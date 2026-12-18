import type {
  ArchProfile,
  ClarificationTicket,
  ClientItemInput,
  CompanyAccount,
  CompanyRole,
  EngineKey,
  FleetHealth,
  MarketplaceQuote,
  MarketplaceRFQ,
  MarketplaceState,
  NotificationItem,
  PriceCheckResponse,
  ShadowCompareResponse,
  SupplierOfferInput,
  SupplyCatalogItem,
} from "./types";

export const ENGINE_META: Record<
  EngineKey,
  { name: string; stack: string; badge: string }
> = {
  c: { name: "Go 1.27 · Fiber v3", stack: "294.7 req/s · 33 MB", badge: "Option C" },
  b: { name: "Rust 1.100 · Actix-web 4", stack: "254.2 req/s · 40 MB", badge: "Option B" },
  a: { name: "Python 3.13 · FastAPI", stack: "187.3 req/s · 95 MB", badge: "Option A" },
};

export const PROFILE_META: Record<
  ArchProfile,
  { label: string; hint: string }
> = {
  P1_HYBRID_L1: { label: "P1 · Hybrid + Redis L1", hint: "Default Production · -74% Cost" },
  P2_HYBRID_L1_L2: { label: "P2 · + Qdrant L2 Semantic", hint: "Bilingual Paraphrase Cache" },
  P3_CLOUD_CASCADE: { label: "P3 · + Tier-2 3.5-Flash", hint: "Low-Confidence Escalation" },
  P0_NAIVE_CLOUD: { label: "P0 · Naive Cloud Baseline", hint: "No Fast Path / No Cache" },
};

export function formatIDR(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  const rounded = Math.round(val);
  const abs = Math.abs(rounded)
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${rounded < 0 ? "-" : ""}Rp ${abs}`;
}

export function formatUSD(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "$0.000000";
  return `$${val.toFixed(6)}`;
}

const BASE_PREFIX = (import.meta.env.BASE_URL || "/").replace(/\/+$/, "");

function prefixUploadsInTree<T>(node: T): T {
  if (!BASE_PREFIX || !node || typeof node !== "object") return node;
  if (Array.isArray(node)) return node.map((x) => prefixUploadsInTree(x)) as unknown as T;
  const obj = node as Record<string, unknown>;
  for (const k of Object.keys(obj)) {
    const v = obj[k];
    if (k === "image_url" && typeof v === "string" && v.startsWith("/uploads/")) {
      obj[k] = `${BASE_PREFIX}${v}`;
    } else if (v && typeof v === "object") {
      prefixUploadsInTree(v);
    }
  }
  return node;
}

export async function fetchMarketplaceState(companyId?: string): Promise<MarketplaceState> {
  const qs = companyId ? `?company_id=${encodeURIComponent(companyId)}` : "";
  const res = await fetch(`/api/marketplace/state${qs}`);
  if (!res.ok) throw new Error(`Failed to load marketplace (${res.status})`);
  return prefixUploadsInTree(await res.json());
}

export async function createRFQ(payload: {
  buyer_company_id: string;
  created_by_user_id: string;
  property_unit: string;
  delivery_location: string;
  category: string;
  closes_in_days?: number;
  closes_at?: string;
  image_url?: string;
  name: string;
  unit: string;
  quantity: number;
  current_price: number;
}): Promise<MarketplaceRFQ> {
  const res = await fetch("/api/marketplace/rfqs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `Create RFQ failed (${res.status})`);
  }
  return res.json();
}

export async function deleteRFQ(rfqId: string, companyId: string): Promise<void> {
  const res = await fetch(
    `/api/marketplace/rfqs/${encodeURIComponent(rfqId)}?company_id=${encodeURIComponent(companyId)}`,
    { method: "DELETE" }
  );
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `Delete request failed (${res.status})`);
  }
}

export async function submitQuote(
  rfqId: string,
  payload: {
    catalog_id?: string;
    supplier_company_id?: string;
    supplier_name: string;
    submitted_by_user_id?: string;
    source: "portal" | "whatsapp";
    product_name: string;
    pack_description: string;
    price: number;
    tax_mode?: "include" | "exclude";
    shipping_fee_idr?: number;
    moq_packs?: number;
    lead_time_days?: number;
    valid_days?: number;
    valid_until?: string;
    image_url?: string;
  }
): Promise<MarketplaceQuote> {
  const res = await fetch(`/api/marketplace/rfqs/${encodeURIComponent(rfqId)}/quotes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `Submit quote failed (${res.status})`);
  }
  return res.json();
}

export async function deleteQuote(rfqId: string, quoteId: string): Promise<void> {
  const res = await fetch(
    `/api/marketplace/rfqs/${encodeURIComponent(rfqId)}/quotes/${encodeURIComponent(quoteId)}`,
    { method: "DELETE" }
  );
  if (!res.ok) throw new Error(`Delete quote failed (${res.status})`);
}

export async function updateQuote(
  rfqId: string,
  quoteId: string,
  payload: {
    pack_description?: string;
    product_name?: string;
    price?: number;
    tax_mode?: "include" | "exclude";
    shipping_fee_idr?: number;
    moq_packs?: number;
    lead_time_days?: number;
    valid_until?: string;
  }
): Promise<MarketplaceQuote> {
  const res = await fetch(
    `/api/marketplace/rfqs/${encodeURIComponent(rfqId)}/quotes/${encodeURIComponent(quoteId)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }
  );
  if (!res.ok) throw new Error(`Update quote failed (${res.status})`);
  return res.json();
}

export async function reviseQuote(
  rfqId: string,
  quoteId: string,
  payload: {
    supplier_company_id: string;
    product_name?: string;
    pack_description?: string;
    price?: number;
    tax_mode?: "include" | "exclude";
    shipping_fee_idr?: number;
    moq_packs?: number;
    lead_time_days?: number;
    valid_days?: number;
    valid_until?: string;
    revision_note?: string;
    image_url?: string;
  }
): Promise<MarketplaceQuote> {
  const res = await fetch(
    `/api/marketplace/rfqs/${encodeURIComponent(rfqId)}/quotes/${encodeURIComponent(quoteId)}`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }
  );
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `Revise quote failed (${res.status})`);
  }
  return res.json();
}

export async function withdrawQuote(
  rfqId: string,
  quoteId: string,
  supplierCompanyId: string
): Promise<void> {
  const res = await fetch(
    `/api/marketplace/rfqs/${encodeURIComponent(rfqId)}/quotes/${encodeURIComponent(quoteId)}/withdraw`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ supplier_company_id: supplierCompanyId }),
    }
  );
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `Withdraw quote failed (${res.status})`);
  }
}

export async function awardRFQ(
  rfqId: string,
  supplierName: string,
  quoteId?: string,
  supplierCompanyId?: string,
  selectionReason?: string
): Promise<MarketplaceRFQ> {
  const res = await fetch(`/api/marketplace/rfqs/${encodeURIComponent(rfqId)}/award`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      supplier_name: supplierName,
      quote_id: quoteId,
      supplier_company_id: supplierCompanyId,
      selection_reason: selectionReason,
    }),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `Award supplier failed (${res.status})`);
  }
  return res.json();
}

export async function fetchNotifications(
  companyId: string
): Promise<{ notifications: NotificationItem[]; unread_count: number }> {
  const res = await fetch(`/api/notifications?company_id=${encodeURIComponent(companyId)}`);
  if (!res.ok) throw new Error(`Failed to load notifications (${res.status})`);
  return res.json();
}

export async function markNotificationRead(notifId: string): Promise<void> {
  await fetch(`/api/notifications/${encodeURIComponent(notifId)}/read`, { method: "POST" });
}

export async function markAllNotificationsRead(companyId: string): Promise<void> {
  await fetch(`/api/notifications/read-all?company_id=${encodeURIComponent(companyId)}`, {
    method: "POST",
  });
}

export async function createCatalogItem(payload: {
  supplier_company_id: string;
  created_by_user_id?: string;
  sku?: string;
  product_name: string;
  category?: string;
  pack_description: string;
  price: number;
  tax_mode?: "include" | "exclude";
  shipping_fee_idr?: number;
  moq?: number;
  lead_time_days?: number;
  stock_status?: "IN_STOCK" | "LOW_STOCK" | "PREORDER";
  image_url?: string;
}): Promise<SupplyCatalogItem> {
  const res = await fetch("/api/marketplace/catalog", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `Add supply product failed (${res.status})`);
  }
  return res.json();
}

export async function deleteCatalogItem(catalogId: string): Promise<void> {
  const res = await fetch(`/api/marketplace/catalog/${encodeURIComponent(catalogId)}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error(`Delete supply product failed (${res.status})`);
}

export async function updateCompanyRoles(
  companyId: string,
  roles: CompanyRole[]
): Promise<CompanyAccount> {
  const res = await fetch(`/api/marketplace/companies/${encodeURIComponent(companyId)}/roles`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ roles }),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `Role update failed (${res.status})`);
  }
  return res.json();
}

export async function uploadProductImage(file: File): Promise<string> {
  const dataUrl = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("Failed to read file"));
    reader.readAsDataURL(file);
  });
  const res = await fetch("/api/marketplace/upload", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ filename: file.name, data_url: dataUrl }),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `Image upload failed (${res.status})`);
  }
  const data = await res.json();
  return data.url as string;
}

export async function fetchFleetHealth(): Promise<FleetHealth> {
  const res = await fetch("/v1/health");
  if (!res.ok) throw new Error(`Health check failed (${res.status})`);
  return res.json();
}

export async function runPriceCheck(
  engine: EngineKey,
  profile: ArchProfile,
  clientItem: ClientItemInput,
  offers: SupplierOfferInput[],
  buyerCompanyId?: string
): Promise<PriceCheckResponse> {
  const res = await fetch(`/route/${engine}/v1/check`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Arch-Profile": profile,
    },
    body: JSON.stringify({
      buyer_company_id: buyerCompanyId,
      client_item: clientItem,
      offers,
      arch_profile: profile,
    }),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`API error (${res.status}): ${txt}`);
  }
  return res.json();
}

export async function runShadowCompare(
  profile: ArchProfile,
  clientItem: ClientItemInput,
  offers: SupplierOfferInput[],
  buyerCompanyId?: string
): Promise<ShadowCompareResponse> {
  const res = await fetch("/compare/check", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Arch-Profile": profile,
    },
    body: JSON.stringify({
      buyer_company_id: buyerCompanyId,
      client_item: clientItem,
      offers,
      arch_profile: profile,
    }),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`Shadow compare error (${res.status}): ${txt}`);
  }
  return res.json();
}

export async function listClarifications(
  engine: EngineKey,
  status: "OPEN" | "RESOLVED" = "OPEN"
): Promise<{ count: number; tickets: ClarificationTicket[] }> {
  const res = await fetch(`/route/${engine}/v1/clarifications?status=${status}&limit=50`);
  if (!res.ok) throw new Error(`Failed to fetch clarifications (${res.status})`);
  return res.json();
}

export async function resolveClarification(
  engine: EngineKey,
  ticketId: string,
  payload: {
    approved_match: "yes" | "no";
    human_answer: string;
    resolved_by: string;
  }
): Promise<Record<string, unknown>> {
  const res = await fetch(`/route/${engine}/v1/clarifications/${ticketId}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`Resolve failed (${res.status}): ${txt}`);
  }
  return res.json();
}

/** Strip internal cache/LLM/token engineering jargon from backend reason strings for business UI. */
export function humanizeReason(reason: string | null | undefined): string {
  if (!reason) return "";
  const lower = reason.toLowerCase();
  if (
    lower.includes("0-token") ||
    lower.includes("fast path") ||
    lower.includes("bilingual synonym") ||
    lower.includes("redis") ||
    lower.includes("l1 cache") ||
    lower.includes("qdrant")
  ) {
    return "Verified like-for-like product match — ready for price comparison.";
  }
  return reason
    .replace(/\s*\([^)]*(?:token|fast path|cache|redis|qdrant|llm)[^)]*\)/gi, "")
    .trim();
}

export interface EnrichedClarification {
  ticket: ClarificationTicket;
  rfq: MarketplaceRFQ;
  quote: MarketplaceQuote | undefined;
  suggestedPlaceholder: string;
}

/**
 * Join live PostgreSQL clarification tickets strictly to the active company's Buying RFQs
 * so each company only sees its own requests, enriched with real product photo, supplier,
 * price, outlet, and clickable RFQ link.
 */
export function matchClarificationsToCompanyRfqs(
  tickets: ClarificationTicket[],
  companyRfqs: MarketplaceRFQ[]
): EnrichedClarification[] {
  const out: EnrichedClarification[] = [];
  const seenRfqQuote = new Set<string>();

  for (const tk of tickets) {
    const clientSig = (tk.client_signature || tk.client_item_name || "").toLowerCase();
    const supSig = (tk.supplier_signature || tk.supplier_product_name || "").toLowerCase();

    for (const rfq of companyRfqs) {
      const itemName = rfq.client_item.name.toLowerCase();
      if (!clientSig.includes(itemName) && !itemName.includes(clientSig.split("(")[0].trim())) {
        continue;
      }

      // Find the matching quote inside this RFQ
      const matchedQuote = rfq.quotes.find((q) => {
        const qName = q.product_name.toLowerCase();
        const qPack = q.pack_description.toLowerCase();
        return (
          (supSig.includes(qName) || qName.includes(supSig.split("(")[0].trim())) &&
          (supSig.includes(qPack) || qPack.length > 0)
        );
      });

      const dedupeKey = `${rfq.rfq_id}::${matchedQuote?.quote_id || tk.question}`;
      if (seenRfqQuote.has(dedupeKey)) break;
      seenRfqQuote.add(dedupeKey);

      const hintPack = rfq.default_supplier_hint?.quick_fix_pack;
      const suggestedPlaceholder = hintPack
        ? `e.g., ${hintPack}`
        : "e.g., 1 dus isi 12 x 1L";

      out.push({
        ticket: tk,
        rfq,
        quote: matchedQuote,
        suggestedPlaceholder,
      });
      break;
    }
  }
  return out;
}
