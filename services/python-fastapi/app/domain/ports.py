from __future__ import annotations

from typing import Any, Protocol
from app.domain.models import (
    ClientItemInput,
    PriceCheckResponse,
    SemanticVerdict,
    SupplierOfferInput,
)


class CachePort(Protocol):
    async def get_idempotency(self, key: str) -> dict[str, Any] | None: ...
    async def set_idempotency(self, key: str, payload: dict[str, Any]) -> None: ...
    async def get_pair_verdict(self, pair_hash: str) -> SemanticVerdict | None: ...
    async def set_pair_verdict(self, pair_hash: str, verdict: SemanticVerdict) -> None: ...
    async def acquire_singleflight(self, pair_hash: str) -> str | None: ...
    async def release_singleflight(self, pair_hash: str, token: str) -> None: ...
    async def is_circuit_open(self, provider: str) -> bool: ...
    async def record_provider_failure(self, provider: str) -> None: ...
    async def record_provider_success(self, provider: str) -> None: ...
    async def clear_namespace(self) -> int: ...
    async def health(self) -> dict[str, Any]: ...


class AuditRepoPort(Protocol):
    async def save_run(
        self,
        response: PriceCheckResponse,
        idempotency_key: str | None,
        client_org_id: str | None,
        pair_hashes: list[str],
    ) -> None: ...
    async def get_trace(self, trace_id: str) -> dict[str, Any] | None: ...
    async def list_clarifications(self, status: str = "OPEN", limit: int = 100) -> list[dict[str, Any]]: ...
    async def resolve_clarification(
        self,
        ticket_id: str,
        approved_match: str,
        human_answer: str,
        resolved_by: str,
        resolved_pack_override: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None: ...
    async def get_canonical_equivalence(self, pair_hash: str) -> dict[str, Any] | None: ...
    async def create_batch_job(
        self,
        job_id: str,
        trace_id: str,
        total_items: int,
        idempotency_key: str | None,
    ) -> None: ...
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
    ) -> None: ...
    async def get_batch_job(self, job_id: str) -> dict[str, Any] | None: ...
    async def health(self) -> dict[str, Any]: ...


class SemanticJudgePort(Protocol):
    async def judge_batch(
        self,
        client_item: ClientItemInput,
        unresolved_offers: list[tuple[int, SupplierOfferInput]],
        *,
        simulate_outage: bool = False,
    ) -> tuple[dict[int, SemanticVerdict], dict[str, Any]]: ...
