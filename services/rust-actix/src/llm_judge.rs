use serde::Deserialize;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::time::{Duration, Instant};

use crate::config::Settings;
use crate::models::{ClientItemInput, MatchVerdict, SemanticVerdict, SupplierOfferInput};
use crate::redis_store::RedisStore;

// Official Google Gemini API Pricing (Dec 2026 · https://ai.google.dev/gemini-api/docs/pricing)
// USD per 1M tokens (paid tier; output includes thinking tokens)
const GEMINI_LITE_IN_PER_M: f64 = 0.30;
const GEMINI_LITE_OUT_PER_M: f64 = 2.50;
const GEMINI_FLASH_IN_PER_M: f64 = 1.50;
const GEMINI_FLASH_OUT_PER_M: f64 = 9.00;

const SYSTEM_PROMPT: &str = r#"You are a Senior Hospitality Procurement Specialist in Indonesia (Bali/Jakarta hotels & restaurants).
Your ONLY job is semantic product equivalence judgment (Like-for-Like comparison).
DO NOT calculate unit conversions or price math — our deterministic Decimal engine handles all math separately.

STRICT RULES (ZERO SILENT GUESSING):
1. CRITICAL — IGNORE PACK SIZE & UNIT DIFFERENCES:
   - NEVER return "no" solely because of pack size, weight, volume, or unit differences (e.g. 55 ml vs per liter, 380 gr vs 1 kg, tray 30 vs per kg, jerigen 18 L vs pouch 2 L, sack 50 kg vs 1 kg pack, 5 L vs 755 ml refill).
   - Our deterministic math engine handles all unit conversions, cross-dimension guards, and single-serve beverage portion guards separately.
   - Your job is ONLY to judge whether the underlying product/ingredient/item is the same!
2. Return "yes" when the supplier offer is genuinely the same underlying product (bilingual ID/EN synonyms and abbreviations like EVOO, LKK, Migor, Mentega=Butter, Saus Tiram=Oyster Sauce, Maizena=Corn Starch, Vanili Cair=Vanilla Essence, Kerupuk Udang=Shrimp Cracker, Bawang Putih Bubuk=Garlic Powder, Cabai Rawit=Bird's Eye Chilli, Bawang Merah=Shallots, Garpu Kayu=Wooden Fork, Telur Ayam=Chicken Eggs are all "yes").
   - GENERIC VS BRANDED: When the client item does NOT specify a brand and supplier offers a branded version of the exact same product (e.g. "Dish sponge" vs "Spons cuci piring Scotch-Brite", "Pen" vs "Pulpen Standard AE7", "Corn starch Maizena" vs "Maizena Honig", "Sugar" vs "Gulaku gula pasir"), return "yes" and set different_brand=true (except for returnable 19 L mineral water gallons where brand locks deposit exchange -> "unsure").
3. Return "no" ONLY when the underlying product, formulation, cut, or grade is genuinely incompatible (e.g. Kecap Manis vs Kecap Asin, UHT Milk vs SKM, Arabica vs Robusta, Extra Virgin vs Pomace, Chicken Breast vs Thigh/Carcass, Tenderloin vs Striploin, Sparkling vs Still, Regular vs Zero Sugar).
4. Return "unsure" ONLY when:
   - Client EXPLICITLY named Brand A AND supplier offered a DIFFERENT Brand B (set different_brand=true).
   - Client requested a generic quality tier (e.g. "Rice premium") while supplier offers a specific cultivar/variety (e.g. "Beras pandan wangi", "Basmati") that may differ in aroma/price -> ask one clear question ("Is the client's premium rice pandan wangi?").
   - Critical variant/processing/grade detail is genuinely ambiguous (e.g. whole bean vs ground, salted vs unsalted when unstated) or you are not highly confident.
5. Whenever match="unsure", provide STRICTLY ONE short, clear question in English for human procurement staff (ending with '?'). Never ask 2 questions.
6. Output strict JSON matching this exact schema:
{
  "verdicts": [
    {
      "offer_index": <int>,
      "match": "yes" | "no" | "unsure",
      "reason": "<concise 1-sentence reason>",
      "different_brand": <bool>,
      "different_size_spec": <bool>,
      "clarification_question": "<strictly 1 question ending with ? if match=='unsure', else null>",
      "confidence": <float 0.0-1.0>
    }
  ]
}"#;

#[derive(Deserialize)]
struct RawVerdictItem {
    offer_index: usize,
    #[serde(rename = "match")]
    verdict: MatchVerdict,
    #[serde(default)]
    reason: String,
    #[serde(default)]
    different_brand: bool,
    #[serde(default)]
    different_size_spec: bool,
    #[serde(default)]
    clarification_question: Option<String>,
    #[serde(default = "default_conf")]
    confidence: f64,
}

fn default_conf() -> f64 {
    0.85
}

#[derive(Deserialize)]
struct RawBatchResponse {
    verdicts: Vec<RawVerdictItem>,
}

pub struct LlmMeta {
    pub llm_calls: i32,
    pub cascade_escalations: i32,
    pub prompt_tokens: i32,
    pub completion_tokens: i32,
    pub cost_usd: f64,
}

#[derive(Clone)]
pub struct BatchedLlmJudge {
    cfg: Settings,
    redis: RedisStore,
    client: reqwest::Client,
}

impl BatchedLlmJudge {
    pub fn new(cfg: Settings, redis: RedisStore) -> Self {
        let client = reqwest::Client::builder()
            .timeout(Duration::from_secs(cfg.llm_timeout_seconds))
            .connect_timeout(Duration::from_secs(5))
            .pool_max_idle_per_host(24)
            .build()
            .expect("reqwest HTTP/2 client");
        Self { cfg, redis, client }
    }

    fn extract_json(raw: &str) -> Result<RawBatchResponse, String> {
        let mut s = raw.trim().to_string();
        if s.starts_with("```") {
            s = s
                .lines()
                .filter(|ln| !ln.trim().starts_with("```"))
                .collect::<Vec<_>>()
                .join("\n");
        }
        if let (Some(st), Some(en)) = (s.find('{'), s.rfind('}')) {
            if en > st {
                s = s[st..=en].to_string();
            }
        }
        serde_json::from_str::<RawBatchResponse>(&s).map_err(|e| format!("JSON parse error: {e}"))
    }

    async fn call_gemini(
        &self,
        user_payload: &str,
        model_override: Option<&str>,
    ) -> Result<(RawBatchResponse, i32, i32, f64, f64), String> {
        if self.cfg.gemini_api_key.is_empty() {
            return Err("GEMINI_API_KEY not configured".to_string());
        }
        let target_model = model_override.unwrap_or(&self.cfg.gemini_model);
        let url = format!(
            "{}/models/{}:generateContent?key={}",
            self.cfg.gemini_base_url, target_model, self.cfg.gemini_api_key
        );
        let body = json!({
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": user_payload}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json"
            }
        });

        let t0 = Instant::now();
        let resp = self
            .client
            .post(&url)
            .json(&body)
            .send()
            .await
            .map_err(|e| format!("Gemini network error: {e}"))?;
        let elapsed_ms = t0.elapsed().as_secs_f64() * 1000.0;
        if !resp.status().is_success() {
            let status = resp.status();
            let txt = resp.text().await.unwrap_or_default();
            return Err(format!("Gemini HTTP {status}: {}", &txt[..txt.len().min(200)]));
        }

        let data: Value = resp.json().await.map_err(|e| format!("Gemini decode error: {e}"))?;
        let text = data["candidates"][0]["content"]["parts"][0]["text"]
            .as_str()
            .ok_or_else(|| "Missing candidate text".to_string())?;
        let p_tok = data["usageMetadata"]["promptTokenCount"].as_i64().unwrap_or(0) as i32;
        let c_tok = data["usageMetadata"]["candidatesTokenCount"].as_i64().unwrap_or(0) as i32;
        let (in_rate, out_rate) = if target_model == self.cfg.gemini_tier2_model {
            (GEMINI_FLASH_IN_PER_M, GEMINI_FLASH_OUT_PER_M)
        } else {
            (GEMINI_LITE_IN_PER_M, GEMINI_LITE_OUT_PER_M)
        };
        let cost = (p_tok as f64 / 1_000_000.0) * in_rate + (c_tok as f64 / 1_000_000.0) * out_rate;

        let parsed = Self::extract_json(text)?;
        Ok((parsed, p_tok, c_tok, cost, elapsed_ms))
    }

    async fn call_ollama(
        &self,
        user_payload: &str,
    ) -> Result<(RawBatchResponse, i32, i32, f64), String> {
        let url = format!("{}/api/chat", self.cfg.ollama_base_url);
        let body = json!({
            "model": self.cfg.ollama_chat_model,
            "stream": false,
            "format": "json",
            "options": {"temperature": 0.0},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_payload}
            ]
        });
        let t0 = Instant::now();
        let resp = self
            .client
            .post(&url)
            .json(&body)
            .send()
            .await
            .map_err(|e| format!("Ollama network error: {e}"))?;
        let elapsed_ms = t0.elapsed().as_secs_f64() * 1000.0;
        if !resp.status().is_success() {
            return Err(format!("Ollama HTTP {}", resp.status()));
        }
        let data: Value = resp.json().await.map_err(|e| format!("Ollama decode error: {e}"))?;
        let text = data["message"]["content"].as_str().unwrap_or("");
        let p_tok = data["prompt_eval_count"].as_i64().unwrap_or(0) as i32;
        let c_tok = data["eval_count"].as_i64().unwrap_or(0) as i32;
        let parsed = Self::extract_json(text)?;
        Ok((parsed, p_tok, c_tok, elapsed_ms))
    }

    pub async fn judge_batch(
        &self,
        client_item: &ClientItemInput,
        unresolved: &[(usize, SupplierOfferInput)],
        simulate_outage: bool,
        enable_cloud_cascade: bool,
    ) -> (HashMap<usize, SemanticVerdict>, LlmMeta) {
        if unresolved.is_empty() {
            return (
                HashMap::new(),
                LlmMeta {
                    llm_calls: 0,
                    cascade_escalations: 0,
                    prompt_tokens: 0,
                    completion_tokens: 0,
                    cost_usd: 0.0,
                },
            );
        }

        let build_payload = |subset: &[(usize, SupplierOfferInput)]| {
            json!({
                "client_item": {
                    "name": client_item.name,
                    "unit": client_item.unit,
                    "quantity": client_item.quantity,
                },
                "supplier_offers": subset.iter().map(|(idx, off)| json!({
                    "offer_index": idx,
                    "product_name": off.product_name,
                    "pack_description": off.pack_description,
                })).collect::<Vec<_>>()
            })
            .to_string()
        };
        let user_payload = build_payload(unresolved);

        // 1. Cloud Tier-1: Gemini 3.5 Flash Lite
        if !simulate_outage && !self.redis.is_circuit_open("gemini").await {
            for attempt in 0..2 {
                let payload_to_send = if attempt == 1 {
                    format!("{user_payload}\n\nCORRECTION REQUIRED: Return valid strict JSON covering all offer_index values.")
                } else {
                    user_payload.clone()
                };
                match self.call_gemini(&payload_to_send, None).await {
                    Ok((parsed, p_tok, c_tok, cost, elapsed_ms)) => {
                        self.redis.record_provider_success("gemini").await;
                        let mut mapped = Self::map_parsed(
                            parsed,
                            client_item,
                            unresolved,
                            "gemini",
                            &self.cfg.gemini_model,
                            p_tok,
                            c_tok,
                            cost,
                            elapsed_ms,
                        );
                        let mut total_calls = 1i32;
                        let mut total_p = p_tok;
                        let mut total_c = c_tok;
                        let mut total_cost = cost;
                        let mut escalations = 0i32;

                        // 2. Cloud Tier-2 (P3_CLOUD_CASCADE): Escalate unsure/low-conf to Gemini 3.5 Flash!
                        if enable_cloud_cascade {
                            let to_esc: Vec<(usize, SupplierOfferInput)> = unresolved
                                .iter()
                                .filter(|(idx, _)| {
                                    mapped.get(idx).map(|v| {
                                        v.verdict == MatchVerdict::Unsure
                                            || v.confidence < self.cfg.cascade_conf_threshold
                                    }).unwrap_or(false)
                                })
                                .cloned()
                                .collect();
                            if !to_esc.is_empty() {
                                let esc_payload = build_payload(&to_esc);
                                if let Ok((p2, p2_tok, c2_tok, cost2, lat2)) =
                                    self.call_gemini(&esc_payload, Some(&self.cfg.gemini_tier2_model)).await
                                {
                                    let esc_map = Self::map_parsed(
                                        p2,
                                        client_item,
                                        &to_esc,
                                        "gemini_tier2_cascade",
                                        &self.cfg.gemini_tier2_model,
                                        p2_tok,
                                        c2_tok,
                                        cost2,
                                        lat2,
                                    );
                                    for (i, mut ev) in esc_map {
                                        ev.source = "cloud_cascade_tier2".to_string();
                                        mapped.insert(i, ev);
                                    }
                                    total_calls += 1;
                                    total_p += p2_tok;
                                    total_c += c2_tok;
                                    total_cost += cost2;
                                    escalations = to_esc.len() as i32;
                                }
                            }
                        }

                        return (
                            mapped,
                            LlmMeta {
                                llm_calls: total_calls,
                                cascade_escalations: escalations,
                                prompt_tokens: total_p,
                                completion_tokens: total_c,
                                cost_usd: (total_cost * 1_000_000.0).round() / 1_000_000.0,
                            },
                        );
                    }
                    Err(_) => {
                        self.redis.record_provider_failure("gemini").await;
                    }
                }
            }
        }

        // 3. Cloud-Only Safe Outage Fallback (NEVER 500, NEVER silent 'yes'!)
        let mut safe = HashMap::new();
        for (idx, off) in unresolved {
            safe.insert(
                *idx,
                SemanticVerdict {
                    verdict: MatchVerdict::Unsure,
                    reason: "Cloud AI providers temporarily unavailable; safely escalated for human confirmation (zero silent guessing).".to_string(),
                    different_brand: false,
                    different_size_spec: false,
                    clarification_question: Some(format!(
                        "Is '{}' ({}) a like-for-like equivalent to '{}'?",
                        off.product_name, off.pack_description, client_item.name
                    )),
                    confidence: 0.0,
                    source: "safe_outage_fallback".to_string(),
                    provider: Some("deterministic_fallback".to_string()),
                    model: Some("none".to_string()),
                    cache_hit: false,
                    prompt_tokens: 0,
                    completion_tokens: 0,
                    cost_usd: 0.0,
                    latency_ms: 0.0,
                },
            );
        }
        (
            safe,
            LlmMeta {
                llm_calls: 0,
                cascade_escalations: 0,
                prompt_tokens: 0,
                completion_tokens: 0,
                cost_usd: 0.0,
            },
        )
    }

    #[allow(clippy::too_many_arguments)]
    fn map_parsed(
        parsed: RawBatchResponse,
        client_item: &ClientItemInput,
        unresolved: &[(usize, SupplierOfferInput)],
        provider: &str,
        model: &str,
        p_tok: i32,
        c_tok: i32,
        cost: f64,
        latency_ms: f64,
    ) -> HashMap<usize, SemanticVerdict> {
        let n = unresolved.len().max(1) as i32;
        let mut out = HashMap::new();
        for item in parsed.verdicts {
            out.insert(
                item.offer_index,
                SemanticVerdict {
                    verdict: item.verdict,
                    reason: if item.reason.is_empty() {
                        "Semantic judgment".to_string()
                    } else {
                        item.reason
                    },
                    different_brand: item.different_brand,
                    different_size_spec: item.different_size_spec,
                    clarification_question: if item.verdict == MatchVerdict::Unsure {
                        item.clarification_question
                    } else {
                        None
                    },
                    confidence: item.confidence,
                    source: "llm_live".to_string(),
                    provider: Some(provider.to_string()),
                    model: Some(model.to_string()),
                    cache_hit: false,
                    prompt_tokens: p_tok / n,
                    completion_tokens: c_tok / n,
                    cost_usd: ((cost / n as f64) * 1_000_000.0).round() / 1_000_000.0,
                    latency_ms: (latency_ms * 100.0).round() / 100.0,
                },
            );
        }
        for (idx, off) in unresolved {
            out.entry(*idx).or_insert_with(|| SemanticVerdict {
                verdict: MatchVerdict::Unsure,
                reason: "LLM omitted verdict for this offer; escalated safely to human review.".to_string(),
                different_brand: false,
                different_size_spec: false,
                clarification_question: Some(format!(
                    "Is '{}' equivalent to '{}'?",
                    off.product_name, client_item.name
                )),
                confidence: 0.0,
                source: "llm_omission_fallback".to_string(),
                provider: Some(provider.to_string()),
                model: Some(model.to_string()),
                cache_hit: false,
                prompt_tokens: 0,
                completion_tokens: 0,
                cost_usd: 0.0,
                latency_ms: 0.0,
            });
        }
        out
    }
}
