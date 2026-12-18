from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any

from app.domain.models import PriceCheckResponse, SemanticVerdict


class InMemoryCacheStore:
    """Zero-Docker in-memory CachePort + Queue for deterministic fast pytest runs."""

    def __init__(self, cb_threshold: int = 5) -> None:
        self._idemp: dict[str, dict[str, Any]] = {}
        self._pairs: dict[str, SemanticVerdict] = {}
        self._locks: dict[str, str] = {}
        self._cb_fails: dict[str, int] = {}
        self._cb_open: set[str] = set()
        self._cb_threshold = cb_threshold
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.dlq: list[dict[str, Any]] = []

    async def get_idempotency(self, key: str) -> dict[str, Any] | None:
        return self._idemp.get(key)

    async def set_idempotency(self, key: str, payload: dict[str, Any]) -> None:
        self._idemp[key] = payload

    async def get_pair_verdict(self, pair_hash: str) -> SemanticVerdict | None:
        v = self._pairs.get(pair_hash)
        if not v:
            return None
        copy = v.model_copy(deep=True)
        copy.cache_hit = True
        copy.source = "redis_l1_cache"
        copy.prompt_tokens = 0
        copy.completion_tokens = 0
        copy.cost_usd = 0.0
        copy.latency_ms = 0.0
        return copy

    async def set_pair_verdict(self, pair_hash: str, verdict: SemanticVerdict) -> None:
        self._pairs[pair_hash] = verdict.model_copy(deep=True)

    async def acquire_singleflight(self, pair_hash: str) -> str | None:
        if pair_hash in self._locks:
            return None
        tok = uuid.uuid4().hex
        self._locks[pair_hash] = tok
        return tok

    async def release_singleflight(self, pair_hash: str, token: str) -> None:
        if self._locks.get(pair_hash) == token:
            del self._locks[pair_hash]

    async def is_circuit_open(self, provider: str) -> bool:
        return provider in self._cb_open

    async def record_provider_failure(self, provider: str) -> None:
        c = self._cb_fails.get(provider, 0) + 1
        self._cb_fails[provider] = c
        if c >= self._cb_threshold:
            self._cb_open.add(provider)

    async def record_provider_success(self, provider: str) -> None:
        self._cb_fails.pop(provider, None)
        self._cb_open.discard(provider)

    async def enqueue_batch_job(self, job_payload: dict[str, Any]) -> str:
        await self.queue.put(job_payload)
        return uuid.uuid4().hex

    async def push_dlq(self, dlq_entry: dict[str, Any]) -> str:
        self.dlq.append(dlq_entry)
        return uuid.uuid4().hex

    async def clear_namespace(self) -> int:
        n = len(self._idemp) + len(self._pairs) + len(self._locks)
        self._idemp.clear()
        self._pairs.clear()
        self._locks.clear()
        self._cb_fails.clear()
        self._cb_open.clear()
        return n

    async def health(self) -> dict[str, Any]:
        return {"status": "ok", "backend": "memory"}


class InMemoryAuditRepo:
    """Zero-Docker in-memory AuditRepoPort for deterministic fast pytest runs."""

    def __init__(self) -> None:
        self.runs: dict[str, dict[str, Any]] = {}
        self.traces_by_trace_id: dict[str, dict[str, Any]] = {}
        self.tickets: dict[str, dict[str, Any]] = {}
        self.equivalences: dict[str, dict[str, Any]] = {}
        self.jobs: dict[str, dict[str, Any]] = {}

    async def save_run(
        self,
        response: PriceCheckResponse,
        idempotency_key: str | None,
        client_org_id: str | None,
        pair_hashes: list[str],
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        decisions = []
        linked_tickets = []
        for i, r in enumerate(response.results):
            decisions.append(
                {
                    "decision_id": r.decision_id,
                    "offer_index": r.offer_index,
                    "match_verdict": r.match,
                    "reason": r.reason,
                    "converted_price_idr": r.converted_price_idr,
                    "diff_idr": r.diff_idr,
                    "diff_pct": r.diff_pct,
                    "flags": list(r.flags),
                    "clarification_question": r.clarification_question,
                    "decision_source": r.trace.final_decision_source,
                    "full_trace_json": r.trace.model_dump(),
                    "created_at": now,
                }
            )
            if r.match == "unsure" and r.clarification_ticket_id and r.clarification_question:
                tk = {
                    "ticket_id": r.clarification_ticket_id,
                    "decision_id": r.decision_id,
                    "trace_id": response.trace_id,
                    "pair_hash": pair_hashes[i],
                    "client_signature": f"{response.client_item.name} ({response.client_item.unit})",
                    "supplier_signature": f"{r.product_name} ({r.pack_description})",
                    "question": r.clarification_question,
                    "status": "OPEN",
                    "resolved_by": None,
                    "human_answer": None,
                    "resolved_at": None,
                    "created_at": now,
                }
                self.tickets[r.clarification_ticket_id] = tk
                linked_tickets.append(tk)

        self.traces_by_trace_id[response.trace_id] = {
            "run": {
                "run_id": response.run_id,
                "trace_id": response.trace_id,
                "architecture_option": "A",
                "idempotency_key": idempotency_key,
                "client_org_id": client_org_id,
                "client_item_json": response.client_item.model_dump(),
                "offer_count": len(response.results),
                "llm_calls": response.metrics.llm_calls,
                "cache_hits": response.metrics.cache_hits,
                "estimated_cost_usd": response.metrics.estimated_cost_usd,
                "total_latency_ms": response.metrics.total_latency_ms,
                "created_at": now,
            },
            "decisions": decisions,
            "clarification_tickets": linked_tickets,
        }

    async def get_trace(self, trace_id: str) -> dict[str, Any] | None:
        return self.traces_by_trace_id.get(trace_id)

    async def list_clarifications(self, status: str = "OPEN", limit: int = 100) -> list[dict[str, Any]]:
        return [t for t in self.tickets.values() if t["status"] == status][:limit]

    async def resolve_clarification(
        self,
        ticket_id: str,
        approved_match: str,
        human_answer: str,
        resolved_by: str,
        resolved_pack_override: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        tk = self.tickets.get(ticket_id)
        if not tk:
            return None
        tk["status"] = "RESOLVED"
        tk["resolved_by"] = resolved_by
        tk["human_answer"] = human_answer
        tk["resolved_at"] = datetime.now(timezone.utc).isoformat()
        self.equivalences[tk["pair_hash"]] = {
            "pair_hash": tk["pair_hash"],
            "approved_match": approved_match,
            "approved_reason": human_answer,
            "resolved_pack_override": resolved_pack_override,
            "approved_by": resolved_by,
        }
        return {
            "ticket_id": ticket_id,
            "pair_hash": tk["pair_hash"],
            "approved_match": approved_match,
            "human_answer": human_answer,
            "resolved_by": resolved_by,
            "resolved_pack_override": resolved_pack_override,
        }

    async def get_canonical_equivalence(self, pair_hash: str) -> dict[str, Any] | None:
        return self.equivalences.get(pair_hash)

    async def create_batch_job(
        self,
        job_id: str,
        trace_id: str,
        total_items: int,
        idempotency_key: str | None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.jobs[job_id] = {
            "job_id": job_id,
            "trace_id": trace_id,
            "architecture_option": "A",
            "status": "QUEUED",
            "total_items": total_items,
            "processed_items": 0,
            "succeeded_items": 0,
            "failed_items": 0,
            "dlq_items": [],
            "results": [],
            "total_cost_usd": 0.0,
            "total_latency_ms": 0.0,
            "created_at": now,
            "updated_at": now,
        }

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
        job = self.jobs.get(job_id)
        if not job:
            return
        job.update(
            {
                "status": status,
                "processed_items": processed_items,
                "succeeded_items": succeeded_items,
                "failed_items": failed_items,
                "dlq_items": dlq_items,
                "results": results,
                "total_cost_usd": total_cost_usd,
                "total_latency_ms": total_latency_ms,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    async def get_batch_job(self, job_id: str) -> dict[str, Any] | None:
        return self.jobs.get(job_id)

    async def health(self) -> dict[str, Any]:
        return {"status": "ok", "backend": "memory"}
