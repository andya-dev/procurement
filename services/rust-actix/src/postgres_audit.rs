use chrono::{DateTime, Utc};
use serde_json::{json, Value};
use sqlx::postgres::PgPoolOptions;
use sqlx::{PgPool, Row};

use crate::config::Settings;
use crate::models::{BatchJobStatusResponse, PriceCheckResponse};

#[derive(Clone)]
pub struct PostgresAuditRepo {
    pool: PgPool,
    opt: String,
}

impl PostgresAuditRepo {
    pub async fn connect(cfg: &Settings) -> Result<Self, sqlx::Error> {
        let pool = PgPoolOptions::new()
            .max_connections(15)
            .min_connections(2)
            .connect(&cfg.database_url)
            .await?;
        Ok(Self {
            pool,
            opt: cfg.architecture_option.clone(),
        })
    }

    pub async fn save_run(
        &self,
        resp: &PriceCheckResponse,
        idempotency_key: Option<&str>,
        client_org_id: Option<&str>,
        pair_hashes: &[String],
    ) -> Result<(), sqlx::Error> {
        let mut tx = self.pool.begin().await?;
        let client_json = serde_json::to_value(&resp.client_item).unwrap_or(json!({}));

        sqlx::query(
            r#"
            INSERT INTO price_check_runs (
                run_id, trace_id, architecture_option, idempotency_key,
                client_org_id, client_item_json, offer_count,
                llm_calls, cache_hits, prompt_tokens, completion_tokens,
                estimated_cost_usd, total_latency_ms
            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12::double precision::numeric,$13)
            ON CONFLICT (architecture_option, idempotency_key) DO NOTHING
            "#,
        )
        .bind(&resp.run_id)
        .bind(&resp.trace_id)
        .bind(&self.opt)
        .bind(idempotency_key)
        .bind(client_org_id)
        .bind(&client_json)
        .bind(resp.results.len() as i32)
        .bind(resp.metrics.llm_calls)
        .bind(resp.metrics.cache_hits)
        .bind(resp.metrics.prompt_tokens)
        .bind(resp.metrics.completion_tokens)
        .bind(resp.metrics.estimated_cost_usd)
        .bind(resp.metrics.total_latency_ms)
        .execute(&mut *tx)
        .await?;

        for (i, r) in resp.results.iter().enumerate() {
            let offer_json = json!({
                "product_name": r.product_name,
                "pack_description": r.pack_description,
                "price": r.supplier_price_idr,
            });
            let trace_json = serde_json::to_value(&r.trace).unwrap_or(json!({}));

            sqlx::query(
                r#"
                INSERT INTO offer_decision_traces (
                    decision_id, run_id, trace_id, architecture_option,
                    offer_index, supplier_offer_json, match_verdict, reason,
                    converted_price_idr, diff_idr, diff_pct, flags,
                    clarification_question, decision_source,
                    rule_version, prompt_version, full_trace_json
                ) VALUES (
                    $1,$2,$3,$4,$5,$6,$7,$8,
                    $9::double precision::numeric,
                    $10::double precision::numeric,
                    $11::double precision::numeric,
                    $12,$13,$14,$15,$16,$17
                )
                "#,
            )
            .bind(&r.decision_id)
            .bind(&resp.run_id)
            .bind(&resp.trace_id)
            .bind(&self.opt)
            .bind(r.offer_index as i32)
            .bind(&offer_json)
            .bind(r.verdict.as_str())
            .bind(&r.reason)
            .bind(r.converted_price_idr)
            .bind(r.diff_idr)
            .bind(r.diff_pct)
            .bind(&r.flags)
            .bind(&r.clarification_question)
            .bind(&r.trace.final_decision_source)
            .bind(&r.trace.rule_version)
            .bind(&r.trace.prompt_version)
            .bind(&trace_json)
            .execute(&mut *tx)
            .await?;

            if r.verdict == crate::models::MatchVerdict::Unsure {
                if let (Some(tkt_id), Some(q)) = (&r.clarification_ticket_id, &r.clarification_question) {
                    let ph = pair_hashes.get(i).cloned().unwrap_or_else(|| r.decision_id.clone());
                    sqlx::query(
                        r#"
                        INSERT INTO clarification_tickets (
                            ticket_id, decision_id, trace_id, architecture_option,
                            pair_hash, client_signature, supplier_signature,
                            question, status
                        ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,'OPEN')
                        "#,
                    )
                    .bind(tkt_id)
                    .bind(&r.decision_id)
                    .bind(&resp.trace_id)
                    .bind(&self.opt)
                    .bind(ph)
                    .bind(format!("{} ({})", resp.client_item.name, resp.client_item.unit))
                    .bind(format!("{} ({})", r.product_name, r.pack_description))
                    .bind(q)
                    .execute(&mut *tx)
                    .await?;
                }
            }
        }

        tx.commit().await?;
        Ok(())
    }

    pub async fn get_trace(&self, trace_id: &str) -> Result<Option<Value>, sqlx::Error> {
        let run_opt = sqlx::query(
            r#"
            SELECT run_id, trace_id, architecture_option, idempotency_key,
                   client_org_id, client_item_json, offer_count,
                   llm_calls, cache_hits, prompt_tokens, completion_tokens,
                   estimated_cost_usd::float8 AS estimated_cost_usd,
                   total_latency_ms, created_at
            FROM price_check_runs
            WHERE trace_id = $1 AND architecture_option = $2
            ORDER BY created_at DESC LIMIT 1
            "#,
        )
        .bind(trace_id)
        .bind(&self.opt)
        .fetch_optional(&self.pool)
        .await?;

        let Some(run) = run_opt else {
            return Ok(None);
        };
        let run_id: String = run.get("run_id");
        let created_at: DateTime<Utc> = run.get("created_at");

        let decisions_rows = sqlx::query(
            r#"
            SELECT decision_id, offer_index, supplier_offer_json, match_verdict,
                   reason, converted_price_idr::float8 AS converted_price_idr,
                   diff_idr::float8 AS diff_idr, diff_pct::float8 AS diff_pct,
                   flags, clarification_question, decision_source,
                   rule_version, prompt_version, full_trace_json, created_at
            FROM offer_decision_traces
            WHERE run_id = $1
            ORDER BY offer_index ASC
            "#,
        )
        .bind(&run_id)
        .fetch_all(&self.pool)
        .await?;

        let decisions: Vec<Value> = decisions_rows
            .into_iter()
            .map(|r| {
                let dt: DateTime<Utc> = r.get("created_at");
                json!({
                    "decision_id": r.get::<String, _>("decision_id"),
                    "offer_index": r.get::<i32, _>("offer_index"),
                    "supplier_offer_json": r.get::<Value, _>("supplier_offer_json"),
                    "match_verdict": r.get::<String, _>("match_verdict"),
                    "reason": r.get::<String, _>("reason"),
                    "converted_price_idr": r.get::<Option<f64>, _>("converted_price_idr"),
                    "diff_idr": r.get::<Option<f64>, _>("diff_idr"),
                    "diff_pct": r.get::<Option<f64>, _>("diff_pct"),
                    "flags": r.get::<Vec<String>, _>("flags"),
                    "clarification_question": r.get::<Option<String>, _>("clarification_question"),
                    "decision_source": r.get::<String, _>("decision_source"),
                    "rule_version": r.get::<String, _>("rule_version"),
                    "prompt_version": r.get::<String, _>("prompt_version"),
                    "full_trace_json": r.get::<Value, _>("full_trace_json"),
                    "created_at": dt.to_rfc3339(),
                })
            })
            .collect();

        let tickets_rows = sqlx::query(
            r#"
            SELECT ticket_id, decision_id, question, status, resolved_by, human_answer, resolved_at
            FROM clarification_tickets
            WHERE trace_id = $1 AND architecture_option = $2
            "#,
        )
        .bind(trace_id)
        .bind(&self.opt)
        .fetch_all(&self.pool)
        .await?;

        let tickets: Vec<Value> = tickets_rows
            .into_iter()
            .map(|t| {
                let r_at: Option<DateTime<Utc>> = t.get("resolved_at");
                json!({
                    "ticket_id": t.get::<String, _>("ticket_id"),
                    "decision_id": t.get::<String, _>("decision_id"),
                    "question": t.get::<String, _>("question"),
                    "status": t.get::<String, _>("status"),
                    "resolved_by": t.get::<Option<String>, _>("resolved_by"),
                    "human_answer": t.get::<Option<String>, _>("human_answer"),
                    "resolved_at": r_at.map(|d| d.to_rfc3339()),
                })
            })
            .collect();

        Ok(Some(json!({
            "run": {
                "run_id": run_id,
                "trace_id": run.get::<String, _>("trace_id"),
                "architecture_option": run.get::<String, _>("architecture_option"),
                "idempotency_key": run.get::<Option<String>, _>("idempotency_key"),
                "client_org_id": run.get::<Option<String>, _>("client_org_id"),
                "client_item_json": run.get::<Value, _>("client_item_json"),
                "offer_count": run.get::<i32, _>("offer_count"),
                "llm_calls": run.get::<i32, _>("llm_calls"),
                "cache_hits": run.get::<i32, _>("cache_hits"),
                "prompt_tokens": run.get::<i32, _>("prompt_tokens"),
                "completion_tokens": run.get::<i32, _>("completion_tokens"),
                "estimated_cost_usd": run.get::<f64, _>("estimated_cost_usd"),
                "total_latency_ms": run.get::<f64, _>("total_latency_ms"),
                "created_at": created_at.to_rfc3339(),
            },
            "decisions": decisions,
            "clarification_tickets": tickets,
        })))
    }

    pub async fn list_clarifications(&self, status: &str, limit: i64) -> Result<Vec<Value>, sqlx::Error> {
        let rows = sqlx::query(
            r#"
            SELECT ticket_id, decision_id, trace_id, pair_hash,
                   client_signature, supplier_signature, question,
                   status, resolved_by, human_answer, resolved_at, created_at
            FROM clarification_tickets
            WHERE architecture_option = $1 AND status = $2
            ORDER BY created_at DESC LIMIT $3
            "#,
        )
        .bind(&self.opt)
        .bind(status)
        .bind(limit)
        .fetch_all(&self.pool)
        .await?;

        Ok(rows
            .into_iter()
            .map(|r| {
                let r_at: Option<DateTime<Utc>> = r.get("resolved_at");
                let c_at: DateTime<Utc> = r.get("created_at");
                json!({
                    "ticket_id": r.get::<String, _>("ticket_id"),
                    "decision_id": r.get::<String, _>("decision_id"),
                    "trace_id": r.get::<String, _>("trace_id"),
                    "pair_hash": r.get::<String, _>("pair_hash"),
                    "client_signature": r.get::<String, _>("client_signature"),
                    "supplier_signature": r.get::<String, _>("supplier_signature"),
                    "question": r.get::<String, _>("question"),
                    "status": r.get::<String, _>("status"),
                    "resolved_by": r.get::<Option<String>, _>("resolved_by"),
                    "human_answer": r.get::<Option<String>, _>("human_answer"),
                    "resolved_at": r_at.map(|d| d.to_rfc3339()),
                    "created_at": c_at.to_rfc3339(),
                })
            })
            .collect())
    }

    pub async fn resolve_clarification(
        &self,
        ticket_id: &str,
        approved_match: &str,
        human_answer: &str,
        resolved_by: &str,
        resolved_pack_override: Option<Value>,
    ) -> Result<Option<Value>, sqlx::Error> {
        let mut tx = self.pool.begin().await?;
        let row_opt = sqlx::query(
            r#"
            UPDATE clarification_tickets
            SET status = 'RESOLVED', resolved_by = $2, human_answer = $3, resolved_at = NOW()
            WHERE ticket_id = $1 AND architecture_option = $4
            RETURNING ticket_id, pair_hash, client_signature, supplier_signature
            "#,
        )
        .bind(ticket_id)
        .bind(resolved_by)
        .bind(human_answer)
        .bind(&self.opt)
        .fetch_optional(&mut *tx)
        .await?;

        let Some(row) = row_opt else {
            return Ok(None);
        };
        let pair_hash: String = row.get("pair_hash");
        let c_sig: String = row.get("client_signature");
        let s_sig: String = row.get("supplier_signature");

        sqlx::query(
            r#"
            INSERT INTO canonical_equivalences (
                architecture_option, pair_hash, client_signature, supplier_signature,
                approved_match, approved_reason, resolved_pack_override,
                approved_by, source_ticket_id
            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
            ON CONFLICT (architecture_option, pair_hash) DO UPDATE SET
                approved_match = EXCLUDED.approved_match,
                approved_reason = EXCLUDED.approved_reason,
                resolved_pack_override = EXCLUDED.resolved_pack_override,
                approved_by = EXCLUDED.approved_by,
                source_ticket_id = EXCLUDED.source_ticket_id
            "#,
        )
        .bind(&self.opt)
        .bind(&pair_hash)
        .bind(&c_sig)
        .bind(&s_sig)
        .bind(approved_match)
        .bind(human_answer)
        .bind(&resolved_pack_override)
        .bind(resolved_by)
        .bind(ticket_id)
        .execute(&mut *tx)
        .await?;

        tx.commit().await?;
        Ok(Some(json!({
            "ticket_id": ticket_id,
            "pair_hash": pair_hash,
            "approved_match": approved_match,
            "human_answer": human_answer,
            "resolved_by": resolved_by,
            "resolved_pack_override": resolved_pack_override,
        })))
    }

    pub async fn get_canonical_equivalence(&self, pair_hash: &str) -> Option<Value> {
        let row = sqlx::query(
            r#"
            SELECT pair_hash, approved_match, approved_reason, resolved_pack_override, approved_by
            FROM canonical_equivalences
            WHERE architecture_option = $1 AND pair_hash = $2
            "#,
        )
        .bind(&self.opt)
        .bind(pair_hash)
        .fetch_optional(&self.pool)
        .await
        .ok()
        .flatten()?;

        Some(json!({
            "pair_hash": row.get::<String, _>("pair_hash"),
            "approved_match": row.get::<String, _>("approved_match"),
            "approved_reason": row.get::<String, _>("approved_reason"),
            "resolved_pack_override": row.get::<Option<Value>, _>("resolved_pack_override"),
            "approved_by": row.get::<String, _>("approved_by"),
        }))
    }

    pub async fn create_batch_job(
        &self,
        job_id: &str,
        trace_id: &str,
        total_items: i32,
        idempotency_key: Option<&str>,
    ) -> Result<(), sqlx::Error> {
        sqlx::query(
            r#"
            INSERT INTO batch_jobs (
                job_id, trace_id, architecture_option, idempotency_key, status, total_items
            ) VALUES ($1,$2,$3,$4,'QUEUED',$5)
            ON CONFLICT (architecture_option, idempotency_key) DO NOTHING
            "#,
        )
        .bind(job_id)
        .bind(trace_id)
        .bind(&self.opt)
        .bind(idempotency_key)
        .bind(total_items)
        .execute(&self.pool)
        .await?;
        Ok(())
    }

    #[allow(clippy::too_many_arguments)]
    pub async fn update_batch_job(
        &self,
        job_id: &str,
        status: &str,
        processed_items: i32,
        succeeded_items: i32,
        failed_items: i32,
        dlq_items: &[Value],
        results: &[Value],
        total_cost_usd: f64,
        total_latency_ms: f64,
    ) -> Result<(), sqlx::Error> {
        sqlx::query(
            r#"
            UPDATE batch_jobs
            SET status = $2, processed_items = $3, succeeded_items = $4, failed_items = $5,
                dlq_items_json = $6, results_json = $7,
                total_cost_usd = $8::double precision::numeric,
                total_latency_ms = $9, updated_at = NOW()
            WHERE job_id = $1 AND architecture_option = $10
            "#,
        )
        .bind(job_id)
        .bind(status)
        .bind(processed_items)
        .bind(succeeded_items)
        .bind(failed_items)
        .bind(Value::Array(dlq_items.to_vec()))
        .bind(Value::Array(results.to_vec()))
        .bind(total_cost_usd)
        .bind(total_latency_ms)
        .bind(&self.opt)
        .execute(&self.pool)
        .await?;
        Ok(())
    }

    pub async fn get_batch_job(&self, job_id: &str) -> Result<Option<BatchJobStatusResponse>, sqlx::Error> {
        let row_opt = sqlx::query(
            r#"
            SELECT job_id, trace_id, architecture_option, status,
                   total_items, processed_items, succeeded_items, failed_items,
                   dlq_items_json, results_json,
                   total_cost_usd::float8 AS total_cost_usd,
                   total_latency_ms, created_at, updated_at
            FROM batch_jobs
            WHERE job_id = $1 AND architecture_option = $2
            "#,
        )
        .bind(job_id)
        .bind(&self.opt)
        .fetch_optional(&self.pool)
        .await?;

        let Some(r) = row_opt else {
            return Ok(None);
        };
        let c_at: DateTime<Utc> = r.get("created_at");
        let u_at: DateTime<Utc> = r.get("updated_at");
        let dlq_val: Value = r.get("dlq_items_json");
        let res_val: Value = r.get("results_json");

        Ok(Some(BatchJobStatusResponse {
            job_id: r.get("job_id"),
            trace_id: r.get("trace_id"),
            architecture_option: r.get("architecture_option"),
            status: r.get("status"),
            total_items: r.get("total_items"),
            processed_items: r.get("processed_items"),
            succeeded_items: r.get("succeeded_items"),
            failed_items: r.get("failed_items"),
            dlq_items: dlq_val.as_array().cloned().unwrap_or_default(),
            results: res_val.as_array().cloned().unwrap_or_default(),
            total_cost_usd: r.get("total_cost_usd"),
            total_latency_ms: r.get("total_latency_ms"),
            created_at: c_at.to_rfc3339(),
            updated_at: u_at.to_rfc3339(),
        }))
    }

    pub async fn health(&self) -> Value {
        match sqlx::query_scalar::<_, i32>("SELECT 1").fetch_one(&self.pool).await {
            Ok(1) => json!({"status": "ok", "backend": "postgres"}),
            Ok(_) => json!({"status": "degraded", "backend": "postgres"}),
            Err(e) => json!({"status": "error", "backend": "postgres", "error": e.to_string()}),
        }
    }
}
