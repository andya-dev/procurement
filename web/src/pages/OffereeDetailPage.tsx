import React, { useEffect, useState } from "react";
import {
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Loader2,
  MessageSquarePlus,
  X,
} from "lucide-react";
import {
  awardRFQ,
  deleteQuote,
  formatIDR,
  humanizeReason,
  listClarifications,
  resolveClarification,
  runPriceCheck,
  submitQuote,
  updateQuote,
} from "../api";
import {
  evaluateLandedOffers,
  formatShortDate,
  isExpiredIso,
  type EvaluatedLandedOffer,
} from "../commercial";
import { ImageUploadField } from "../components/ImageUploadField";
import { QBreadcrumbs, QStatusBadge, QTrashIcon } from "../components/QCashPrimitives";
import type {
  ArchProfile,
  CompanyAccount,
  EngineKey,
  MarketplaceRFQ,
  OfferEvaluationResult,
  PriceCheckResponse,
  UserAccount,
} from "../types";

interface OffereeDetailPageProps {
  rfq: MarketplaceRFQ | undefined;
  activeUser: UserAccount;
  activeCompany: CompanyAccount;
  engine: EngineKey;
  profile: ArchProfile;
  onRefresh: () => Promise<void>;
  onTicketsChanged: () => void;
  navigate: (to: string) => void;
}

export const OffereeDetailPage: React.FC<OffereeDetailPageProps> = ({
  rfq,
  activeUser,
  engine,
  profile,
  onRefresh,
  onTicketsChanged,
  navigate,
}) => {
  const [loading, setLoading] = useState(false);
  const [awarding, setAwarding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PriceCheckResponse | null>(null);
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});
  const [inlineResolveIdx, setInlineResolveIdx] = useState<number | null>(null);
  const [inlinePackInput, setInlinePackInput] = useState<string>("");
  const [inlineSaving, setInlineSaving] = useState(false);

  // Confirm Supplier Selection Modal (allows selecting ANY comparable supplier: #1, #2, #3...)
  const [awardCandidate, setAwardCandidate] = useState<{
    supplierName: string;
    supplierCompanyId?: string;
    quoteId?: string;
    rank: number | null;
    unitPrice: number;
    packDesc: string;
    rawPrice: number;
  } | null>(null);
  const [awardReason, setAwardReason] = useState("");

  const [waModalOpen, setWaModalOpen] = useState(false);
  const [waSubmitting, setWaSubmitting] = useState(false);
  const [waErr, setWaErr] = useState<string | null>(null);
  const [waForm, setWaForm] = useState({
    supplier_name: "",
    product_name: rfq?.client_item.name || "",
    pack_description: rfq?.client_item.unit || "1 L",
    price: rfq?.client_item.current_price || 0,
    tax_mode: "include" as "include" | "exclude",
    shipping_fee_idr: 0,
    moq_packs: 1,
    lead_time_days: 1,
    valid_days: 7,
    image_url: "",
  });

  useEffect(() => {
    if (rfq) {
      setWaForm({
        supplier_name: "",
        product_name: rfq.client_item.name,
        pack_description: rfq.client_item.unit,
        price: rfq.client_item.current_price ?? 0,
        tax_mode: "include",
        shipping_fee_idr: 0,
        moq_packs: 1,
        lead_time_days: 1,
        valid_days: 7,
        image_url: "",
      });
    }
  }, [rfq?.rfq_id]);

  async function runComparison(currentRfq: MarketplaceRFQ) {
    if (currentRfq.quotes.length === 0) {
      setResult(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const resp = await runPriceCheck(
        engine,
        profile,
        {
          ...currentRfq.client_item,
          buyer_company_id: currentRfq.buyer_company_id,
        },
        currentRfq.quotes.map((q) => ({
          supplier_name: q.supplier_name,
          supplier_company_id: q.supplier_company_id,
          product_name: q.product_name,
          pack_description: q.pack_description,
          price: q.price,
        })),
        currentRfq.buyer_company_id
      );
      setResult(resp);
      onTicketsChanged();
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : "Failed to compare quotes.");
    } finally {
      setLoading(false);
    }
  }

  const quotesSignature = rfq
    ? rfq.quotes
        .map(
          (q) =>
            `${q.quote_id}:${q.price}:${q.pack_description}:${q.revision_count ?? 1}:${q.tax_mode ?? "include"}:${q.shipping_fee_idr ?? 0}:${q.valid_until ?? ""}`
        )
        .join("|")
    : "";

  useEffect(() => {
    if (rfq) {
      runComparison(rfq);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rfq?.rfq_id, quotesSignature, engine, profile]);

  async function handleLogOfflineQuote(e: React.FormEvent) {
    e.preventDefault();
    if (!rfq) return;
    setWaSubmitting(true);
    setWaErr(null);
    try {
      await submitQuote(rfq.rfq_id, {
        supplier_name: waForm.supplier_name.trim() || "WhatsApp Supplier",
        submitted_by_user_id: activeUser.user_id,
        source: "whatsapp",
        product_name: waForm.product_name,
        pack_description: waForm.pack_description,
        price: Number(waForm.price) || 0,
        tax_mode: waForm.tax_mode,
        shipping_fee_idr: Number(waForm.shipping_fee_idr) || 0,
        moq_packs: Math.max(1, Number(waForm.moq_packs) || 1),
        lead_time_days: Math.max(0, Number(waForm.lead_time_days) || 0),
        valid_days: Math.max(1, Number(waForm.valid_days) || 7),
        image_url: waForm.image_url || undefined,
      });
      await onRefresh();
      setWaModalOpen(false);
    } catch (ex) {
      setWaErr(ex instanceof Error ? ex.message : "Failed to log offline quote");
    } finally {
      setWaSubmitting(false);
    }
  }

  async function handleDeleteQuote(quoteId: string) {
    if (!rfq) return;
    await deleteQuote(rfq.rfq_id, quoteId);
    await onRefresh();
  }

  async function handleInlineResolve(
    row: OfferEvaluationResult,
    origQuoteId: string | undefined,
    decision: "yes" | "no"
  ) {
    if (!rfq) return;
    setInlineSaving(true);
    setError(null);
    try {
      const answer =
        inlinePackInput.trim() ||
        (decision === "yes"
          ? rfq.default_supplier_hint?.quick_fix_pack || "1 dus isi 12 x 1L"
          : "Confirmed not a matching product.");

      // Resolve any matching open clarification ticket in PostgreSQL
      try {
        const open = await listClarifications(engine, "OPEN");
        const matchTk = (open.tickets ?? []).find(
          (tk) =>
            (tk.question || "").trim().toLowerCase() ===
              (row.clarification_question || "").trim().toLowerCase() ||
            (tk.supplier_signature || "")
              .toLowerCase()
              .includes((row.product_name || "").toLowerCase())
        );
        if (matchTk) {
          await resolveClarification(engine, matchTk.ticket_id, {
            approved_match: decision,
            human_answer: answer,
            resolved_by: activeUser.full_name,
          });
        }
      } catch {
        // non-fatal if ticket already resolved
      }

      // If buyer confirmed exact pack size (e.g. "1 dus isi 12 x 1L"), update quote so it re-ranks live!
      if (decision === "yes" && origQuoteId && !origQuoteId.startsWith("CAT-")) {
        await updateQuote(rfq.rfq_id, origQuoteId, { pack_description: answer });
      }

      setInlineResolveIdx(null);
      setInlinePackInput("");
      await onRefresh();
      await runComparison(rfq);
      onTicketsChanged();
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : "Failed to save confirmation.");
    } finally {
      setInlineSaving(false);
    }
  }

  async function handleConfirmAward() {
    if (!rfq || !awardCandidate) return;
    setAwarding(true);
    setError(null);
    try {
      await awardRFQ(
        rfq.rfq_id,
        awardCandidate.supplierName,
        awardCandidate.quoteId,
        awardCandidate.supplierCompanyId,
        awardReason.trim() || undefined
      );
      setAwardCandidate(null);
      setAwardReason("");
      await onRefresh();
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : "Failed to select supplier");
    } finally {
      setAwarding(false);
    }
  }

  if (!rfq) {
    return (
      <div>
        <QBreadcrumbs
          items={[
            { label: "Procurement" },
            { label: "Offeree", to: "/procurement/offeree" },
            { label: "Not Found" },
          ]}
          navigate={navigate}
        />
        <div className="q-card p-10 text-center">
          <div className="text-[15px] font-bold text-[#292929]">
            Request not found for this company.
          </div>
          <button
            type="button"
            onClick={() => navigate("/procurement/offeree")}
            className="q-btn-primary mt-4"
          >
            Back to Offeree Requests
          </button>
        </div>
      </div>
    );
  }

  const evaluatedOffers: EvaluatedLandedOffer[] = result
    ? evaluateLandedOffers(result.results, rfq)
    : [];

  const winnerOffer = evaluatedOffers.find(
    (item) => item.effectiveRank === 1 && item.landedUnitPrice !== null && !item.isExpired
  );
  const conclusion = result?.conclusion;
  const effectiveMonthlySavings =
    winnerOffer && winnerOffer.diffIdr !== null && winnerOffer.diffIdr < 0
      ? Math.round(-winnerOffer.diffIdr * rfq.client_item.quantity)
      : 0;
  const hasSavings = Boolean(winnerOffer && effectiveMonthlySavings > 0);
  const rfqDeadlinePassed = Boolean(rfq.is_deadline_passed || isExpiredIso(rfq.closes_at));

  const comparablePrices = evaluatedOffers
    .filter((item) => item.row.match === "yes" && item.landedUnitPrice !== null)
    .map((item) => item.landedUnitPrice as number);
  const baselinePrice = rfq.client_item.current_price ?? 0;
  const scaleMax = Math.max(
    1,
    baselinePrice * 1.35,
    ...comparablePrices.map((p) => (baselinePrice > 0 ? Math.min(p * 1.15, baselinePrice * 2.2) : p * 1.25))
  );
  const baselinePct = baselinePrice > 0
    ? Math.min(90, Math.max(15, (baselinePrice / scaleMax) * 100))
    : 0;

  return (
    <div className="space-y-5">
      {/* Q-Cash Breadcrumbs + Pure Business Action Row */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <QBreadcrumbs
          items={[
            { label: "Procurement" },
            { label: "Buying", to: "/buying" },
            { label: rfq.rfq_id },
          ]}
          navigate={navigate}
        />

        <div className="flex flex-wrap items-center gap-2.5">
          {rfq.status !== "AWARDED" && !rfqDeadlinePassed && (
            <button
              type="button"
              onClick={() => setWaModalOpen(true)}
              className="q-btn-secondary"
            >
              <MessageSquarePlus className="h-4 w-4" />
              Add WhatsApp quote
            </button>
          )}

          {rfq.status === "AWARDED" ? (
            <QStatusBadge variant="success" className="!px-3.5 !py-2 !text-[13px]">
              <CheckCircle2 className="h-4 w-4" />
              Awarded: {rfq.awarded_supplier_name}
            </QStatusBadge>
          ) : (
            winnerOffer && winnerOffer.landedUnitPrice !== null && (
              <button
                type="button"
                onClick={() => {
                  const wq = winnerOffer.quote;
                  setAwardCandidate({
                    supplierName:
                      wq?.supplier_name ||
                      winnerOffer.row.supplier_name ||
                      winnerOffer.row.product_name,
                    supplierCompanyId: wq?.supplier_company_id,
                    quoteId: wq?.quote_id,
                    rank: winnerOffer.effectiveRank ?? 1,
                    unitPrice: winnerOffer.landedUnitPrice!,
                    packDesc: winnerOffer.row.pack_description,
                    rawPrice: wq?.price ?? winnerOffer.row.supplier_price_idr ?? 0,
                  });
                  setAwardReason("");
                }}
                className="q-btn-primary"
              >
                <CheckCircle2 className="h-4 w-4" />
                Select #1 Recommended
              </button>
            )
          )}
        </div>
      </div>

      {/* Request Baseline Header Card with Product Photo */}
      <div className="q-card flex flex-col justify-between gap-5 p-6 md:flex-row md:items-center">
        <div className="flex items-center gap-4">
          <img
            src={rfq.image_url || "/uploads/seed_coffee.jpg"}
            alt=""
            className="h-16 w-16 shrink-0 rounded-[10px] border border-[#EAEBEB] object-cover"
          />
          <div>
            <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
              <span className="font-mono font-bold text-[#006CC7]">{rfq.rfq_id}</span>
              <span className="text-[#D3D4D4]">·</span>
              <span className="text-[#777777]">{rfq.property_unit}</span>
              {rfq.closes_at && rfq.status !== "AWARDED" && (
                <>
                  <span className="text-[#D3D4D4]">·</span>
                  <QStatusBadge variant={rfqDeadlinePassed ? "danger" : "neutral"}>
                    {rfqDeadlinePassed
                      ? `Deadline closed (${formatShortDate(rfq.closes_at)})`
                      : `Closes ${formatShortDate(rfq.closes_at)}`}
                  </QStatusBadge>
                </>
              )}
            </div>
            <h1 className="mt-0.5 font-display text-[22px] font-bold leading-[30px] text-[#292929]">
              {rfq.client_item.name}
            </h1>
            <div className="mt-1.5 flex flex-wrap items-center gap-4 text-[13px] text-[#666666]">
              <span>
                Unit: <strong className="font-mono text-[#292929]">{rfq.client_item.unit}</strong>
              </span>
              <span>
                Monthly Qty:{" "}
                <strong className="tabular-nums text-[#292929]">{rfq.client_item.quantity}</strong>
              </span>
              <span>
                Current Invoice:{" "}
                <strong className="tabular-nums text-[#292929]">
                  {rfq.client_item.current_price != null && rfq.client_item.current_price > 0
                    ? `${formatIDR(rfq.client_item.current_price)} / ${rfq.client_item.unit}`
                    : "No baseline price"}
                </strong>
              </span>
            </div>
          </div>
        </div>

        <div className="border-t border-[#EAEBEB] pt-3 md:border-t-0 md:border-l md:pt-0 md:pl-6 md:text-right">
          <div className="text-[12px] font-medium text-[#777777]">Current Monthly Spend</div>
          <div className="tabular-nums mt-0.5 font-display text-[24px] font-bold text-[#292929]">
            {rfq.client_item.current_price != null && rfq.client_item.current_price > 0
              ? formatIDR(rfq.client_item.current_price * rfq.client_item.quantity)
              : "No baseline"}
          </div>
          <div className="mt-1 text-[12px] text-[#777777]">
            {rfq.quotes.length} {rfq.quotes.length === 1 ? "quote" : "quotes"} received
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-[10px] border border-[#F6B7B7] bg-[#FCE7E7] px-5 py-3 text-[13px] font-semibold text-[#E41F1F]">
          {error}
        </div>
      )}

      {/* Decision Banner + Incoming Supplier Quotes */}
      {rfq.quotes.length === 0 ? (
        <div className="q-card p-12 text-center">
          <div className="text-[15px] font-bold text-[#292929]">
            No supplier quotes received yet
          </div>
          <p className="mx-auto mt-1.5 max-w-md text-[13px] text-[#777777]">
            External suppliers can submit quotes from <strong>Procurement → Supplier</strong>, or
            you can click <strong>Log WhatsApp / offline quote</strong> above.
          </p>
        </div>
      ) : (
        <div className="q-card overflow-hidden">
          {/* Calm Business Decision Top Band */}
          {result && (
            <div className="flex flex-col justify-between gap-4 border-b border-[#EAEBEB] bg-[#F8F9F9] px-6 py-5 sm:flex-row sm:items-end">
              <div>
                <div className="text-[12.5px] font-medium text-[#777777]">
                  {hasSavings
                    ? "Recommended supplier (Landed Net · Incl. PPN 11%)"
                    : conclusion?.status === "PENDING_CLARIFICATION"
                    ? "Action needed before ranking"
                    : winnerOffer
                    ? "Keep current supplier"
                    : "No valid matching offer"}
                </div>
                <h2 className="mt-0.5 font-display text-[22px] font-bold text-[#292929]">
                  {hasSavings && winnerOffer
                    ? winnerOffer.quote?.supplier_name ||
                      winnerOffer.row.supplier_name ||
                      winnerOffer.row.product_name
                    : conclusion?.status === "PENDING_CLARIFICATION"
                    ? "Ask supplier to confirm pack size"
                    : winnerOffer
                    ? "Your current price is still lowest"
                    : "No active comparable quotes"}
                </h2>
                <p className="mt-1 text-[13px] text-[#525252]">
                  {hasSavings && winnerOffer && winnerOffer.landedUnitPrice !== null
                    ? `${formatIDR(winnerOffer.landedUnitPrice)} landed per ${rfq.client_item.unit} vs your current ${formatIDR(rfq.client_item.current_price ?? 0)} (${winnerOffer.diffPct?.toFixed(1)}%)`
                    : conclusion?.status === "PENDING_CLARIFICATION"
                    ? "Pack size details are needed before comparing unit prices."
                    : rfq.client_item.current_price != null && rfq.client_item.current_price > 0
                    ? `Baseline invoice price: ${formatIDR(rfq.client_item.current_price)} per ${rfq.client_item.unit}.`
                    : "No baseline invoice price provided — showing normalized supplier unit prices."}
                </p>
              </div>

              {hasSavings && effectiveMonthlySavings > 0 ? (
                <div className="shrink-0 sm:text-right">
                  <div className="text-[12px] font-semibold text-[#1D8348]">Estimated savings</div>
                  <div className="tabular-nums font-display text-[28px] font-bold leading-tight text-[#27AE60]">
                    {formatIDR(effectiveMonthlySavings)}
                    <span className="text-[14px] font-medium text-[#777777]">/mo</span>
                  </div>
                </div>
              ) : null}
            </div>
          )}

          {/* Incoming Quotes List */}
          <div className="divide-y divide-[#EAEBEB]">
            {loading && !result ? (
              <div className="flex items-center justify-center gap-2 py-14 text-[13px] text-[#777777]">
                <Loader2 className="h-4 w-4 animate-spin text-[#006CC7]" />
                Normalizing and comparing incoming quotes...
              </div>
            ) : (
              evaluatedOffers.map((item) => {
                const { row, quote: origQuote } = item;
                const isOpen = !!expanded[row.offer_index];
                const supName = origQuote?.supplier_name || row.supplier_name || "Supplier";
                const source = origQuote?.source || "portal";
                const cheaper = (item.diffIdr ?? 0) <= 0;
                const revCount = origQuote?.revision_count ?? 1;

                return (
                  <div
                    key={origQuote?.quote_id || row.offer_index}
                    className={`px-6 py-4.5 ${item.isExpired ? "bg-[#F8F9F9]/70 opacity-80" : ""}`}
                  >
                    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                      {/* Left: Product Photo + Supplier + Source + Commercial Terms */}
                      <div className="flex min-w-0 items-start gap-3.5">
                        <img
                          src={origQuote?.image_url || rfq.image_url || "/uploads/seed_coffee.jpg"}
                          alt=""
                          className="h-12 w-12 shrink-0 rounded-[8px] border border-[#EAEBEB] object-cover"
                        />
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            {item.effectiveRank === 1 && (
                              <span className="rounded-[6px] bg-[#E1F8EB] px-1.5 py-0.5 font-mono text-[11.5px] font-bold text-[#1D8348]">
                                #1
                              </span>
                            )}
                            {item.effectiveRank && item.effectiveRank > 1 && (
                              <span className="font-mono text-[12px] font-semibold text-[#929393]">
                                #{item.effectiveRank}
                              </span>
                            )}
                            <span
                              className={`text-[14.5px] font-bold ${
                                row.match === "no" || item.isExpired
                                  ? "text-[#A3A3A3] line-through"
                                  : "text-[#292929]"
                              }`}
                            >
                              {supName}
                            </span>
                            <QStatusBadge
                              variant={
                                source === "catalog"
                                  ? "info"
                                  : source === "portal"
                                  ? "orange"
                                  : "success"
                              }
                            >
                              {source === "catalog"
                                ? "Catalog"
                                : source === "portal"
                                ? "Supplier Quote"
                                : "WhatsApp"}
                            </QStatusBadge>
                            {item.taxMode === "exclude" && (
                              <QStatusBadge variant="warning">Excl. PPN (+11%)</QStatusBadge>
                            )}
                            {item.moqExceeded && (
                              <QStatusBadge variant="warning">
                                MOQ {item.moqPacks} packs (need {item.packsNeeded})
                              </QStatusBadge>
                            )}
                            {item.isExpired && (
                              <QStatusBadge variant="danger">Expired</QStatusBadge>
                            )}
                            {revCount > 1 && (
                              <QStatusBadge variant="neutral">v{revCount}</QStatusBadge>
                            )}
                          </div>
                          <div className="mt-1 text-[13px] text-[#666666]">
                            {row.product_name} ·{" "}
                            <span className="font-mono font-medium text-[#292929]">
                              {row.pack_description}
                            </span>{" "}
                            ({formatIDR(origQuote?.price ?? row.supplier_price_idr)})
                          </div>
                          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11.5px] text-[#777777]">
                            <span>{item.taxMode === "exclude" ? "Excl. PPN 11%" : "Incl. PPN 11%"}</span>
                            <span>·</span>
                            <span>
                              {item.shippingFee > 0
                                ? `Delivery +${formatIDR(item.shippingFee)}`
                                : "Free delivery"}
                            </span>
                            <span>·</span>
                            <span>Lead time H+{item.leadTimeDays}</span>
                            <span>·</span>
                            <span>MOQ {item.moqPacks} pack{item.moqPacks > 1 ? "s" : ""}</span>
                            {item.validUntil && (
                              <>
                                <span>·</span>
                                <span className={item.isExpired ? "font-semibold text-[#E41F1F]" : ""}>
                                  {item.isExpired ? "Expired" : "Valid until"}{" "}
                                  {formatShortDate(item.validUntil)}
                                </span>
                              </>
                            )}
                          </div>
                        </div>
                      </div>

                      {/* Right: Effective Landed Net Price + Select Supplier (ANY non-expired comparable!) + Delete */}
                      <div className="flex shrink-0 items-center gap-3 sm:text-right">
                        <div>
                          {row.match === "yes" && item.landedUnitPrice !== null ? (
                            <>
                              <div className="tabular-nums font-display text-[18px] font-bold leading-none text-[#292929]">
                                {formatIDR(item.landedUnitPrice)}
                              </div>
                              {item.diffPct !== null && (
                                <div
                                  className={`tabular-nums mt-1 font-mono text-[12px] font-semibold ${
                                    cheaper ? "text-[#1D8348]" : "text-[#E41F1F]"
                                  }`}
                                >
                                  {item.diffPct > 0 ? "+" : ""}
                                  {item.diffPct.toFixed(1)}% landed
                                </div>
                              )}
                            </>
                          ) : row.match === "unsure" ? (
                            <QStatusBadge variant="warning">Needs pack info</QStatusBadge>
                          ) : (
                            <QStatusBadge variant="danger">Different product</QStatusBadge>
                          )}
                        </div>

                        {/* Allow Buyer to select ANY valid, non-expired comparable supplier (#1, #2, #3...) */}
                        {row.match === "yes" && item.landedUnitPrice !== null && (
                          rfq.status === "AWARDED" ? (
                            (rfq.awarded_quote_id && rfq.awarded_quote_id === origQuote?.quote_id) ||
                            (!rfq.awarded_quote_id && rfq.awarded_supplier_name === supName) ? (
                              <QStatusBadge variant="success">
                                <Check className="h-3.5 w-3.5" />
                                Selected
                              </QStatusBadge>
                            ) : null
                          ) : item.isExpired ? (
                            <button
                              type="button"
                              disabled
                              title="Quotation has expired"
                              className="q-btn-secondary !cursor-not-allowed !px-3.5 !py-1.5 !text-[12.5px] opacity-50"
                            >
                              Expired
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => {
                                setAwardCandidate({
                                  supplierName: supName,
                                  supplierCompanyId: origQuote?.supplier_company_id,
                                  quoteId: origQuote?.quote_id,
                                  rank: item.effectiveRank ?? null,
                                  unitPrice: item.landedUnitPrice!,
                                  packDesc: row.pack_description,
                                  rawPrice: origQuote?.price ?? row.supplier_price_idr ?? 0,
                                });
                                setAwardReason("");
                              }}
                              className={
                                item.effectiveRank === 1
                                  ? "q-btn-primary !px-3.5 !py-1.5 !text-[12.5px]"
                                  : "q-btn-secondary !px-3.5 !py-1.5 !text-[12.5px]"
                              }
                            >
                              Select
                            </button>
                          )
                        )}

                        {origQuote && origQuote.source !== "catalog" && rfq.status !== "AWARDED" && (
                          <button
                            type="button"
                            onClick={() => handleDeleteQuote(origQuote.quote_id)}
                            title="Remove quote"
                            className="cursor-pointer rounded-[6px] p-1.5 text-[#B5B6B6] transition-colors hover:bg-[#FCE7E7] hover:text-[#E84040]"
                          >
                            <QTrashIcon className="h-4 w-4" />
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Clean Visual Price Bar (based on Effective Landed Net Price) */}
                    {row.match === "yes" && item.landedUnitPrice !== null && (
                      <div className="relative mt-3 h-2 w-full overflow-hidden rounded-full bg-[#EAEBEB]">
                        <div
                          className="pointer-events-none absolute top-0 bottom-0 z-10 w-[2px] bg-[#292929]/55"
                          style={{ left: `${baselinePct}%` }}
                        />
                        <div
                          className={`h-full rounded-full ${
                            item.isExpired
                              ? "bg-[#B5B6B6]"
                              : cheaper
                              ? "bg-[#27AE60]"
                              : "bg-[#E84040]"
                          }`}
                          style={{
                            width: `${Math.min(
                              100,
                              Math.max(8, (item.landedUnitPrice / scaleMax) * 100)
                            )}%`,
                          }}
                        />
                      </div>
                    )}

                    {/* Inline Clarification Prompt — Resolve Directly Inside Buying */}
                    {row.clarification_question && (
                      <div className="mt-3 rounded-[8px] border border-[#FAEBBC] bg-[#FDF8E9] px-4 py-3 text-[13px]">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <span className="font-medium text-[#292929]">
                            {row.clarification_question}
                          </span>
                          {inlineResolveIdx !== row.offer_index && (
                            <button
                              type="button"
                              onClick={() => {
                                setInlineResolveIdx(row.offer_index);
                                setInlinePackInput(
                                  rfq.default_supplier_hint?.quick_fix_pack || ""
                                );
                              }}
                              className="q-btn-primary !px-3.5 !py-1.5 !text-[12px]"
                            >
                              Confirm pack size
                            </button>
                          )}
                        </div>

                        {inlineResolveIdx === row.offer_index && (
                          <div className="mt-3 flex flex-col gap-2.5 border-t border-[#FAEBBC] pt-3 sm:flex-row sm:items-center">
                            <input
                              type="text"
                              value={inlinePackInput}
                              onChange={(e) => setInlinePackInput(e.target.value)}
                              placeholder="Enter confirmed pack size (e.g., 1 dus isi 12 x 1L)"
                              className="field-input h-9 flex-1 bg-white px-3 font-mono text-[12.5px]"
                            />
                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                disabled={inlineSaving}
                                onClick={() =>
                                  handleInlineResolve(row, origQuote?.quote_id, "yes")
                                }
                                className="q-btn-primary !px-3.5 !py-1.5 !text-[12px]"
                              >
                                {inlineSaving ? (
                                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                ) : (
                                  <Check className="h-3.5 w-3.5" />
                                )}
                                Save &amp; re-rank
                              </button>
                              <button
                                type="button"
                                disabled={inlineSaving}
                                onClick={() =>
                                  handleInlineResolve(row, origQuote?.quote_id, "no")
                                }
                                className="q-btn-secondary !px-3 !py-1.5 !text-[12px]"
                              >
                                Not a match
                              </button>
                              <button
                                type="button"
                                onClick={() => setInlineResolveIdx(null)}
                                className="cursor-pointer rounded-[6px] p-1 text-[#777777] hover:bg-white"
                                title="Cancel"
                              >
                                <X className="h-4 w-4" />
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    )}

                    {/* Quiet On-Demand Math & Audit Drawer */}
                    <div className="mt-2.5 flex items-center justify-between">
                      <span className="truncate text-[12px] text-[#777777]">
                        {row.match === "no"
                          ? humanizeReason(row.reason)
                          : row.flags.includes("different_size") && row.match === "yes"
                          ? `Normalized from ${row.pack_description} to ${rfq.client_item.unit}`
                          : row.flags.includes("price_looks_like_error")
                          ? "Price looks unusually high for this unit"
                          : ""}
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          setExpanded((prev) => ({ ...prev, [row.offer_index]: !isOpen }))
                        }
                        className="inline-flex shrink-0 cursor-pointer items-center gap-1 text-[12px] font-medium text-[#006CC7] hover:text-[#00549B]"
                      >
                        {isOpen ? "Hide breakdown" : "Price breakdown"}
                        {isOpen ? (
                          <ChevronUp className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronDown className="h-3.5 w-3.5" />
                        )}
                      </button>
                    </div>

                    {isOpen && (
                      <div className="mt-3 space-y-2.5 border-t border-[#EAEBEB] pt-3 text-[12.5px] text-[#525252]">
                        <p>{humanizeReason(row.reason)}</p>
                        <div className="grid grid-cols-1 gap-2 rounded-[8px] border border-[#EAEBEB] bg-[#F8F9F9] p-3 font-mono text-[12px] sm:grid-cols-2">
                          <div>
                            <span className="text-[#929393]">Pack math: </span>
                            <span className="text-[#292929]">
                              {row.trace?.conversion_formula || "Direct unit price"}
                            </span>
                          </div>
                          <div>
                            <span className="text-[#929393]">Quoted pack: </span>
                            <span className="text-[#292929]">
                              {row.pack_description} ·{" "}
                              {formatIDR(origQuote?.price ?? row.supplier_price_idr)}
                            </span>
                          </div>
                          {item.baseUnitPrice !== null && (
                            <>
                              <div>
                                <span className="text-[#929393]">PPN 11%: </span>
                                <span className="text-[#292929]">
                                  {item.taxMode === "exclude"
                                    ? `+${formatIDR(item.taxAddedPerUnit)}/${rfq.client_item.unit} (Excl. PPN normalized)`
                                    : "Already included"}
                                </span>
                              </div>
                              <div>
                                <span className="text-[#929393]">Delivery / unit: </span>
                                <span className="text-[#292929]">
                                  {item.shippingFee > 0
                                    ? `+${formatIDR(item.shippingPerUnit)} (${formatIDR(item.shippingFee)} ÷ ${rfq.client_item.quantity})`
                                    : "Rp 0 (Free delivery)"}
                                </span>
                              </div>
                            </>
                          )}
                        </div>
                        {origQuote?.revisions && origQuote.revisions.length > 0 && (
                          <div className="rounded-[8px] border border-[#EAEBEB] bg-white p-3 text-[12px]">
                            <div className="font-semibold text-[#292929]">
                              Supplier Revision History ({origQuote.revisions.length})
                            </div>
                            <div className="mt-1.5 space-y-1">
                              {origQuote.revisions.map((rev) => (
                                <div key={rev.revision} className="text-[#666666]">
                                  <span className="font-mono font-semibold text-[#292929]">
                                    v{rev.revision}
                                  </span>{" "}
                                  · {rev.pack_description} · {formatIDR(rev.price)}
                                  {rev.note ? ` — "${rev.note}"` : ""}
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* Modal: Confirm Supplier Selection (supports #1 or any non-lowest supplier with audit reason) */}
      {awardCandidate && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#292929]/40 p-4 backdrop-blur-[1px]"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setAwardCandidate(null);
          }}
        >
          <div className="q-elev-3 w-full max-w-md overflow-hidden rounded-[12px] border border-[#EAEBEB] bg-white">
            <div className="flex items-center justify-between border-b border-[#EAEBEB] px-6 py-4">
              <div>
                <h2 className="font-display text-[18px] font-bold text-[#292929]">
                  Confirm Supplier Selection
                </h2>
                <p className="mt-0.5 text-[12px] text-[#777777]">
                  {rfq.rfq_id} · {rfq.client_item.name}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setAwardCandidate(null)}
                className="cursor-pointer rounded-[6px] p-1 text-[#777777] hover:bg-[#F8F9F9]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-4 p-6">
              <div className="rounded-[8px] border border-[#EAEBEB] bg-[#F8F9F9] p-4 text-[13px]">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-[#292929]">{awardCandidate.supplierName}</span>
                  {awardCandidate.rank && (
                    <QStatusBadge variant={awardCandidate.rank === 1 ? "success" : "info"}>
                      Rank #{awardCandidate.rank}
                    </QStatusBadge>
                  )}
                </div>
                <div className="mt-1.5 text-[#525252]">
                  {formatIDR(awardCandidate.unitPrice)} / {rfq.client_item.unit} ({awardCandidate.packDesc} ·{" "}
                  {formatIDR(awardCandidate.rawPrice)})
                </div>
                <div className="tabular-nums mt-1 font-semibold text-[#292929]">
                  Est. Monthly Total:{" "}
                  {formatIDR(awardCandidate.unitPrice * rfq.client_item.quantity)}
                </div>
              </div>

              {awardCandidate.rank && awardCandidate.rank > 1 && (
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Reason for choosing non-lowest offer (optional)
                  </label>
                  <input
                    type="text"
                    value={awardReason}
                    onChange={(e) => setAwardReason(e.target.value)}
                    placeholder="e.g., Faster next-day delivery, lower MOQ, preferred vendor"
                    className="field-input h-10 px-3.5 text-[13px]"
                  />
                </div>
              )}

              <p className="text-[12px] text-[#777777]">
                Once confirmed, this request moves to <strong>Awarded</strong>, locks against
                further quote edits, and notifies the selected supplier.
              </p>
            </div>

            <div className="flex items-center justify-end gap-2.5 border-t border-[#EAEBEB] bg-[#F8F9F9] px-6 py-3.5">
              <button
                type="button"
                onClick={() => setAwardCandidate(null)}
                className="q-btn-secondary"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={awarding}
                onClick={handleConfirmAward}
                className="q-btn-primary"
              >
                {awarding ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <CheckCircle2 className="h-4 w-4" />
                )}
                Confirm Award
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Log WhatsApp / Offline Quote with Photo Upload */}
      {waModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#292929]/40 p-4 backdrop-blur-[1px]"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setWaModalOpen(false);
          }}
        >
          <form
            onSubmit={handleLogOfflineQuote}
            className="q-elev-3 w-full max-w-lg overflow-hidden rounded-[12px] border border-[#EAEBEB] bg-white"
          >
            <div className="flex items-center justify-between border-b border-[#EAEBEB] px-6 py-4">
              <div>
                <h2 className="font-display text-[18px] font-bold text-[#292929]">
                  Log WhatsApp / Offline Quote
                </h2>
                <p className="mt-0.5 text-[12px] text-[#777777]">
                  Record a supplier quote received via WhatsApp, email, or paper pricelist
                </p>
              </div>
              <button
                type="button"
                onClick={() => setWaModalOpen(false)}
                className="cursor-pointer rounded-[6px] p-1 text-[#777777] hover:bg-[#F8F9F9] hover:text-[#292929]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-4 p-6">
              <ImageUploadField
                label="Supplier Product / Pricelist Photo"
                value={waForm.image_url}
                onChange={(url) => setWaForm({ ...waForm, image_url: url })}
              />

              <div>
                <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                  External Supplier Name <span className="text-[#E84040]">*</span>
                </label>
                <input
                  required
                  type="text"
                  value={waForm.supplier_name}
                  onChange={(e) => setWaForm({ ...waForm, supplier_name: e.target.value })}
                  placeholder="e.g., UD Gianyar Wholesale"
                  className="field-input h-10 px-3.5"
                />
              </div>

              <div>
                <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                  Quoted Product Name <span className="text-[#E84040]">*</span>
                </label>
                <input
                  required
                  type="text"
                  value={waForm.product_name}
                  onChange={(e) => setWaForm({ ...waForm, product_name: e.target.value })}
                  className="field-input h-10 px-3.5"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Pack Wording <span className="text-[#E84040]">*</span>
                  </label>
                  <input
                    required
                    type="text"
                    value={waForm.pack_description}
                    onChange={(e) => setWaForm({ ...waForm, pack_description: e.target.value })}
                    placeholder="e.g., 1 dus / botol 55ml"
                    className="field-input h-10 px-3 font-mono text-[13px]"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Quoted Price (IDR) <span className="text-[#E84040]">*</span>
                  </label>
                  <input
                    required
                    type="number"
                    min={0}
                    step={500}
                    value={waForm.price}
                    onChange={(e) => setWaForm({ ...waForm, price: Number(e.target.value) || 0 })}
                    className="field-input tabular-nums h-10 px-3 font-semibold"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div>
                  <label className="mb-1.5 block text-[12px] font-semibold text-[#292929]">
                    PPN 11%
                  </label>
                  <select
                    value={waForm.tax_mode}
                    onChange={(e) =>
                      setWaForm({ ...waForm, tax_mode: e.target.value as "include" | "exclude" })
                    }
                    className="field-input h-9 px-2.5 text-[12.5px]"
                  >
                    <option value="include">Incl. PPN</option>
                    <option value="exclude">Excl. PPN</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1.5 block text-[12px] font-semibold text-[#292929]">
                    Delivery (IDR)
                  </label>
                  <input
                    type="number"
                    min={0}
                    step={5000}
                    value={waForm.shipping_fee_idr}
                    onChange={(e) =>
                      setWaForm({ ...waForm, shipping_fee_idr: Number(e.target.value) || 0 })
                    }
                    className="field-input tabular-nums h-9 px-2.5 text-[12.5px]"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-[12px] font-semibold text-[#292929]">
                    MOQ (packs)
                  </label>
                  <input
                    type="number"
                    min={1}
                    value={waForm.moq_packs}
                    onChange={(e) =>
                      setWaForm({ ...waForm, moq_packs: Math.max(1, Number(e.target.value) || 1) })
                    }
                    className="field-input tabular-nums h-9 px-2.5 text-[12.5px]"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-[12px] font-semibold text-[#292929]">
                    Lead Time (H+)
                  </label>
                  <input
                    type="number"
                    min={0}
                    value={waForm.lead_time_days}
                    onChange={(e) =>
                      setWaForm({
                        ...waForm,
                        lead_time_days: Math.max(0, Number(e.target.value) || 0),
                      })
                    }
                    className="field-input tabular-nums h-9 px-2.5 text-[12.5px]"
                  />
                </div>
              </div>

              {waErr && <div className="text-[12.5px] font-medium text-[#E84040]">{waErr}</div>}
            </div>

            <div className="flex items-center justify-end gap-2.5 border-t border-[#EAEBEB] bg-[#F8F9F9] px-6 py-3.5">
              <button
                type="button"
                onClick={() => setWaModalOpen(false)}
                className="q-btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" disabled={waSubmitting} className="q-btn-primary">
                {waSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
                Save &amp; Compare
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
