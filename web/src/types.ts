export type EngineKey = "c" | "b" | "a";
export type ArchProfile =
  | "P1_HYBRID_L1"
  | "P2_HYBRID_L1_L2"
  | "P3_CLOUD_CASCADE"
  | "P0_NAIVE_CLOUD";

export type CompanyRole = "offeree" | "supplier";
export type LangCode = "EN" | "ID";

export interface CompanyAccount {
  company_id: string;
  name: string;
  short_name: string;
  city: string;
  business_type: string;
  roles: CompanyRole[];
}

export interface UserAccount {
  user_id: string;
  username: string;
  full_name: string;
  title: string;
  email: string;
  company_id: string;
  initials: string;
}

export interface ClientItemInput {
  name: string;
  unit: string;
  quantity: number;
  current_price: number | null;
  price_basis?: "per_unit" | "total_line";
  buyer_company_id?: string;
}

export interface SupplierOfferInput {
  product_name: string;
  pack_description: string;
  price: number;
  supplier_name?: string;
  supplier_company_id?: string;
}

export type TaxMode = "include" | "exclude";

export interface QuoteRevision {
  revision: number;
  product_name: string;
  pack_description: string;
  price: number;
  tax_mode?: TaxMode;
  shipping_fee_idr?: number;
  moq_packs?: number;
  lead_time_days?: number;
  valid_until?: string | null;
  revised_at: string;
  note?: string | null;
}

export interface MarketplaceQuote {
  quote_id: string;
  catalog_id?: string;
  supplier_company_id: string;
  supplier_name: string;
  submitted_by_user_id: string;
  source: "portal" | "whatsapp" | "catalog";
  product_name: string;
  pack_description: string;
  price: number;
  tax_mode?: TaxMode;
  shipping_fee_idr?: number;
  moq_packs?: number;
  lead_time_days?: number;
  valid_until?: string | null;
  revision_count?: number;
  revisions?: QuoteRevision[];
  image_url?: string | null;
  created_at: string;
  updated_at?: string;
}

export interface SupplierHint {
  product_name: string;
  pack_description: string;
  price: number;
  quick_fix_pack?: string;
  quick_fix_price?: number;
  quick_fix_label?: string;
}

export interface MarketplaceRFQ {
  rfq_id: string;
  buyer_company_id: string;
  buyer_company_name: string;
  created_by_user_id: string;
  property_unit: string;
  delivery_location: string;
  due_label: string;
  closes_at?: string | null;
  is_deadline_passed?: boolean;
  matched_catalog_ids?: string[];
  matched_catalog_names?: string[];
  category: string;
  status: string;
  awarded_supplier_name?: string;
  awarded_quote_id?: string;
  awarded_supplier_company_id?: string;
  award_reason?: string;
  awarded_at?: string;
  image_url?: string | null;
  created_at: string;
  client_item: ClientItemInput;
  default_supplier_hint?: SupplierHint;
  quotes: MarketplaceQuote[];
}

export interface SupplyCatalogItem {
  catalog_id: string;
  supplier_company_id: string;
  supplier_name: string;
  created_by_user_id: string;
  sku: string;
  product_name: string;
  category: string;
  pack_description: string;
  price: number;
  tax_mode?: TaxMode;
  shipping_fee_idr?: number;
  moq: number;
  lead_time_days?: number;
  stock_status: "IN_STOCK" | "LOW_STOCK" | "PREORDER";
  image_url?: string | null;
  created_at: string;
}

export interface NotificationItem {
  notif_id: string;
  target_company_id: string;
  type:
    | "NEW_RFQ"
    | "NEW_QUOTE"
    | "QUOTE_REVISED"
    | "QUOTE_WITHDRAWN"
    | "RFQ_AWARDED"
    | "RFQ_CLOSED_OTHER_SELECTED"
    | "RFQ_CANCELLED"
    | string;
  title: string;
  message: string;
  link: string;
  read: boolean;
  created_at: string;
}

export interface SupplierQuoteHistoryItem {
  rfq_id: string;
  rfq_status: string;
  buyer_company_name: string;
  delivery_location: string;
  requested_item_name: string;
  requested_qty: number;
  requested_unit: string;
  rfq_image_url?: string | null;
  awarded_at?: string | null;
  award_reason?: string | null;
  outcome: "WON" | "NOT_SELECTED" | "ACTIVE";
  quote: MarketplaceQuote;
}

export interface MarketplaceState {
  companies: CompanyAccount[];
  users: UserAccount[];
  offeree_rfqs: MarketplaceRFQ[];
  supplier_rfqs: MarketplaceRFQ[];
  supplier_quote_history?: SupplierQuoteHistoryItem[];
  all_rfqs: MarketplaceRFQ[];
  my_catalog: SupplyCatalogItem[];
  all_catalog: SupplyCatalogItem[];
}

export interface SemanticProvenance {
  source: string;
  provider?: string | null;
  model?: string | null;
  cache_hit?: boolean;
  confidence?: number;
  prompt_tokens?: number;
  completion_tokens?: number;
  cost_usd?: number;
  latency_ms?: number;
}

export interface OfferTrace {
  client_unit_ast?: Record<string, unknown>;
  supplier_unit_ast?: Record<string, unknown>;
  conversion_formula?: string | null;
  price_anomaly_hint?: string | null;
  semantic_provenance?: SemanticProvenance;
}

export interface OfferEvaluationResult {
  offer_index: number;
  supplier_name?: string | null;
  product_name: string;
  pack_description: string;
  raw_price_idr?: number;
  supplier_price_idr?: number;
  match: "yes" | "no" | "unsure";
  reason: string;
  rank?: number | null;
  rank_reason?: string;
  converted_price_idr: number | null;
  diff_idr: number | null;
  diff_pct: number | null;
  flags: string[];
  clarification_question: string | null;
  clarification_ticket_id?: string | null;
  trace?: OfferTrace;
}

export interface ComparisonConclusion {
  recommended_offer_index: number | null;
  recommended_supplier_name: string | null;
  recommended_product_name: string | null;
  recommended_unit_price_idr: number | null;
  savings_per_unit_idr: number | null;
  savings_pct: number | null;
  estimated_monthly_savings_idr: number | null;
  comparable_count: number;
  clarification_count: number;
  rejected_count: number;
  status:
    | "SAVINGS_FOUND"
    | "NO_SAVINGS_BASELINE_BEST"
    | "PENDING_CLARIFICATION"
    | "NO_COMPARABLE_MATCH";
  headline: string;
  summary: string;
  caveats: string[];
}

export interface RunMetrics {
  total_latency_ms: number;
  llm_calls: number;
  cache_hits: number;
  qdrant_l2_hits?: number;
  cascade_escalations?: number;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number;
}

export interface PriceCheckResponse {
  run_id: string;
  trace_id: string;
  architecture_option: string;
  arch_profile?: string;
  client_item: ClientItemInput;
  results: OfferEvaluationResult[];
  conclusion?: ComparisonConclusion | null;
  self_dealing_blocked?: Array<{
    offer_index: number;
    supplier_company_id: string;
    product_name?: string;
    reason: string;
  }>;
  metrics: RunMetrics;
}

export interface ShadowCompareResponse {
  compare_trace_id: string;
  all_agree: boolean;
  latency_ms: Record<string, number>;
  cost_usd: Record<string, number>;
  raw: Record<string, { http_status: number; wall_ms: number; body: PriceCheckResponse }>;
}

export interface ClarificationTicket {
  ticket_id: string;
  run_id?: string;
  decision_id?: string;
  trace_id: string;
  architecture_option?: string;
  client_signature?: string;
  supplier_signature?: string;
  client_item_name?: string;
  supplier_product_name?: string;
  supplier_pack_description?: string;
  question: string;
  status: string;
  approved_match?: string | null;
  human_answer?: string | null;
  resolved_by?: string | null;
  created_at?: string;
}

export interface FleetHealth {
  status: string;
  router_port: number;
  backends: Record<
    string,
    {
      status: string;
      framework?: string;
      rss_memory_mb?: number;
      probe_ms?: number;
      primary_llm?: string;
    }
  >;
}
