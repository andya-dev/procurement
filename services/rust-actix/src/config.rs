use std::env;
use std::path::PathBuf;

#[derive(Clone, Debug)]
pub struct Settings {
    pub architecture_option: String,
    pub service_name: String,
    pub rule_version: String,
    pub prompt_version: String,
    pub database_url: String,
    pub redis_url: String,
    pub redis_prefix: String,
    pub gemini_api_key: String,
    pub gemini_model: String,
    pub gemini_tier2_model: String,
    pub gemini_embed_model: String,
    pub gemini_base_url: String,
    pub qdrant_url: String,
    pub qdrant_collection: String,
    pub qdrant_threshold: f64,
    pub cascade_conf_threshold: f64,
    pub ollama_base_url: String,
    pub ollama_chat_model: String,
    pub port: u16,
    pub cache_ttl_seconds: u64,
    pub idempotency_ttl_seconds: u64,
    pub singleflight_lock_ms: u64,
    pub llm_timeout_seconds: u64,
    pub cb_failure_threshold: i64,
    pub cb_reset_seconds: u64,
}

impl Settings {
    pub fn load() -> Self {
        // Load root .env or infra/.env if present
        let candidates = [
            PathBuf::from("../../.env"),
            PathBuf::from("../../infra/.env"),
            PathBuf::from("../infra/.env"),
            PathBuf::from("infra/.env"),
            PathBuf::from(".env"),
        ];
        for p in candidates {
            if p.exists() {
                let _ = dotenvy::from_path(&p);
                break;
            }
        }

        Self {
            architecture_option: "B".to_string(),
            service_name: "buyamia-lfl-option-b-rust".to_string(),
            rule_version: "units-v1.3.0-rs".to_string(),
            prompt_version: "semantic-judge-v1.2.0".to_string(),
            database_url: env::var("DATABASE_URL").unwrap_or_else(|_| {
                "postgresql://buyamia:buyamia2026@127.0.0.1:5434/buyamia_lfl".to_string()
            }),
            redis_url: env::var("REDIS_URL")
                .unwrap_or_else(|_| "redis://127.0.0.1:6379/0".to_string()),
            redis_prefix: "lfl:b".to_string(),
            gemini_api_key: env::var("GEMINI_API_KEY").unwrap_or_default(),
            gemini_model: env::var("GEMINI_MODEL")
                .unwrap_or_else(|_| "gemini-3.5-flash-lite".to_string()),
            gemini_tier2_model: env::var("GEMINI_TIER2_MODEL")
                .unwrap_or_else(|_| "gemini-3.5-flash".to_string()),
            gemini_embed_model: env::var("GEMINI_EMBED_MODEL")
                .unwrap_or_else(|_| "gemini-embedding-001".to_string()),
            gemini_base_url: env::var("GEMINI_BASE_URL")
                .unwrap_or_else(|_| "https://generativelanguage.googleapis.com/v1beta".to_string()),
            qdrant_url: env::var("QDRANT_URL")
                .unwrap_or_else(|_| "http://127.0.0.1:6333".to_string()),
            qdrant_collection: "lfl_b_l2_cloud".to_string(),
            qdrant_threshold: env::var("QDRANT_SEMANTIC_THRESHOLD")
                .ok()
                .and_then(|s| s.parse().ok())
                .unwrap_or(0.93),
            cascade_conf_threshold: env::var("CASCADE_OLLAMA_CONFIDENCE_THRESHOLD")
                .ok()
                .and_then(|s| s.parse().ok())
                .unwrap_or(0.85),
            ollama_base_url: env::var("OLLAMA_BASE_URL")
                .unwrap_or_else(|_| "http://127.0.0.1:11434".to_string()),
            ollama_chat_model: env::var("OLLAMA_CHAT_MODEL")
                .unwrap_or_else(|_| "qwen2.5:7b".to_string()),
            port: env::var("OPTION_B_PORT")
                .ok()
                .and_then(|s| s.parse().ok())
                .unwrap_or(8002),
            cache_ttl_seconds: env::var("CACHE_TTL_SECONDS")
                .ok()
                .and_then(|s| s.parse().ok())
                .unwrap_or(604800),
            idempotency_ttl_seconds: env::var("IDEMPOTENCY_TTL_SECONDS")
                .ok()
                .and_then(|s| s.parse().ok())
                .unwrap_or(86400),
            singleflight_lock_ms: env::var("SINGLEFLIGHT_LOCK_MS")
                .ok()
                .and_then(|s| s.parse().ok())
                .unwrap_or(15000),
            llm_timeout_seconds: env::var("LLM_TIMEOUT_SECONDS")
                .ok()
                .and_then(|s| s.parse().ok())
                .unwrap_or(12),
            cb_failure_threshold: env::var("CIRCUIT_BREAKER_FAILURE_THRESHOLD")
                .ok()
                .and_then(|s| s.parse().ok())
                .unwrap_or(5),
            cb_reset_seconds: env::var("CIRCUIT_BREAKER_RESET_SECONDS")
                .ok()
                .and_then(|s| s.parse().ok())
                .unwrap_or(30),
        }
    }
}
