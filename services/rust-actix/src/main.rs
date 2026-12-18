mod config;
mod fast_path;
mod llm_judge;
mod models;
mod policy;
mod postgres_audit;
mod price_math;
mod qdrant_cache;
mod ranking;
mod redis_store;
mod service;
mod unit_parser;

use actix_web::{get, post, web, App, HttpRequest, HttpResponse, HttpServer, Responder};
use serde::Deserialize;
use serde_json::{json, Value};
use std::sync::atomic::Ordering;
use sysinfo::{Pid, ProcessesToUpdate, System};
use uuid::Uuid;

use crate::config::Settings;
use crate::models::{
    BatchCheckRequest, DurableBatchJobRequest, PriceCheckRequest, ResolveClarificationRequest,
};
use crate::postgres_audit::PostgresAuditRepo;
use crate::qdrant_cache::CloudQdrantL2Cache;
use crate::redis_store::RedisStore;
use crate::service::LikeForLikeService;

fn current_rss_bytes() -> u64 {
    let pid = Pid::from_u32(std::process::id());
    let mut sys = System::new();
    sys.refresh_processes(ProcessesToUpdate::Some(&[pid]), true);
    sys.process(pid).map(|p| p.memory()).unwrap_or(0)
}

fn header_str(req: &HttpRequest, name: &str) -> Option<String> {
    req.headers()
        .get(name)
        .and_then(|v| v.to_str().ok())
        .map(|s| s.to_string())
        .filter(|s| !s.is_empty())
}

fn extract_trace_id(req: &HttpRequest) -> String {
    header_str(req, "X-Trace-Id")
        .unwrap_or_else(|| format!("trc_b_{}", &Uuid::new_v4().simple().to_string()[..12]))
}

fn ok_with_trace(tid: &str, body: Value) -> HttpResponse {
    HttpResponse::Ok()
        .insert_header(("X-Trace-Id", tid))
        .insert_header(("X-Architecture-Option", "B"))
        .json(body)
}

#[get("/v1/health")]
async fn health(svc: web::Data<LikeForLikeService>) -> impl Responder {
    let pg = svc.audit.health().await;
    let rd = svc.redis.health().await;
    let qd = svc.qdrant.health().await;
    let overall = if pg["status"] == "ok" && rd["status"] == "ok" {
        "ok"
    } else {
        "degraded"
    };
    let rss_mb = ((current_rss_bytes() as f64 / (1024.0 * 1024.0)) * 100.0).round() / 100.0;
    HttpResponse::Ok().json(json!({
        "status": overall,
        "architecture_option": svc.cfg.architecture_option,
        "framework": "actix-web/4",
        "service": svc.cfg.service_name,
        "rule_version": svc.cfg.rule_version,
        "prompt_version": svc.cfg.prompt_version,
        "primary_llm": format!("gemini/{}", svc.cfg.gemini_model),
        "tier2_llm": format!("gemini/{}", svc.cfg.gemini_tier2_model),
        "embed_model": format!("gemini/{}", svc.cfg.gemini_embed_model),
        "rss_memory_mb": rss_mb,
        "dependencies": {
            "postgres": pg,
            "redis": rd,
            "qdrant": qd,
        }
    }))
}

#[get("/metrics")]
async fn metrics(svc: web::Data<LikeForLikeService>) -> impl Responder {
    let t = &svc.telemetry;
    let cost = t.cost_micro_usd_total.load(Ordering::Relaxed) as f64 / 1_000_000.0;
    let lat_ms = t.latency_us_sum.load(Ordering::Relaxed) as f64 / 1000.0;
    let rss = current_rss_bytes();
    let body = format!(
        "lfl_requests_total{{option=\"B\"}} {}\n\
         lfl_offers_total{{option=\"B\"}} {}\n\
         lfl_llm_calls_total{{option=\"B\"}} {}\n\
         lfl_cache_hits_total{{option=\"B\"}} {}\n\
         lfl_unsure_total{{option=\"B\"}} {}\n\
         lfl_llm_cost_usd_total{{option=\"B\"}} {:.6}\n\
         lfl_latency_ms_sum{{option=\"B\"}} {:.2}\n\
         lfl_process_rss_bytes{{option=\"B\"}} {}\n",
        t.requests_total.load(Ordering::Relaxed),
        t.offers_total.load(Ordering::Relaxed),
        t.llm_calls_total.load(Ordering::Relaxed),
        t.cache_hits_total.load(Ordering::Relaxed),
        t.unsure_total.load(Ordering::Relaxed),
        cost,
        lat_ms,
        rss
    );
    HttpResponse::Ok()
        .content_type("text/plain; charset=utf-8")
        .body(body)
}

#[post("/v1/check")]
async fn check_single(
    svc: web::Data<LikeForLikeService>,
    http_req: HttpRequest,
    req: web::Json<PriceCheckRequest>,
) -> impl Responder {
    let tid = extract_trace_id(&http_req);
    let idemp = header_str(&http_req, "Idempotency-Key");
    let profile = header_str(&http_req, "X-Arch-Profile");
    let resp = svc
        .check_single(req.into_inner(), Some(tid.clone()), idemp, profile)
        .await;
    ok_with_trace(&tid, serde_json::to_value(resp).unwrap_or(json!({})))
}

#[post("/v1/check/batch")]
async fn check_batch(
    svc: web::Data<LikeForLikeService>,
    http_req: HttpRequest,
    req: web::Json<BatchCheckRequest>,
) -> impl Responder {
    let tid = extract_trace_id(&http_req);
    let resp = svc.check_batch_sync(req.into_inner(), tid.clone()).await;
    ok_with_trace(&tid, serde_json::to_value(resp).unwrap_or(json!({})))
}

#[post("/v1/jobs/batch")]
async fn submit_batch_job(
    svc: web::Data<LikeForLikeService>,
    http_req: HttpRequest,
    req: web::Json<DurableBatchJobRequest>,
) -> impl Responder {
    let tid = extract_trace_id(&http_req);
    let idemp = header_str(&http_req, "Idempotency-Key");
    let body = req.into_inner();

    if let Some(ref ikey) = idemp {
        if let Some(mut cached) = svc.redis.get_idempotency(&format!("job:{ikey}")).await {
            if let Some(obj) = cached.as_object_mut() {
                obj.insert("idempotency_replayed".to_string(), json!(true));
            }
            return ok_with_trace(&tid, cached);
        }
    }

    let job_id = format!("job_b_{}", &Uuid::new_v4().simple().to_string()[..12]);
    let _ = svc
        .audit
        .create_batch_job(&job_id, &tid, body.items.len() as i32, idemp.as_deref())
        .await;

    let stream_msg_id = svc
        .redis
        .enqueue_batch_job(&json!({
            "job_id": job_id,
            "trace_id": tid,
            "items": body.items,
            "client_org_id": body.client_org_id,
            "simulate_llm_outage": body.simulate_llm_outage,
        }))
        .await
        .unwrap_or_default();

    let ack = json!({
        "job_id": job_id,
        "trace_id": tid,
        "architecture_option": svc.cfg.architecture_option,
        "status": "QUEUED",
        "total_items": body.items.len(),
        "stream_message_id": stream_msg_id,
    });

    if let Some(ref ikey) = idemp {
        svc.redis.set_idempotency(&format!("job:{ikey}"), &ack).await;
    }

    ok_with_trace(&tid, ack)
}

#[get("/v1/jobs/{job_id}")]
async fn get_batch_job(
    svc: web::Data<LikeForLikeService>,
    path: web::Path<String>,
) -> impl Responder {
    let job_id = path.into_inner();
    match svc.audit.get_batch_job(&job_id).await {
        Ok(Some(job)) => HttpResponse::Ok().json(serde_json::to_value(job).unwrap_or(json!({}))),
        Ok(None) => HttpResponse::NotFound().json(json!({"detail": format!("Job '{job_id}' not found")})),
        Err(e) => HttpResponse::InternalServerError().json(json!({"detail": e.to_string()})),
    }
}

#[get("/v1/traces/{trace_id}")]
async fn get_trace(
    svc: web::Data<LikeForLikeService>,
    path: web::Path<String>,
) -> impl Responder {
    let trace_id = path.into_inner();
    match svc.audit.get_trace(&trace_id).await {
        Ok(Some(tr)) => HttpResponse::Ok().json(tr),
        Ok(None) => HttpResponse::NotFound().json(json!({"detail": format!("Trace '{trace_id}' not found")})),
        Err(e) => HttpResponse::InternalServerError().json(json!({"detail": e.to_string()})),
    }
}

#[derive(Deserialize)]
struct ClarQuery {
    #[serde(default = "default_open")]
    status: String,
    #[serde(default = "default_limit")]
    limit: i64,
}
fn default_open() -> String {
    "OPEN".to_string()
}
fn default_limit() -> i64 {
    100
}

#[get("/v1/clarifications")]
async fn list_clarifications(
    svc: web::Data<LikeForLikeService>,
    q: web::Query<ClarQuery>,
) -> impl Responder {
    match svc.audit.list_clarifications(&q.status, q.limit).await {
        Ok(tickets) => HttpResponse::Ok().json(json!({
            "architecture_option": svc.cfg.architecture_option,
            "count": tickets.len(),
            "tickets": tickets,
        })),
        Err(e) => HttpResponse::InternalServerError().json(json!({"detail": e.to_string()})),
    }
}

#[post("/v1/clarifications/{ticket_id}/resolve")]
async fn resolve_clarification(
    svc: web::Data<LikeForLikeService>,
    path: web::Path<String>,
    req: web::Json<ResolveClarificationRequest>,
) -> impl Responder {
    let ticket_id = path.into_inner();
    let body = req.into_inner();
    match svc
        .audit
        .resolve_clarification(
            &ticket_id,
            &body.approved_match,
            &body.human_answer,
            &body.resolved_by,
            body.resolved_pack_override,
        )
        .await
    {
        Ok(Some(mut resolved)) => {
            if let Some(obj) = resolved.as_object_mut() {
                obj.insert("status".to_string(), json!("resolved"));
                obj.insert("architecture_option".to_string(), json!(svc.cfg.architecture_option));
            }
            HttpResponse::Ok().json(resolved)
        }
        Ok(None) => HttpResponse::NotFound().json(json!({"detail": format!("Clarification ticket '{ticket_id}' not found")})),
        Err(e) => HttpResponse::InternalServerError().json(json!({"detail": e.to_string()})),
    }
}

#[post("/v1/cache/clear")]
async fn clear_cache(svc: web::Data<LikeForLikeService>) -> impl Responder {
    let deleted = svc.redis.clear_namespace().await;
    svc.qdrant.clear().await;
    HttpResponse::Ok().json(json!({
        "status": "cleared",
        "architecture_option": svc.cfg.architecture_option,
        "deleted_keys": deleted,
        "qdrant_cleared": true,
    }))
}

#[actix_web::main]
async fn main() -> std::io::Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::from_default_env()
                .add_directive("info".parse().unwrap()),
        )
        .init();

    let cfg = Settings::load();
    let port = cfg.port;
    let redis = RedisStore::connect(&cfg).await.expect("connect Redis 7");
    let qdrant = CloudQdrantL2Cache::new(cfg.clone()).await;
    let audit = PostgresAuditRepo::connect(&cfg)
        .await
        .expect("connect PostgreSQL 16");
    let service = LikeForLikeService::new(cfg, redis, qdrant, audit);

    // Spawn durable Redis Streams background worker on Tokio runtime
    service.clone().spawn_streams_worker();

    let shared = web::Data::new(service);
    let host = std::env::var("BIND_HOST").unwrap_or_else(|_| "127.0.0.1".to_string());
    tracing::info!(
        "BUYAMIA Option B (Pure Rust Actix-web 4 --release) listening on http://{host}:{port}"
    );

    HttpServer::new(move || {
        App::new()
            .app_data(shared.clone())
            .app_data(web::JsonConfig::default().limit(16 * 1024 * 1024))
            .service(health)
            .service(metrics)
            .service(check_single)
            .service(check_batch)
            .service(submit_batch_job)
            .service(get_batch_job)
            .service(get_trace)
            .service(list_clarifications)
            .service(resolve_clarification)
            .service(clear_cache)
    })
    .bind((host.as_str(), port))?
    .run()
    .await
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::fast_path::evaluate_fast_path;
    use crate::models::{
        ClientItemInput, ConversionOutcome, Dimension, MatchVerdict, SemanticVerdict,
        SupplierOfferInput,
    };
    use crate::policy::synthesize_policy_decision;
    use crate::price_math::compute_price_conversion;
    use crate::unit_parser::{parse_client_unit, parse_supplier_unit};
    use rust_decimal::Decimal;
    use std::str::FromStr;

    #[test]
    fn test_indonesian_units_compound_and_anti_double_count() {
        let u1 = parse_supplier_unit("Bertolli EVOO", "botol 55ml");
        assert_eq!(u1.dimension, Dimension::Volume);
        assert_eq!(u1.base_qty_decimal(), Some(Decimal::from(55)));

        let u2 = parse_supplier_unit("Aqua Air Mineral", "botol 1,5 L");
        assert_eq!(u2.base_qty_decimal(), Some(Decimal::from(1500)));

        let u3 = parse_supplier_unit("Coca Cola Original", "dus isi 24 kaleng @ 330ml");
        assert_eq!(u3.base_qty_decimal(), Some(Decimal::from(7920)));
        assert_eq!(u3.count_qty.as_deref(), Some("24"));
        assert_eq!(u3.per_unit_qty.as_deref(), Some("330"));

        let u4 = parse_supplier_unit("Sendok Makan Stainless 18/10", "2 lusin (24 pcs)");
        assert_eq!(u4.dimension, Dimension::Count);
        assert_eq!(u4.base_qty_decimal(), Some(Decimal::from(24)));

        let u5 = parse_supplier_unit("Bawang Putih", "5 ons");
        assert_eq!(u5.dimension, Dimension::Mass);
        assert_eq!(u5.base_qty_decimal(), Some(Decimal::from(500)));

        let u6 = parse_supplier_unit("Sunlight Professional Lime", "1 galon");
        assert_eq!(u6.dimension, Dimension::ContainerUnknown);

        let u7 = parse_supplier_unit("Aqua Air Mineral", "1 galon");
        assert_eq!(u7.dimension, Dimension::Volume);
        assert_eq!(u7.base_qty_decimal(), Some(Decimal::from(19000)));
    }

    #[test]
    fn test_exact_decimal_math_and_anomalies() {
        let c = ClientItemInput {
            name: "Olive oil extra virgin".to_string(),
            unit: "1 L".to_string(),
            quantity: 5.0,
            current_price: Some(185000.0),
            price_basis: "per_unit".to_string(),
        };
        let o = SupplierOfferInput {
            product_name: "Bertolli Extra Virgin Olive Oil".to_string(),
            pack_description: "botol 55ml".to_string(),
            price: 16500.0,
            supplier_name: None,
        };
        let conv = compute_price_conversion(
            &c,
            &o,
            &parse_client_unit(&c.name, &c.unit),
            &parse_supplier_unit(&o.product_name, &o.pack_description),
        );
        match conv {
            ConversionOutcome::Convertible {
                converted_price_idr,
                diff_idr,
                diff_pct,
                price_anomaly,
                ..
            } => {
                assert_eq!(converted_price_idr, 300000.0);
                assert_eq!(diff_idr, Some(115000.0));
                assert_eq!(diff_pct, Some(62.16));
                assert!(!price_anomaly);
            }
            _ => panic!("Expected convertible"),
        }

        let c_oil = ClientItemInput {
            name: "Minyak Goreng Tropical".into(),
            unit: "1 L".into(),
            quantity: 20.0,
            current_price: Some(18500.0),
            price_basis: "per_unit".into(),
        };
        let o_kg = SupplierOfferInput {
            product_name: "Minyak Goreng Tropical".into(),
            pack_description: "jerigen 18 kg".into(),
            price: 315000.0,
            supplier_name: None,
        };
        let conv_oil = compute_price_conversion(
            &c_oil,
            &o_kg,
            &parse_client_unit(&c_oil.name, &c_oil.unit),
            &parse_supplier_unit(&o_kg.product_name, &o_kg.pack_description),
        );
        assert!(matches!(
            conv_oil,
            ConversionOutcome::Unconvertible {
                is_container_unknown: false,
                ..
            }
        ));

        let c_oat = ClientItemInput {
            name: "Oatside Barista Blend".into(),
            unit: "1 L".into(),
            quantity: 36.0,
            current_price: Some(38000.0),
            price_basis: "per_unit".into(),
        };
        let o_12x = SupplierOfferInput {
            product_name: "Oatside Barista Blend".into(),
            pack_description: "1 L".into(),
            price: 456000.0,
            supplier_name: None,
        };
        let conv_12x = compute_price_conversion(
            &c_oat,
            &o_12x,
            &parse_client_unit(&c_oat.name, &c_oat.unit),
            &parse_supplier_unit(&o_12x.product_name, &o_12x.pack_description),
        );
        match conv_12x {
            ConversionOutcome::Convertible {
                price_anomaly,
                anomaly_hint,
                ..
            } => {
                assert!(price_anomaly);
                assert!(anomaly_hint.unwrap_or_default().contains("12-unit carton"));
            }
            _ => panic!("Expected convertible anomaly"),
        }
    }

    #[test]
    fn test_compile_time_zero_silent_guess_policy_override() {
        let c = ClientItemInput {
            name: "Susu UHT Greenfields".into(),
            unit: "1 L".into(),
            quantity: 24.0,
            current_price: Some(21000.0),
            price_basis: "per_unit".into(),
        };
        let o = SupplierOfferInput {
            product_name: "Greenfields UHT Full Cream".into(),
            pack_description: "1 dus".into(),
            price: 240000.0,
            supplier_name: None,
        };
        let c_ast = parse_client_unit(&c.name, &c.unit);
        let s_ast = parse_supplier_unit(&o.product_name, &o.pack_description);
        let conv = compute_price_conversion(&c, &o, &c_ast, &s_ast);
        let llm_yes = SemanticVerdict {
            verdict: MatchVerdict::Yes,
            reason: "Same milk".into(),
            different_brand: false,
            different_size_spec: false,
            clarification_question: None,
            confidence: 0.99,
            source: "llm_live".into(),
            provider: Some("gemini".into()),
            model: Some("gemini-3.5-flash-lite".into()),
            cache_hit: false,
            prompt_tokens: 0,
            completion_tokens: 0,
            cost_usd: 0.0,
            latency_ms: 0.0,
        };
        let pol = synthesize_policy_decision(&c, &o, &c_ast, &s_ast, &conv, &llm_yes);
        assert_eq!(pol.verdict, MatchVerdict::Unsure);
        assert!(pol.converted_price_idr.is_none());
        assert!(pol.flags.contains(&"unit_mismatch".to_string()));
        assert_eq!(
            pol.clarification_question
                .as_deref()
                .unwrap_or("")
                .matches('?')
                .count(),
            1
        );
    }

    #[test]
    fn test_hard_contradictions_and_30_cases_rules() {
        let raw = std::fs::read_to_string("../../datasets/synthetic_30_cases.json")
            .or_else(|_| std::fs::read_to_string("../datasets/synthetic_30_cases.json"))
            .expect("read 30 cases");
        let parsed: Value = serde_json::from_str(&raw).unwrap();
        let cases = parsed["cases"].as_array().unwrap();
        assert_eq!(cases.len(), 30);
        for case in cases {
            let c: ClientItemInput = serde_json::from_value(case["client_item"].clone()).unwrap();
            let offers: Vec<SupplierOfferInput> =
                serde_json::from_value(case["offers"].clone()).unwrap();
            let gts = case["ground_truth"].as_array().unwrap();
            let c_ast = parse_client_unit(&c.name, &c.unit);
            for (i, o) in offers.iter().enumerate() {
                let s_ast = parse_supplier_unit(&o.product_name, &o.pack_description);
                let conv = compute_price_conversion(&c, o, &c_ast, &s_ast);
                let sem = evaluate_fast_path(&c, o, &c_ast, &s_ast).unwrap_or(SemanticVerdict {
                    verdict: MatchVerdict::Yes,
                    reason: "stub_llm_yes".into(),
                    different_brand: false,
                    different_size_spec: false,
                    clarification_question: None,
                    confidence: 0.95,
                    source: "llm_live".into(),
                    provider: Some("gemini".into()),
                    model: None,
                    cache_hit: false,
                    prompt_tokens: 0,
                    completion_tokens: 0,
                    cost_usd: 0.0,
                    latency_ms: 0.0,
                });
                let pol = synthesize_policy_decision(&c, o, &c_ast, &s_ast, &conv, &sem);
                let exp_match = gts[i]["expected_match"].as_str().unwrap();
                assert_eq!(
                    pol.verdict.as_str(),
                    exp_match,
                    "Mismatch on {}[{i}]: {}",
                    case["case_id"],
                    pol.reason
                );
                if gts[i]["expected_converted_price_idr"].is_null() {
                    assert!(
                        pol.converted_price_idr.is_none(),
                        "Silent guess on {}[{i}]!",
                        case["case_id"]
                    );
                } else {
                    let exp_p = gts[i]["expected_converted_price_idr"].as_f64().unwrap();
                    assert!((pol.converted_price_idr.unwrap() - exp_p).abs() <= 1.0);
                }
                let _ = Decimal::from_str("1");
            }
        }
    }

    #[test]
    fn test_official_30_case_generalizable_patterns() {
        // 1. Tableware ml capacity stays COUNT (Case 28: Drinking glass 350 ml)
        let c_glass = parse_client_unit("Drinking glass 350 ml", "dozen");
        let s_glass = parse_supplier_unit("Gelas minum 350 ml", "per pcs");
        assert_eq!(c_glass.dimension, Dimension::Count);
        assert_eq!(s_glass.dimension, Dimension::Count);
        assert_eq!(c_glass.base_qty_decimal(), Some(Decimal::from(12)));
        assert_eq!(s_glass.base_qty_decimal(), Some(Decimal::from(1)));

        // 2. Single-serve beverage portion mismatch (Case 9: Bintang 330 ml vs 620 ml)
        let c_beer = ClientItemInput {
            name: "Beer Bintang 330 ml".into(),
            unit: "per bottle".into(),
            quantity: 24.0,
            current_price: Some(19500.0),
            price_basis: "per_unit".into(),
        };
        let o_beer = SupplierOfferInput {
            product_name: "Bir Bintang Pilsener 620 ml".into(),
            pack_description: "krat isi 12".into(),
            price: 396000.0,
            supplier_name: None,
        };
        let c_ast = parse_client_unit(&c_beer.name, &c_beer.unit);
        let s_ast = parse_supplier_unit(&o_beer.product_name, &o_beer.pack_description);
        let fp = evaluate_fast_path(&c_beer, &o_beer, &c_ast, &s_ast).expect("portion guard");
        assert_eq!(fp.verdict, MatchVerdict::No);

        // 3. Missing client baseline price (Case 18)
        let c_no_price = ClientItemInput {
            name: "Toilet paper roll".into(),
            unit: "per pcs".into(),
            quantity: 10.0,
            current_price: None,
            price_basis: "per_unit".into(),
        };
        let o_tp = SupplierOfferInput {
            product_name: "Tissue toilet Paseo".into(),
            pack_description: "pak isi 8".into(),
            price: 294800.0,
            supplier_name: None,
        };
        let conv = compute_price_conversion(
            &c_no_price,
            &o_tp,
            &parse_client_unit(&c_no_price.name, &c_no_price.unit),
            &parse_supplier_unit(&o_tp.product_name, &o_tp.pack_description),
        );
        match conv {
            ConversionOutcome::Convertible {
                converted_price_idr,
                diff_idr,
                diff_pct,
                ..
            } => {
                assert_eq!(converted_price_idr, 36850.0);
                assert!(diff_idr.is_none());
                assert!(diff_pct.is_none());
            }
            _ => panic!("Expected convertible"),
        }

        // 4. Returnable 19 L mineral water gallon brand guard (Case 23)
        let c_gal = ClientItemInput {
            name: "Mineral water gallon 19 L".into(),
            unit: "gallon".into(),
            quantity: 10.0,
            current_price: Some(21000.0),
            price_basis: "per_unit".into(),
        };
        let o_gal = SupplierOfferInput {
            product_name: "Aqua galon 19 L".into(),
            pack_description: "1 galon".into(),
            price: 19500.0,
            supplier_name: None,
        };
        let fp_gal = evaluate_fast_path(
            &c_gal,
            &o_gal,
            &parse_client_unit(&c_gal.name, &c_gal.unit),
            &parse_supplier_unit(&o_gal.product_name, &o_gal.pack_description),
        )
        .expect("water gallon brand guard");
        assert_eq!(fp_gal.verdict, MatchVerdict::Unsure);
        assert!(fp_gal.different_brand);
    }
}
