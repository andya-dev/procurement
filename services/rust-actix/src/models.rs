use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::BTreeMap;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum MatchVerdict {
    Yes,
    No,
    Unsure,
}

impl MatchVerdict {
    pub fn as_str(&self) -> &'static str {
        match self {
            MatchVerdict::Yes => "yes",
            MatchVerdict::No => "no",
            MatchVerdict::Unsure => "unsure",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum Dimension {
    #[serde(rename = "MASS")]
    Mass,
    #[serde(rename = "VOLUME")]
    Volume,
    #[serde(rename = "COUNT")]
    Count,
    #[serde(rename = "CONTAINER_UNKNOWN")]
    ContainerUnknown,
}

impl Dimension {
    pub fn as_str(&self) -> &'static str {
        match self {
            Dimension::Mass => "MASS",
            Dimension::Volume => "VOLUME",
            Dimension::Count => "COUNT",
            Dimension::ContainerUnknown => "CONTAINER_UNKNOWN",
        }
    }
}

fn default_qty() -> f64 {
    1.0
}

fn default_price_basis() -> String {
    "per_unit".to_string()
}

fn default_concurrency() -> usize {
    12
}

fn default_resolved_by() -> String {
    "procurement_staff".to_string()
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ClientItemInput {
    pub name: String,
    pub unit: String,
    #[serde(default = "default_qty")]
    pub quantity: f64,
    #[serde(default)]
    pub current_price: Option<f64>,
    #[serde(default = "default_price_basis")]
    pub price_basis: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SupplierOfferInput {
    pub product_name: String,
    #[serde(default)]
    pub pack_description: String,
    pub price: f64,
    #[serde(default)]
    pub supplier_name: Option<String>,
}

fn default_arch_profile() -> String {
    "P1_HYBRID_L1".to_string()
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct PriceCheckRequest {
    pub client_item: ClientItemInput,
    pub offers: Vec<SupplierOfferInput>,
    #[serde(default)]
    pub client_org_id: Option<String>,
    #[serde(default = "default_arch_profile")]
    pub arch_profile: String,
    #[serde(default)]
    pub simulate_llm_outage: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct BatchCheckItem {
    #[serde(default)]
    pub item_id: Option<String>,
    pub client_item: ClientItemInput,
    pub offers: Vec<SupplierOfferInput>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct BatchCheckRequest {
    pub items: Vec<BatchCheckItem>,
    #[serde(default)]
    pub client_org_id: Option<String>,
    #[serde(default = "default_concurrency")]
    pub concurrency: usize,
    #[serde(default)]
    pub simulate_llm_outage: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct DurableBatchJobRequest {
    pub items: Vec<Value>,
    #[serde(default)]
    pub client_org_id: Option<String>,
    #[serde(default)]
    pub simulate_llm_outage: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ResolveClarificationRequest {
    pub approved_match: String,
    pub human_answer: String,
    #[serde(default = "default_resolved_by")]
    pub resolved_by: String,
    #[serde(default)]
    pub resolved_pack_override: Option<Value>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct UnitAST {
    pub raw: String,
    pub dimension: Dimension,
    pub base_qty: Option<String>,
    pub base_unit: Option<String>,
    pub count_qty: Option<String>,
    pub per_unit_qty: Option<String>,
    pub extracted_from: String,
    pub container_word: Option<String>,
    pub non_convertible_specs: BTreeMap<String, String>,
    pub notes: Vec<String>,
}

impl UnitAST {
    pub fn base_qty_decimal(&self) -> Option<Decimal> {
        self.base_qty.as_ref().and_then(|s| s.parse::<Decimal>().ok())
    }
}

/// Compile-time exhaustive conversion outcome — makes silent guessing impossible!
#[derive(Clone, Debug)]
pub enum ConversionOutcome {
    Convertible {
        same_size: bool,
        converted_price_idr: f64,
        diff_idr: Option<f64>,
        diff_pct: Option<f64>,
        conversion_formula: String,
        price_anomaly: bool,
        anomaly_kind: Option<String>,
        anomaly_hint: Option<String>,
        anomaly_checks: Vec<Value>,
    },
    Unconvertible {
        is_container_unknown: bool,
        reason: String,
        container_word: Option<String>,
    },
}

impl ConversionOutcome {
    pub fn status_str(&self) -> &'static str {
        match self {
            ConversionOutcome::Convertible { same_size: true, .. } => "EXACT_SAME_SIZE",
            ConversionOutcome::Convertible { same_size: false, .. } => "CONVERTIBLE_DIFF_SIZE",
            ConversionOutcome::Unconvertible { is_container_unknown: true, .. } => "CONTAINER_UNKNOWN",
            ConversionOutcome::Unconvertible { is_container_unknown: false, .. } => "UNIT_MISMATCH",
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SemanticVerdict {
    #[serde(rename = "match")]
    pub verdict: MatchVerdict,
    pub reason: String,
    #[serde(default)]
    pub different_brand: bool,
    #[serde(default)]
    pub different_size_spec: bool,
    #[serde(default)]
    pub clarification_question: Option<String>,
    #[serde(default = "default_conf")]
    pub confidence: f64,
    #[serde(default)]
    pub source: String,
    #[serde(default)]
    pub provider: Option<String>,
    #[serde(default)]
    pub model: Option<String>,
    #[serde(default)]
    pub cache_hit: bool,
    #[serde(default)]
    pub prompt_tokens: i32,
    #[serde(default)]
    pub completion_tokens: i32,
    #[serde(default)]
    pub cost_usd: f64,
    #[serde(default)]
    pub latency_ms: f64,
}

fn default_conf() -> f64 {
    0.9
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct DecisionTrace {
    pub trace_id: String,
    pub offer_index: usize,
    pub architecture_option: String,
    pub rule_version: String,
    pub prompt_version: String,
    pub client_unit_ast: UnitAST,
    pub supplier_unit_ast: UnitAST,
    pub conversion_status: String,
    pub conversion_formula: Option<String>,
    pub anomaly_checks: Vec<Value>,
    pub semantic_provenance: Value,
    pub policy_overrides: Vec<String>,
    pub final_decision_source: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct OfferCheckResult {
    pub offer_index: usize,
    #[serde(default)]
    pub supplier_name: Option<String>,
    pub product_name: String,
    pub pack_description: String,
    pub supplier_price_idr: f64,
    #[serde(rename = "match")]
    pub verdict: MatchVerdict,
    pub reason: String,
    #[serde(default)]
    pub rank: Option<usize>,
    #[serde(default)]
    pub rank_reason: String,
    pub converted_price_idr: Option<f64>,
    pub diff_idr: Option<f64>,
    pub diff_pct: Option<f64>,
    pub flags: Vec<String>,
    pub clarification_question: Option<String>,
    pub decision_id: String,
    pub clarification_ticket_id: Option<String>,
    pub trace: DecisionTrace,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct RunMetrics {
    #[serde(default = "default_arch_profile")]
    pub arch_profile: String,
    pub llm_calls: i32,
    pub cache_hits: i32,
    #[serde(default)]
    pub qdrant_l2_hits: i32,
    #[serde(default)]
    pub cascade_escalations: i32,
    pub prompt_tokens: i32,
    pub completion_tokens: i32,
    pub estimated_cost_usd: f64,
    pub total_latency_ms: f64,
    pub idempotency_replayed: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ComparisonConclusion {
    pub recommended_offer_index: Option<usize>,
    pub recommended_supplier_name: Option<String>,
    pub recommended_product_name: Option<String>,
    pub recommended_unit_price_idr: Option<f64>,
    pub savings_per_unit_idr: Option<f64>,
    pub savings_pct: Option<f64>,
    pub estimated_monthly_savings_idr: Option<f64>,
    pub comparable_count: usize,
    pub clarification_count: usize,
    pub rejected_count: usize,
    pub status: String,
    pub headline: String,
    pub summary: String,
    pub caveats: Vec<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct PriceCheckResponse {
    pub run_id: String,
    pub trace_id: String,
    pub architecture_option: String,
    pub client_item: ClientItemInput,
    pub results: Vec<OfferCheckResult>,
    #[serde(default)]
    pub conclusion: Option<ComparisonConclusion>,
    pub metrics: RunMetrics,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct BatchCheckResponse {
    pub trace_id: String,
    pub architecture_option: String,
    pub total_items: usize,
    pub total_offers: usize,
    pub items: Vec<Value>,
    pub summary: Value,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct BatchJobStatusResponse {
    pub job_id: String,
    pub trace_id: String,
    pub architecture_option: String,
    pub status: String,
    pub total_items: i32,
    pub processed_items: i32,
    pub succeeded_items: i32,
    pub failed_items: i32,
    pub dlq_items: Vec<Value>,
    pub results: Vec<Value>,
    pub total_cost_usd: f64,
    pub total_latency_ms: f64,
    pub created_at: String,
    pub updated_at: String,
}

pub fn sanitize_single_question(q: Option<String>) -> Option<String> {
    let raw = q?;
    let cleaned = raw.split_whitespace().collect::<Vec<_>>().join(" ");
    if cleaned.is_empty() {
        return None;
    }
    let q_count = cleaned.matches('?').count();
    if q_count > 1 {
        let first = cleaned.split('?').next().unwrap_or("").trim();
        Some(format!("{first}?"))
    } else if !cleaned.ends_with('?') {
        Some(format!("{}?", cleaned.trim_end_matches('.')))
    } else {
        Some(cleaned)
    }
}
