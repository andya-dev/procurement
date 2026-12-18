from __future__ import annotations

import json
import uuid
from typing import Any
import redis.asyncio as aioredis

from app.config import Settings
from app.domain.models import SemanticVerdict

_RELEASE_LOCK_LUA = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""


class RedisStore:
    """
    Production Redis 7 adapter for Option A (isolated namespace `lfl:a:*`):
      - Idempotency-Key response cache (24h TTL)
      - L1 Semantic Pair Cache (7d TTL)
      - Distributed Singleflight Lock (SET NX PX + atomic Lua release)
      - Shared Provider Circuit Breaker
      - Durable Redis Streams Queue + Consumer Group + Dead-Letter Queue (DLQ)
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.prefix = settings.redis_prefix
        self.client: aioredis.Redis = aioredis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=3.0,
            socket_timeout=5.0,
        )
        self.stream_key = f"{self.prefix}:jobs:pending"
        self.dlq_stream_key = f"{self.prefix}:jobs:dlq"
        self.consumer_group = "lfl_a_workers"

    async def aclose(self) -> None:
        await self.client.aclose()

    def _k(self, suffix: str) -> str:
        return f"{self.prefix}:{suffix}"

    async def ensure_stream_group(self) -> None:
        try:
            await self.client.xgroup_create(
                name=self.stream_key,
                groupname=self.consumer_group,
                id="0",
                mkstream=True,
            )
        except Exception as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    # --- Idempotency ---
    async def get_idempotency(self, key: str) -> dict[str, Any] | None:
        raw = await self.client.get(self._k(f"idemp:{key}"))
        return json.loads(raw) if raw else None

    async def set_idempotency(self, key: str, payload: dict[str, Any]) -> None:
        await self.client.setex(
            self._k(f"idemp:{key}"),
            self.settings.idempotency_ttl_seconds,
            json.dumps(payload, ensure_ascii=False, default=str),
        )

    # --- L1 Pair Cache ---
    async def get_pair_verdict(self, pair_hash: str) -> SemanticVerdict | None:
        raw = await self.client.get(self._k(f"pair:{pair_hash}"))
        if not raw:
            return None
        v = SemanticVerdict.model_validate_json(raw)
        v.cache_hit = True
        v.source = "redis_l1_cache"
        v.prompt_tokens = 0
        v.completion_tokens = 0
        v.cost_usd = 0.0
        v.latency_ms = 0.0
        return v

    async def set_pair_verdict(self, pair_hash: str, verdict: SemanticVerdict) -> None:
        await self.client.setex(
            self._k(f"pair:{pair_hash}"),
            self.settings.cache_ttl_seconds,
            verdict.model_dump_json(),
        )

    # --- Distributed Singleflight ---
    async def acquire_singleflight(self, pair_hash: str) -> str | None:
        token = uuid.uuid4().hex
        acquired = await self.client.set(
            self._k(f"lock:{pair_hash}"),
            token,
            nx=True,
            px=self.settings.singleflight_lock_ms,
        )
        return token if acquired else None

    async def release_singleflight(self, pair_hash: str, token: str) -> None:
        await self.client.eval(_RELEASE_LOCK_LUA, 1, self._k(f"lock:{pair_hash}"), token)

    # --- Circuit Breaker ---
    async def is_circuit_open(self, provider: str) -> bool:
        val = await self.client.get(self._k(f"cb:{provider}:open"))
        return val == "1"

    async def record_provider_failure(self, provider: str) -> None:
        fk = self._k(f"cb:{provider}:fails")
        count = await self.client.incr(fk)
        await self.client.expire(fk, self.settings.cb_reset_seconds * 2)
        if count >= self.settings.cb_failure_threshold:
            await self.client.setex(
                self._k(f"cb:{provider}:open"),
                self.settings.cb_reset_seconds,
                "1",
            )

    async def record_provider_success(self, provider: str) -> None:
        await self.client.delete(
            self._k(f"cb:{provider}:fails"),
            self._k(f"cb:{provider}:open"),
        )

    # --- Durable Redis Streams + DLQ ---
    async def enqueue_batch_job(self, job_payload: dict[str, Any]) -> str:
        await self.ensure_stream_group()
        msg_id = await self.client.xadd(
            self.stream_key,
            {"payload": json.dumps(job_payload, ensure_ascii=False, default=str)},
        )
        return str(msg_id)

    async def push_dlq(self, dlq_entry: dict[str, Any]) -> str:
        msg_id = await self.client.xadd(
            self.dlq_stream_key,
            {"payload": json.dumps(dlq_entry, ensure_ascii=False, default=str)},
        )
        return str(msg_id)

    async def read_job_batch(self, consumer_name: str, block_ms: int = 1000, count: int = 5) -> list[tuple[str, dict[str, Any]]]:
        await self.ensure_stream_group()
        rows = await self.client.xreadgroup(
            groupname=self.consumer_group,
            consumername=consumer_name,
            streams={self.stream_key: ">"},
            count=count,
            block=block_ms,
        )
        items: list[tuple[str, dict[str, Any]]] = []
        if rows:
            for _stream, entries in rows:
                for msg_id, fields in entries:
                    payload_raw = fields.get("payload", "{}")
                    items.append((msg_id, json.loads(payload_raw)))
        return items

    async def ack_job(self, msg_id: str) -> None:
        await self.client.xack(self.stream_key, self.consumer_group, msg_id)

    async def clear_namespace(self) -> int:
        deleted = 0
        cursor = 0
        pattern = f"{self.prefix}:*"
        while True:
            cursor, keys = await self.client.scan(cursor=cursor, match=pattern, count=200)
            # Keep active streams intact; flush cache/idemp/lock/cb keys
            to_del = [k for k in keys if ":jobs:" not in k]
            if to_del:
                deleted += await self.client.delete(*to_del)
            if cursor == 0:
                break
        return deleted

    async def health(self) -> dict[str, Any]:
        try:
            pong = await self.client.ping()
            return {"status": "ok" if pong else "degraded", "backend": "redis"}
        except Exception as exc:
            return {"status": "error", "backend": "redis", "error": str(exc)}
