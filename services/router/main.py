"""
BUYAMIA Like-for-Like Price Check — Unified Traffic Router, Marketplace Hub & Anti-Self-Dealing Gateway (:8010)

Routes identical traffic across all 3 production architectures:
  - Option A (:8001) — Python 3.13 FastAPI + PG 16 + Redis 7 + Batched Gemini
  - Option B (:8002) — Rust 1.100 Actix-web 4 + rust_decimal + sqlx PG 16 + Redis 7 + HTTP/2 Gemini
  - Option C (:8003) — Go 1.27 Fiber v3 + shopspring/decimal + Qdrant L2 + PG 16 + Redis 7

Supported Capabilities:
  1. Direct Explicit Routing: /route/{a|b|c}/{path} OR header `X-Target-Option: a|b|c`
  2. Weighted Canary Split:   POST /v1/check -> weighted A/B/C split
  3. Broadcast Shadow Compare: POST /compare/check -> parallel fan-out to A, B, C + live diff report
  4. Hard Anti-Self-Dealing Pipeline Guard: strips any offer where supplier_company_id == buyer_company_id
     BEFORE it can ever reach Python/Rust/Go or Cloud Gemini!
  5. Shared Multi-Tenant Marketplace Store (/api/marketplace/*) + Image Upload (/uploads/*)
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import random
import re
import socket
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

import httpx
import redis.asyncio as aioredis
from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from marketplace import (
    UPLOAD_DIR,
    MarketplaceStore,
    _catalog_matches_rfq,
    filter_self_dealing_payload,
)

_HERE = Path(__file__).resolve()
WEB_DIST = (_HERE.parents[2] / "web" / "dist") if len(_HERE.parents) > 2 else Path("/app/web/dist")
if not WEB_DIST.exists():
    WEB_DIST = Path("/app/web/dist")

BACKENDS: dict[str, str] = {
    "a": os.getenv("OPTION_A_URL", "http://127.0.0.1:8001"),
    "b": os.getenv("OPTION_B_URL", "http://127.0.0.1:8002"),
    "c": os.getenv("OPTION_C_URL", "http://127.0.0.1:8003"),
}


class CanaryWeights(BaseModel):
    a: int = int(os.getenv("CANARY_WEIGHT_A", "34"))
    b: int = int(os.getenv("CANARY_WEIGHT_B", "33"))
    c: int = int(os.getenv("CANARY_WEIGHT_C", "33"))


class CreateRFQRequest(BaseModel):
    buyer_company_id: str
    created_by_user_id: str | None = None
    property_unit: str | None = None
    delivery_location: str | None = None
    due_label: str | None = None
    closes_at: str | None = None
    closes_in_days: int | None = 3
    category: str | None = None
    image_url: str | None = None
    name: str
    unit: str
    quantity: int = 1
    current_price: float | None = None


class CreateQuoteRequest(BaseModel):
    catalog_id: str | None = None
    supplier_company_id: str | None = None
    supplier_name: str
    submitted_by_user_id: str | None = None
    source: Literal["portal", "whatsapp"] = "portal"
    product_name: str
    pack_description: str
    price: float
    tax_mode: Literal["include", "exclude"] = "include"
    shipping_fee_idr: float = 0.0
    moq_packs: int = 1
    lead_time_days: int = 1
    valid_until: str | None = None
    valid_days: int | None = 7
    image_url: str | None = None


class UpdateRolesRequest(BaseModel):
    roles: list[Literal["offeree", "supplier"]]


class AwardRFQRequest(BaseModel):
    supplier_name: str
    quote_id: str | None = None
    supplier_company_id: str | None = None
    selection_reason: str | None = None


class UpdateQuoteRequest(BaseModel):
    pack_description: str | None = None
    product_name: str | None = None
    price: float | None = None
    tax_mode: Literal["include", "exclude"] | None = None
    shipping_fee_idr: float | None = None
    moq_packs: int | None = None
    lead_time_days: int | None = None
    valid_until: str | None = None


class ReviseQuoteRequest(BaseModel):
    supplier_company_id: str
    product_name: str | None = None
    pack_description: str | None = None
    price: float | None = None
    tax_mode: Literal["include", "exclude"] | None = None
    shipping_fee_idr: float | None = None
    moq_packs: int | None = None
    lead_time_days: int | None = None
    valid_until: str | None = None
    valid_days: int | None = None
    revision_note: str | None = None
    image_url: str | None = None


class WithdrawQuoteRequest(BaseModel):
    supplier_company_id: str


class CreateCatalogItemRequest(BaseModel):
    supplier_company_id: str
    created_by_user_id: str | None = None
    sku: str | None = None
    product_name: str
    category: str | None = None
    pack_description: str
    price: float
    tax_mode: Literal["include", "exclude"] = "include"
    shipping_fee_idr: float = 0.0
    moq: int = 1
    lead_time_days: int = 1
    stock_status: Literal["IN_STOCK", "LOW_STOCK", "PREORDER"] = "IN_STOCK"
    image_url: str | None = None


class ImageUploadRequest(BaseModel):
    filename: str
    data_url: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.client = httpx.AsyncClient(
        timeout=httpx.Timeout(180.0, connect=5.0),
        limits=httpx.Limits(max_connections=120, max_keepalive_connections=60),
    )
    app.state.weights = CanaryWeights()
    app.state.marketplace = MarketplaceStore()
    app.state.sse_subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}
    app.state.redis = None
    app.state.sse_transport = "in_memory"
    try:
        r_client = aioredis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
        await r_client.ping()
        app.state.redis = r_client
        app.state.sse_transport = "redis_pubsub"
    except Exception:
        app.state.redis = None
        app.state.sse_transport = "in_memory"
    try:
        yield
    finally:
        if app.state.redis is not None:
            try:
                await app.state.redis.aclose()
            except Exception:
                pass
        await app.state.client.aclose()


app = FastAPI(
    title="BUYAMIA Traffic Router & Marketplace Gateway (:8010)",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


LFL_QDRANT_COLLECTIONS = (
    "lfl_a_l2_cloud",
    "lfl_b_l2_cloud",
    "lfl_c_l2_cloud",
    "lfl_c_semantic_cache",
)
QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))


def _redis_purge_lfl_keys() -> int:
    """Purge LFL exact-match keys (lfl:*) in Redis L1 safely via RESP without touching other apps."""
    deleted = 0
    try:
        with socket.create_connection((REDIS_HOST, REDIS_PORT), timeout=1.5) as s:
            s.settimeout(1.5)
            # Send inline SCAN 0 MATCH *lfl* COUNT 200
            cursor = "0"
            for _ in range(5):
                cmd = f"*6\r\n$4\r\nSCAN\r\n${len(cursor)}\r\n{cursor}\r\n$5\r\nMATCH\r\n$5\r\n*lfl*\r\n$5\r\nCOUNT\r\n$3\r\n200\r\n"
                s.sendall(cmd.encode("utf-8"))
                raw = s.recv(16384).decode("utf-8", errors="ignore")
                tokens = [ln for ln in raw.splitlines() if ln and not ln.startswith(("*", "$"))]
                if not tokens:
                    break
                cursor = tokens[0]
                keys = [k for k in tokens[1:] if "lfl" in k.lower()]
                if keys:
                    del_cmd = f"*{len(keys) + 1}\r\n$3\r\nDEL\r\n" + "".join(
                        f"${len(k.encode('utf-8'))}\r\n{k}\r\n" for k in keys
                    )
                    s.sendall(del_cmd.encode("utf-8"))
                    s.recv(1024)
                    deleted += len(keys)
                if cursor == "0":
                    break
    except Exception:
        pass
    return deleted


async def _invalidate_stale_caches(client: httpx.AsyncClient) -> dict[str, int]:
    """
    Cross-store Cache Consistency Guard:
    When a human resolves a clarification or mutates a quote pack, purge:
      1. Redis L1 exact-match keys (*lfl*)
      2. Qdrant L2 stale 'unsure' vector points across all 3 engines' collections
    so no engine ever serves a stale 'unsure' verdict after confirmation.
    """
    redis_deleted = _redis_purge_lfl_keys()
    qdrant_collections_cleaned = 0
    for col in LFL_QDRANT_COLLECTIONS:
        try:
            r = await client.post(
                f"{QDRANT_URL}/collections/{col}/points/delete",
                json={"filter": {"must": [{"key": "match", "match": {"value": "unsure"}}]}},
                timeout=2.5,
            )
            if r.status_code == 200:
                qdrant_collections_cleaned += 1
        except Exception:
            pass
    return {"redis_keys_purged": redis_deleted, "qdrant_collections_cleaned": qdrant_collections_cleaned}


async def _emit_notification(
    app_state: Any,
    target_company_id: str,
    notif_type: str,
    title: str,
    message: str,
    link: str = "/",
) -> dict[str, Any]:
    """
    Persist notification in MarketplaceStore and publish live over Redis Pub/Sub
    (multi-instance safe) with graceful fallback to local in-memory queues.
    """
    store: MarketplaceStore = app_state.marketplace
    notif = store.add_notification(target_company_id, notif_type, title, message, link)
    cid = target_company_id.strip().upper()
    published_via_redis = False
    redis_client = getattr(app_state, "redis", None)
    if redis_client is not None:
        try:
            await redis_client.publish(f"buyamia:sse:company:{cid}", json.dumps(notif))
            published_via_redis = True
        except Exception:
            published_via_redis = False

    if not published_via_redis:
        subs: set[asyncio.Queue[dict[str, Any]]] = app_state.sse_subscribers.get(cid, set())
        for q in list(subs):
            try:
                q.put_nowait(notif)
            except Exception:
                pass
    return notif


def _pick_canary(w: CanaryWeights) -> str:
    total = max(w.a + w.b + w.c, 1)
    r = random.randint(1, total)
    if r <= w.a:
        return "a"
    if r <= w.a + w.b:
        return "b"
    return "c"


def _apply_anti_self_dealing(path: str, body: bytes) -> tuple[bytes, list[dict[str, Any]]]:
    """Intercept /v1/check payloads BEFORE they reach any backend or LLM."""
    norm_path = f"/{path.strip('/')}"
    if not body or not norm_path.endswith("/v1/check"):
        return body, []
    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception:
        return body, []
    if not isinstance(payload, dict):
        return body, []

    sanitized, blocked = filter_self_dealing_payload(payload)
    if blocked and len(sanitized.get("offers") or []) == 0:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "self_dealing_blocked",
                "message": "All offers belong to the buyer's own company_id and were blocked before entering the matching pipeline.",
                "blocked_offers": blocked,
            },
        )
    if blocked:
        return json.dumps(sanitized).encode("utf-8"), blocked
    return body, []


async def _proxy(
    client: httpx.AsyncClient,
    opt: str,
    method: str,
    path: str,
    body: bytes,
    headers: dict[str, str],
    query: str,
) -> Response:
    base = BACKENDS.get(opt.lower())
    if not base:
        raise HTTPException(status_code=400, detail=f"Invalid option '{opt}'. Must be a, b, or c.")

    clean_body, blocked = _apply_anti_self_dealing(path, body)

    url = f"{base}/{path.lstrip('/')}"
    if query:
        url = f"{url}?{query}"

    fwd_headers = {}
    for k in ("content-type", "x-trace-id", "idempotency-key", "x-arch-profile"):
        if k in headers:
            fwd_headers[k] = headers[k]

    t0 = time.perf_counter()
    resp = await client.request(
        method=method, url=url, content=clean_body if clean_body else None, headers=fwd_headers
    )
    router_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    out_headers = {
        "X-Routed-Option": opt.upper(),
        "X-Router-Wall-Ms": str(router_ms),
        "X-Self-Dealing-Blocked": str(len(blocked)),
    }
    if "x-trace-id" in resp.headers:
        out_headers["X-Trace-Id"] = resp.headers["x-trace-id"]
    if "x-architecture-option" in resp.headers:
        out_headers["X-Architecture-Option"] = resp.headers["x-architecture-option"]

    content = resp.content
    norm_path = f"/{path.strip('/')}"

    # Deduplicate clarification tickets by (client_signature, supplier_signature, question)
    # so re-opening a Buying request never spams duplicate open tickets in the UI.
    if method.upper() == "GET" and norm_path.endswith("/v1/clarifications") and resp.status_code == 200:
        try:
            data = json.loads(content.decode("utf-8"))
            if isinstance(data, dict) and isinstance(data.get("tickets"), list):
                seen_keys: set[tuple[str, str, str]] = set()
                unique_tickets: list[dict[str, Any]] = []
                for tk in data["tickets"]:
                    key = (
                        str(tk.get("client_signature") or tk.get("client_item_name") or "").strip().lower(),
                        str(tk.get("supplier_signature") or tk.get("supplier_product_name") or "").strip().lower(),
                        str(tk.get("question") or "").strip().lower(),
                    )
                    if key in seen_keys:
                        continue
                    seen_keys.add(key)
                    unique_tickets.append(tk)
                data["tickets"] = unique_tickets
                data["count"] = len(unique_tickets)
                content = json.dumps(data).encode("utf-8")
        except Exception:
            pass

    # When resolving a clarification ticket, also resolve any duplicate OPEN rows with the
    # same (client_signature, supplier_signature, question) so it disappears cleanly in 1 click.
    if (
        method.upper() == "POST"
        and "/v1/clarifications/" in norm_path
        and norm_path.endswith("/resolve")
        and resp.status_code == 200
    ):
        try:
            resolved_id = norm_path.split("/v1/clarifications/")[1].split("/resolve")[0]
            open_resp = await client.get(f"{base}/v1/clarifications?status=OPEN&limit=100")
            if open_resp.status_code == 200:
                res_data = json.loads(content.decode("utf-8"))
                target_tk = res_data.get("ticket") or res_data
                t_client = str(target_tk.get("client_signature") or target_tk.get("client_item_name") or "").strip().lower()
                t_sup = str(target_tk.get("supplier_signature") or target_tk.get("supplier_product_name") or "").strip().lower()
                t_q = str(target_tk.get("question") or "").strip().lower()
                if t_client or t_q:
                    for dup in (open_resp.json().get("tickets") or []):
                        did = dup.get("ticket_id")
                        if not did or did == resolved_id:
                            continue
                        d_client = str(dup.get("client_signature") or dup.get("client_item_name") or "").strip().lower()
                        d_sup = str(dup.get("supplier_signature") or dup.get("supplier_product_name") or "").strip().lower()
                        d_q = str(dup.get("question") or "").strip().lower()
                        if (d_client, d_sup, d_q) == (t_client, t_sup, t_q):
                            await client.post(
                                f"{base}/v1/clarifications/{did}/resolve",
                                content=clean_body if clean_body else None,
                                headers=fwd_headers,
                            )
            await _invalidate_stale_caches(client)
        except Exception:
            pass

    if blocked and resp.status_code == 200:
        try:
            data = json.loads(content.decode("utf-8"))
            if isinstance(data, dict):
                data["self_dealing_blocked"] = blocked
                content = json.dumps(data).encode("utf-8")
        except Exception:
            pass

    return Response(
        content=content,
        status_code=resp.status_code,
        media_type=resp.headers.get("content-type", "application/json"),
        headers=out_headers,
    )


# =============================================================================
# SHARED MULTI-TENANT MARKETPLACE & IMAGE UPLOAD APIs
# =============================================================================


@app.get("/api/marketplace/state")
async def get_marketplace_state(request: Request, company_id: str | None = None) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    return store.get_full_state(company_id)


@app.get("/api/notifications")
async def get_notifications(request: Request, company_id: str) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    items = store.list_notifications(company_id)
    unread = sum(1 for n in items if not n.get("read"))
    return {"notifications": items, "unread_count": unread}


@app.post("/api/notifications/{notif_id}/read")
async def mark_notification_read(notif_id: str, request: Request) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    updated = store.mark_notification_read(notif_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Notification not found")
    return updated


@app.post("/api/notifications/read-all")
async def mark_all_notifications_read(request: Request, company_id: str) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    cnt = store.mark_all_notifications_read(company_id)
    return {"marked_read": cnt}


@app.get("/api/notifications/stream")
async def stream_notifications(
    request: Request,
    company_id: str,
    last_event_id: str | None = None,
) -> StreamingResponse:
    """
    Production Server-Sent Events (SSE) stream per company_id backed by Redis Pub/Sub
    (horizontally scalable across pods) + Last-Event-ID replay catch-up on reconnect.
    """
    cid = company_id.strip().upper()
    store: MarketplaceStore = request.app.state.marketplace
    redis_client = getattr(request.app.state, "redis", None)
    resume_id = (request.headers.get("last-event-id") or last_event_id or "").strip() or None

    async def event_gen():
        seen_ids: set[str] = set()
        transport = "redis_pubsub" if redis_client is not None else "in_memory"
        yield f"event: connected\ndata: {json.dumps({'company_id': cid, 'transport': transport})}\n\n"

        # Replay any missed notifications created after Last-Event-ID
        if resume_id:
            for missed in store.list_notifications_after(cid, resume_id):
                nid = missed["notif_id"]
                seen_ids.add(nid)
                yield f"id: {nid}\nevent: notification\ndata: {json.dumps(missed)}\n\n"

        # Primary production transport: Redis Pub/Sub channel per company_id
        if redis_client is not None:
            pubsub = redis_client.pubsub()
            channel = f"buyamia:sse:company:{cid}"
            await pubsub.subscribe(channel)
            last_ping = time.monotonic()
            try:
                while True:
                    if await request.is_disconnected():
                        break
                    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                    if msg and msg.get("type") == "message":
                        raw_data = msg.get("data")
                        try:
                            notif = json.loads(raw_data) if isinstance(raw_data, str) else raw_data
                            nid = notif.get("notif_id") or ""
                            if nid and nid in seen_ids:
                                continue
                            if nid:
                                seen_ids.add(nid)
                            yield f"id: {nid}\nevent: notification\ndata: {json.dumps(notif)}\n\n"
                        except Exception:
                            pass
                    elif time.monotonic() - last_ping >= 20.0:
                        last_ping = time.monotonic()
                        yield ": keep-alive\n\n"
                    await asyncio.sleep(0.05)
            finally:
                try:
                    await pubsub.unsubscribe(channel)
                    await pubsub.aclose()
                except Exception:
                    pass
            return

        # Graceful fallback: local in-memory asyncio.Queue if Redis is unreachable
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=50)
        subs: dict[str, set[asyncio.Queue[dict[str, Any]]]] = request.app.state.sse_subscribers
        subs.setdefault(cid, set()).add(queue)
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    notif = await asyncio.wait_for(queue.get(), timeout=20.0)
                    nid = notif.get("notif_id") or ""
                    if nid and nid in seen_ids:
                        continue
                    if nid:
                        seen_ids.add(nid)
                    yield f"id: {nid}\nevent: notification\ndata: {json.dumps(notif)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            subs.get(cid, set()).discard(queue)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/marketplace/rfqs")
async def create_marketplace_rfq(payload: CreateRFQRequest, request: Request) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    try:
        created = store.create_rfq(payload.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    buyer_cid = created["buyer_company_id"].upper()
    all_catalog = store._state.get("catalog_items", [])
    for comp in store._state.get("companies", []):
        sup_cid = comp["company_id"].upper()
        if sup_cid == buyer_cid or "supplier" not in comp.get("roles", []):
            continue
        sup_items = [c for c in all_catalog if (c.get("supplier_company_id") or "").upper() == sup_cid]
        matched = [c for c in sup_items if store.matcher.is_match(c, created)]
        if matched:
            await _emit_notification(
                request.app.state,
                comp["company_id"],
                "NEW_RFQ",
                "New matching buyer request",
                f"{created['buyer_company_name']} requested {created['client_item']['name']} ({created['client_item']['quantity']} × {created['client_item']['unit']}) — matches your {matched[0]['product_name']}.",
                f"/selling/{created['rfq_id']}",
            )
    return created


@app.put("/api/marketplace/rfqs/{rfq_id}")
@app.patch("/api/marketplace/rfqs/{rfq_id}")
async def reject_rfq_edit(rfq_id: str) -> dict[str, Any]:
    """Purchase requests are strictly immutable once created to protect supplier quote integrity."""
    raise HTTPException(
        status_code=405,
        detail=(
            f"Purchase request '{rfq_id}' cannot be edited after creation. "
            "Delete the open request and create a new one if specifications changed."
        ),
    )


@app.delete("/api/marketplace/rfqs/{rfq_id}")
async def delete_marketplace_rfq(
    rfq_id: str, request: Request, company_id: str | None = None
) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    client: httpx.AsyncClient = request.app.state.client
    try:
        deleted = store.delete_rfq(rfq_id, company_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    # Cascade-close any orphaned OPEN clarifications in PostgreSQL for this deleted RFQ's item
    try:
        item_name = ((deleted.get("client_item") or {}).get("name") or "").strip().lower()
        if item_name:
            base = BACKENDS["c"]
            open_resp = await client.get(f"{base}/v1/clarifications?status=OPEN&limit=100", timeout=4.0)
            if open_resp.status_code == 200:
                for tk in open_resp.json().get("tickets") or []:
                    sig = str(tk.get("client_signature") or tk.get("client_item_name") or "").lower()
                    if item_name in sig:
                        tid = tk.get("ticket_id")
                        if tid:
                            await client.post(
                                f"{base}/v1/clarifications/{tid}/resolve",
                                json={
                                    "approved_match": "no",
                                    "human_answer": f"Cancelled: parent request {rfq_id} deleted by buyer.",
                                    "resolved_by": "system_cascade",
                                },
                                timeout=3.0,
                            )
    except Exception:
        pass

    # Notify all registered suppliers who submitted a quote that this request was cancelled
    notified_sups: set[str] = set()
    for q in deleted.get("quotes", []):
        sup_cid = (q.get("supplier_company_id") or "").strip().upper()
        if sup_cid and sup_cid not in notified_sups and store.get_company(sup_cid):
            notified_sups.add(sup_cid)
            await _emit_notification(
                request.app.state,
                sup_cid,
                "RFQ_CANCELLED",
                "Purchase request cancelled",
                f"{deleted['buyer_company_name']} cancelled {deleted['client_item']['name']} ({rfq_id}). Your quotation has been closed.",
                "/selling",
            )

    return {"deleted": True, "rfq_id": rfq_id}


@app.post("/api/marketplace/rfqs/{rfq_id}/quotes")
async def create_marketplace_quote(
    rfq_id: str, payload: CreateQuoteRequest, request: Request
) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    try:
        created = store.add_quote(rfq_id, payload.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if created.get("source") == "portal":
        rfq = next((r for r in store._state["rfqs"] if r["rfq_id"].upper() == rfq_id.upper()), None)
        if rfq:
            await _emit_notification(
                request.app.state,
                rfq["buyer_company_id"],
                "NEW_QUOTE",
                "New quotation received",
                f"{created['supplier_name']} sent a quote for {rfq['client_item']['name']} ({created['pack_description']} · Rp {int(created['price']):,}).".replace(",", "."),
                f"/buying/{rfq['rfq_id']}",
            )
    return created


@app.put("/api/marketplace/rfqs/{rfq_id}/quotes/{quote_id}")
async def revise_marketplace_quote(
    rfq_id: str, quote_id: str, payload: ReviseQuoteRequest, request: Request
) -> dict[str, Any]:
    """Supplier revises their own open quotation with full revision history and live SSE update to Buyer."""
    store: MarketplaceStore = request.app.state.marketplace
    client: httpx.AsyncClient = request.app.state.client
    try:
        rfq, updated = store.revise_quote(
            rfq_id,
            quote_id,
            payload.supplier_company_id,
            payload.model_dump(exclude_none=True),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        code = 409 if ("awarded" in str(exc).lower() or "closed" in str(exc).lower()) else 422
        raise HTTPException(status_code=code, detail=str(exc)) from exc

    await _invalidate_stale_caches(client)
    await _emit_notification(
        request.app.state,
        rfq["buyer_company_id"],
        "QUOTE_REVISED",
        f"Quotation revised (v{updated.get('revision_count', 2)})",
        f"{updated['supplier_name']} updated their quote for {rfq['client_item']['name']} to {updated['pack_description']} · Rp {int(updated['price']):,}.".replace(",", "."),
        f"/buying/{rfq['rfq_id']}",
    )
    return updated


@app.post("/api/marketplace/rfqs/{rfq_id}/quotes/{quote_id}/withdraw")
async def withdraw_marketplace_quote(
    rfq_id: str, quote_id: str, payload: WithdrawQuoteRequest, request: Request
) -> dict[str, Any]:
    """Supplier withdraws their own open quotation and immediately notifies the Buyer via SSE."""
    store: MarketplaceStore = request.app.state.marketplace
    try:
        rfq, removed = store.withdraw_quote(rfq_id, quote_id, payload.supplier_company_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    await _emit_notification(
        request.app.state,
        rfq["buyer_company_id"],
        "QUOTE_WITHDRAWN",
        "Supplier withdrew quotation",
        f"{removed['supplier_name']} withdrew their quote ({removed['pack_description']}) from {rfq['client_item']['name']} ({rfq['rfq_id']}).",
        f"/buying/{rfq['rfq_id']}",
    )
    return {"withdrawn": True, "quote_id": quote_id, "rfq_id": rfq["rfq_id"]}


@app.delete("/api/marketplace/rfqs/{rfq_id}/quotes/{quote_id}")
async def delete_marketplace_quote(rfq_id: str, quote_id: str, request: Request) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    try:
        ok = store.delete_quote(rfq_id, quote_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=404, detail="Quote not found")
    return {"deleted": True, "quote_id": quote_id}


@app.patch("/api/marketplace/rfqs/{rfq_id}/quotes/{quote_id}")
async def update_marketplace_quote(
    rfq_id: str, quote_id: str, payload: UpdateQuoteRequest, request: Request
) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    client: httpx.AsyncClient = request.app.state.client
    try:
        updated = store.update_quote(rfq_id, quote_id, payload.model_dump(exclude_none=True))
    except ValueError as exc:
        code = 409 if "awarded" in str(exc).lower() else 422
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Quote not found")
    await _invalidate_stale_caches(client)
    return updated


@app.post("/api/marketplace/rfqs/{rfq_id}/award")
async def award_marketplace_rfq(
    rfq_id: str, payload: AwardRFQRequest, request: Request
) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    try:
        awarded = store.award_rfq(
            rfq_id,
            payload.supplier_name,
            payload.quote_id,
            payload.supplier_company_id,
            payload.selection_reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    win_cid = (awarded.get("awarded_supplier_company_id") or payload.supplier_company_id or "").strip().upper()
    if win_cid and store.get_company(win_cid):
        await _emit_notification(
            request.app.state,
            win_cid,
            "RFQ_AWARDED",
            "You were selected as supplier!",
            f"{awarded['buyer_company_name']} awarded {awarded['client_item']['name']} ({awarded['rfq_id']}) to {awarded['awarded_supplier_name']}.",
            "/selling",
        )

    # Notify every OTHER participating supplier so they can release reserved inventory
    notified_losers: set[str] = set()
    for q in awarded.get("quotes", []):
        sup_cid = (q.get("supplier_company_id") or "").strip().upper()
        if (
            q.get("source") == "portal"
            and sup_cid
            and sup_cid != win_cid
            and sup_cid not in notified_losers
            and store.get_company(sup_cid)
        ):
            notified_losers.add(sup_cid)
            await _emit_notification(
                request.app.state,
                sup_cid,
                "RFQ_CLOSED_OTHER_SELECTED",
                "Request closed — another supplier selected",
                f"{awarded['buyer_company_name']} closed {awarded['client_item']['name']} ({awarded['rfq_id']}) and selected another supplier. You may release reserved stock.",
                "/selling",
            )
    return awarded


@app.post("/api/marketplace/catalog")
async def create_catalog_item(payload: CreateCatalogItemRequest, request: Request) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    try:
        return store.add_catalog_item(payload.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.delete("/api/marketplace/catalog/{catalog_id}")
async def delete_catalog_item(catalog_id: str, request: Request) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    ok = store.delete_catalog_item(catalog_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Catalog item not found")
    return {"deleted": True, "catalog_id": catalog_id}


@app.put("/api/marketplace/companies/{company_id}/roles")
async def update_company_roles(
    company_id: str, payload: UpdateRolesRequest, request: Request
) -> dict[str, Any]:
    store: MarketplaceStore = request.app.state.marketplace
    try:
        return store.update_company_roles(company_id, payload.roles)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/marketplace/upload")
async def upload_product_image(payload: ImageUploadRequest) -> dict[str, str]:
    """Save a real uploaded PNG/JPG/WEBP image to /uploads/ and return its URL."""
    m = re.match(r"^data:image/(png|jpeg|jpg|webp|gif);base64,(.+)$", payload.data_url, re.DOTALL)
    if not m:
        raise HTTPException(status_code=400, detail="Unsupported image format. Use PNG, JPG, or WEBP.")
    ext = "jpg" if m.group(1) in ("jpeg", "jpg") else m.group(1)
    try:
        raw = base64.b64decode(m.group(2))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid base64 image payload.") from exc
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image exceeds 5 MB limit.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    fname = f"img_{uuid.uuid4().hex[:10]}.{ext}"
    (UPLOAD_DIR / fname).write_bytes(raw)
    return {"url": f"/uploads/{fname}", "filename": fname}


# =============================================================================
# FLEET HEALTH, CANARY ROUTER & SHADOW COMPARE
# =============================================================================


@app.get("/v1/health")
async def fleet_health(request: Request) -> dict[str, Any]:
    client: httpx.AsyncClient = request.app.state.client

    async def probe(opt: str, url: str) -> tuple[str, dict[str, Any]]:
        t0 = time.perf_counter()
        try:
            r = await client.get(f"{url}/v1/health", timeout=5.0)
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return opt.upper(), {**r.json(), "probe_ms": ms}
        except Exception as exc:
            return opt.upper(), {"status": "down", "error": str(exc)}

    results = await asyncio.gather(*[probe(k, v) for k, v in BACKENDS.items()])
    fleet = dict(results)
    all_ok = all(v.get("status") == "ok" for v in fleet.values())
    return {
        "status": "ok" if all_ok else "degraded",
        "router_port": 8010,
        "sse_transport": getattr(request.app.state, "sse_transport", "in_memory"),
        "semantic_matcher": request.app.state.marketplace.matcher.status_dict(),
        "canary_weights": request.app.state.weights.model_dump(),
        "backends": fleet,
    }


@app.get("/router/weights")
async def get_weights(request: Request) -> CanaryWeights:
    return request.app.state.weights


@app.post("/router/weights")
async def set_weights(w: CanaryWeights, request: Request) -> CanaryWeights:
    request.app.state.weights = w
    return w


@app.api_route("/route/{opt}/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def route_explicit(opt: str, path: str, request: Request) -> Response:
    body = await request.body()
    headers = {k.lower(): v for k, v in request.headers.items()}
    return await _proxy(
        request.app.state.client,
        opt=opt,
        method=request.method,
        path=path,
        body=body,
        headers=headers,
        query=request.url.query,
    )


@app.post("/v1/check")
async def route_check(
    request: Request,
    x_target_option: str | None = Header(default=None, alias="X-Target-Option"),
) -> Response:
    opt = (x_target_option or _pick_canary(request.app.state.weights)).lower()
    body = await request.body()
    headers = {k.lower(): v for k, v in request.headers.items()}
    return await _proxy(
        request.app.state.client,
        opt=opt,
        method="POST",
        path="/v1/check",
        body=body,
        headers=headers,
        query=request.url.query,
    )


@app.post("/compare/check")
async def broadcast_shadow_compare(request: Request) -> dict[str, Any]:
    client: httpx.AsyncClient = request.app.state.client
    raw_payload = await request.json()
    payload, blocked = filter_self_dealing_payload(raw_payload)
    if blocked and len(payload.get("offers") or []) == 0:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "self_dealing_blocked",
                "message": "All offers belong to the buyer's own company_id and were blocked before entering the matching pipeline.",
                "blocked_offers": blocked,
            },
        )

    shared_tid = request.headers.get("X-Trace-Id") or f"trc_cmp_{uuid.uuid4().hex[:10]}"
    arch_profile = request.headers.get("X-Arch-Profile") or payload.get("arch_profile") or "P1_HYBRID_L1"

    async def call_one(opt: str, base_url: str) -> tuple[str, dict[str, Any]]:
        t0 = time.perf_counter()
        try:
            r = await client.post(
                f"{base_url}/v1/check",
                json=payload,
                headers={"X-Trace-Id": f"{shared_tid}_{opt}", "X-Arch-Profile": arch_profile},
            )
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return opt.upper(), {
                "http_status": r.status_code,
                "wall_ms": ms,
                "body": r.json() if r.status_code == 200 else {"error": r.text},
            }
        except Exception as exc:
            return opt.upper(), {"http_status": 502, "wall_ms": 0.0, "body": {"error": str(exc)}}

    responses = dict(await asyncio.gather(*[call_one(k, v) for k, v in BACKENDS.items()]))

    offer_diffs = []
    all_agree = True
    n_offers = len(payload.get("offers", []))
    for i in range(n_offers):
        matches = {}
        prices = {}
        flags = {}
        for opt in ("A", "B", "C"):
            b = responses[opt]["body"]
            if isinstance(b, dict) and "results" in b and i < len(b["results"]):
                res = b["results"][i]
                matches[opt] = res.get("match")
                prices[opt] = res.get("converted_price_idr")
                flags[opt] = sorted(res.get("flags", []))
        agree_match = len(set(matches.values())) == 1
        num_prices = [p for p in prices.values() if p is not None]
        agree_price = (len(num_prices) in (0, 3)) and (
            (max(num_prices) - min(num_prices) <= 1.0) if len(num_prices) == 3 else True
        )
        if not (agree_match and agree_price):
            all_agree = False
        offer_diffs.append(
            {
                "offer_index": i,
                "agree_match": agree_match,
                "agree_price": agree_price,
                "matches": matches,
                "converted_prices_idr": prices,
                "flags": flags,
            }
        )

    return {
        "compare_trace_id": shared_tid,
        "all_agree": all_agree,
        "self_dealing_blocked": blocked,
        "offer_comparison": offer_diffs,
        "latency_ms": {opt: responses[opt]["wall_ms"] for opt in ("A", "B", "C")},
        "cost_usd": {
            opt: responses[opt]["body"].get("metrics", {}).get("estimated_cost_usd", 0.0)
            for opt in ("A", "B", "C")
        },
        "raw": responses,
    }


# Static mounts for uploaded images & React assets
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

if (WEB_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(WEB_DIST / "assets")), name="assets")


@app.post("/api/marketplace/reset-demo")
async def reset_marketplace_demo(request: Request) -> dict[str, Any]:
    """Reset the live demo workspace back to the clean Sinta <-> Rina baseline."""
    store: MarketplaceStore = request.app.state.marketplace
    from marketplace import _default_state
    store._state = _default_state()
    store._migrate_state()
    store._save()
    store.matcher.sync_all(store._state.get("rfqs", []), store._state.get("catalog_items", []))
    return {"reset": True, "users": [u["full_name"] for u in store._state["users"]]}


CHECK_UI_HTML = Path(__file__).resolve().parent / "check_ui.html"


@app.get("/check")
@app.get("/tester")
async def serve_check_tester_ui() -> Response:
    """Standalone lightweight API tester UI for POST /v1/check (no Postman needed)."""
    if CHECK_UI_HTML.exists():
        return FileResponse(
            str(CHECK_UI_HTML),
            media_type="text/html",
            headers={"Cache-Control": "no-store"},
        )
    raise HTTPException(status_code=404, detail="Check tester UI not found")


@app.get("/favicon.svg")
async def serve_favicon() -> Response:
    fav = WEB_DIST / "favicon.svg"
    if fav.exists():
        return FileResponse(str(fav), media_type="image/svg+xml")
    raise HTTPException(status_code=404, detail="Favicon not found")


@app.get("/")
async def serve_ui_index() -> Response:
    index_file = WEB_DIST / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return JSONResponse({"error": "UI not built yet. Run npm run build in interview/web."}, status_code=404)


@app.get("/{full_path:path}")
async def serve_spa_fallback(full_path: str) -> Response:
    """Clean SPA fallback so refreshing /procurement/offeree/:id, /analytics, /settings, /profile works."""
    if full_path.startswith(("api/", "route/", "v1/", "compare/", "router/", "uploads/", "assets/")):
        raise HTTPException(status_code=404, detail="Not found")
    index_file = WEB_DIST / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    raise HTTPException(status_code=404, detail="UI not built")
