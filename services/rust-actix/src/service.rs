use futures::stream::{self, StreamExt};
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tokio::sync::watch;
use uuid::Uuid;

use crate::config::Settings;
use crate::fast_path::{compute_pair_hash, evaluate_fast_path, normalize_product_text};
use crate::llm_judge::BatchedLlmJudge;
use crate::models::{
    BatchCheckRequest, BatchCheckResponse, ConversionOutcome, DecisionTrace, Dimension,
    MatchVerdict, OfferCheckResult, PriceCheckRequest, PriceCheckResponse, RunMetrics,
    SemanticVerdict, SupplierOfferInput, UnitAST,
};
use crate::policy::synthesize_policy_decision;
use crate::postgres_audit::PostgresAuditRepo;
use crate::price_math::compute_price_conversion;
use crate::qdrant_cache::CloudQdrantL2Cache;
use crate::ranking::apply_ranking_and_conclusion;
use crate::redis_store::RedisStore;
use crate::unit_parser::{parse_client_unit, parse_supplier_unit};

#[derive(Default)]
pub struct Telemetry {
    pub requests_total: AtomicU64,
    pub offers_total: AtomicU64,
    pub llm_calls_total: AtomicU64,
    pub cache_hits_total: AtomicU64,
    pub unsure_total: AtomicU64,
    pub cost_micro_usd_total: AtomicU64,
    pub latency_us_sum: AtomicU64,
}

impl Telemetry {
    pub fn record(&self, resp: &PriceCheckResponse) {
        self.requests_total.fetch_add(1, Ordering::Relaxed);
        self.offers_total.fetch_add(resp.results.len() as u64, Ordering::Relaxed);
        self.llm_calls_total.fetch_add(resp.metrics.llm_calls.max(0) as u64, Ordering::Relaxed);
        self.cache_hits_total.fetch_add(resp.metrics.cache_hits.max(0) as u64, Ordering::Relaxed);
        let unsures = resp.results.iter().filter(|r| r.verdict == MatchVerdict::Unsure).count() as u64;
        self.unsure_total.fetch_add(unsures, Ordering::Relaxed);
        let micro_usd = (resp.metrics.estimated_cost_usd * 1_000_000.0).round().max(0.0) as u64;
        self.cost_micro_usd_total.fetch_add(micro_usd, Ordering::Relaxed);
        let us = (resp.metrics.total_latency_ms * 1000.0).round().max(0.0) as u64;
        self.latency_us_sum.fetch_add(us, Ordering::Relaxed);
    }
}

type InflightMap = Arc<Mutex<HashMap<String, watch::Receiver<Option<HashMap<usize, SemanticVerdict>>>>>>;

#[derive(Clone)]
pub struct LikeForLikeService {
    pub cfg: Settings,
    pub redis: RedisStore,
    pub qdrant: CloudQdrantL2Cache,
    pub audit: PostgresAuditRepo,
    pub judge: BatchedLlmJudge,
    pub telemetry: Arc<Telemetry>,
    pub inflight: InflightMap,
}

impl LikeForLikeService {
    pub fn new(cfg: Settings, redis: RedisStore, qdrant: CloudQdrantL2Cache, audit: PostgresAuditRepo) -> Self {
        let judge = BatchedLlmJudge::new(cfg.clone(), redis.clone());
        Self {
            cfg,
            redis,
            qdrant,
            audit,
            judge,
            telemetry: Arc::new(Telemetry::default()),
            inflight: Arc::new(Mutex::new(HashMap::new())),
        }
    }

    fn profile_flags(profile: &str) -> (bool, bool, bool, bool) {
        match profile.to_uppercase().as_str() {
            "P0_NAIVE_CLOUD" => (false, false, false, false),
            "P2_HYBRID_L1_L2" => (true, true, true, false),
            "P3_CLOUD_CASCADE" => (true, true, true, true),
            _ => (true, true, false, false),
        }
    }

    pub async fn check_single(
        &self,
        req: PriceCheckRequest,
        trace_id: Option<String>,
        idempotency_key: Option<String>,
        arch_profile_override: Option<String>,
    ) -> PriceCheckResponse {
        let t0 = Instant::now();
        let tid = trace_id.unwrap_or_else(|| format!("trc_b_{}", &Uuid::new_v4().simple().to_string()[..12]));
        let profile = arch_profile_override
            .unwrap_or_else(|| req.arch_profile.clone())
            .to_uppercase();
        let (use_fast_path, use_redis_l1, use_qdrant_l2, use_cloud_cascade) = Self::profile_flags(&profile);

        // 0. Idempotency replay
        if let Some(ref ikey) = idempotency_key {
            if let Some(cached_val) = self.redis.get_idempotency(ikey).await {
                if let Ok(mut replayed) = serde_json::from_value::<PriceCheckResponse>(cached_val) {
                    replayed.metrics.idempotency_replayed = true;
                    replayed.metrics.llm_calls = 0;
                    replayed.metrics.prompt_tokens = 0;
                    replayed.metrics.completion_tokens = 0;
                    replayed.metrics.estimated_cost_usd = 0.0;
                    replayed.metrics.total_latency_ms = (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0;
                    return replayed;
                }
            }
        }

        let run_id = format!("run_b_{}", &Uuid::new_v4().simple().to_string()[..12]);
        let client_ast = parse_client_unit(&req.client_item.name, &req.client_item.unit);

        let mut supplier_asts: Vec<UnitAST> = Vec::with_capacity(req.offers.len());
        let mut pair_hashes: Vec<String> = Vec::with_capacity(req.offers.len());
        let mut verdicts: HashMap<usize, SemanticVerdict> = HashMap::new();
        let mut unresolved: Vec<(usize, SupplierOfferInput, String, String, Option<Vec<f64>>)> = Vec::new();
        let mut cache_hits = 0i32;
        let mut qdrant_l2_hits = 0i32;
        let mut embed_cost_total = 0.0f64;

        // Stage 1 + 3A/3B/3C/3D
        for (idx, offer) in req.offers.iter().enumerate() {
            let mut s_ast = parse_supplier_unit(&offer.product_name, &offer.pack_description);
            let ph = compute_pair_hash(&req.client_item, offer, &client_ast, &s_ast);

            // 3A: Human-verified canonical equivalence (PostgreSQL)
            if let Some(equiv) = self.audit.get_canonical_equivalence(&ph).await {
                if let Some(ov) = equiv.get("resolved_pack_override").and_then(|v| v.as_object()) {
                    if let (Some(dim_s), Some(qty_s)) = (
                        ov.get("dimension").and_then(|v| v.as_str()),
                        ov.get("base_qty").and_then(|v| v.as_str()),
                    ) {
                        let dim = match dim_s {
                            "MASS" => Dimension::Mass,
                            "VOLUME" => Dimension::Volume,
                            "COUNT" => Dimension::Count,
                            _ => Dimension::ContainerUnknown,
                        };
                        s_ast = UnitAST {
                            raw: format!("{} [human_override]", offer.pack_description),
                            dimension: dim,
                            base_qty: Some(qty_s.to_string()),
                            base_unit: ov.get("base_unit").and_then(|v| v.as_str()).map(|s| s.to_string()),
                            count_qty: None,
                            per_unit_qty: None,
                            extracted_from: "pack_description".to_string(),
                            container_word: None,
                            non_convertible_specs: BTreeMap::new(),
                            notes: vec!["applied_human_pack_override".to_string()],
                        };
                    }
                }
                let approved = match equiv.get("approved_match").and_then(|v| v.as_str()) {
                    Some("yes") => MatchVerdict::Yes,
                    _ => MatchVerdict::No,
                };
                verdicts.insert(
                    idx,
                    SemanticVerdict {
                        verdict: approved,
                        reason: format!(
                            "Verified human equivalence ({}): {}",
                            equiv.get("approved_by").and_then(|v| v.as_str()).unwrap_or("staff"),
                            equiv.get("approved_reason").and_then(|v| v.as_str()).unwrap_or("")
                        ),
                        different_brand: false,
                        different_size_spec: false,
                        clarification_question: None,
                        confidence: 1.0,
                        source: "human_canonical_equivalence".to_string(),
                        provider: None,
                        model: None,
                        cache_hit: true,
                        prompt_tokens: 0,
                        completion_tokens: 0,
                        cost_usd: 0.0,
                        latency_ms: 0.0,
                    },
                );
                cache_hits += 1;
                supplier_asts.push(s_ast);
                pair_hashes.push(ph);
                continue;
            }

            supplier_asts.push(s_ast.clone());
            pair_hashes.push(ph.clone());

            // 3B: 0-Token Deterministic Fast Path
            if use_fast_path {
                if let Some(fp) = evaluate_fast_path(&req.client_item, offer, &client_ast, &s_ast) {
                    verdicts.insert(idx, fp);
                    continue;
                }
            }

            // 3C: Redis L1 Pair Cache
            if use_redis_l1 {
                if let Some(cached_v) = self.redis.get_pair_verdict(&ph).await {
                    verdicts.insert(idx, cached_v);
                    cache_hits += 1;
                    continue;
                }
            }

            // 3D: Qdrant L2 Cloud Semantic Vector Cache (enabled in P2, P3!)
            let pair_text = format!(
                "client: {} || supplier: {}",
                normalize_product_text(&req.client_item.name),
                normalize_product_text(&offer.product_name)
            );
            let mut vec_opt: Option<Vec<f64>> = None;
            if use_qdrant_l2 {
                let (qv_opt, v_emb, e_cost) = self
                    .qdrant
                    .lookup(&pair_text, req.client_org_id.as_deref())
                    .await;
                embed_cost_total += e_cost;
                vec_opt = v_emb;
                if let Some(qv) = qv_opt {
                    if use_redis_l1 {
                        self.redis.set_pair_verdict(&ph, &qv).await;
                    }
                    verdicts.insert(idx, qv);
                    cache_hits += 1;
                    qdrant_l2_hits += 1;
                    continue;
                }
            }

            unresolved.push((idx, offer.clone(), ph, pair_text, vec_opt));
        }

        // Stage 3E: Distributed Singleflight + Cloud Gemini (Tier-1 -> optional Tier-2 Cascade)
        let mut llm_calls = 0i32;
        let mut cascade_escalations = 0i32;
        let mut prompt_tokens = 0i32;
        let mut completion_tokens = 0i32;
        let mut cost_usd = embed_cost_total;

        if !unresolved.is_empty() {
            if !use_redis_l1 {
                let batch_in: Vec<(usize, SupplierOfferInput)> =
                    unresolved.iter().map(|(i, o, _, _, _)| (*i, o.clone())).collect();
                let (llm_verdicts, meta) = self
                    .judge
                    .judge_batch(&req.client_item, &batch_in, req.simulate_llm_outage, use_cloud_cascade)
                    .await;
                llm_calls += meta.llm_calls;
                cascade_escalations += meta.cascade_escalations;
                prompt_tokens += meta.prompt_tokens;
                completion_tokens += meta.completion_tokens;
                cost_usd += meta.cost_usd;
                for (i, _o, _ph, _pt, _vec) in &unresolved {
                    if let Some(v) = llm_verdicts.get(i) {
                        verdicts.insert(*i, v.clone());
                    }
                }
            } else {
                // In-process Singleflight (tokio::sync::watch) + Distributed Redis Lock (1:1 parity with Go & Python!)
                let sf_key = format!(
                    "{}:{}",
                    profile,
                    unresolved.iter().map(|(_, _, ph, _, _)| ph.as_str()).collect::<Vec<_>>().join("+")
                );

                let maybe_leader: Result<watch::Sender<Option<HashMap<usize, SemanticVerdict>>>, watch::Receiver<Option<HashMap<usize, SemanticVerdict>>>> = {
                    let mut map = self.inflight.lock().unwrap();
                    if let Some(rx) = map.get(&sf_key) {
                        Err(rx.clone())
                    } else {
                        let (tx, rx) = watch::channel(None);
                        map.insert(sf_key.clone(), rx);
                        Ok(tx)
                    }
                };

                match maybe_leader {
                    Err(mut rx) => {
                        // Follower: wakes up in < 0.05ms as soon as leader finishes (success OR fallback!)
                        let _ = rx.wait_for(|v| v.is_some()).await;
                        if let Some(shared_map) = rx.borrow().clone() {
                            for (i, _o, _ph, _pt, _vec) in &unresolved {
                                if let Some(mut v) = shared_map.get(i).cloned() {
                                    v.cache_hit = true;
                                    v.source = "singleflight_coalesced_cache".to_string();
                                    v.prompt_tokens = 0;
                                    v.completion_tokens = 0;
                                    v.cost_usd = 0.0;
                                    verdicts.insert(*i, v);
                                    cache_hits += 1;
                                }
                            }
                        }
                    }
                    Ok(tx) => {
                        let mut acquired_locks: HashMap<String, String> = HashMap::new();
                        for (_, _, ph, _, _) in &unresolved {
                            if !acquired_locks.contains_key(ph) {
                                if let Some(tok) = self.redis.acquire_singleflight(ph).await {
                                    acquired_locks.insert(ph.clone(), tok);
                                }
                            }
                        }

                        let batch_in: Vec<(usize, SupplierOfferInput)> =
                            unresolved.iter().map(|(i, o, _, _, _)| (*i, o.clone())).collect();
                        let (llm_verdicts, meta) = self
                            .judge
                            .judge_batch(&req.client_item, &batch_in, req.simulate_llm_outage, use_cloud_cascade)
                            .await;
                        llm_calls += meta.llm_calls;
                        cascade_escalations += meta.cascade_escalations;
                        prompt_tokens += meta.prompt_tokens;
                        completion_tokens += meta.completion_tokens;
                        cost_usd += meta.cost_usd;

                        for (i, _o, ph, pt, vec_opt) in &unresolved {
                            if let Some(v) = llm_verdicts.get(i) {
                                if v.source == "llm_live" || v.source == "cloud_cascade_tier2" {
                                    self.redis.set_pair_verdict(ph, v).await;
                                    if use_qdrant_l2 {
                                        let q = self.qdrant.clone();
                                        let ph_c = ph.clone();
                                        let pt_c = pt.clone();
                                        let vec_c = vec_opt.clone();
                                        let v_c = v.clone();
                                        let tenant_c = req.client_org_id.clone();
                                        tokio::spawn(async move {
                                            q.store(&ph_c, &pt_c, vec_c, &v_c, tenant_c.as_deref()).await;
                                        });
                                    }
                                }
                                verdicts.insert(*i, v.clone());
                            }
                        }

                        // Wake all followers immediately & clean up locks
                        let _ = tx.send(Some(llm_verdicts));
                        {
                            let mut map = self.inflight.lock().unwrap();
                            map.remove(&sf_key);
                        }
                        for (ph, tok) in acquired_locks {
                            self.redis.release_singleflight(&ph, &tok).await;
                        }
                    }
                }
            }
        }

        // Stage 2 & Stage 4: Exact rust_decimal Math + Exhaustive Policy Synthesizer
        let mut results = Vec::with_capacity(req.offers.len());
        for (idx, offer) in req.offers.iter().enumerate() {
            let s_ast = &supplier_asts[idx];
            let conv = compute_price_conversion(&req.client_item, offer, &client_ast, s_ast);
            let sem = verdicts.get(&idx).cloned().unwrap_or_else(|| SemanticVerdict {
                verdict: MatchVerdict::Unsure,
                reason: "Missing semantic verdict; escalated safely.".to_string(),
                different_brand: false,
                different_size_spec: false,
                clarification_question: Some(format!("Is '{}' equivalent to '{}'?", offer.product_name, req.client_item.name)),
                confidence: 0.0,
                source: "fallback".to_string(),
                provider: None,
                model: None,
                cache_hit: false,
                prompt_tokens: 0,
                completion_tokens: 0,
                cost_usd: 0.0,
                latency_ms: 0.0,
            });

            let pol = synthesize_policy_decision(&req.client_item, offer, &client_ast, s_ast, &conv, &sem);
            let decision_id = format!("dec_b_{}", &Uuid::new_v4().simple().to_string()[..12]);
            let ticket_id = if pol.verdict == MatchVerdict::Unsure {
                Some(format!("tkt_b_{}", &Uuid::new_v4().simple().to_string()[..12]))
            } else {
                None
            };

            let (conv_formula, anomaly_checks) = match &conv {
                ConversionOutcome::Convertible {
                    conversion_formula,
                    anomaly_checks,
                    ..
                } => (Some(conversion_formula.clone()), anomaly_checks.clone()),
                ConversionOutcome::Unconvertible { .. } => (None, Vec::new()),
            };

            let final_source = if !pol.policy_overrides.is_empty() {
                format!("{}+policy_override", sem.source)
            } else if sem.source == "llm_live" {
                "hybrid_rules_llm".to_string()
            } else {
                sem.source.clone()
            };

            let trace = DecisionTrace {
                trace_id: tid.clone(),
                offer_index: idx,
                architecture_option: self.cfg.architecture_option.clone(),
                rule_version: self.cfg.rule_version.clone(),
                prompt_version: self.cfg.prompt_version.clone(),
                client_unit_ast: client_ast.clone(),
                supplier_unit_ast: s_ast.clone(),
                conversion_status: conv.status_str().to_string(),
                conversion_formula: conv_formula,
                anomaly_checks,
                semantic_provenance: json!({
                    "source": sem.source,
                    "provider": sem.provider,
                    "model": sem.model,
                    "cache_hit": sem.cache_hit,
                    "confidence": sem.confidence,
                    "prompt_tokens": sem.prompt_tokens,
                    "completion_tokens": sem.completion_tokens,
                    "cost_usd": sem.cost_usd,
                    "latency_ms": sem.latency_ms,
                }),
                policy_overrides: pol.policy_overrides,
                final_decision_source: final_source,
            };

            results.push(OfferCheckResult {
                offer_index: idx,
                supplier_name: offer.supplier_name.clone(),
                product_name: offer.product_name.clone(),
                pack_description: offer.pack_description.clone(),
                supplier_price_idr: offer.price,
                verdict: pol.verdict,
                reason: pol.reason,
                rank: None,
                rank_reason: String::new(),
                converted_price_idr: pol.converted_price_idr,
                diff_idr: pol.diff_idr,
                diff_pct: pol.diff_pct,
                flags: pol.flags,
                clarification_question: pol.clarification_question,
                decision_id,
                clarification_ticket_id: ticket_id,
                trace,
            });
        }

        let conclusion = apply_ranking_and_conclusion(&req.client_item, &req.offers, &mut results);
        let total_latency_ms = (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0;
        let response = PriceCheckResponse {
            run_id,
            trace_id: tid,
            architecture_option: self.cfg.architecture_option.clone(),
            client_item: req.client_item,
            results,
            conclusion: Some(conclusion),
            metrics: RunMetrics {
                arch_profile: profile,
                llm_calls,
                cache_hits,
                qdrant_l2_hits,
                cascade_escalations,
                prompt_tokens,
                completion_tokens,
                estimated_cost_usd: (cost_usd * 1_000_000.0).round() / 1_000_000.0,
                total_latency_ms,
                idempotency_replayed: false,
            },
        };

        let _ = self
            .audit
            .save_run(
                &response,
                idempotency_key.as_deref(),
                req.client_org_id.as_deref(),
                &pair_hashes,
            )
            .await;

        if let Some(ref ikey) = idempotency_key {
            if let Ok(val) = serde_json::to_value(&response) {
                self.redis.set_idempotency(ikey, &val).await;
            }
        }

        self.telemetry.record(&response);
        response
    }

    pub async fn check_batch_sync(&self, req: BatchCheckRequest, trace_id: String) -> BatchCheckResponse {
        let t0 = Instant::now();
        let concurrency = req.concurrency.clamp(1, 50);
        let client_org_id = req.client_org_id.clone();
        let simulate_outage = req.simulate_llm_outage;

        let indexed: Vec<(usize, _)> = req.items.into_iter().enumerate().collect();
        let svc = self.clone();
        let tid_base = trace_id.clone();

        let mut indexed_results: Vec<(usize, Value)> = stream::iter(indexed)
            .map(move |(idx, item)| {
                let svc = svc.clone();
                let tid = format!("{tid_base}_{idx:03}");
                let org = client_org_id.clone();
                async move {
                    let sub_req = PriceCheckRequest {
                        client_item: item.client_item,
                        offers: item.offers,
                        client_org_id: org,
                        arch_profile: "P1_HYBRID_L1".to_string(),
                        simulate_llm_outage: simulate_outage,
                    };
                    let res = svc.check_single(sub_req, Some(tid), None, None).await;
                    let item_id = item.item_id.unwrap_or_else(|| format!("ITEM-{:03}", idx + 1));
                    (idx, json!({"item_id": item_id, "response": res}))
                }
            })
            .buffer_unordered(concurrency)
            .collect()
            .await;

        indexed_results.sort_by_key(|(idx, _)| *idx);
        let items_out: Vec<Value> = indexed_results.into_iter().map(|(_, v)| v).collect();

        let wall_ms = (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0;
        let mut total_offers = 0usize;
        let mut total_llm = 0i64;
        let mut total_cache = 0i64;
        let mut total_p = 0i64;
        let mut total_c = 0i64;
        let mut total_cost = 0.0f64;

        for x in &items_out {
            if let Some(r) = x.get("response") {
                total_offers += r["results"].as_array().map(|a| a.len()).unwrap_or(0);
                total_llm += r["metrics"]["llm_calls"].as_i64().unwrap_or(0);
                total_cache += r["metrics"]["cache_hits"].as_i64().unwrap_or(0);
                total_p += r["metrics"]["prompt_tokens"].as_i64().unwrap_or(0);
                total_c += r["metrics"]["completion_tokens"].as_i64().unwrap_or(0);
                total_cost += r["metrics"]["estimated_cost_usd"].as_f64().unwrap_or(0.0);
            }
        }
        let rounded_cost = (total_cost * 1_000_000.0).round() / 1_000_000.0;

        BatchCheckResponse {
            trace_id,
            architecture_option: self.cfg.architecture_option.clone(),
            total_items: items_out.len(),
            total_offers,
            items: items_out,
            summary: json!({
                "wall_clock_ms": wall_ms,
                "total_llm_calls": total_llm,
                "total_cache_hits": total_cache,
                "prompt_tokens": total_p,
                "completion_tokens": total_c,
                "estimated_cost_usd": rounded_cost,
                "estimated_cost_idr": ((rounded_cost * 16000.0) * 100.0).round() / 100.0,
            }),
        }
    }

    pub fn spawn_streams_worker(self) {
        let consumer = format!("worker_b_{}", &Uuid::new_v4().simple().to_string()[..6]);
        tokio::spawn(async move {
            loop {
                let entries = self.redis.read_job_batch(&consumer).await;
                if entries.is_empty() {
                    tokio::time::sleep(Duration::from_millis(80)).await;
                    continue;
                }
                for (msg_id, payload) in entries {
                    self.process_stream_job(payload).await;
                    self.redis.ack_job(&msg_id).await;
                }
            }
        });
    }

    async fn process_stream_job(&self, payload: Value) {
        let job_id = payload["job_id"].as_str().unwrap_or("").to_string();
        let trace_id = payload["trace_id"].as_str().unwrap_or("").to_string();
        let client_org_id = payload["client_org_id"].as_str().map(|s| s.to_string());
        let simulate_outage = payload["simulate_llm_outage"].as_bool().unwrap_or(false);
        let raw_items = payload["items"].as_array().cloned().unwrap_or_default();

        let t0 = Instant::now();
        let _ = self
            .audit
            .update_batch_job(&job_id, "RUNNING", 0, 0, 0, &[], &[], 0.0, 0.0)
            .await;

        let mut results: Vec<Value> = Vec::new();
        let mut dlq_items: Vec<Value> = Vec::new();
        let mut total_cost = 0.0f64;

        for (idx, raw_item) in raw_items.iter().enumerate() {
            let item_id = raw_item
                .get("item_id")
                .and_then(|v| v.as_str())
                .map(|s| s.to_string())
                .unwrap_or_else(|| format!("JOBITEM-{:03}", idx + 1));

            let req_candidate = json!({
                "client_item": raw_item.get("client_item"),
                "offers": raw_item.get("offers"),
                "client_org_id": client_org_id,
                "simulate_llm_outage": simulate_outage,
            });

            match serde_json::from_value::<PriceCheckRequest>(req_candidate) {
                Ok(parsed)
                    if !parsed.client_item.name.trim().is_empty()
                        && !parsed.client_item.unit.trim().is_empty()
                        && parsed.client_item.quantity > 0.0
                        && parsed.client_item.current_price.map(|p| p >= 0.0).unwrap_or(true)
                        && !parsed.offers.is_empty() =>
                {
                    let res = self
                        .check_single(parsed, Some(format!("{trace_id}_{idx:03}")), None, None)
                        .await;
                    total_cost += res.metrics.estimated_cost_usd;
                    results.push(json!({"item_id": item_id, "response": res}));
                }
                Ok(_) => {
                    let dlq = json!({
                        "job_id": job_id,
                        "item_index": idx,
                        "item_id": item_id,
                        "error": "ValidationError: invalid client_item or empty offers",
                        "raw_item": raw_item,
                    });
                    self.redis.push_dlq(&dlq).await;
                    dlq_items.push(dlq);
                }
                Err(e) => {
                    let dlq = json!({
                        "job_id": job_id,
                        "item_index": idx,
                        "item_id": item_id,
                        "error": format!("ValidationError: {e}"),
                        "raw_item": raw_item,
                    });
                    self.redis.push_dlq(&dlq).await;
                    dlq_items.push(dlq);
                }
            }
        }

        let elapsed_ms = (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0;
        let final_status = if dlq_items.is_empty() {
            "COMPLETED"
        } else if !results.is_empty() {
            "PARTIAL"
        } else {
            "FAILED"
        };

        let _ = self
            .audit
            .update_batch_job(
                &job_id,
                final_status,
                raw_items.len() as i32,
                results.len() as i32,
                dlq_items.len() as i32,
                &dlq_items,
                &results,
                (total_cost * 1_000_000.0).round() / 1_000_000.0,
                elapsed_ms,
            )
            .await;
    }
}
