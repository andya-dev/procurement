package infra

import (
	"context"
	"encoding/json"
	"strings"
	"time"

	"buyamia-lfl-option-c-go/internal/config"
	"buyamia-lfl-option-c-go/internal/domain"
	"github.com/google/uuid"
	"github.com/redis/go-redis/v9"
)

var releaseLockLua = redis.NewScript(`
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
`)

type RedisStore struct {
	client        *redis.Client
	prefix        string
	cacheTTL      time.Duration
	idempTTL      time.Duration
	lockTTL       time.Duration
	cbThreshold   int64
	cbResetTTL    time.Duration
	StreamKey     string
	DLQStreamKey  string
	ConsumerGroup string
}

func NewRedisStore(cfg config.Settings) (*RedisStore, error) {
	opts, err := redis.ParseURL(cfg.RedisURL)
	if err != nil {
		return nil, err
	}
	opts.DialTimeout = 3 * time.Second
	opts.ReadTimeout = 5 * time.Second
	opts.WriteTimeout = 5 * time.Second
	client := redis.NewClient(opts)

	st := &RedisStore{
		client:        client,
		prefix:        cfg.RedisPrefix,
		cacheTTL:      time.Duration(cfg.CacheTTLSeconds) * time.Second,
		idempTTL:      time.Duration(cfg.IdempotencyTTLSeconds) * time.Second,
		lockTTL:       time.Duration(cfg.SingleflightLockMS) * time.Millisecond,
		cbThreshold:   cfg.CBFailureThreshold,
		cbResetTTL:    time.Duration(cfg.CBResetSeconds) * time.Second,
		StreamKey:     cfg.RedisPrefix + ":jobs:pending",
		DLQStreamKey:  cfg.RedisPrefix + ":jobs:dlq",
		ConsumerGroup: "lfl_c_workers",
	}
	st.EnsureStreamGroup(context.Background())
	return st, nil
}

func (r *RedisStore) Close() error { return r.client.Close() }

func (r *RedisStore) k(suffix string) string { return r.prefix + ":" + suffix }

func (r *RedisStore) EnsureStreamGroup(ctx context.Context) {
	_ = r.client.XGroupCreateMkStream(ctx, r.StreamKey, r.ConsumerGroup, "0").Err()
}

func (r *RedisStore) GetIdempotency(ctx context.Context, key string) ([]byte, bool) {
	val, err := r.client.Get(ctx, r.k("idemp:"+key)).Bytes()
	if err != nil || len(val) == 0 {
		return nil, false
	}
	return val, true
}

func (r *RedisStore) SetIdempotency(ctx context.Context, key string, payload any) {
	if b, err := json.Marshal(payload); err == nil {
		_ = r.client.Set(ctx, r.k("idemp:"+key), b, r.idempTTL).Err()
	}
}

func (r *RedisStore) GetPairVerdict(ctx context.Context, pairHash string) (*domain.SemanticVerdict, bool) {
	b, err := r.client.Get(ctx, r.k("pair:"+pairHash)).Bytes()
	if err != nil || len(b) == 0 {
		return nil, false
	}
	var v domain.SemanticVerdict
	if err := json.Unmarshal(b, &v); err != nil {
		return nil, false
	}
	v.CacheHit = true
	v.Source = "redis_l1_cache"
	v.PromptTokens = 0
	v.CompletionTokens = 0
	v.CostUSD = 0
	v.LatencyMS = 0
	return &v, true
}

func (r *RedisStore) SetPairVerdict(ctx context.Context, pairHash string, v domain.SemanticVerdict) {
	if b, err := json.Marshal(v); err == nil {
		_ = r.client.Set(ctx, r.k("pair:"+pairHash), b, r.cacheTTL).Err()
	}
}

func (r *RedisStore) AcquireSingleflight(ctx context.Context, pairHash string) (string, bool) {
	tok := strings.ReplaceAll(uuid.NewString(), "-", "")
	ok, err := r.client.SetNX(ctx, r.k("lock:"+pairHash), tok, r.lockTTL).Result()
	if err != nil || !ok {
		return "", false
	}
	return tok, true
}

func (r *RedisStore) ReleaseSingleflight(ctx context.Context, pairHash, token string) {
	_ = releaseLockLua.Run(ctx, r.client, []string{r.k("lock:" + pairHash)}, token).Err()
}

func (r *RedisStore) IsCircuitOpen(ctx context.Context, provider string) bool {
	val, err := r.client.Get(ctx, r.k("cb:"+provider+":open")).Result()
	return err == nil && val == "1"
}

func (r *RedisStore) RecordProviderFailure(ctx context.Context, provider string) {
	fk := r.k("cb:" + provider + ":fails")
	cnt, err := r.client.Incr(ctx, fk).Result()
	if err == nil {
		_ = r.client.Expire(ctx, fk, r.cbResetTTL*2).Err()
		if cnt >= r.cbThreshold {
			_ = r.client.Set(ctx, r.k("cb:"+provider+":open"), "1", r.cbResetTTL).Err()
		}
	}
}

func (r *RedisStore) RecordProviderSuccess(ctx context.Context, provider string) {
	_ = r.client.Del(ctx, r.k("cb:"+provider+":fails"), r.k("cb:"+provider+":open")).Err()
}

func (r *RedisStore) EnqueueBatchJob(ctx context.Context, payload any) (string, error) {
	r.EnsureStreamGroup(ctx)
	b, _ := json.Marshal(payload)
	return r.client.XAdd(ctx, &redis.XAddArgs{
		Stream: r.StreamKey,
		Values: map[string]any{"payload": string(b)},
	}).Result()
}

func (r *RedisStore) PushDLQ(ctx context.Context, entry any) {
	b, _ := json.Marshal(entry)
	_ = r.client.XAdd(ctx, &redis.XAddArgs{
		Stream: r.DLQStreamKey,
		Values: map[string]any{"payload": string(b)},
	}).Err()
}

type StreamJobEntry struct {
	ID      string
	Payload map[string]any
}

func (r *RedisStore) ReadJobBatch(ctx context.Context, consumer string) []StreamJobEntry {
	res, err := r.client.XReadGroup(ctx, &redis.XReadGroupArgs{
		Group:    r.ConsumerGroup,
		Consumer: consumer,
		Streams:  []string{r.StreamKey, ">"},
		Count:    5,
		Block:    -1, // Non-blocking so Redis pool never stalls!
	}).Result()
	if err != nil {
		return nil
	}
	var out []StreamJobEntry
	for _, st := range res {
		for _, msg := range st.Messages {
			if raw, ok := msg.Values["payload"].(string); ok {
				var p map[string]any
				if json.Unmarshal([]byte(raw), &p) == nil {
					out = append(out, StreamJobEntry{ID: msg.ID, Payload: p})
				}
			}
		}
	}
	return out
}

func (r *RedisStore) AckJob(ctx context.Context, msgID string) {
	_ = r.client.XAck(ctx, r.StreamKey, r.ConsumerGroup, msgID).Err()
}

func (r *RedisStore) ClearNamespace(ctx context.Context) int {
	keys, err := r.client.Keys(ctx, r.prefix+":*").Result()
	if err != nil {
		return 0
	}
	var toDel []string
	for _, k := range keys {
		if !strings.Contains(k, ":jobs:") {
			toDel = append(toDel, k)
		}
	}
	if len(toDel) > 0 {
		_ = r.client.Del(ctx, toDel...).Err()
	}
	return len(toDel)
}

func (r *RedisStore) Health(ctx context.Context) map[string]any {
	pong, err := r.client.Ping(ctx).Result()
	if err != nil {
		return map[string]any{"status": "error", "backend": "redis", "error": err.Error()}
	}
	if pong == "PONG" {
		return map[string]any{"status": "ok", "backend": "redis"}
	}
	return map[string]any{"status": "degraded", "backend": "redis", "reply": pong}
}
