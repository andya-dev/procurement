import type { MarketplaceQuote, MarketplaceRFQ, OfferEvaluationResult, TaxMode } from "./types";

export const PPN_RATE = 0.11;

export function isExpiredIso(iso?: string | null): boolean {
  if (!iso) return false;
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return false;
  return Date.now() > ts;
}

export function formatShortDate(iso?: string | null): string {
  if (!iso) return "No expiry";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return String(iso);
  return dt.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}

export interface EvaluatedLandedOffer {
  row: OfferEvaluationResult;
  quote: MarketplaceQuote | undefined;
  taxMode: TaxMode;
  shippingFee: number;
  moqPacks: number;
  leadTimeDays: number;
  validUntil: string | null;
  isExpired: boolean;
  baseUnitPrice: number | null;
  taxAddedPerUnit: number;
  shippingPerUnit: number;
  landedUnitPrice: number | null;
  diffIdr: number | null;
  diffPct: number | null;
  packsNeeded: number | null;
  moqExceeded: boolean;
  effectiveRank: number | null;
  hasCommercialAdjustment: boolean;
}

/**
 * Compute Effective Landed Net Unit Price (Normalized Pack + PPN 11% Normalization + Delivery/unit)
 * plus MOQ compliance and Quote Validity (TTL), then re-rank comparable non-expired offers.
 */
export function evaluateLandedOffers(
  results: OfferEvaluationResult[],
  rfq: MarketplaceRFQ
): EvaluatedLandedOffer[] {
  const qty = Math.max(1, rfq.client_item.quantity || 1);
  const baseline = rfq.client_item.current_price || 0;

  const items: EvaluatedLandedOffer[] = results.map((row) => {
    const quote = rfq.quotes[row.offer_index];
    const taxMode: TaxMode = quote?.tax_mode === "exclude" ? "exclude" : "include";
    const shippingFee = Math.max(0, Number(quote?.shipping_fee_idr || 0));
    const moqPacks = Math.max(1, Number(quote?.moq_packs || 1));
    const leadTimeDays = Math.max(0, Number(quote?.lead_time_days ?? 1));
    const validUntil = quote?.valid_until ?? null;
    const isExpired = isExpiredIso(validUntil);
    const baseUnitPrice = row.match === "yes" && row.converted_price_idr !== null
      ? Math.round(row.converted_price_idr)
      : null;

    if (baseUnitPrice === null) {
      return {
        row,
        quote,
        taxMode,
        shippingFee,
        moqPacks,
        leadTimeDays,
        validUntil,
        isExpired,
        baseUnitPrice: null,
        taxAddedPerUnit: 0,
        shippingPerUnit: 0,
        landedUnitPrice: null,
        diffIdr: null,
        diffPct: null,
        packsNeeded: null,
        moqExceeded: false,
        effectiveRank: null,
        hasCommercialAdjustment: false,
      };
    }

    const taxAddedPerUnit = taxMode === "exclude" ? Math.round(baseUnitPrice * PPN_RATE) : 0;
    const shippingPerUnit = Math.round(shippingFee / qty);
    const landedUnitPrice = baseUnitPrice + taxAddedPerUnit + shippingPerUnit;
    const diffIdr = baseline > 0 ? landedUnitPrice - baseline : null;
    const diffPct = baseline > 0 && diffIdr !== null ? (diffIdr / baseline) * 100 : null;

    const rawPrice = Number(quote?.price ?? row.supplier_price_idr ?? 0);
    const unitsPerPack = baseUnitPrice > 0 && rawPrice > 0 ? Math.max(0.01, rawPrice / baseUnitPrice) : 1;
    const packsNeeded = Math.max(1, Math.ceil(qty / unitsPerPack));
    const moqExceeded = moqPacks > packsNeeded;

    return {
      row,
      quote,
      taxMode,
      shippingFee,
      moqPacks,
      leadTimeDays,
      validUntil,
      isExpired,
      baseUnitPrice,
      taxAddedPerUnit,
      shippingPerUnit,
      landedUnitPrice,
      diffIdr,
      diffPct,
      packsNeeded,
      moqExceeded,
      effectiveRank: null,
      hasCommercialAdjustment: taxAddedPerUnit > 0 || shippingPerUnit > 0,
    };
  });

  // Rank comparable & NON-EXPIRED offers strictly by Effective Landed Net Unit Price
  const rankable = items
    .filter((i) => i.row.match === "yes" && i.landedUnitPrice !== null && !i.isExpired)
    .sort((a, b) => (a.landedUnitPrice! - b.landedUnitPrice!) || (a.row.offer_index - b.row.offer_index));

  rankable.forEach((item, idx) => {
    item.effectiveRank = idx + 1;
  });

  // Sort display order: Ranked (#1, #2, ...) -> Expired comparable -> Unsure -> Not a match
  return [...items].sort((a, b) => {
    const score = (x: EvaluatedLandedOffer) => {
      if (x.effectiveRank !== null) return x.effectiveRank;
      if (x.row.match === "yes" && x.isExpired) return 800;
      if (x.row.match === "unsure") return 900;
      return 999;
    };
    const sa = score(a);
    const sb = score(b);
    if (sa !== sb) return sa - sb;
    return a.row.offer_index - b.row.offer_index;
  });
}
