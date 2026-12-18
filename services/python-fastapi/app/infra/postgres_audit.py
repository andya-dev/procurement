from __future__ import annotations

import json
from typing import Any
import asyncpg

from app.config import Settings
from app.domain.models import PriceCheckResponse


class PostgresAuditRepo:
    """
    Production PostgreSQL 16 ACID Audit & HITL Repository (`asyncpg` pool).
    Strictly scoped to architecture_option = 'A'.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.opt = settings.architecture_option
        self.pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        self.pool = await asyncpg.create_pool(
            dsn=self.settings.database_url,
            min_size=2,
            max_size=15,
            command_timeout=10.0,
        )

    async def aclose(self) -> None:
        if self.pool is not None:
            await self.pool.close()
            self.pool = None

    async def save_run(
        self,
        response: PriceCheckResponse,
        idempotency_key: str | None,
        client_org_id: str | None,
        pair_hashes: list[str],
    ) -> None:
        assert self.pool is not None
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    """
                    INSERT INTO price_check_runs (
                        run_id, trace_id, architecture_option, idempotency_key,
                        client_org_id, client_item_json, offer_count,
                        llm_calls, cache_hits, prompt_tokens, completion_tokens,
                        estimated_cost_usd, total_latency_ms
                    ) VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7,$8,$9,$10,$11,$12,$13)
                    ON CONFLICT (architecture_option, idempotency_key) DO NOTHING
                    """,
                    response.run_id,
                    response.trace_id,
                    self.opt,
                    idempotency_key,
                    client_org_id,
                    response.client_item.model_dump_json(),
                    len(response.results),
                    response.metrics.llm_calls,
                    response.metrics.cache_hits,
                    response.metrics.prompt_tokens,
                    response.metrics.completion_tokens,
                    response.metrics.estimated_cost_usd,
                    response.metrics.total_latency_ms,
                )

                for i, r in enumerate(response.results):
                    offer_json = json.dumps(
                        {
                            "product_name": r.product_name,
                            "pack_description": r.pack_description,
                            "price": r.supplier_price_idr,
                        },
                        ensure_ascii=False,
                    )
                    await conn.execute(
                        """
                        INSERT INTO offer_decision_traces (
                            decision_id, run_id, trace_id, architecture_option,
                            offer_index, supplier_offer_json, match_verdict, reason,
                            converted_price_idr, diff_idr, diff_pct, flags,
                            clarification_question, decision_source,
                            rule_version, prompt_version, full_trace_json
                        ) VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17::jsonb)
                        """,
                        r.decision_id,
                        response.run_id,
                        response.trace_id,
                        self.opt,
                        r.offer_index,
                        offer_json,
                        r.match,
                        r.reason,
                        r.converted_price_idr,
                        r.diff_idr,
                        r.diff_pct,
                        list(r.flags),
                        r.clarification_question,
                        r.trace.final_decision_source,
                        r.trace.rule_version,
                        r.trace.prompt_version,
                        r.trace.model_dump_json(),
                    )

                    if r.match == "unsure" and r.clarification_ticket_id and r.clarification_question:
                        ph = pair_hashes[i] if i < len(pair_hashes) else r.decision_id
                        await conn.execute(
                            """
                            INSERT INTO clarification_tickets (
                                ticket_id, decision_id, trace_id, architecture_option,
                                pair_hash, client_signature, supplier_signature,
                                question, status
                            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,'OPEN')
                            """,
                            r.clarification_ticket_id,
                            r.decision_id,
                            response.trace_id,
                            self.opt,
                            ph,
                            f"{response.client_item.name} ({response.client_item.unit})",
                            f"{r.product_name} ({r.pack_description})",
                            r.clarification_question,
                        )

    async def get_trace(self, trace_id: str) -> dict[str, Any] | None:
        assert self.pool is not None
        async with self.pool.acquire() as conn:
            run = await conn.fetchrow(
                """
                SELECT run_id, trace_id, architecture_option, idempotency_key,
                       client_org_id, client_item_json, offer_count,
                       llm_calls, cache_hits, prompt_tokens, completion_tokens,
                       estimated_cost_usd::float8 AS estimated_cost_usd,
                       total_latency_ms, created_at
                FROM price_check_runs
                WHERE trace_id = $1 AND architecture_option = $2
                ORDER BY created_at DESC LIMIT 1
                """,
                trace_id,
                self.opt,
            )
            if not run:
                return None

            traces = await conn.fetch(
                """
                SELECT decision_id, offer_index, supplier_offer_json, match_verdict,
                       reason, converted_price_idr::float8 AS converted_price_idr,
                       diff_idr::float8 AS diff_idr, diff_pct::float8 AS diff_pct,
                       flags, clarification_question, decision_source,
                       rule_version, prompt_version, full_trace_json, created_at
                FROM offer_decision_traces
                WHERE run_id = $1
                ORDER BY offer_index ASC
                """,
                run["run_id"],
            )
            tickets = await conn.fetch(
                """
                SELECT ticket_id, decision_id, question, status, resolved_by, human_answer, resolved_at
                FROM clarification_tickets
                WHERE trace_id = $1 AND architecture_option = $2
                """,
                trace_id,
                self.opt,
            )
            return {
                "run": {
                    **dict(run),
                    "client_item_json": json.loads(run["client_item_json"]) if isinstance(run["client_item_json"], str) else run["client_item_json"],
                    "created_at": run["created_at"].isoformat(),
                },
                "decisions": [
                    {
                        **dict(t),
                        "supplier_offer_json": json.loads(t["supplier_offer_json"]) if isinstance(t["supplier_offer_json"], str) else t["supplier_offer_json"],
                        "full_trace_json": json.loads(t["full_trace_json"]) if isinstance(t["full_trace_json"], str) else t["full_trace_json"],
                        "created_at": t["created_at"].isoformat(),
                    }
                    for t in traces
                ],
                "clarification_tickets": [
                    {
                        **dict(tk),
                        "resolved_at": tk["resolved_at"].isoformat() if tk["resolved_at"] else None,
                    }
                    for tk in tickets
                ],
            }

    async def list_clarifications(self, status: str = "OPEN", limit: int = 100) -> list[dict[str, Any]]:
        assert self.pool is not None
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT ticket_id, decision_id, trace_id, pair_hash,
                       client_signature, supplier_signature, question,
                       status, resolved_by, human_answer, resolved_at, created_at
                FROM clarification_tickets
                WHERE architecture_option = $1 AND status = $2
                ORDER BY created_at DESC LIMIT $3
                """,
                self.opt,
                status,
                limit,
            )
            return [
                {
                    **dict(r),
                    "resolved_at": r["resolved_at"].isoformat() if r["resolved_at"] else None,
                    "created_at": r["created_at"].isoformat(),
                }
                for r in rows
            ]

    async def resolve_clarification(
        self,
        ticket_id: str,
        approved_match: str,
        human_answer: str,
        resolved_by: str,
        resolved_pack_override: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        assert self.pool is not None
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    """
                    UPDATE clarification_tickets
                    SET status = 'RESOLVED',
                        resolved_by = $2,
                        human_answer = $3,
                        resolved_at = NOW()
                    WHERE ticket_id = $1 AND architecture_option = $4
                    RETURNING ticket_id, pair_hash, client_signature, supplier_signature, trace_id
                    """,
                    ticket_id,
                    resolved_by,
                    human_answer,
                    self.opt,
                )
                if not row:
                    return None

                pack_json = json.dumps(resolved_pack_override) if resolved_pack_override else None
                await conn.execute(
                    """
                    INSERT INTO canonical_equivalences (
                        architecture_option, pair_hash, client_signature, supplier_signature,
                        approved_match, approved_reason, resolved_pack_override,
                        approved_by, source_ticket_id
                    ) VALUES ($1,$2,$3,$4,$5,$6,$7::jsonb,$8,$9)
                    ON CONFLICT (architecture_option, pair_hash) DO UPDATE SET
                        approved_match = EXCLUDED.approved_match,
                        approved_reason = EXCLUDED.approved_reason,
                        resolved_pack_override = EXCLUDED.resolved_pack_override,
                        approved_by = EXCLUDED.approved_by,
                        source_ticket_id = EXCLUDED.source_ticket_id
                    """,
                    self.opt,
                    row["pair_hash"],
                    row["client_signature"],
                    row["supplier_signature"],
                    approved_match,
                    human_answer,
                    pack_json,
                    resolved_by,
                    ticket_id,
                )
                return {
                    "ticket_id": row["ticket_id"],
                    "pair_hash": row["pair_hash"],
                    "approved_match": approved_match,
                    "human_answer": human_answer,
                    "resolved_by": resolved_by,
                    "resolved_pack_override": resolved_pack_override,
                }

    async def get_canonical_equivalence(self, pair_hash: str) -> dict[str, Any] | None:
        assert self.pool is not None
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT pair_hash, approved_match, approved_reason, resolved_pack_override, approved_by
                FROM canonical_equivalences
                WHERE architecture_option = $1 AND pair_hash = $2
                """,
                self.opt,
                pair_hash,
            )
            if not row:
                return None
            r = dict(row)
            if isinstance(r.get("resolved_pack_override"), str):
                r["resolved_pack_override"] = json.loads(r["resolved_pack_override"])
            return r

    async def create_batch_job(
        self,
        job_id: str,
        trace_id: str,
        total_items: int,
        idempotency_key: str | None,
    ) -> None:
        assert self.pool is not None
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO batch_jobs (
                    job_id, trace_id, architecture_option, idempotency_key,
                    status, total_items
                ) VALUES ($1,$2,$3,$4,'QUEUED',$5)
                ON CONFLICT (architecture_option, idempotency_key) DO NOTHING
                """,
                job_id,
                trace_id,
                self.opt,
                idempotency_key,
                total_items,
            )

    async def update_batch_job(
        self,
        job_id: str,
        *,
        status: str,
        processed_items: int,
        succeeded_items: int,
        failed_items: int,
        dlq_items: list[dict[str, Any]],
        results: list[dict[str, Any]],
        total_cost_usd: float,
        total_latency_ms: float,
    ) -> None:
        assert self.pool is not None
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE batch_jobs
                SET status = $2,
                    processed_items = $3,
                    succeeded_items = $4,
                    failed_items = $5,
                    dlq_items_json = $6::jsonb,
                    results_json = $7::jsonb,
                    total_cost_usd = $8,
                    total_latency_ms = $9,
                    updated_at = NOW()
                WHERE job_id = $1 AND architecture_option = $10
                """,
                job_id,
                status,
                processed_items,
                succeeded_items,
                failed_items,
                json.dumps(dlq_items, ensure_ascii=False, default=str),
                json.dumps(results, ensure_ascii=False, default=str),
                total_cost_usd,
                total_latency_ms,
                self.opt,
            )

    async def get_batch_job(self, job_id: str) -> dict[str, Any] | None:
        assert self.pool is not None
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT job_id, trace_id, architecture_option, status,
                       total_items, processed_items, succeeded_items, failed_items,
                       dlq_items_json, results_json,
                       total_cost_usd::float8 AS total_cost_usd,
                       total_latency_ms, created_at, updated_at
                FROM batch_jobs
                WHERE job_id = $1 AND architecture_option = $2
                """,
                job_id,
                self.opt,
            )
            if not row:
                return None
            return {
                "job_id": row["job_id"],
                "trace_id": row["trace_id"],
                "architecture_option": row["architecture_option"],
                "status": row["status"],
                "total_items": row["total_items"],
                "processed_items": row["processed_items"],
                "succeeded_items": row["succeeded_items"],
                "failed_items": row["failed_items"],
                "dlq_items": json.loads(row["dlq_items_json"]) if isinstance(row["dlq_items_json"], str) else row["dlq_items_json"],
                "results": json.loads(row["results_json"]) if isinstance(row["results_json"], str) else row["results_json"],
                "total_cost_usd": row["total_cost_usd"],
                "total_latency_ms": row["total_latency_ms"],
                "created_at": row["created_at"].isoformat(),
                "updated_at": row["updated_at"].isoformat(),
            }

    async def health(self) -> dict[str, Any]:
        if self.pool is None:
            return {"status": "disconnected", "backend": "postgres"}
        try:
            async with self.pool.acquire() as conn:
                val = await conn.fetchval("SELECT 1")
            return {"status": "ok" if val == 1 else "degraded", "backend": "postgres"}
        except Exception as exc:
            return {"status": "error", "backend": "postgres", "error": str(exc)}
