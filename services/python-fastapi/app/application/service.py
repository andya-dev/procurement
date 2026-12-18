from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

from app.config import Settings
from app.domain.models import (
    BatchCheckRequest,
    BatchCheckResponse,
    DecisionTrace,
    OfferCheckResult,
    PriceCheckRequest,
    PriceCheckResponse,
    RunMetrics,
    SemanticVerdict,
    SupplierOfferInput,
    UnitAST,
)
from app.domain.ports import AuditRepoPort, CachePort, SemanticJudgePort
from app.rules.fast_path import compute_pair_hash, evaluate_fast_path, normalize_product_text
from app.rules.policy import synthesize_policy_decision
from app.rules.price_math import compute_price_conversion
from app.rules.ranking import apply_ranking_and_conclusion
from app.rules.unit_parser import parse_client_unit, parse_supplier_unit


class RuntimeTelemetry:
    """In-process Prometheus counters for /metrics."""

    def __init__(self) -> None:
        self.requests_total: int = 0
        self.offers_total: int = 0
        self.llm_calls_total: int = 0
        self.cache_hits_total: int = 0
        self.unsure_total: int = 0
        self.cost_usd_total: float = 0.0
        self.latency_ms_sum: float = 0.0

    def record(self, resp: PriceCheckResponse) -> None:
        self.requests_total += 1
        self.offers_total += len(resp.results)
        self.llm_calls_total += resp.metrics.llm_calls
        self.cache_hits_total += resp.metrics.cache_hits
        self.unsure_total += sum(1 for r in resp.results if r.match == "unsure")
        self.cost_usd_total += resp.metrics.estimated_cost_usd
        self.latency_ms_sum += resp.metrics.total_latency_ms


class LikeForLikeService:
    """
    Core Orchestrator for Option A (Python FastAPI + PG 16 + Redis 7 + Batched Gemini):
      Stage 0-1: Parse Indonesian Unit & Compound Pack AST
      Stage 2:   Exact Decimal Conversion + Anomaly Guard
      Stage 3:   Tiered Semantic Funnel (Human Equivalences -> 0-Token Fast Path -> Redis L1 + Singleflight -> Batched LLM)
      Stage 4:   Zero-Silent-Guess Policy Synthesizer + Immutable PostgreSQL ACID Audit
    """

    def __init__(
        self,
        settings: Settings,
        cache: CachePort,
        audit: AuditRepoPort,
        judge: SemanticJudgePort,
        qdrant: Any = None,
    ) -> None:
        self.settings = settings
        self.cache = cache
        self.audit = audit
        self.judge = judge
        self.qdrant = qdrant
        self.telemetry = RuntimeTelemetry()
        # In-process singleflight coalescer (1:1 parity with Go x/sync/singleflight & Rust tokio::sync::watch!)
        self._inflight: dict[str, asyncio.Future[tuple[dict[int, SemanticVerdict], dict[str, Any]]]] = {}

    @staticmethod
    def _profile_flags(profile: str) -> tuple[bool, bool, bool, bool]:
        """Returns (use_fast_path, use_redis_l1, use_qdrant_l2, use_cloud_cascade)."""
        p = (profile or "P1_HYBRID_L1").upper()
        if p == "P0_NAIVE_CLOUD":
            return (False, False, False, False)
        if p == "P2_HYBRID_L1_L2":
            return (True, True, True, False)
        if p == "P3_CLOUD_CASCADE":
            return (True, True, True, True)
        return (True, True, False, False)

    async def check_single(
        self,
        req: PriceCheckRequest,
        *,
        trace_id: str | None = None,
        idempotency_key: str | None = None,
        arch_profile_override: str | None = None,
    ) -> PriceCheckResponse:
        t0 = time.perf_counter()
        tid = trace_id or f"trc_a_{uuid.uuid4().hex[:12]}"
        profile = (arch_profile_override or req.arch_profile or "P1_HYBRID_L1").upper()
        use_fast_path, use_redis_l1, use_qdrant_l2, use_cloud_cascade = self._profile_flags(profile)

        # 0. Idempotency-Key Replay Check (0 extra LLM spend, exact replay!)
        if idempotency_key:
            cached_resp = await self.cache.get_idempotency(idempotency_key)
            if cached_resp:
                replayed = PriceCheckResponse.model_validate(cached_resp)
                replayed.metrics.idempotency_replayed = True
                replayed.metrics.llm_calls = 0
                replayed.metrics.prompt_tokens = 0
                replayed.metrics.completion_tokens = 0
                replayed.metrics.estimated_cost_usd = 0.0
                replayed.metrics.total_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                return replayed

        run_id = f"run_a_{uuid.uuid4().hex[:12]}"
        client_ast = parse_client_unit(req.client_item.name, req.client_item.unit)

        supplier_asts: list[UnitAST] = []
        pair_hashes: list[str] = []
        verdicts: dict[int, SemanticVerdict] = {}
        unresolved: list[tuple[int, SupplierOfferInput, str, str, list[float] | None]] = []
        acquired_locks: dict[str, str] = {}
        cache_hits = 0
        qdrant_l2_hits = 0
        embed_cost_total = 0.0

        # Stage 1 & 3A/3B/3C/3D
        for idx, offer in enumerate(req.offers):
            s_ast = parse_supplier_unit(offer.product_name, offer.pack_description)
            ph = compute_pair_hash(req.client_item, offer, client_ast, s_ast)

            # 3A: Human-Approved Equivalence Flywheel (PostgreSQL) — always respected if present!
            equiv = await self.audit.get_canonical_equivalence(ph)
            if equiv:
                override = equiv.get("resolved_pack_override")
                if isinstance(override, dict) and override.get("dimension") and override.get("base_qty"):
                    s_ast = UnitAST(
                        raw=f"{offer.pack_description} [human_override]",
                        dimension=override["dimension"],
                        base_qty=str(override["base_qty"]),
                        base_unit=override.get("base_unit"),
                        extracted_from="pack_description",
                        notes=["applied_human_pack_override"],
                    )
                verdicts[idx] = SemanticVerdict(
                    match=equiv["approved_match"],
                    reason=f"Verified human equivalence ({equiv['approved_by']}): {equiv['approved_reason']}",
                    source="human_canonical_equivalence",
                    cache_hit=True,
                    confidence=1.0,
                )
                cache_hits += 1
                supplier_asts.append(s_ast)
                pair_hashes.append(ph)
                continue

            supplier_asts.append(s_ast)
            pair_hashes.append(ph)

            # 3B: 0-Token Deterministic Fast Path (enabled in P1, P2, P3; disabled in P0_NAIVE_CLOUD!)
            if use_fast_path:
                fp_verdict = evaluate_fast_path(req.client_item, offer, client_ast, s_ast)
                if fp_verdict is not None:
                    verdicts[idx] = fp_verdict
                    continue

            # 3C: Redis L1 Pair Cache (enabled in P1, P2, P3; disabled in P0!)
            if use_redis_l1:
                cached_v = await self.cache.get_pair_verdict(ph)
                if cached_v is not None:
                    verdicts[idx] = cached_v
                    cache_hits += 1
                    continue

            # 3D: Qdrant L2 Cloud Semantic Vector Cache (enabled in P2, P3!)
            pair_text = f"client: {normalize_product_text(req.client_item.name)} || supplier: {normalize_product_text(offer.product_name)}"
            vec: list[float] | None = None
            if use_qdrant_l2 and self.qdrant is not None:
                qv, vec, e_cost = await self.qdrant.lookup(pair_text, tenant_id=req.client_org_id)
                embed_cost_total += e_cost
                if qv is not None:
                    verdicts[idx] = qv
                    cache_hits += 1
                    qdrant_l2_hits += 1
                    if use_redis_l1:
                        await self.cache.set_pair_verdict(ph, qv)
                    continue

            unresolved.append((idx, offer, ph, pair_text, vec))

        # Stage 3E: Distributed Singleflight + Cloud Gemini (Tier-1 -> optional Tier-2 Cascade)
        llm_calls = 0
        cascade_escalations = 0
        prompt_tokens = 0
        completion_tokens = 0
        cost_usd = embed_cost_total

        if unresolved:
            if not use_redis_l1:
                try:
                    llm_verdicts, llm_meta = await self.judge.judge_batch(
                        req.client_item,
                        [(i, o) for i, o, _, _, _ in unresolved],
                        simulate_outage=req.simulate_llm_outage,
                        enable_cloud_cascade=use_cloud_cascade,
                    )
                except TypeError:
                    llm_verdicts, llm_meta = await self.judge.judge_batch(
                        req.client_item,
                        [(i, o) for i, o, _, _, _ in unresolved],
                        simulate_outage=req.simulate_llm_outage,
                    )
                llm_calls += int(llm_meta.get("llm_calls", 0))
                cascade_escalations += int(llm_meta.get("cascade_escalations", 0))
                prompt_tokens += int(llm_meta.get("prompt_tokens", 0))
                completion_tokens += int(llm_meta.get("completion_tokens", 0))
                cost_usd += float(llm_meta.get("cost_usd", 0.0))
                for i, _o, _ph, _pt, _vec in unresolved:
                    verdicts[i] = llm_verdicts[i]
            else:
                # In-process Singleflight (asyncio.Future) + Distributed Redis Lock (1:1 parity with Go & Rust!)
                sf_key = f"{profile}:{'+'.join(ph for _, _, ph, _, _ in unresolved)}"
                existing_fut = self._inflight.get(sf_key)
                if existing_fut is not None:
                    shared_verdicts, _ = await existing_fut
                    for i, _o, _ph, _pt, _vec in unresolved:
                        v = shared_verdicts[i].model_copy(deep=True)
                        v.cache_hit = True
                        v.source = "singleflight_coalesced_cache"
                        v.prompt_tokens = 0
                        v.completion_tokens = 0
                        v.cost_usd = 0.0
                        verdicts[i] = v
                        cache_hits += 1
                else:
                    loop = asyncio.get_running_loop()
                    fut: asyncio.Future[tuple[dict[int, SemanticVerdict], dict[str, Any]]] = loop.create_future()
                    self._inflight[sf_key] = fut
                    try:
                        for _, _, ph, _, _ in unresolved:
                            if ph not in acquired_locks:
                                tok = await self.cache.acquire_singleflight(ph)
                                if tok is not None:
                                    acquired_locks[ph] = tok
                        try:
                            llm_verdicts, llm_meta = await self.judge.judge_batch(
                                req.client_item,
                                [(i, o) for i, o, _, _, _ in unresolved],
                                simulate_outage=req.simulate_llm_outage,
                                enable_cloud_cascade=use_cloud_cascade,
                            )
                        except TypeError:
                            llm_verdicts, llm_meta = await self.judge.judge_batch(
                                req.client_item,
                                [(i, o) for i, o, _, _, _ in unresolved],
                                simulate_outage=req.simulate_llm_outage,
                            )
                        llm_calls += int(llm_meta.get("llm_calls", 0))
                        cascade_escalations += int(llm_meta.get("cascade_escalations", 0))
                        prompt_tokens += int(llm_meta.get("prompt_tokens", 0))
                        completion_tokens += int(llm_meta.get("completion_tokens", 0))
                        cost_usd += float(llm_meta.get("cost_usd", 0.0))

                        for i, _o, ph, pt, vec in unresolved:
                            v = llm_verdicts[i]
                            verdicts[i] = v
                            if v.source in ("llm_live", "cloud_cascade_tier2"):
                                await self.cache.set_pair_verdict(ph, v)
                                if use_qdrant_l2 and self.qdrant is not None:
                                    asyncio.create_task(
                                        self.qdrant.store(ph, pt, vec, v, tenant_id=req.client_org_id)
                                    )

                        if not fut.done():
                            fut.set_result((llm_verdicts, llm_meta))
                    except Exception as exc:
                        if not fut.done():
                            fut.set_exception(exc)
                        raise
                    finally:
                        self._inflight.pop(sf_key, None)
                        for ph, tok in acquired_locks.items():
                            await self.cache.release_singleflight(ph, tok)

        # Stage 2 & Stage 4: Exact Decimal Math + Zero-Silent-Guess Policy Synthesizer
        results: list[OfferCheckResult] = []
        for idx, offer in enumerate(req.offers):
            s_ast = supplier_asts[idx]
            conversion = compute_price_conversion(req.client_item, offer, client_ast, s_ast)
            sem = verdicts[idx]
            (
                final_match,
                final_reason,
                conv_price,
                diff_idr,
                diff_pct,
                flags,
                question,
                overrides,
            ) = synthesize_policy_decision(
                req.client_item, offer, client_ast, s_ast, conversion, sem
            )

            decision_id = f"dec_a_{uuid.uuid4().hex[:12]}"
            ticket_id = f"tkt_a_{uuid.uuid4().hex[:12]}" if final_match == "unsure" else None

            final_source = (
                f"{sem.source}+policy_override"
                if overrides
                else (
                    "hybrid_rules_llm"
                    if sem.source == "llm_live"
                    else sem.source
                )
            )
            trace = DecisionTrace(
                trace_id=tid,
                offer_index=idx,
                architecture_option=self.settings.architecture_option,
                rule_version=self.settings.rule_version,
                prompt_version=self.settings.prompt_version,
                client_unit_ast=client_ast,
                supplier_unit_ast=s_ast,
                conversion_status=conversion.status,
                conversion_formula=conversion.conversion_formula,
                anomaly_checks=conversion.anomaly_checks,
                semantic_provenance={
                    "source": sem.source,
                    "provider": sem.provider,
                    "model": sem.model,
                    "cache_hit": sem.cache_hit,
                    "confidence": sem.confidence,
                    "prompt_tokens": sem.prompt_tokens,
                    "completion_tokens": sem.completion_tokens,
                    "cost_usd": sem.cost_usd,
                    "latency_ms": sem.latency_ms,
                },
                policy_overrides=overrides,
                final_decision_source=final_source,
            )

            results.append(
                OfferCheckResult(
                    offer_index=idx,
                    supplier_name=offer.supplier_name,
                    product_name=offer.product_name,
                    pack_description=offer.pack_description,
                    supplier_price_idr=offer.price,
                    match=final_match,
                    reason=final_reason,
                    converted_price_idr=conv_price,
                    diff_idr=diff_idr,
                    diff_pct=diff_pct,
                    flags=flags,
                    clarification_question=question,
                    decision_id=decision_id,
                    clarification_ticket_id=ticket_id,
                    trace=trace,
                )
            )

        conclusion = apply_ranking_and_conclusion(req.client_item, req.offers, results)
        total_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        response = PriceCheckResponse(
            run_id=run_id,
            trace_id=tid,
            architecture_option=self.settings.architecture_option,
            client_item=req.client_item,
            results=results,
            conclusion=conclusion,
            metrics=RunMetrics(
                arch_profile=profile,
                llm_calls=llm_calls,
                cache_hits=cache_hits,
                qdrant_l2_hits=qdrant_l2_hits,
                cascade_escalations=cascade_escalations,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                estimated_cost_usd=round(cost_usd, 6),
                total_latency_ms=total_latency_ms,
                idempotency_replayed=False,
            ),
        )

        # Persist ACID Audit Trail in PostgreSQL 16 + Idempotency Cache in Redis 7
        await self.audit.save_run(response, idempotency_key, req.client_org_id, pair_hashes)
        if idempotency_key:
            await self.cache.set_idempotency(idempotency_key, response.model_dump())

        self.telemetry.record(response)
        return response

    async def check_batch_sync(
        self,
        req: BatchCheckRequest,
        *,
        trace_id: str | None = None,
    ) -> BatchCheckResponse:
        t0 = time.perf_counter()
        tid = trace_id or f"trc_ab_{uuid.uuid4().hex[:12]}"
        sem = asyncio.Semaphore(req.concurrency)

        async def _run_one(idx: int, item: Any) -> dict[str, Any]:
            async with sem:
                sub_req = PriceCheckRequest(
                    client_item=item.client_item,
                    offers=item.offers,
                    client_org_id=req.client_org_id,
                    simulate_llm_outage=req.simulate_llm_outage,
                )
                res = await self.check_single(sub_req, trace_id=f"{tid}_{idx:03d}")
                return {
                    "item_id": item.item_id or f"ITEM-{idx + 1:03d}",
                    "response": res.model_dump(),
                }

        items_out = await asyncio.gather(*[_run_one(i, it) for i, it in enumerate(req.items)])
        wall_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        total_offers = sum(len(x["response"]["results"]) for x in items_out)
        total_llm = sum(x["response"]["metrics"]["llm_calls"] for x in items_out)
        total_cache = sum(x["response"]["metrics"]["cache_hits"] for x in items_out)
        total_p_tok = sum(x["response"]["metrics"]["prompt_tokens"] for x in items_out)
        total_c_tok = sum(x["response"]["metrics"]["completion_tokens"] for x in items_out)
        total_cost = round(sum(x["response"]["metrics"]["estimated_cost_usd"] for x in items_out), 6)

        return BatchCheckResponse(
            trace_id=tid,
            architecture_option=self.settings.architecture_option,
            total_items=len(items_out),
            total_offers=total_offers,
            items=items_out,
            summary={
                "wall_clock_ms": wall_ms,
                "total_llm_calls": total_llm,
                "total_cache_hits": total_cache,
                "prompt_tokens": total_p_tok,
                "completion_tokens": total_c_tok,
                "estimated_cost_usd": total_cost,
                "estimated_cost_idr": round(total_cost * 16000.0, 2),
            },
        )
