from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

MatchVerdict = Literal["yes", "no", "unsure"]
FlagType = Literal[
    "different_size",
    "different_brand",
    "unit_mismatch",
    "price_looks_like_error",
]
DimensionType = Literal["MASS", "VOLUME", "COUNT", "CONTAINER_UNKNOWN"]
PriceBasisType = Literal["per_unit", "total_for_quantity"]


# ---------------------------------------------------------------------------
# Unified API Request Models (100% Identical across Option A, B, and C)
# ---------------------------------------------------------------------------
class ClientItemInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = Field(..., min_length=1, description="Client item name")
    unit: str = Field(..., min_length=1, description="Client unit (e.g. '1 L', '1 kg', '600 ml')")
    quantity: float = Field(default=1.0, gt=0, description="Order quantity")
    current_price: float | None = Field(default=None, ge=0, description="Client's current price in IDR (optional)")
    price_basis: PriceBasisType = Field(
        default="per_unit",
        description="Whether current_price is per 1 unit or total for quantity",
    )


class SupplierOfferInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    product_name: str = Field(..., min_length=1)
    pack_description: str = Field(default="")
    price: float = Field(..., description="Supplier price in IDR (can be 0 or negative for error guard)")
    supplier_name: str | None = None


ArchProfileType = Literal[
    "P0_NAIVE_CLOUD",
    "P1_HYBRID_L1",
    "P2_HYBRID_L1_L2",
    "P3_CLOUD_CASCADE",
]


class PriceCheckRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    client_item: ClientItemInput
    offers: list[SupplierOfferInput] = Field(..., min_length=1)
    client_org_id: str | None = None
    arch_profile: ArchProfileType = Field(
        default="P1_HYBRID_L1",
        description="Dynamic cloud architecture profile: P0_NAIVE_CLOUD | P1_HYBRID_L1 | P2_HYBRID_L1_L2 | P3_CLOUD_CASCADE",
    )
    simulate_llm_outage: bool = Field(
        default=False,
        description="Chaos test flag: force primary cloud LLM failure to test failover safety",
    )


class BatchCheckItem(BaseModel):
    item_id: str | None = None
    client_item: ClientItemInput
    offers: list[SupplierOfferInput] = Field(..., min_length=1)


class BatchCheckRequest(BaseModel):
    items: list[BatchCheckItem] = Field(..., min_length=1)
    client_org_id: str | None = None
    concurrency: int = Field(default=10, ge=1, le=50)
    simulate_llm_outage: bool = False


class DurableBatchJobRequest(BaseModel):
    items: list[dict[str, Any]] = Field(..., min_length=1)
    client_org_id: str | None = None
    simulate_llm_outage: bool = False


class ResolveClarificationRequest(BaseModel):
    approved_match: Literal["yes", "no"]
    human_answer: str = Field(..., min_length=1)
    resolved_by: str = Field(default="procurement_staff")
    resolved_pack_override: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Internal AST, Math & Semantic Verdict Models
# ---------------------------------------------------------------------------
class UnitAST(BaseModel):
    raw: str
    dimension: DimensionType
    base_qty: str | None = None  # Decimal serialized as string for exactness
    base_unit: Literal["g", "ml", "pcs"] | None = None
    count_qty: str | None = None  # Dual-dimension: e.g. 24 pcs in "dus isi 24 kaleng @ 330ml"
    per_unit_qty: str | None = None  # Dual-dimension: e.g. 330 ml
    extracted_from: Literal["pack_description", "product_name", "combined", "client_unit"] = "pack_description"
    container_word: str | None = None
    non_convertible_specs: dict[str, str] = Field(default_factory=dict)  # e.g. {"cup_oz": "12oz", "gsm": "600gsm"}
    notes: list[str] = Field(default_factory=list)

    @property
    def base_qty_decimal(self) -> Decimal | None:
        return Decimal(self.base_qty) if self.base_qty is not None else None


class ConversionResult(BaseModel):
    status: Literal["EXACT_SAME_SIZE", "CONVERTIBLE_DIFF_SIZE", "UNIT_MISMATCH", "CONTAINER_UNKNOWN"]
    converted_price_idr: float | None = None
    diff_idr: float | None = None
    diff_pct: float | None = None
    conversion_formula: str | None = None
    ratio_to_client: float | None = None
    price_anomaly: bool = False
    anomaly_kind: str | None = None
    anomaly_hint: str | None = None
    anomaly_checks: list[dict[str, Any]] = Field(default_factory=list)
    unit_mismatch_reason: str | None = None


class SemanticVerdict(BaseModel):
    match: MatchVerdict
    reason: str
    different_brand: bool = False
    different_size_spec: bool = False
    clarification_question: str | None = None
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    source: str = "deterministic_fast_path"
    provider: str | None = None
    model: str | None = None
    cache_hit: bool = False
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0


# ---------------------------------------------------------------------------
# Unified API Response & Audit Trace Models
# ---------------------------------------------------------------------------
class DecisionTrace(BaseModel):
    trace_id: str
    offer_index: int
    architecture_option: str = "A"
    rule_version: str
    prompt_version: str
    client_unit_ast: UnitAST
    supplier_unit_ast: UnitAST
    conversion_status: str
    conversion_formula: str | None = None
    anomaly_checks: list[dict[str, Any]] = Field(default_factory=list)
    semantic_provenance: dict[str, Any] = Field(default_factory=dict)
    policy_overrides: list[str] = Field(default_factory=list)
    final_decision_source: str


class OfferCheckResult(BaseModel):
    offer_index: int
    supplier_name: str | None = None
    product_name: str
    pack_description: str
    supplier_price_idr: float
    match: MatchVerdict
    reason: str
    rank: int | None = None
    rank_reason: str = ""
    converted_price_idr: float | None = None
    diff_idr: float | None = None
    diff_pct: float | None = None
    flags: list[FlagType] = Field(default_factory=list)
    clarification_question: str | None = None
    decision_id: str
    clarification_ticket_id: str | None = None
    trace: DecisionTrace

    @field_validator("clarification_question")
    @classmethod
    def ensure_single_question_if_present(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = " ".join(v.strip().split())
        if not cleaned:
            return None
        # Guarantee strictly ONE question mark (never multi-question)
        if cleaned.count("?") > 1:
            cleaned = cleaned.split("?")[0].strip() + "?"
        elif not cleaned.endswith("?"):
            cleaned = cleaned.rstrip(".") + "?"
        return cleaned


class RunMetrics(BaseModel):
    arch_profile: str = "P1_HYBRID_L1"
    llm_calls: int = 0
    cache_hits: int = 0
    qdrant_l2_hits: int = 0
    cascade_escalations: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    total_latency_ms: float = 0.0
    idempotency_replayed: bool = False


class ComparisonConclusion(BaseModel):
    recommended_offer_index: int | None = None
    recommended_supplier_name: str | None = None
    recommended_product_name: str | None = None
    recommended_unit_price_idr: float | None = None
    savings_per_unit_idr: float | None = None
    savings_pct: float | None = None
    estimated_monthly_savings_idr: float | None = None
    comparable_count: int = 0
    clarification_count: int = 0
    rejected_count: int = 0
    status: Literal[
        "SAVINGS_FOUND",
        "NO_SAVINGS_BASELINE_BEST",
        "PENDING_CLARIFICATION",
        "NO_COMPARABLE_MATCH",
    ] = "NO_COMPARABLE_MATCH"
    headline: str = ""
    summary: str = ""
    caveats: list[str] = Field(default_factory=list)


class PriceCheckResponse(BaseModel):
    run_id: str
    trace_id: str
    architecture_option: str = "A"
    client_item: ClientItemInput
    results: list[OfferCheckResult]
    conclusion: ComparisonConclusion | None = None
    metrics: RunMetrics


class BatchCheckResponse(BaseModel):
    trace_id: str
    architecture_option: str = "A"
    total_items: int
    total_offers: int
    items: list[dict[str, Any]]
    summary: dict[str, Any]


class BatchJobStatusResponse(BaseModel):
    job_id: str
    trace_id: str
    architecture_option: str = "A"
    status: Literal["QUEUED", "RUNNING", "COMPLETED", "PARTIAL", "FAILED"]
    total_items: int
    processed_items: int
    succeeded_items: int
    failed_items: int
    dlq_items: list[dict[str, Any]] = Field(default_factory=list)
    results: list[dict[str, Any]] = Field(default_factory=list)
    total_cost_usd: float = 0.0
    total_latency_ms: float = 0.0
    created_at: datetime | str | None = None
    updated_at: datetime | str | None = None
