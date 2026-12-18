package domain

import (
	"strings"

	"github.com/shopspring/decimal"
)

type MatchVerdict string

const (
	VerdictYes    MatchVerdict = "yes"
	VerdictNo     MatchVerdict = "no"
	VerdictUnsure MatchVerdict = "unsure"
)

type Dimension string

const (
	DimMass             Dimension = "MASS"
	DimVolume           Dimension = "VOLUME"
	DimCount            Dimension = "COUNT"
	DimContainerUnknown Dimension = "CONTAINER_UNKNOWN"
)

type ClientItemInput struct {
	Name         string   `json:"name"`
	Unit         string   `json:"unit"`
	Quantity     float64  `json:"quantity"`
	CurrentPrice *float64 `json:"current_price"`
	PriceBasis   string   `json:"price_basis,omitempty"`
}

func FloatPtr(v float64) *float64 { return &v }

type SupplierOfferInput struct {
	ProductName     string  `json:"product_name"`
	PackDescription string  `json:"pack_description"`
	Price           float64 `json:"price"`
	SupplierName    *string `json:"supplier_name,omitempty"`
}

type PriceCheckRequest struct {
	ClientItem        ClientItemInput      `json:"client_item"`
	Offers            []SupplierOfferInput `json:"offers"`
	ClientOrgID       *string              `json:"client_org_id,omitempty"`
	ArchProfile       string               `json:"arch_profile,omitempty"`
	SimulateLLMOutage bool                 `json:"simulate_llm_outage,omitempty"`
}

type BatchCheckItem struct {
	ItemID     string               `json:"item_id,omitempty"`
	ClientItem ClientItemInput      `json:"client_item"`
	Offers     []SupplierOfferInput `json:"offers"`
}

type BatchCheckRequest struct {
	Items             []BatchCheckItem `json:"items"`
	ClientOrgID       *string          `json:"client_org_id,omitempty"`
	Concurrency       int              `json:"concurrency,omitempty"`
	SimulateLLMOutage bool             `json:"simulate_llm_outage,omitempty"`
}

type DurableBatchJobRequest struct {
	Items             []map[string]any `json:"items"`
	ClientOrgID       *string          `json:"client_org_id,omitempty"`
	SimulateLLMOutage bool             `json:"simulate_llm_outage,omitempty"`
}

type ResolveClarificationRequest struct {
	ApprovedMatch        string         `json:"approved_match"`
	HumanAnswer          string         `json:"human_answer"`
	ResolvedBy           string         `json:"resolved_by,omitempty"`
	ResolvedPackOverride map[string]any `json:"resolved_pack_override,omitempty"`
}

type UnitAST struct {
	Raw                 string            `json:"raw"`
	Dimension           Dimension         `json:"dimension"`
	BaseQty             *string           `json:"base_qty"`
	BaseUnit            *string           `json:"base_unit"`
	CountQty            *string           `json:"count_qty"`
	PerUnitQty          *string           `json:"per_unit_qty"`
	ExtractedFrom       string            `json:"extracted_from"`
	ContainerWord       *string           `json:"container_word"`
	NonConvertibleSpecs map[string]string `json:"non_convertible_specs"`
	Notes               []string          `json:"notes"`
}

func (u UnitAST) BaseQtyDecimal() (decimal.Decimal, bool) {
	if u.BaseQty == nil {
		return decimal.Zero, false
	}
	d, err := decimal.NewFromString(*u.BaseQty)
	if err != nil {
		return decimal.Zero, false
	}
	return d, true
}

type ConversionResult struct {
	Status            string           `json:"status"` // EXACT_SAME_SIZE | CONVERTIBLE_DIFF_SIZE | UNIT_MISMATCH | CONTAINER_UNKNOWN
	ConvertedPriceIDR *float64         `json:"converted_price_idr"`
	DiffIDR           *float64         `json:"diff_idr"`
	DiffPct           *float64         `json:"diff_pct"`
	ConversionFormula *string          `json:"conversion_formula"`
	PriceAnomaly      bool             `json:"price_anomaly"`
	AnomalyKind       string           `json:"anomaly_kind,omitempty"`
	AnomalyHint       *string          `json:"anomaly_hint"`
	AnomalyChecks     []map[string]any `json:"anomaly_checks"`
	UnitMismatchMsg   *string          `json:"unit_mismatch_reason"`
}

type SemanticVerdict struct {
	Match                 MatchVerdict `json:"match"`
	Reason                string       `json:"reason"`
	DifferentBrand        bool         `json:"different_brand"`
	DifferentSizeSpec     bool         `json:"different_size_spec"`
	ClarificationQuestion *string      `json:"clarification_question"`
	Confidence            float64      `json:"confidence"`
	Source                string       `json:"source"`
	Provider              *string      `json:"provider"`
	Model                 *string      `json:"model"`
	CacheHit              bool         `json:"cache_hit"`
	CascadeEscalated      bool         `json:"cascade_escalated"`
	SemanticScore         float64      `json:"semantic_score,omitempty"`
	PromptTokens          int          `json:"prompt_tokens"`
	CompletionTokens      int          `json:"completion_tokens"`
	CostUSD               float64      `json:"cost_usd"`
	LatencyMS             float64      `json:"latency_ms"`
}

type DecisionTrace struct {
	TraceID             string           `json:"trace_id"`
	OfferIndex          int              `json:"offer_index"`
	ArchitectureOption  string           `json:"architecture_option"`
	RuleVersion         string           `json:"rule_version"`
	PromptVersion       string           `json:"prompt_version"`
	ClientUnitAST       UnitAST          `json:"client_unit_ast"`
	SupplierUnitAST     UnitAST          `json:"supplier_unit_ast"`
	ConversionStatus    string           `json:"conversion_status"`
	ConversionFormula   *string          `json:"conversion_formula"`
	AnomalyChecks       []map[string]any `json:"anomaly_checks"`
	SemanticProvenance  map[string]any   `json:"semantic_provenance"`
	PolicyOverrides     []string         `json:"policy_overrides"`
	FinalDecisionSource string           `json:"final_decision_source"`
}

type OfferCheckResult struct {
	OfferIndex            int           `json:"offer_index"`
	SupplierName          *string       `json:"supplier_name,omitempty"`
	ProductName           string        `json:"product_name"`
	PackDescription       string        `json:"pack_description"`
	SupplierPriceIDR      float64       `json:"supplier_price_idr"`
	Match                 MatchVerdict  `json:"match"`
	Reason                string        `json:"reason"`
	Rank                  *int          `json:"rank"`
	RankReason            string        `json:"rank_reason"`
	ConvertedPriceIDR     *float64      `json:"converted_price_idr"`
	DiffIDR               *float64      `json:"diff_idr"`
	DiffPct               *float64      `json:"diff_pct"`
	Flags                 []string      `json:"flags"`
	ClarificationQuestion *string       `json:"clarification_question"`
	DecisionID            string        `json:"decision_id"`
	ClarificationTicketID *string       `json:"clarification_ticket_id"`
	Trace                 DecisionTrace `json:"trace"`
}

type RunMetrics struct {
	ArchProfile         string  `json:"arch_profile"`
	LLMCalls            int     `json:"llm_calls"`
	CacheHits           int     `json:"cache_hits"`
	QdrantL2Hits        int     `json:"qdrant_l2_hits"`
	OllamaLocalHandled  int     `json:"ollama_local_handled"`
	CascadeEscalations  int     `json:"cascade_escalations"`
	PromptTokens        int     `json:"prompt_tokens"`
	CompletionTokens    int     `json:"completion_tokens"`
	EstimatedCostUSD    float64 `json:"estimated_cost_usd"`
	TotalLatencyMS      float64 `json:"total_latency_ms"`
	IdempotencyReplayed bool    `json:"idempotency_replayed"`
}

type ComparisonConclusion struct {
	RecommendedOfferIndex      *int     `json:"recommended_offer_index"`
	RecommendedSupplierName    *string  `json:"recommended_supplier_name"`
	RecommendedProductName     *string  `json:"recommended_product_name"`
	RecommendedUnitPriceIDR    *float64 `json:"recommended_unit_price_idr"`
	SavingsPerUnitIDR          *float64 `json:"savings_per_unit_idr"`
	SavingsPct                 *float64 `json:"savings_pct"`
	EstimatedMonthlySavingsIDR *float64 `json:"estimated_monthly_savings_idr"`
	ComparableCount            int      `json:"comparable_count"`
	ClarificationCount         int      `json:"clarification_count"`
	RejectedCount              int      `json:"rejected_count"`
	Status                     string   `json:"status"`
	Headline                   string   `json:"headline"`
	Summary                    string   `json:"summary"`
	Caveats                    []string `json:"caveats"`
}

type PriceCheckResponse struct {
	RunID              string                `json:"run_id"`
	TraceID            string                `json:"trace_id"`
	ArchitectureOption string                `json:"architecture_option"`
	ClientItem         ClientItemInput       `json:"client_item"`
	Results            []OfferCheckResult    `json:"results"`
	Conclusion         *ComparisonConclusion `json:"conclusion,omitempty"`
	Metrics            RunMetrics            `json:"metrics"`
}

type BatchCheckResponse struct {
	TraceID            string           `json:"trace_id"`
	ArchitectureOption string           `json:"architecture_option"`
	TotalItems         int              `json:"total_items"`
	TotalOffers        int              `json:"total_offers"`
	Items              []map[string]any `json:"items"`
	Summary            map[string]any   `json:"summary"`
}

type BatchJobStatusResponse struct {
	JobID              string           `json:"job_id"`
	TraceID            string           `json:"trace_id"`
	ArchitectureOption string           `json:"architecture_option"`
	Status             string           `json:"status"`
	TotalItems         int              `json:"total_items"`
	ProcessedItems     int              `json:"processed_items"`
	SucceededItems     int              `json:"succeeded_items"`
	FailedItems        int              `json:"failed_items"`
	DLQItems           []map[string]any `json:"dlq_items"`
	Results            []map[string]any `json:"results"`
	TotalCostUSD       float64          `json:"total_cost_usd"`
	TotalLatencyMS     float64          `json:"total_latency_ms"`
	CreatedAt          string           `json:"created_at"`
	UpdatedAt          string           `json:"updated_at"`
}

func SanitizeSingleQuestion(q *string) *string {
	if q == nil {
		return nil
	}
	cleaned := strings.Join(strings.Fields(strings.TrimSpace(*q)), " ")
	if cleaned == "" {
		return nil
	}
	if strings.Count(cleaned, "?") > 1 {
		idx := strings.Index(cleaned, "?")
		cleaned = strings.TrimSpace(cleaned[:idx]) + "?"
	} else if !strings.HasSuffix(cleaned, "?") {
		cleaned = strings.TrimRight(cleaned, ".") + "?"
	}
	return &cleaned
}

func StrPtr(s string) *string { return &s }
