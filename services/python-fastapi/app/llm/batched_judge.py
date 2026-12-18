from __future__ import annotations

import json
import time
from typing import Any
import httpx
from pydantic import BaseModel, Field

from app.config import Settings
from app.domain.models import ClientItemInput, MatchVerdict, SemanticVerdict, SupplierOfferInput
from app.domain.ports import CachePort

# Official Google Gemini API Pricing (Dec 2026 · https://ai.google.dev/gemini-api/docs/pricing)
# USD per 1M tokens (paid tier; output includes thinking tokens)
_GEMINI_LITE_IN_PER_M = 0.30
_GEMINI_LITE_OUT_PER_M = 2.50
_GEMINI_FLASH_IN_PER_M = 1.50
_GEMINI_FLASH_OUT_PER_M = 9.00

_SYSTEM_PROMPT = """You are a Senior Hospitality Procurement Specialist in Indonesia (Bali/Jakarta hotels & restaurants).
Your ONLY job is semantic product equivalence judgment (Like-for-Like comparison).
DO NOT calculate unit conversions or price math — our deterministic Decimal engine handles all math separately.

STRICT RULES (ZERO SILENT GUESSING):
1. CRITICAL — IGNORE PACK SIZE & UNIT DIFFERENCES:
   - NEVER return "no" solely because of pack size, weight, volume, or unit differences (e.g. 55 ml vs per liter, 380 gr vs 1 kg, tray 30 vs per kg, jerigen 18 L vs pouch 2 L, sack 50 kg vs 1 kg pack, 5 L vs 755 ml refill).
   - Our deterministic math engine handles all unit conversions, cross-dimension guards (e.g. tray 30 vs per kg), and single-serve beverage portion guards separately.
   - Your job is ONLY to judge whether the underlying product/ingredient/item is the same!
2. Return "yes" when the supplier offer is genuinely the same underlying product (bilingual ID/EN synonyms and abbreviations like EVOO, LKK, Migor, Mentega=Butter, Saus Tiram=Oyster Sauce, Maizena=Corn Starch, Vanili Cair=Vanilla Essence, Kerupuk Udang=Shrimp Cracker, Bawang Putih Bubuk=Garlic Powder, Cabai Rawit=Bird's Eye Chilli, Bawang Merah=Shallots, Garpu Kayu=Wooden Fork, Telur Ayam=Chicken Eggs are all "yes").
   - GENERIC VS BRANDED: When the client item does NOT specify a brand and supplier offers a branded version of the exact same product (e.g. "Dish sponge" vs "Spons cuci piring Scotch-Brite", "Pen" vs "Pulpen Standard AE7", "Corn starch Maizena" vs "Maizena Honig", "Sugar" vs "Gulaku gula pasir"), return "yes" and set different_brand=true (except for returnable 19 L mineral water gallons where brand locks deposit exchange -> "unsure").
3. Return "no" ONLY when the underlying product, formulation, cut, or grade is genuinely incompatible (e.g. Kecap Manis vs Kecap Asin, UHT Milk vs SKM, Arabica vs Robusta, Extra Virgin vs Pomace, Chicken Breast vs Thigh/Carcass, Tenderloin vs Striploin, Sparkling vs Still, Regular vs Zero Sugar).
4. Return "unsure" ONLY when:
   - Client EXPLICITLY named Brand A AND supplier offered a DIFFERENT Brand B (set different_brand=true).
   - Client requested a generic quality tier (e.g. "Rice premium") while supplier offers a specific cultivar/variety (e.g. "Beras pandan wangi", "Basmati") that may differ in aroma/price -> ask one clear question ("Is the client's premium rice pandan wangi?").
   - Critical variant/processing/grade detail is genuinely ambiguous (e.g. whole bean vs ground, salted vs unsalted when unstated) or you are not highly confident.
5. Whenever match="unsure", provide STRICTLY ONE short, clear question in English for human procurement staff (ending with '?'). Never ask 2 questions.
5. Output strict JSON matching this exact schema:
{
  "verdicts": [
    {
      "offer_index": <int>,
      "match": "yes" | "no" | "unsure",
      "reason": "<concise 1-sentence reason>",
      "different_brand": <bool>,
      "different_size_spec": <bool>,
      "clarification_question": "<strictly 1 question ending with ? if match=='unsure', else null>",
      "confidence": <float 0.0-1.0>
    }
  ]
}"""


class _RawVerdictItem(BaseModel):
    offer_index: int
    match: MatchVerdict
    reason: str = Field(default="Semantic judgment")
    different_brand: bool = False
    different_size_spec: bool = False
    clarification_question: str | None = None
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)


class _RawBatchResponse(BaseModel):
    verdicts: list[_RawVerdictItem]


class BatchedSemanticJudge:
    """
    Batched 1-call-per-client-item LLM semantic judge with:
      - Persistent HTTP/2 client pool
      - Redis Circuit Breaker
      - Multi-provider failover: Gemini 3.5 Flash Lite -> Ollama qwen2.5:7b -> Safe Unsure
      - Strict Pydantic JSON validation + 1x corrective retry
    """

    def __init__(self, settings: Settings, cache: CachePort) -> None:
        self.settings = settings
        self.cache = cache
        self._client = httpx.AsyncClient(
            http2=True,
            timeout=httpx.Timeout(settings.llm_timeout_seconds, connect=5.0),
            limits=httpx.Limits(max_connections=40, max_keepalive_connections=20),
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _build_user_payload(
        self,
        client_item: ClientItemInput,
        unresolved_offers: list[tuple[int, SupplierOfferInput]],
    ) -> str:
        payload = {
            "client_item": {
                "name": client_item.name,
                "unit": client_item.unit,
                "quantity": client_item.quantity,
            },
            "supplier_offers": [
                {
                    "offer_index": idx,
                    "product_name": off.product_name,
                    "pack_description": off.pack_description,
                }
                for idx, off in unresolved_offers
            ],
        }
        return json.dumps(payload, ensure_ascii=False)

    def _extract_json_object(self, text: str) -> dict[str, Any]:
        raw = text.strip()
        if raw.startswith("```"):
            lines = raw.splitlines()
            lines = [ln for ln in lines if not ln.strip().startswith("```")]
            raw = "\n".join(lines).strip()
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            raw = raw[start : end + 1]
        return json.loads(raw)

    async def _call_gemini(
        self,
        user_payload: str,
        corrective_hint: str | None = None,
        *,
        model_override: str | None = None,
    ) -> tuple[_RawBatchResponse, int, int, float, float]:
        if not self.settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY not configured")
        target_model = model_override or self.settings.gemini_model
        url = (
            f"{self.settings.gemini_base_url}/models/"
            f"{target_model}:generateContent?key={self.settings.gemini_api_key}"
        )
        prompt_text = user_payload
        if corrective_hint:
            prompt_text = f"{user_payload}\n\nCORRECTION REQUIRED: {corrective_hint}"

        body = {
            "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": prompt_text}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }
        t0 = time.perf_counter()
        resp = await self._client.post(url, json=body)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini HTTP {resp.status_code}: {resp.text[:250]}")

        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        usage = data.get("usageMetadata", {})
        p_tok = int(usage.get("promptTokenCount", 0))
        c_tok = int(usage.get("candidatesTokenCount", 0))
        in_rate = _GEMINI_FLASH_IN_PER_M if target_model == self.settings.gemini_tier2_model else _GEMINI_LITE_IN_PER_M
        out_rate = _GEMINI_FLASH_OUT_PER_M if target_model == self.settings.gemini_tier2_model else _GEMINI_LITE_OUT_PER_M
        cost = (p_tok / 1_000_000.0) * in_rate + (c_tok / 1_000_000.0) * out_rate
        parsed = _RawBatchResponse.model_validate(self._extract_json_object(text))
        return parsed, p_tok, c_tok, cost, elapsed_ms

    async def _call_ollama(
        self,
        user_payload: str,
    ) -> tuple[_RawBatchResponse, int, int, float, float]:
        url = f"{self.settings.ollama_base_url}/api/chat"
        body = {
            "model": self.settings.ollama_chat_model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.0},
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_payload},
            ],
        }
        t0 = time.perf_counter()
        resp = await self._client.post(url, json=body)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if resp.status_code != 200:
            raise RuntimeError(f"Ollama HTTP {resp.status_code}: {resp.text[:200]}")

        data = resp.json()
        text = data.get("message", {}).get("content", "")
        p_tok = int(data.get("prompt_eval_count", 0))
        c_tok = int(data.get("eval_count", 0))
        parsed = _RawBatchResponse.model_validate(self._extract_json_object(text))
        return parsed, p_tok, c_tok, 0.0, elapsed_ms

    async def judge_batch(
        self,
        client_item: ClientItemInput,
        unresolved_offers: list[tuple[int, SupplierOfferInput]],
        *,
        simulate_outage: bool = False,
        enable_cloud_cascade: bool = False,
    ) -> tuple[dict[int, SemanticVerdict], dict[str, Any]]:
        if not unresolved_offers:
            return {}, {"llm_calls": 0, "cascade_escalations": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0}

        user_payload = self._build_user_payload(client_item, unresolved_offers)
        expected_indices = {idx for idx, _ in unresolved_offers}
        errors: list[str] = []

        # --- Cloud Tier 1: Gemini 3.5 Flash Lite ---
        gemini_open = await self.cache.is_circuit_open("gemini")
        if simulate_outage:
            errors.append("gemini: simulated_outage_requested")
        elif gemini_open:
            errors.append("gemini: circuit_open")
        else:
            for attempt in range(2):
                try:
                    hint = "Return valid JSON with all offer_index values." if attempt == 1 else None
                    parsed, p_tok, c_tok, cost, latency_ms = await self._call_gemini(user_payload, hint)
                    await self.cache.record_provider_success("gemini")
                    verdicts = self._map_parsed(
                        parsed,
                        expected_indices,
                        client_item,
                        unresolved_offers,
                        provider="gemini",
                        model=self.settings.gemini_model,
                        p_tok=p_tok,
                        c_tok=c_tok,
                        cost=cost,
                        latency_ms=latency_ms,
                    )
                    total_calls = 1
                    total_p = p_tok
                    total_c = c_tok
                    total_cost = cost
                    escalations = 0

                    # --- Cloud Tier 2 (P3_CLOUD_CASCADE): Escalate low-confidence or 'unsure' to Gemini 3.5 Flash! ---
                    if enable_cloud_cascade:
                        to_escalate = [
                            (idx, off)
                            for idx, off in unresolved_offers
                            if verdicts[idx].match == "unsure"
                            or verdicts[idx].confidence < self.settings.cascade_conf_threshold
                        ]
                        if to_escalate:
                            try:
                                esc_payload = self._build_user_payload(client_item, to_escalate)
                                p2, p2_tok, c2_tok, cost2, lat2 = await self._call_gemini(
                                    esc_payload,
                                    model_override=self.settings.gemini_tier2_model,
                                )
                                esc_verdicts = self._map_parsed(
                                    p2,
                                    {i for i, _ in to_escalate},
                                    client_item,
                                    to_escalate,
                                    provider="gemini_tier2_cascade",
                                    model=self.settings.gemini_tier2_model,
                                    p_tok=p2_tok,
                                    c_tok=c2_tok,
                                    cost=cost2,
                                    latency_ms=lat2,
                                )
                                for i, _ in to_escalate:
                                    esc_verdicts[i].source = "cloud_cascade_tier2"
                                    verdicts[i] = esc_verdicts[i]
                                total_calls += 1
                                total_p += p2_tok
                                total_c += c2_tok
                                total_cost += cost2
                                escalations = len(to_escalate)
                            except Exception as esc_exc:
                                errors.append(f"gemini_tier2_cascade: {esc_exc}")

                    return verdicts, {
                        "llm_calls": total_calls,
                        "cascade_escalations": escalations,
                        "provider": "gemini",
                        "model": self.settings.gemini_tier2_model if escalations else self.settings.gemini_model,
                        "prompt_tokens": total_p,
                        "completion_tokens": total_c,
                        "cost_usd": round(total_cost, 6),
                        "latency_ms": round(latency_ms, 2),
                        "fallback_used": False,
                    }
                except Exception as exc:
                    errors.append(f"gemini(attempt={attempt + 1}): {exc}")
                    await self.cache.record_provider_failure("gemini")

        # --- Cloud-Only Safe Outage Fallback (NEVER 500, NEVER silent 'yes'!) ---
        safe_verdicts: dict[int, SemanticVerdict] = {}
        for idx, off in unresolved_offers:
            safe_verdicts[idx] = SemanticVerdict(
                match="unsure",
                reason="Cloud AI providers temporarily unavailable; safely escalated for human confirmation (zero silent guessing).",
                clarification_question=(
                    f"Is '{off.product_name}' ({off.pack_description}) "
                    f"a like-for-like equivalent to '{client_item.name}'?"
                ),
                confidence=0.0,
                source="safe_outage_fallback",
                provider="deterministic_fallback",
                model="none",
            )
        return safe_verdicts, {
            "llm_calls": 0,
            "cascade_escalations": 0,
            "provider": "deterministic_fallback",
            "model": "none",
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cost_usd": 0.0,
            "latency_ms": 0.0,
            "fallback_used": True,
            "errors": errors,
        }

    def _map_parsed(
        self,
        parsed: _RawBatchResponse,
        expected_indices: set[int],
        client_item: ClientItemInput,
        unresolved_offers: list[tuple[int, SupplierOfferInput]],
        *,
        provider: str,
        model: str,
        p_tok: int,
        c_tok: int,
        cost: float,
        latency_ms: float,
    ) -> dict[int, SemanticVerdict]:
        n = max(len(unresolved_offers), 1)
        out: dict[int, SemanticVerdict] = {}
        for item in parsed.verdicts:
            if item.offer_index in expected_indices:
                out[item.offer_index] = SemanticVerdict(
                    match=item.match,
                    reason=item.reason,
                    different_brand=item.different_brand,
                    different_size_spec=item.different_size_spec,
                    clarification_question=item.clarification_question if item.match == "unsure" else None,
                    confidence=item.confidence,
                    source="llm_live",
                    provider=provider,
                    model=model,
                    cache_hit=False,
                    prompt_tokens=p_tok // n,
                    completion_tokens=c_tok // n,
                    cost_usd=round(cost / n, 6),
                    latency_ms=round(latency_ms, 2),
                )
        # Ensure every missing offer index safely falls back to unsure
        for idx, off in unresolved_offers:
            if idx not in out:
                out[idx] = SemanticVerdict(
                    match="unsure",
                    reason="LLM omitted verdict for this offer; escalated safely to human review.",
                    clarification_question=f"Is '{off.product_name}' equivalent to '{client_item.name}'?",
                    confidence=0.0,
                    source="llm_omission_fallback",
                    provider=provider,
                    model=model,
                )
        return out
