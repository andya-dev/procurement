package infra

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"math"
	"net/http"
	"regexp"
	"sort"
	"strings"
	"time"

	"buyamia-lfl-option-c-go/internal/config"
	"buyamia-lfl-option-c-go/internal/domain"
	"github.com/google/uuid"
)

const (
	embedCostPerM   = 0.15
	DefaultTenantID = "buyamia_global"
	sparseBuckets   = 262144
)

var sparseTokenRe = regexp.MustCompile(`[a-z0-9]+`)

// SparseVector represents a Qdrant sparse lexical vector (indices + TF values).
type SparseVector struct {
	Indices []uint32  `json:"indices"`
	Values  []float64 `json:"values"`
}

// BuildLexicalSparse computes a deterministic FNV-1a 32-bit sparse vector matching Python & Rust parity.
func BuildLexicalSparse(text string) SparseVector {
	counts := map[uint32]float64{}
	for _, tok := range sparseTokenRe.FindAllString(strings.ToLower(text), -1) {
		if len(tok) < 2 {
			continue
		}
		var h uint32 = 2166136261
		for i := 0; i < len(tok); i++ {
			h ^= uint32(tok[i])
			h *= 16777619
		}
		idx := h % sparseBuckets
		counts[idx] += 1.0
	}
	indices := make([]uint32, 0, len(counts))
	for k := range counts {
		indices = append(indices, k)
	}
	sort.Slice(indices, func(i, j int) bool { return indices[i] < indices[j] })
	values := make([]float64, len(indices))
	for i, idx := range indices {
		values[i] = counts[idx]
	}
	return SparseVector{Indices: indices, Values: values}
}

// BuildQdrantCollectionSchema returns the Named Multi-Vectors + Sparse + INT8 + Tenant HNSW schema.
func BuildQdrantCollectionSchema() map[string]any {
	return map[string]any{
		"vectors": map[string]any{
			"text_dense":  map[string]any{"size": 768, "distance": "Cosine"},
			"image_dense": map[string]any{"size": 512, "distance": "Cosine", "on_disk": true},
		},
		"sparse_vectors": map[string]any{
			"lexical_sparse": map[string]any{"modifier": "idf"},
		},
		"hnsw_config": map[string]any{"m": 16, "payload_m": 16},
		"quantization_config": map[string]any{
			"scalar": map[string]any{"type": "int8", "quantile": 0.99, "always_ram": true},
		},
	}
}

// QdrantSemanticCache implements Cloud-Native Multi-Vector, Tenant-Isolated Qdrant L2 Cache:
//   - Named Multi-Vectors (`text_dense` 768d + `image_dense` 512d + `lexical_sparse` IDF)
//   - Tenant-aware HNSW (`tenant_id` payload index with `is_tenant: true`) for White-Label SaaS
//   - Indexed `match` keyword field for O(1) stale `unsure` invalidation
//   - INT8 Scalar Quantization (4x RAM reduction)
type QdrantSemanticCache struct {
	qdrantURL     string
	collection    string
	geminiBaseURL string
	geminiAPIKey  string
	embedModel    string
	threshold     float64
	httpClient    *http.Client
}

func NewQdrantSemanticCache(cfg config.Settings) *QdrantSemanticCache {
	tr := &http.Transport{
		MaxIdleConns:        64,
		MaxIdleConnsPerHost: 32,
		IdleConnTimeout:     90 * time.Second,
		ForceAttemptHTTP2:   true,
	}
	c := &QdrantSemanticCache{
		qdrantURL:     cfg.QdrantURL,
		collection:    cfg.QdrantCollection,
		geminiBaseURL: cfg.GeminiBaseURL,
		geminiAPIKey:  cfg.GeminiAPIKey,
		embedModel:    cfg.GeminiEmbedModel,
		threshold:     cfg.QdrantSemanticThreshold,
		httpClient:    &http.Client{Transport: tr, Timeout: 10 * time.Second},
	}
	_ = c.EnsureCollection(context.Background())
	return c
}

func (q *QdrantSemanticCache) ensurePayloadIndexes(ctx context.Context) {
	base := fmt.Sprintf("%s/collections/%s/index?wait=true", q.qdrantURL, q.collection)
	indexes := []map[string]any{
		{"field_name": "tenant_id", "field_schema": map[string]any{"type": "keyword", "is_tenant": true}},
		{"field_name": "match", "field_schema": "keyword"},
	}
	for _, idxBody := range indexes {
		b, _ := json.Marshal(idxBody)
		req, _ := http.NewRequestWithContext(ctx, http.MethodPut, base, bytes.NewReader(b))
		req.Header.Set("Content-Type", "application/json")
		if resp, err := q.httpClient.Do(req); err == nil {
			_ = resp.Body.Close()
		}
	}
}

func (q *QdrantSemanticCache) EnsureCollection(ctx context.Context) error {
	url := fmt.Sprintf("%s/collections/%s", q.qdrantURL, q.collection)
	req, _ := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	resp, err := q.httpClient.Do(req)
	if err == nil {
		if resp.StatusCode == http.StatusOK {
			var info map[string]any
			_ = json.NewDecoder(resp.Body).Decode(&info)
			_ = resp.Body.Close()
			if res, ok := info["result"].(map[string]any); ok {
				if cfg, ok := res["config"].(map[string]any); ok {
					if params, ok := cfg["params"].(map[string]any); ok {
						if vecs, ok := params["vectors"].(map[string]any); ok {
							if _, hasNamed := vecs["text_dense"]; hasNamed {
								q.ensurePayloadIndexes(ctx)
								return nil
							}
						}
					}
				}
			}
			// Auto-upgrade legacy unnamed single-vector collection to Named Multi-Vectors
			delReq, _ := http.NewRequestWithContext(ctx, http.MethodDelete, url, nil)
			if delResp, delErr := q.httpClient.Do(delReq); delErr == nil {
				_ = delResp.Body.Close()
			}
		} else {
			_ = resp.Body.Close()
		}
	}
	body, _ := json.Marshal(BuildQdrantCollectionSchema())
	putReq, _ := http.NewRequestWithContext(ctx, http.MethodPut, url, bytes.NewReader(body))
	putReq.Header.Set("Content-Type", "application/json")
	putResp, err := q.httpClient.Do(putReq)
	if err != nil {
		return err
	}
	_ = putResp.Body.Close()
	q.ensurePayloadIndexes(ctx)
	return nil
}

func (q *QdrantSemanticCache) EmbedCloud(ctx context.Context, text string) ([]float64, float64, error) {
	if q.geminiAPIKey == "" {
		return nil, 0, fmt.Errorf("GEMINI_API_KEY not configured")
	}
	url := fmt.Sprintf("%s/models/%s:embedContent?key=%s", q.geminiBaseURL, q.embedModel, q.geminiAPIKey)
	body, _ := json.Marshal(map[string]any{
		"content":              map[string]any{"parts": []map[string]string{{"text": text}}},
		"outputDimensionality": 768,
	})
	req, _ := http.NewRequestWithContext(ctx, http.MethodPost, url, bytes.NewReader(body))
	req.Header.Set("Content-Type", "application/json")
	resp, err := q.httpClient.Do(req)
	if err != nil {
		return nil, 0, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return nil, 0, fmt.Errorf("gemini embed HTTP %d", resp.StatusCode)
	}
	var out struct {
		Embedding struct {
			Values []float64 `json:"values"`
		} `json:"embedding"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&out); err != nil {
		return nil, 0, err
	}
	if len(out.Embedding.Values) != 768 {
		return nil, 0, fmt.Errorf("unexpected embedding dim %d", len(out.Embedding.Values))
	}
	estToks := math.Max(float64(len(text))/4.0, 4.0)
	cost := (estToks / 1_000_000.0) * embedCostPerM
	return out.Embedding.Values, cost, nil
}

func normalizeTenant(tenantID string) string {
	t := strings.TrimSpace(tenantID)
	if t == "" {
		return DefaultTenantID
	}
	return t
}

func (q *QdrantSemanticCache) Lookup(ctx context.Context, pairText string, tenantID ...string) (*domain.SemanticVerdict, []float64, float64, bool) {
	vec, embedCost, err := q.EmbedCloud(ctx, pairText)
	if err != nil {
		return nil, nil, embedCost, false
	}
	tid := DefaultTenantID
	if len(tenantID) > 0 {
		tid = normalizeTenant(tenantID[0])
	}
	body, _ := json.Marshal(map[string]any{
		"vector": map[string]any{"name": "text_dense", "vector": vec},
		"filter": map[string]any{
			"must": []map[string]any{
				{"key": "tenant_id", "match": map[string]any{"value": tid}},
			},
		},
		"limit":           1,
		"with_payload":    true,
		"score_threshold": q.threshold,
	})
	url := fmt.Sprintf("%s/collections/%s/points/search", q.qdrantURL, q.collection)
	req, _ := http.NewRequestWithContext(ctx, http.MethodPost, url, bytes.NewReader(body))
	req.Header.Set("Content-Type", "application/json")
	resp, err := q.httpClient.Do(req)
	if err != nil {
		return nil, vec, embedCost, false
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return nil, vec, embedCost, false
	}
	var sr struct {
		Result []struct {
			Score   float64        `json:"score"`
			Payload map[string]any `json:"payload"`
		} `json:"result"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&sr); err != nil || len(sr.Result) == 0 {
		return nil, vec, embedCost, false
	}
	top := sr.Result[0]
	rawV, ok := top.Payload["verdict_json"].(string)
	if !ok || rawV == "" {
		return nil, vec, embedCost, false
	}
	var v domain.SemanticVerdict
	if err := json.Unmarshal([]byte(rawV), &v); err != nil {
		return nil, vec, embedCost, false
	}
	v.CacheHit = true
	v.Source = "qdrant_l2_semantic_cache"
	v.SemanticScore = top.Score
	v.PromptTokens = 0
	v.CompletionTokens = 0
	v.CostUSD = math.Round(embedCost*1_000_000.0) / 1_000_000.0
	v.LatencyMS = 0
	return &v, vec, embedCost, true
}

func (q *QdrantSemanticCache) Store(ctx context.Context, pairHash, pairText string, vec []float64, verdict domain.SemanticVerdict, tenantID ...string) {
	if len(vec) != 768 {
		var err error
		vec, _, err = q.EmbedCloud(ctx, pairText)
		if err != nil {
			return
		}
	}
	vBytes, err := json.Marshal(verdict)
	if err != nil {
		return
	}
	tid := DefaultTenantID
	if len(tenantID) > 0 {
		tid = normalizeTenant(tenantID[0])
	}
	pointID := uuid.NewSHA1(uuid.NameSpaceOID, []byte(tid+":"+pairHash)).String()
	vecs := map[string]any{"text_dense": vec}
	sparse := BuildLexicalSparse(pairText)
	if len(sparse.Indices) > 0 {
		vecs["lexical_sparse"] = sparse
	}
	body, _ := json.Marshal(map[string]any{
		"points": []map[string]any{
			{
				"id":     pointID,
				"vector": vecs,
				"payload": map[string]any{
					"tenant_id":    tid,
					"match":        string(verdict.Match),
					"pair_hash":    pairHash,
					"pair_text":    pairText,
					"verdict_json": string(vBytes),
				},
			},
		},
	})
	url := fmt.Sprintf("%s/collections/%s/points?wait=false", q.qdrantURL, q.collection)
	req, _ := http.NewRequestWithContext(ctx, http.MethodPut, url, bytes.NewReader(body))
	req.Header.Set("Content-Type", "application/json")
	resp, err := q.httpClient.Do(req)
	if err == nil {
		_ = resp.Body.Close()
	}
}

func (q *QdrantSemanticCache) Clear(ctx context.Context) error {
	url := fmt.Sprintf("%s/collections/%s", q.qdrantURL, q.collection)
	req, _ := http.NewRequestWithContext(ctx, http.MethodDelete, url, nil)
	if resp, err := q.httpClient.Do(req); err == nil {
		_ = resp.Body.Close()
	}
	return q.EnsureCollection(ctx)
}

func (q *QdrantSemanticCache) Health(ctx context.Context) map[string]any {
	req, _ := http.NewRequestWithContext(ctx, http.MethodGet, q.qdrantURL+"/collections/"+q.collection, nil)
	resp, err := q.httpClient.Do(req)
	if err != nil {
		return map[string]any{"status": "error", "backend": "qdrant", "error": err.Error()}
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusOK {
		return map[string]any{
			"status":       "ok",
			"backend":      "qdrant",
			"collection":   q.collection,
			"vectors":      []string{"text_dense(768d)", "image_dense(512d)", "lexical_sparse(idf)"},
			"quantization": "int8",
			"tenant_index": true,
		}
	}
	return map[string]any{"status": "degraded", "backend": "qdrant", "http_status": resp.StatusCode}
}
