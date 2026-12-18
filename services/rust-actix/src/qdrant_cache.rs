use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::time::Duration;
use uuid::Uuid;

use crate::config::Settings;
use crate::models::SemanticVerdict;

const EMBED_COST_PER_M: f64 = 0.15;
pub const DEFAULT_TENANT_ID: &str = "buyamia_global";
const SPARSE_BUCKETS: u32 = 262_144;

/// Deterministic FNV-1a 32-bit sparse lexical vector (exact parity with Python & Go).
pub fn build_lexical_sparse(text: &str) -> (Vec<u32>, Vec<f64>) {
    let mut counts: BTreeMap<u32, f64> = BTreeMap::new();
    let lower = text.to_lowercase();
    for tok in lower.split(|c: char| !c.is_ascii_alphanumeric()) {
        if tok.len() < 2 {
            continue;
        }
        let mut h: u32 = 2166136261;
        for b in tok.as_bytes() {
            h ^= *b as u32;
            h = h.wrapping_mul(16777619);
        }
        let idx = h % SPARSE_BUCKETS;
        *counts.entry(idx).or_insert(0.0) += 1.0;
    }
    let indices: Vec<u32> = counts.keys().copied().collect();
    let values: Vec<f64> = counts.values().copied().collect();
    (indices, values)
}

/// Named Multi-Vectors (text_dense + image_dense + lexical_sparse) + INT8 Quantization + Tenant HNSW.
pub fn build_collection_schema() -> Value {
    json!({
        "vectors": {
            "text_dense": {"size": 768, "distance": "Cosine"},
            "image_dense": {"size": 512, "distance": "Cosine", "on_disk": true}
        },
        "sparse_vectors": {
            "lexical_sparse": {"modifier": "idf"}
        },
        "hnsw_config": {"m": 16, "payload_m": 16},
        "quantization_config": {
            "scalar": {"type": "int8", "quantile": 0.99, "always_ram": true}
        }
    })
}

#[derive(Clone)]
pub struct CloudQdrantL2Cache {
    cfg: Settings,
    client: reqwest::Client,
}

impl CloudQdrantL2Cache {
    pub async fn new(cfg: Settings) -> Self {
        let client = reqwest::Client::builder()
            .timeout(Duration::from_secs(10))
            .connect_timeout(Duration::from_secs(3))
            .build()
            .expect("qdrant http client");
        let q = Self { cfg, client };
        q.ensure_collection().await;
        q
    }

    async fn ensure_payload_indexes(&self) {
        let url = format!(
            "{}/collections/{}/index?wait=true",
            self.cfg.qdrant_url, self.cfg.qdrant_collection
        );
        let indexes = [
            json!({"field_name": "tenant_id", "field_schema": {"type": "keyword", "is_tenant": true}}),
            json!({"field_name": "match", "field_schema": "keyword"}),
        ];
        for body in indexes {
            let _ = self.client.put(&url).json(&body).send().await;
        }
    }

    pub async fn ensure_collection(&self) {
        let url = format!("{}/collections/{}", self.cfg.qdrant_url, self.cfg.qdrant_collection);
        if let Ok(r) = self.client.get(&url).send().await {
            if r.status().is_success() {
                if let Ok(info) = r.json::<Value>().await {
                    if info["result"]["config"]["params"]["vectors"]
                        .get("text_dense")
                        .is_some()
                    {
                        self.ensure_payload_indexes().await;
                        return;
                    }
                }
                // Auto-upgrade legacy single-vector collection to Named Multi-Vectors
                let _ = self.client.delete(&url).send().await;
            }
        }
        let _ = self
            .client
            .put(&url)
            .json(&build_collection_schema())
            .send()
            .await;
        self.ensure_payload_indexes().await;
    }

    pub async fn embed_cloud(&self, text: &str) -> (Option<Vec<f64>>, f64) {
        if self.cfg.gemini_api_key.is_empty() {
            return (None, 0.0);
        }
        let url = format!(
            "{}/models/{}:embedContent?key={}",
            self.cfg.gemini_base_url, self.cfg.gemini_embed_model, self.cfg.gemini_api_key
        );
        let Ok(resp) = self
            .client
            .post(&url)
            .json(&json!({
                "content": {"parts": [{"text": text}]},
                "outputDimensionality": 768
            }))
            .send()
            .await
        else {
            return (None, 0.0);
        };
        if !resp.status().is_success() {
            return (None, 0.0);
        }
        let Ok(data) = resp.json::<Value>().await else {
            return (None, 0.0);
        };
        let Some(arr) = data["embedding"]["values"].as_array() else {
            return (None, 0.0);
        };
        if arr.len() != 768 {
            return (None, 0.0);
        }
        let vec: Vec<f64> = arr.iter().filter_map(|v| v.as_f64()).collect();
        let est_toks = (text.len() as f64 / 4.0).max(4.0);
        let cost = (est_toks / 1_000_000.0) * EMBED_COST_PER_M;
        (Some(vec), cost)
    }

    pub async fn lookup(
        &self,
        pair_text: &str,
        tenant_id: Option<&str>,
    ) -> (Option<SemanticVerdict>, Option<Vec<f64>>, f64) {
        let (vec_opt, embed_cost) = self.embed_cloud(pair_text).await;
        let Some(vec) = vec_opt else {
            return (None, None, embed_cost);
        };
        let tid = tenant_id
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .unwrap_or(DEFAULT_TENANT_ID);
        let url = format!(
            "{}/collections/{}/points/search",
            self.cfg.qdrant_url, self.cfg.qdrant_collection
        );
        let Ok(resp) = self
            .client
            .post(&url)
            .json(&json!({
                "vector": {"name": "text_dense", "vector": vec},
                "filter": {"must": [{"key": "tenant_id", "match": {"value": tid}}]},
                "limit": 1,
                "with_payload": true,
                "score_threshold": self.cfg.qdrant_threshold,
            }))
            .send()
            .await
        else {
            return (None, Some(vec), embed_cost);
        };
        if !resp.status().is_success() {
            return (None, Some(vec), embed_cost);
        }
        let Ok(data) = resp.json::<Value>().await else {
            return (None, Some(vec), embed_cost);
        };
        let Some(top) = data["result"].as_array().and_then(|a| a.first()) else {
            return (None, Some(vec), embed_cost);
        };
        let Some(raw_v) = top["payload"]["verdict_json"].as_str() else {
            return (None, Some(vec), embed_cost);
        };
        let Ok(mut v) = serde_json::from_str::<SemanticVerdict>(raw_v) else {
            return (None, Some(vec), embed_cost);
        };
        v.cache_hit = true;
        v.source = "qdrant_l2_semantic_cache".to_string();
        v.prompt_tokens = 0;
        v.completion_tokens = 0;
        v.cost_usd = (embed_cost * 1_000_000.0).round() / 1_000_000.0;
        v.latency_ms = 0.0;
        (Some(v), Some(vec), embed_cost)
    }

    pub async fn store(
        &self,
        pair_hash: &str,
        pair_text: &str,
        vec_opt: Option<Vec<f64>>,
        verdict: &SemanticVerdict,
        tenant_id: Option<&str>,
    ) {
        let vec = match vec_opt {
            Some(v) if v.len() == 768 => v,
            _ => match self.embed_cloud(pair_text).await.0 {
                Some(v) => v,
                None => return,
            },
        };
        let Ok(v_str) = serde_json::to_string(verdict) else {
            return;
        };
        let tid = tenant_id
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .unwrap_or(DEFAULT_TENANT_ID);
        let key = format!("{}:{}", tid, pair_hash);
        let pt_id = Uuid::new_v5(&Uuid::NAMESPACE_OID, key.as_bytes()).to_string();
        let (sp_idx, sp_val) = build_lexical_sparse(pair_text);
        let vec_json = if sp_idx.is_empty() {
            json!({"text_dense": vec})
        } else {
            json!({
                "text_dense": vec,
                "lexical_sparse": {"indices": sp_idx, "values": sp_val}
            })
        };
        let match_str = serde_json::to_value(verdict.verdict)
            .ok()
            .and_then(|v| v.as_str().map(str::to_string))
            .unwrap_or_else(|| "unsure".to_string());
        let url = format!(
            "{}/collections/{}/points?wait=false",
            self.cfg.qdrant_url, self.cfg.qdrant_collection
        );
        let _ = self
            .client
            .put(&url)
            .json(&json!({
                "points": [{
                    "id": pt_id,
                    "vector": vec_json,
                    "payload": {
                        "tenant_id": tid,
                        "match": match_str,
                        "pair_hash": pair_hash,
                        "pair_text": pair_text,
                        "verdict_json": v_str,
                    }
                }]
            }))
            .send()
            .await;
    }

    pub async fn clear(&self) {
        let url = format!("{}/collections/{}", self.cfg.qdrant_url, self.cfg.qdrant_collection);
        let _ = self.client.delete(&url).send().await;
        self.ensure_collection().await;
    }

    pub async fn health(&self) -> Value {
        let url = format!("{}/collections/{}", self.cfg.qdrant_url, self.cfg.qdrant_collection);
        match self.client.get(&url).send().await {
            Ok(r) if r.status().is_success() => json!({
                "status": "ok",
                "backend": "qdrant",
                "collection": self.cfg.qdrant_collection,
                "vectors": ["text_dense(768d)", "image_dense(512d)", "lexical_sparse(idf)"],
                "quantization": "int8",
                "tenant_index": true,
            }),
            Ok(r) => json!({
                "status": "degraded",
                "backend": "qdrant",
                "http_status": r.status().as_u16(),
            }),
            Err(e) => json!({
                "status": "error",
                "backend": "qdrant",
                "error": e.to_string(),
            }),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fnv1a_bucket(tok: &str) -> u32 {
        let mut h: u32 = 2166136261;
        for b in tok.as_bytes() {
            h ^= *b as u32;
            h = h.wrapping_mul(16777619);
        }
        h % SPARSE_BUCKETS
    }

    #[test]
    fn test_collection_schema_named_multivectors_and_int8() {
        let s = build_collection_schema();
        assert_eq!(s["vectors"]["text_dense"]["size"], 768);
        assert_eq!(s["vectors"]["text_dense"]["distance"], "Cosine");
        assert_eq!(s["vectors"]["image_dense"]["size"], 512);
        assert_eq!(s["vectors"]["image_dense"]["on_disk"], true);
        assert_eq!(s["sparse_vectors"]["lexical_sparse"]["modifier"], "idf");
        assert_eq!(s["hnsw_config"]["payload_m"], 16);
        assert_eq!(s["quantization_config"]["scalar"]["type"], "int8");
    }

    #[test]
    fn test_build_lexical_sparse_parity() {
        let (indices, values) =
            build_lexical_sparse("Greenfields UHT Milk 1L || greenfields fresh uht");
        assert_eq!(indices.len(), values.len());
        assert!(!indices.is_empty());
        for w in indices.windows(2) {
            assert!(w[0] < w[1]);
        }
        let gf = fnv1a_bucket("greenfields");
        let pos = indices.iter().position(|&x| x == gf).expect("greenfields bucket");
        assert_eq!(values[pos], 2.0);

        let (empty_i, _) = build_lexical_sparse("a b c");
        assert!(empty_i.is_empty());
    }
}
