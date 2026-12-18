from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any
from pydantic import ValidationError

from app.application.service import LikeForLikeService
from app.domain.models import PriceCheckRequest
from app.domain.ports import AuditRepoPort


class DurableBatchWorker:
    """
    Durable Bulk Job Processor backed by Redis Streams (with explicit XACK + 3x retry + DLQ)
    or in-memory asyncio.Queue during fast zero-Docker pytest runs.
    Never drops valid items if 1 malformed item appears in a bulk batch -> sets job status = PARTIAL!
    """

    def __init__(
        self,
        service: LikeForLikeService,
        cache_or_stream: Any,
        audit: AuditRepoPort,
        consumer_name: str | None = None,
    ) -> None:
        self.service = service
        self.store = cache_or_stream
        self.audit = audit
        self.consumer_name = consumer_name or f"worker_a_{uuid.uuid4().hex[:6]}"
        self._task: asyncio.Task[None] | None = None
        self._stopped = False

    def start(self) -> None:
        self._stopped = False
        self._task = asyncio.create_task(self._loop(), name=f"batch-worker-{self.consumer_name}")

    async def stop(self) -> None:
        self._stopped = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        is_redis = hasattr(self.store, "read_job_batch")
        while not self._stopped:
            try:
                if is_redis:
                    entries = await self.store.read_job_batch(self.consumer_name, block_ms=500, count=2)
                    for msg_id, payload in entries:
                        await self._process_job(payload)
                        await self.store.ack_job(msg_id)
                else:
                    try:
                        payload = await asyncio.wait_for(self.store.queue.get(), timeout=0.2)
                    except asyncio.TimeoutError:
                        continue
                    await self._process_job(payload)
            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(0.5)

    async def _process_job(self, payload: dict[str, Any]) -> None:
        job_id = payload["job_id"]
        trace_id = payload["trace_id"]
        raw_items: list[dict[str, Any]] = payload.get("items", [])
        client_org_id = payload.get("client_org_id")
        simulate_outage = bool(payload.get("simulate_llm_outage", False))

        t0 = time.perf_counter()
        await self.audit.update_batch_job(
            job_id,
            status="RUNNING",
            processed_items=0,
            succeeded_items=0,
            failed_items=0,
            dlq_items=[],
            results=[],
            total_cost_usd=0.0,
            total_latency_ms=0.0,
        )

        results: list[dict[str, Any]] = []
        dlq_items: list[dict[str, Any]] = []
        total_cost = 0.0

        for idx, raw_item in enumerate(raw_items):
            item_id = raw_item.get("item_id") or f"JOBITEM-{idx + 1:03d}"
            last_error: str | None = None
            succeeded = False

            for attempt in range(3):
                try:
                    parsed = PriceCheckRequest.model_validate(
                        {
                            "client_item": raw_item.get("client_item"),
                            "offers": raw_item.get("offers"),
                            "client_org_id": client_org_id,
                            "simulate_llm_outage": simulate_outage,
                        }
                    )
                    res = await self.service.check_single(parsed, trace_id=f"{trace_id}_{idx:03d}")
                    results.append({"item_id": item_id, "response": res.model_dump()})
                    total_cost += res.metrics.estimated_cost_usd
                    succeeded = True
                    break
                except ValidationError as ve:
                    # Schema error won't succeed on retry -> move straight to DLQ
                    last_error = f"ValidationError: {ve.errors()[0].get('msg', str(ve))}"
                    break
                except Exception as exc:
                    last_error = str(exc)
                    await asyncio.sleep(0.05 * (2**attempt))

            if not succeeded:
                dlq_entry = {
                    "job_id": job_id,
                    "item_index": idx,
                    "item_id": item_id,
                    "error": last_error or "unknown_error",
                    "raw_item": raw_item,
                }
                dlq_items.append(dlq_entry)
                if hasattr(self.store, "push_dlq"):
                    await self.store.push_dlq(dlq_entry)

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if not dlq_items:
            final_status = "COMPLETED"
        elif results:
            final_status = "PARTIAL"
        else:
            final_status = "FAILED"

        await self.audit.update_batch_job(
            job_id,
            status=final_status,
            processed_items=len(raw_items),
            succeeded_items=len(results),
            failed_items=len(dlq_items),
            dlq_items=dlq_items,
            results=results,
            total_cost_usd=round(total_cost, 6),
            total_latency_ms=elapsed_ms,
        )
