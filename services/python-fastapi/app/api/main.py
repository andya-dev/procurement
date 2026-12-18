from __future__ import annotations

import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import psutil
from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse

from app.application.batch_worker import DurableBatchWorker
from app.application.service import LikeForLikeService
from app.config import Settings, load_settings
from app.domain.models import (
    BatchCheckRequest,
    BatchCheckResponse,
    BatchJobStatusResponse,
    DurableBatchJobRequest,
    PriceCheckRequest,
    PriceCheckResponse,
    ResolveClarificationRequest,
)
from app.infra.memory_adapters import InMemoryAuditRepo, InMemoryCacheStore
from app.infra.postgres_audit import PostgresAuditRepo
from app.infra.qdrant_cache import CloudQdrantL2Cache
from app.infra.redis_store import RedisStore
from app.llm.batched_judge import BatchedSemanticJudge


def create_app(
    settings: Settings | None = None,
    *,
    cache_override: Any = None,
    audit_override: Any = None,
    judge_override: Any = None,
) -> FastAPI:
    cfg = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        use_memory = cfg.storage_backend == "memory" or (cache_override is not None and audit_override is not None)

        if cache_override is not None:
            cache = cache_override
        elif use_memory:
            cache = InMemoryCacheStore(cb_threshold=cfg.cb_failure_threshold)
        else:
            cache = RedisStore(cfg)
            await cache.ensure_stream_group()

        if audit_override is not None:
            audit = audit_override
        elif use_memory:
            audit = InMemoryAuditRepo()
        else:
            audit = PostgresAuditRepo(cfg)
            await audit.connect()

        qdrant = None
        if not use_memory:
            qdrant = CloudQdrantL2Cache(cfg)
            await qdrant.ensure_collection()

        judge = judge_override or BatchedSemanticJudge(cfg, cache)
        service = LikeForLikeService(cfg, cache, audit, judge, qdrant=qdrant)
        worker = DurableBatchWorker(service, cache, audit)
        worker.start()

        app.state.settings = cfg
        app.state.cache = cache
        app.state.audit = audit
        app.state.qdrant = qdrant
        app.state.judge = judge
        app.state.service = service
        app.state.worker = worker

        try:
            yield
        finally:
            await worker.stop()
            if qdrant is not None:
                await qdrant.aclose()
            if hasattr(judge, "aclose"):
                await judge.aclose()
            if hasattr(cache, "aclose"):
                await cache.aclose()
            if hasattr(audit, "aclose"):
                await audit.aclose()

    app = FastAPI(
        title="BUYAMIA Like-for-Like Price Check — Option A (Python FastAPI)",
        version="1.0.0",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def trace_middleware(request: Request, call_next):
        tid = request.headers.get("X-Trace-Id") or f"trc_a_{uuid.uuid4().hex[:12]}"
        request.state.trace_id = tid
        response: Response = await call_next(request)
        response.headers["X-Trace-Id"] = tid
        response.headers["X-Architecture-Option"] = cfg.architecture_option
        return response

    @app.get("/v1/health")
    async def health(request: Request) -> dict[str, Any]:
        proc = psutil.Process(os.getpid())
        rss_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
        pg_h = await request.app.state.audit.health()
        rd_h = await request.app.state.cache.health()
        qd_h = (
            await request.app.state.qdrant.health()
            if request.app.state.qdrant is not None
            else {"status": "disabled", "backend": "qdrant"}
        )
        overall = "ok" if pg_h.get("status") == "ok" and rd_h.get("status") == "ok" else "degraded"
        return {
            "status": overall,
            "architecture_option": cfg.architecture_option,
            "service": cfg.service_name,
            "rule_version": cfg.rule_version,
            "prompt_version": cfg.prompt_version,
            "primary_llm": f"gemini/{cfg.gemini_model}",
            "failover_llm": f"ollama/{cfg.ollama_chat_model}",
            "rss_memory_mb": rss_mb,
            "dependencies": {
                "postgres": pg_h,
                "redis": rd_h,
                "qdrant": qd_h,
            },
        }

    @app.get("/metrics", response_class=PlainTextResponse)
    async def metrics(request: Request) -> str:
        t = request.app.state.service.telemetry
        rss_bytes = psutil.Process(os.getpid()).memory_info().rss
        lines = [
            f'lfl_requests_total{{option="A"}} {t.requests_total}',
            f'lfl_offers_total{{option="A"}} {t.offers_total}',
            f'lfl_llm_calls_total{{option="A"}} {t.llm_calls_total}',
            f'lfl_cache_hits_total{{option="A"}} {t.cache_hits_total}',
            f'lfl_unsure_total{{option="A"}} {t.unsure_total}',
            f'lfl_llm_cost_usd_total{{option="A"}} {t.cost_usd_total:.6f}',
            f'lfl_latency_ms_sum{{option="A"}} {t.latency_ms_sum:.2f}',
            f'lfl_process_rss_bytes{{option="A"}} {rss_bytes}',
        ]
        return "\n".join(lines) + "\n"

    @app.post("/v1/check", response_model=PriceCheckResponse)
    async def check_single(
        req: PriceCheckRequest,
        request: Request,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
        x_arch_profile: str | None = Header(default=None, alias="X-Arch-Profile"),
    ) -> PriceCheckResponse:
        return await request.app.state.service.check_single(
            req,
            trace_id=request.state.trace_id,
            idempotency_key=idempotency_key,
            arch_profile_override=x_arch_profile,
        )

    @app.post("/v1/check/batch", response_model=BatchCheckResponse)
    async def check_batch(
        req: BatchCheckRequest,
        request: Request,
    ) -> BatchCheckResponse:
        return await request.app.state.service.check_batch_sync(
            req,
            trace_id=request.state.trace_id,
        )

    @app.post("/v1/jobs/batch")
    async def submit_durable_batch_job(
        req: DurableBatchJobRequest,
        request: Request,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> dict[str, Any]:
        cache = request.app.state.cache
        audit = request.app.state.audit

        if idempotency_key:
            cached = await cache.get_idempotency(f"job:{idempotency_key}")
            if cached:
                return {**cached, "idempotency_replayed": True}

        job_id = f"job_a_{uuid.uuid4().hex[:12]}"
        tid = request.state.trace_id
        await audit.create_batch_job(job_id, tid, len(req.items), idempotency_key)
        stream_msg_id = await cache.enqueue_batch_job(
            {
                "job_id": job_id,
                "trace_id": tid,
                "items": req.items,
                "client_org_id": req.client_org_id,
                "simulate_llm_outage": req.simulate_llm_outage,
            }
        )
        ack = {
            "job_id": job_id,
            "trace_id": tid,
            "architecture_option": cfg.architecture_option,
            "status": "QUEUED",
            "total_items": len(req.items),
            "stream_message_id": stream_msg_id,
        }
        if idempotency_key:
            await cache.set_idempotency(f"job:{idempotency_key}", ack)
        return ack

    @app.get("/v1/jobs/{job_id}", response_model=BatchJobStatusResponse)
    async def get_batch_job(job_id: str, request: Request) -> BatchJobStatusResponse:
        job = await request.app.state.audit.get_batch_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
        return BatchJobStatusResponse.model_validate(job)

    @app.get("/v1/traces/{trace_id}")
    async def get_trace(trace_id: str, request: Request) -> dict[str, Any]:
        trace = await request.app.state.audit.get_trace(trace_id)
        if not trace:
            raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' not found")
        return trace

    @app.get("/v1/clarifications")
    async def list_clarifications(
        request: Request,
        status: str = "OPEN",
        limit: int = 100,
    ) -> dict[str, Any]:
        tickets = await request.app.state.audit.list_clarifications(status=status, limit=limit)
        return {"architecture_option": cfg.architecture_option, "count": len(tickets), "tickets": tickets}

    @app.post("/v1/clarifications/{ticket_id}/resolve")
    async def resolve_clarification(
        ticket_id: str,
        req: ResolveClarificationRequest,
        request: Request,
    ) -> dict[str, Any]:
        resolved = await request.app.state.audit.resolve_clarification(
            ticket_id=ticket_id,
            approved_match=req.approved_match,
            human_answer=req.human_answer,
            resolved_by=req.resolved_by,
            resolved_pack_override=req.resolved_pack_override,
        )
        if not resolved:
            raise HTTPException(status_code=404, detail=f"Clarification ticket '{ticket_id}' not found")
        return {"status": "resolved", "architecture_option": cfg.architecture_option, **resolved}

    @app.get("/check", include_in_schema=False)
    @app.get("/tester", include_in_schema=False)
    async def serve_check_tester_ui() -> Response:
        """Standalone lightweight API tester UI for POST /v1/check (no Postman needed)."""
        here = Path(__file__).resolve()
        candidates = [Path("/app/check_ui.html")]
        if len(here.parents) > 3:
            candidates.insert(0, here.parents[3] / "router" / "check_ui.html")
        for candidate in candidates:
            if candidate.exists():
                return FileResponse(str(candidate), media_type="text/html")
        raise HTTPException(status_code=404, detail="Check tester UI not found")

    @app.post("/v1/cache/clear")
    async def clear_cache(request: Request) -> dict[str, Any]:
        deleted = await request.app.state.cache.clear_namespace()
        q_cleared = False
        if request.app.state.qdrant is not None:
            await request.app.state.qdrant.clear()
            q_cleared = True
        return {"status": "cleared", "architecture_option": cfg.architecture_option, "deleted_keys": deleted, "qdrant_cleared": q_cleared}

    return app


app = create_app()
