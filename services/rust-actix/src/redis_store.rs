use redis::aio::ConnectionManager;
use redis::{AsyncCommands, Script};
use serde_json::{json, Value};
use uuid::Uuid;

use crate::config::Settings;
use crate::models::SemanticVerdict;

const RELEASE_LOCK_LUA: &str = r#"
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"#;

#[derive(Clone)]
pub struct RedisStore {
    conn: ConnectionManager,
    prefix: String,
    cache_ttl: u64,
    idemp_ttl: u64,
    lock_ms: u64,
    cb_threshold: i64,
    cb_reset_secs: u64,
    pub stream_key: String,
    pub dlq_stream_key: String,
    pub consumer_group: String,
}

impl RedisStore {
    pub async fn connect(cfg: &Settings) -> Result<Self, redis::RedisError> {
        let client = redis::Client::open(cfg.redis_url.as_str())?;
        let conn = ConnectionManager::new(client).await?;
        let prefix = cfg.redis_prefix.clone();
        let store = Self {
            conn,
            stream_key: format!("{prefix}:jobs:pending"),
            dlq_stream_key: format!("{prefix}:jobs:dlq"),
            consumer_group: "lfl_b_workers".to_string(),
            prefix,
            cache_ttl: cfg.cache_ttl_seconds,
            idemp_ttl: cfg.idempotency_ttl_seconds,
            lock_ms: cfg.singleflight_lock_ms,
            cb_threshold: cfg.cb_failure_threshold,
            cb_reset_secs: cfg.cb_reset_seconds,
        };
        store.ensure_stream_group().await;
        Ok(store)
    }

    fn k(&self, suffix: &str) -> String {
        format!("{}:{suffix}", self.prefix)
    }

    pub async fn ensure_stream_group(&self) {
        let mut c = self.conn.clone();
        let _: Result<String, _> = redis::cmd("XGROUP")
            .arg("CREATE")
            .arg(&self.stream_key)
            .arg(&self.consumer_group)
            .arg("0")
            .arg("MKSTREAM")
            .query_async(&mut c)
            .await;
    }

    pub async fn get_idempotency(&self, key: &str) -> Option<Value> {
        let mut c = self.conn.clone();
        let raw: Option<String> = c.get(self.k(&format!("idemp:{key}"))).await.ok()?;
        raw.and_then(|s| serde_json::from_str(&s).ok())
    }

    pub async fn set_idempotency(&self, key: &str, payload: &Value) {
        let mut c = self.conn.clone();
        if let Ok(s) = serde_json::to_string(payload) {
            let _: Result<(), _> = c.set_ex(self.k(&format!("idemp:{key}")), s, self.idemp_ttl).await;
        }
    }

    pub async fn get_pair_verdict(&self, pair_hash: &str) -> Option<SemanticVerdict> {
        let mut c = self.conn.clone();
        let raw: Option<String> = c.get(self.k(&format!("pair:{pair_hash}"))).await.ok()?;
        let mut v: SemanticVerdict = serde_json::from_str(&raw?).ok()?;
        v.cache_hit = true;
        v.source = "redis_l1_cache".to_string();
        v.prompt_tokens = 0;
        v.completion_tokens = 0;
        v.cost_usd = 0.0;
        v.latency_ms = 0.0;
        Some(v)
    }

    pub async fn set_pair_verdict(&self, pair_hash: &str, verdict: &SemanticVerdict) {
        let mut c = self.conn.clone();
        if let Ok(s) = serde_json::to_string(verdict) {
            let _: Result<(), _> = c.set_ex(self.k(&format!("pair:{pair_hash}")), s, self.cache_ttl).await;
        }
    }

    pub async fn acquire_singleflight(&self, pair_hash: &str) -> Option<String> {
        let mut c = self.conn.clone();
        let token = Uuid::new_v4().simple().to_string();
        let res: Result<Option<String>, _> = redis::cmd("SET")
            .arg(self.k(&format!("lock:{pair_hash}")))
            .arg(&token)
            .arg("NX")
            .arg("PX")
            .arg(self.lock_ms)
            .query_async(&mut c)
            .await;
        match res {
            Ok(Some(_)) => Some(token),
            _ => None,
        }
    }

    pub async fn release_singleflight(&self, pair_hash: &str, token: &str) {
        let mut c = self.conn.clone();
        let script = Script::new(RELEASE_LOCK_LUA);
        let _: Result<i32, _> = script
            .key(self.k(&format!("lock:{pair_hash}")))
            .arg(token)
            .invoke_async(&mut c)
            .await;
    }

    pub async fn is_circuit_open(&self, provider: &str) -> bool {
        let mut c = self.conn.clone();
        let v: Option<String> = c.get(self.k(&format!("cb:{provider}:open"))).await.ok().flatten();
        v.as_deref() == Some("1")
    }

    pub async fn record_provider_failure(&self, provider: &str) {
        let mut c = self.conn.clone();
        let fk = self.k(&format!("cb:{provider}:fails"));
        if let Ok(count) = c.incr::<_, _, i64>(&fk, 1).await {
            let _: Result<(), _> = c.expire(&fk, (self.cb_reset_secs * 2) as i64).await;
            if count >= self.cb_threshold {
                let _: Result<(), _> = c
                    .set_ex(self.k(&format!("cb:{provider}:open")), "1", self.cb_reset_secs)
                    .await;
            }
        }
    }

    pub async fn record_provider_success(&self, provider: &str) {
        let mut c = self.conn.clone();
        let _: Result<(), _> = c
            .del(&[
                self.k(&format!("cb:{provider}:fails")),
                self.k(&format!("cb:{provider}:open")),
            ])
            .await;
    }

    pub async fn enqueue_batch_job(&self, payload: &Value) -> Result<String, redis::RedisError> {
        self.ensure_stream_group().await;
        let mut c = self.conn.clone();
        let s = serde_json::to_string(payload).unwrap_or_else(|_| "{}".to_string());
        let id: String = redis::cmd("XADD")
            .arg(&self.stream_key)
            .arg("*")
            .arg("payload")
            .arg(s)
            .query_async(&mut c)
            .await?;
        Ok(id)
    }

    pub async fn push_dlq(&self, entry: &Value) {
        let mut c = self.conn.clone();
        if let Ok(s) = serde_json::to_string(entry) {
            let _: Result<String, _> = redis::cmd("XADD")
                .arg(&self.dlq_stream_key)
                .arg("*")
                .arg("payload")
                .arg(s)
                .query_async(&mut c)
                .await;
        }
    }

    pub async fn read_job_batch(&self, consumer: &str) -> Vec<(String, Value)> {
        let mut c = self.conn.clone();
        // Non-blocking XREADGROUP so we never block the shared multiplexed Redis ConnectionManager!
        let res: Result<redis::Value, _> = redis::cmd("XREADGROUP")
            .arg("GROUP")
            .arg(&self.consumer_group)
            .arg(consumer)
            .arg("COUNT")
            .arg(5)
            .arg("STREAMS")
            .arg(&self.stream_key)
            .arg(">")
            .query_async(&mut c)
            .await;

        let mut out = Vec::new();
        if let Ok(redis::Value::Array(streams)) = res {
            for stream_entry in streams {
                if let redis::Value::Array(parts) = stream_entry {
                    if parts.len() == 2 {
                        if let redis::Value::Array(messages) = &parts[1] {
                            for msg in messages {
                                if let redis::Value::Array(m_parts) = msg {
                                    if m_parts.len() == 2 {
                                        let id = match &m_parts[0] {
                                            redis::Value::BulkString(b) => String::from_utf8_lossy(b).to_string(),
                                            _ => continue,
                                        };
                                        if let redis::Value::Array(kvs) = &m_parts[1] {
                                            let mut idx = 0;
                                            while idx + 1 < kvs.len() {
                                                let k = match &kvs[idx] {
                                                    redis::Value::BulkString(b) => String::from_utf8_lossy(b),
                                                    _ => std::borrow::Cow::Borrowed(""),
                                                };
                                                if k == "payload" {
                                                    if let redis::Value::BulkString(val_b) = &kvs[idx + 1] {
                                                        if let Ok(v) = serde_json::from_slice::<Value>(val_b) {
                                                            out.push((id.clone(), v));
                                                        }
                                                    }
                                                }
                                                idx += 2;
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        out
    }

    pub async fn ack_job(&self, msg_id: &str) {
        let mut c = self.conn.clone();
        let _: Result<i64, _> = redis::cmd("XACK")
            .arg(&self.stream_key)
            .arg(&self.consumer_group)
            .arg(msg_id)
            .query_async(&mut c)
            .await;
    }

    pub async fn clear_namespace(&self) -> usize {
        let mut c = self.conn.clone();
        let pattern = format!("{}:*", self.prefix);
        let keys: Vec<String> = redis::cmd("KEYS")
            .arg(&pattern)
            .query_async(&mut c)
            .await
            .unwrap_or_default();
        let to_del: Vec<String> = keys.into_iter().filter(|k| !k.contains(":jobs:")).collect();
        let count = to_del.len();
        if !to_del.is_empty() {
            let _: Result<usize, _> = c.del(to_del).await;
        }
        count
    }

    pub async fn health(&self) -> Value {
        let mut c = self.conn.clone();
        match redis::cmd("PING").query_async::<String>(&mut c).await {
            Ok(p) if p == "PONG" => json!({"status": "ok", "backend": "redis"}),
            Ok(p) => json!({"status": "degraded", "backend": "redis", "reply": p}),
            Err(e) => json!({"status": "error", "backend": "redis", "error": e.to_string()}),
        }
    }
}
