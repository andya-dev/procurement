import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  Loader2,
  RotateCcw,
  Send,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import {
  formatIDR,
  humanizeReason,
  reviseQuote,
  runPriceCheck,
  submitQuote,
  withdrawQuote,
} from "../api";
import { formatShortDate, isExpiredIso } from "../commercial";
import { ImageUploadField } from "../components/ImageUploadField";
import { QBreadcrumbs, QStatusBadge } from "../components/QCashPrimitives";
import type {
  ArchProfile,
  CompanyAccount,
  EngineKey,
  MarketplaceRFQ,
  OfferEvaluationResult,
  SupplyCatalogItem,
  UserAccount,
} from "../types";

interface SupplierDetailPageProps {
  rfq: MarketplaceRFQ | undefined;
  activeUser: UserAccount;
  activeCompany: CompanyAccount;
  myCatalog: SupplyCatalogItem[];
  engine: EngineKey;
  profile: ArchProfile;
  onRefresh: () => Promise<void>;
  onTicketsChanged: () => void;
  navigate: (to: string) => void;
}

export const SupplierDetailPage: React.FC<SupplierDetailPageProps> = ({
  rfq,
  activeUser,
  activeCompany,
  myCatalog,
  engine,
  profile,
  onRefresh,
  onTicketsChanged,
  navigate,
}) => {
  const existingMyQuote = rfq
    ? [...rfq.quotes]
        .reverse()
        .find(
          (q) =>
            q.source === "portal" &&
            q.supplier_company_id.toUpperCase() === activeCompany.company_id.toUpperCase()
        )
    : undefined;

  const matchingCatalog = rfq
    ? myCatalog.filter((c) => {
        if (rfq.matched_catalog_ids && rfq.matched_catalog_ids.length > 0) {
          return rfq.matched_catalog_ids.includes(c.catalog_id);
        }
        const rfqCat = (rfq.category || "").toLowerCase();
        const itemCat = (c.category || "").toLowerCase();
        if (rfqCat && itemCat && rfqCat === itemCat) return true;
        const rfqWords = rfq.client_item.name.toLowerCase().split(/\W+/).filter((w) => w.length >= 3);
        const itemWords = c.product_name.toLowerCase().split(/\W+/).filter((w) => w.length >= 3);
        return rfqWords.some((w) => itemWords.includes(w));
      })
    : [];

  const [selectedCatalogId, setSelectedCatalogId] = useState<string>("");
  const [productName, setProductName] = useState("");
  const [packDesc, setPackDesc] = useState("");
  const [price, setPrice] = useState<number>(0);
  const [taxMode, setTaxMode] = useState<"include" | "exclude">("include");
  const [shippingFee, setShippingFee] = useState<number>(0);
  const [moqPacks, setMoqPacks] = useState<number>(1);
  const [leadTimeDays, setLeadTimeDays] = useState<number>(1);
  const [validDays, setValidDays] = useState<number>(7);
  const [revisionNote, setRevisionNote] = useState<string>("");
  const [imageUrl, setImageUrl] = useState<string>("");

  const [checking, setChecking] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [withdrawing, setWithdrawing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<OfferEvaluationResult | null>(null);
  const [submittedQuoteId, setSubmittedQuoteId] = useState<string | null>(null);
  const [withdrawnBanner, setWithdrawnBanner] = useState(false);
  const [isRevising, setIsRevising] = useState(false);

  useEffect(() => {
    if (!rfq) return;
    if (existingMyQuote) {
      setSelectedCatalogId(existingMyQuote.catalog_id || matchingCatalog[0]?.catalog_id || "");
      setProductName(existingMyQuote.product_name);
      setPackDesc(existingMyQuote.pack_description);
      setPrice(existingMyQuote.price);
      setTaxMode(existingMyQuote.tax_mode === "exclude" ? "exclude" : "include");
      setShippingFee(existingMyQuote.shipping_fee_idr ?? 0);
      setMoqPacks(existingMyQuote.moq_packs ?? 1);
      setLeadTimeDays(existingMyQuote.lead_time_days ?? 1);
      setImageUrl(existingMyQuote.image_url || rfq.image_url || "");
    } else if (matchingCatalog.length > 0) {
      const first = matchingCatalog[0];
      setSelectedCatalogId(first.catalog_id);
      setProductName(first.product_name);
      setPackDesc(first.pack_description);
      setPrice(first.price);
      setTaxMode(first.tax_mode === "exclude" ? "exclude" : "include");
      setShippingFee(first.shipping_fee_idr ?? 0);
      setMoqPacks(first.moq ?? 1);
      setLeadTimeDays(first.lead_time_days ?? 1);
      setImageUrl(first.image_url || rfq.image_url || "");
    } else {
      setSelectedCatalogId("");
      setProductName("");
      setPackDesc("");
      setPrice(0);
      setTaxMode("include");
      setShippingFee(0);
      setMoqPacks(1);
      setLeadTimeDays(1);
      setImageUrl("");
    }
    setValidDays(7);
    setRevisionNote("");
    setPreview(null);
    setError(null);
    setIsRevising(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rfq?.rfq_id, existingMyQuote?.quote_id, matchingCatalog.length]);

  if (!rfq) {
    return (
      <div>
        <QBreadcrumbs
          items={[
            { label: "Procurement" },
            { label: "Selling", to: "/selling" },
            { label: "Not Found" },
          ]}
          navigate={navigate}
        />
        <div className="q-card p-10 text-center">
          <div className="text-[15px] font-bold text-[#292929]">Request not found.</div>
          <button
            type="button"
            onClick={() => navigate("/selling")}
            className="q-btn-primary mt-4"
          >
            Back to Selling Hub
          </button>
        </div>
      </div>
    );
  }

  // Hard UI + API Anti-Self-Dealing Check
  const isSelfOwned =
    rfq.buyer_company_id.toUpperCase() === activeCompany.company_id.toUpperCase();

  if (isSelfOwned) {
    return (
      <div className="space-y-4">
        <QBreadcrumbs
          items={[
            { label: "Procurement" },
            { label: "Supplier", to: "/procurement/supplier" },
            { label: rfq.rfq_id },
          ]}
          navigate={navigate}
        />
        <div className="rounded-[12px] border border-[#F6B7B7] bg-[#FCE7E7] p-8">
          <div className="flex items-start gap-3.5">
            <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-[#E41F1F]" />
            <div>
              <h1 className="font-display text-[18px] font-bold text-[#E41F1F]">
                Self-Dealing Blocked ({activeCompany.company_id})
              </h1>
              <p className="mt-1 text-[13.5px] text-[#292929]">
                <strong>{rfq.rfq_id}</strong> belongs to your own company (
                <strong>{activeCompany.name}</strong>). A company cannot submit supplier quotes to
                its own procurement requests — blocked in both UI and API gateway before matching.
              </p>
              <button
                type="button"
                onClick={() => navigate(`/buying/${rfq.rfq_id}`)}
                className="q-btn-primary mt-4"
              >
                Open in Buying Instead →
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  async function runBuyerPreview(
    pName = productName,
    pPack = packDesc,
    pPrice = price
  ) {
    if (!rfq) return;
    setChecking(true);
    setError(null);
    try {
      const resp = await runPriceCheck(
        engine,
        profile,
        {
          ...rfq.client_item,
          buyer_company_id: rfq.buyer_company_id,
        },
        [
          {
            supplier_name: activeCompany.name,
            supplier_company_id: activeCompany.company_id,
            product_name: pName,
            pack_description: pPack,
            price: pPrice,
          },
        ],
        rfq.buyer_company_id
      );
      setPreview(resp.results[0] ?? null);
      onTicketsChanged();
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : "Pre-check failed.");
    } finally {
      setChecking(false);
    }
  }

  async function handleQuickFix() {
    const hint = rfq?.default_supplier_hint;
    if (!hint?.quick_fix_pack) return;
    const nextPack = hint.quick_fix_pack;
    const nextPrice = hint.quick_fix_price ?? price;
    setPackDesc(nextPack);
    setPrice(nextPrice);
    await runBuyerPreview(productName, nextPack, nextPrice);
  }

  const rfqDeadlinePassed = Boolean(rfq.is_deadline_passed || isExpiredIso(rfq.closes_at));
  const rfqLocked = rfq.status === "AWARDED" || rfqDeadlinePassed;

  async function handleSubmitToBuyer() {
    if (!rfq) return;
    setSubmitting(true);
    setError(null);
    setWithdrawnBanner(false);
    try {
      if (existingMyQuote) {
        const updated = await reviseQuote(rfq.rfq_id, existingMyQuote.quote_id, {
          supplier_company_id: activeCompany.company_id,
          product_name: productName,
          pack_description: packDesc,
          price: Number(price) || 0,
          tax_mode: taxMode,
          shipping_fee_idr: Number(shippingFee) || 0,
          moq_packs: Math.max(1, Number(moqPacks) || 1),
          lead_time_days: Math.max(0, Number(leadTimeDays) || 0),
          valid_days: Math.max(1, Number(validDays) || 7),
          revision_note: revisionNote.trim() || undefined,
          image_url: imageUrl || undefined,
        });
        await onRefresh();
        setSubmittedQuoteId(`${updated.quote_id} (v${updated.revision_count ?? 2})`);
        setRevisionNote("");
        setIsRevising(false);
      } else {
        const created = await submitQuote(rfq.rfq_id, {
          catalog_id: selectedCatalogId || undefined,
          supplier_company_id: activeCompany.company_id,
          supplier_name: activeCompany.name,
          submitted_by_user_id: activeUser.user_id,
          source: "portal",
          product_name: productName,
          pack_description: packDesc,
          price: Number(price) || 0,
          tax_mode: taxMode,
          shipping_fee_idr: Number(shippingFee) || 0,
          moq_packs: Math.max(1, Number(moqPacks) || 1),
          lead_time_days: Math.max(0, Number(leadTimeDays) || 0),
          valid_days: Math.max(1, Number(validDays) || 7),
          image_url: imageUrl || undefined,
        });
        await onRefresh();
        setSubmittedQuoteId(created.quote_id);
        setIsRevising(false);
      }
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : "Quote submission failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleWithdrawMyQuote() {
    if (!rfq || !existingMyQuote) return;
    setWithdrawing(true);
    setError(null);
    try {
      await withdrawQuote(rfq.rfq_id, existingMyQuote.quote_id, activeCompany.company_id);
      await onRefresh();
      setSubmittedQuoteId(null);
      setWithdrawnBanner(true);
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : "Withdraw quote failed.");
    } finally {
      setWithdrawing(false);
    }
  }

  const targetPrice = rfq.client_item.current_price ?? 0;

  return (
    <div className="space-y-4">
      <QBreadcrumbs
        items={[
          { label: "Procurement" },
          { label: "Selling", to: "/selling" },
          { label: rfq.rfq_id },
        ]}
        navigate={navigate}
      />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left: Buyer RFQ Spec Card (5 cols) */}
        <div className="space-y-4 lg:col-span-5">
          <div className="q-card p-6">
            <div className="flex items-start gap-4">
              <img
                src={rfq.image_url || "/uploads/seed_coffee.jpg"}
                alt=""
                className="h-20 w-20 shrink-0 rounded-[10px] border border-[#EAEBEB] object-cover"
              />
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[13px] font-bold text-[#006CC7]">
                    {rfq.rfq_id}
                  </span>
                  <QStatusBadge variant="info">{rfq.due_label}</QStatusBadge>
                </div>
                <h1 className="mt-1 font-display text-[20px] font-bold leading-[28px] text-[#292929]">
                  {rfq.client_item.name}
                </h1>
                <div className="mt-1 text-[13px] font-medium text-[#525252]">
                  {rfq.buyer_company_name}
                </div>
                <div className="text-[12px] text-[#777777]">
                  {rfq.property_unit} · {rfq.delivery_location}
                </div>
              </div>
            </div>

            <div className="mt-5 grid grid-cols-2 gap-3 border-t border-[#EAEBEB] pt-4">
              <div className="rounded-[8px] border border-[#EAEBEB] bg-[#F8F9F9] p-3.5">
                <div className="text-[12px] text-[#777777]">Requested Volume</div>
                <div className="tabular-nums mt-1 font-mono text-[15px] font-bold text-[#292929]">
                  {rfq.client_item.quantity} × {rfq.client_item.unit}
                </div>
              </div>
              <div className="rounded-[8px] border border-[#EAEBEB] bg-[#F8F9F9] p-3.5">
                <div className="text-[12px] text-[#777777]">Buyer&apos;s Budget</div>
                <div className="tabular-nums mt-1 text-[15px] font-bold text-[#006CC7]">
                  ≤ {formatIDR(targetPrice)} / {rfq.client_item.unit}
                </div>
              </div>
            </div>
          </div>

          <div className="q-card p-5 text-[13px] text-[#525252]">
            <div className="font-bold text-[#292929]">Submitting as Supplier</div>
            <div className="mt-1">
              {activeCompany.name} · {activeUser.full_name}
            </div>
            <p className="mt-1.5 text-[12px] text-[#777777]">
              Submitted quotes are sent directly to {rfq.buyer_company_name} for evaluation.
            </p>
          </div>
        </div>

        {/* Right: Supplier Quote Submission & Instant Pre-Check (7 cols) */}
        <div className="space-y-4 lg:col-span-7">
          <div className="q-card p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-display text-[18px] font-bold text-[#292929]">
                  {existingMyQuote && !isRevising
                    ? "Your Submitted Quotation"
                    : existingMyQuote && isRevising
                    ? `Revise Quotation (${existingMyQuote.quote_id})`
                    : "Send Quotation"}
                </h2>
                <p className="mt-0.5 text-[12.5px] text-[#777777]">
                  {existingMyQuote && !isRevising
                    ? `Sent to ${rfq.buyer_company_name} for price comparison.`
                    : existingMyQuote && isRevising
                    ? "Update your price, pack size, tax, or delivery terms — previous versions are kept in the revision log."
                    : "Choose a matching product from your catalog and confirm your price for this buyer."}
                </p>
              </div>
              {existingMyQuote && (
                <QStatusBadge variant="success">
                  Submitted · v{existingMyQuote.revision_count ?? 1}
                </QStatusBadge>
              )}
            </div>

            {rfqLocked && (
              <div className="mt-4 rounded-[8px] border border-[#F6B7B7] bg-[#FCE7E7] px-4 py-2.5 text-[12.5px] font-semibold text-[#E41F1F]">
                {rfq.status === "AWARDED"
                  ? "This buyer request has been awarded and is now closed."
                  : `Submission deadline passed on ${formatShortDate(rfq.closes_at)}. New quotes or revisions are disabled.`}
              </div>
            )}

            <div className="mt-5 space-y-4">
              {existingMyQuote && !isRevising ? (
                <div className="space-y-4">
                  <div className="flex items-start gap-4 rounded-[10px] border border-[#EAEBEB] bg-[#F8F9F9] p-4">
                    <img
                      src={existingMyQuote.image_url || rfq.image_url || "/uploads/seed_coffee.jpg"}
                      alt=""
                      className="h-14 w-14 shrink-0 rounded-[8px] border border-[#EAEBEB] object-cover"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="font-bold text-[#292929]">
                          {existingMyQuote.product_name}
                        </div>
                        <div className="tabular-nums font-display text-[18px] font-bold text-[#006CC7]">
                          {formatIDR(existingMyQuote.price)}
                        </div>
                      </div>
                      <div className="mt-1 font-mono text-[12.5px] text-[#525252]">
                        {existingMyQuote.pack_description} · {existingMyQuote.quote_id}
                      </div>
                      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-[#777777]">
                        <span>
                          {existingMyQuote.tax_mode === "exclude" ? "Excl. PPN 11%" : "Incl. PPN 11%"}
                        </span>
                        <span>·</span>
                        <span>
                          {(existingMyQuote.shipping_fee_idr ?? 0) > 0
                            ? `Delivery +${formatIDR(existingMyQuote.shipping_fee_idr)}`
                            : "Free delivery"}
                        </span>
                        <span>·</span>
                        <span>MOQ {existingMyQuote.moq_packs ?? 1} packs</span>
                        <span>·</span>
                        <span>Lead time H+{existingMyQuote.lead_time_days ?? 1}</span>
                        {existingMyQuote.valid_until && (
                          <>
                            <span>·</span>
                            <span>Valid until {formatShortDate(existingMyQuote.valid_until)}</span>
                          </>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2.5 border-t border-[#EAEBEB] pt-4">
                    <button
                      type="button"
                      onClick={() => navigate("/selling")}
                      className="q-btn-secondary"
                    >
                      Back to Selling Hub
                    </button>

                    {!rfqLocked && (
                      <div className="flex flex-wrap items-center gap-2.5">
                        <button
                          type="button"
                          disabled={withdrawing}
                          onClick={handleWithdrawMyQuote}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded-[8px] border border-[#F6B7B7] bg-white px-3.5 py-2 text-[13px] font-semibold text-[#E41F1F] transition-colors hover:bg-[#FCE7E7] disabled:opacity-50"
                        >
                          {withdrawing ? (
                            <Loader2 className="h-4 w-4 animate-spin" />
                          ) : (
                            <Trash2 className="h-4 w-4" />
                          )}
                          Withdraw Quote
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setSubmittedQuoteId(null);
                            setIsRevising(true);
                          }}
                          className="q-btn-primary"
                        >
                          <RotateCcw className="h-4 w-4" />
                          Revise Quote
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ) : !existingMyQuote && matchingCatalog.length === 0 ? (
                <div className="rounded-[10px] border border-[#FAEBBC] bg-[#FDF8E9] p-5 text-[13px]">
                  <div className="font-bold text-[#9A7405]">
                    No matching product in your catalog
                  </div>
                  <p className="mt-1 text-[#525252]">
                    {activeCompany.name} does not currently list a product matching{" "}
                    <strong>{rfq.client_item.name}</strong> in <strong>My Products</strong>. Add
                    the product to your catalog first before sending a quotation.
                  </p>
                  <button
                    type="button"
                    onClick={() => navigate("/selling")}
                    className="q-btn-primary mt-3 !px-4 !py-2 !text-[12.5px]"
                  >
                    Go to My Products →
                  </button>
                </div>
              ) : (
                <>
                  <div>
                    <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                      Select from My Products <span className="text-[#E84040]">*</span>
                    </label>
                    <select
                      value={selectedCatalogId}
                      onChange={(e) => {
                        const cid = e.target.value;
                        setSelectedCatalogId(cid);
                        const picked = myCatalog.find((c) => c.catalog_id === cid);
                        if (picked) {
                          setProductName(picked.product_name);
                          setPackDesc(picked.pack_description);
                          setPrice(picked.price);
                          setTaxMode(picked.tax_mode === "exclude" ? "exclude" : "include");
                          setShippingFee(picked.shipping_fee_idr ?? 0);
                          setMoqPacks(picked.moq ?? 1);
                          setLeadTimeDays(picked.lead_time_days ?? 1);
                          if (picked.image_url) setImageUrl(picked.image_url);
                        }
                      }}
                      className="field-input h-10 px-3 text-[13px] font-medium"
                    >
                      {!selectedCatalogId && (
                        <option value="">Choose a product from your catalog...</option>
                      )}
                      {(matchingCatalog.length > 0 ? matchingCatalog : myCatalog).map((c) => (
                        <option key={c.catalog_id} value={c.catalog_id}>
                          [{c.sku}] {c.product_name} · {c.pack_description} ({formatIDR(c.price)})
                        </option>
                      ))}
                    </select>
                    <p className="mt-1 text-[11.5px] text-[#777777]">
                      Your quote is bound to a verified SKU in your catalog; adjust price or terms
                      below for this buyer.
                    </p>
                  </div>

              <ImageUploadField
                label="Quoted Product / Packaging Photo"
                value={imageUrl}
                onChange={setImageUrl}
              />

              <div>
                <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                  Product Name <span className="text-[#E84040]">*</span>
                </label>
                <input
                  type="text"
                  value={productName}
                  onChange={(e) => setProductName(e.target.value)}
                  className="field-input h-10 px-3.5 font-medium"
                />
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Pack Description <span className="text-[#E84040]">*</span>
                  </label>
                  <input
                    type="text"
                    value={packDesc}
                    onChange={(e) => setPackDesc(e.target.value)}
                    placeholder="e.g., 1 dus isi 12 x 1L"
                    className="field-input h-10 px-3.5 font-mono font-semibold"
                  />
                  <p className="mt-1 text-[11.5px] text-[#777777]">
                    Include exact inner contents so buyer can rank automatically.
                  </p>
                </div>

                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Pack Price (IDR) <span className="text-[#E84040]">*</span>
                  </label>
                  <input
                    type="number"
                    min={0}
                    step={500}
                    value={price}
                    onChange={(e) => setPrice(Number(e.target.value) || 0)}
                    className="field-input tabular-nums h-10 px-3.5 font-mono font-bold"
                  />
                </div>
              </div>

              {/* Commercial Terms: PPN 11%, Delivery Fee, MOQ, Lead Time, Validity */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                <div>
                  <label className="mb-1.5 block text-[12px] font-semibold text-[#292929]">
                    PPN 11%
                  </label>
                  <select
                    value={taxMode}
                    onChange={(e) => setTaxMode(e.target.value as "include" | "exclude")}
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
                    value={shippingFee}
                    onChange={(e) => setShippingFee(Number(e.target.value) || 0)}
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
                    value={moqPacks}
                    onChange={(e) => setMoqPacks(Math.max(1, Number(e.target.value) || 1))}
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
                    value={leadTimeDays}
                    onChange={(e) => setLeadTimeDays(Math.max(0, Number(e.target.value) || 0))}
                    className="field-input tabular-nums h-9 px-2.5 text-[12.5px]"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-[12px] font-semibold text-[#292929]">
                    Valid For
                  </label>
                  <select
                    value={validDays}
                    onChange={(e) => setValidDays(Number(e.target.value) || 7)}
                    className="field-input h-9 px-2.5 text-[12.5px]"
                  >
                    <option value={3}>3 days</option>
                    <option value={7}>7 days</option>
                    <option value={14}>14 days</option>
                    <option value={30}>30 days</option>
                  </select>
                </div>
              </div>

              {existingMyQuote && (
                <div>
                  <label className="mb-1.5 block text-[12px] font-semibold text-[#292929]">
                    Revision Note (optional)
                  </label>
                  <input
                    type="text"
                    value={revisionNote}
                    onChange={(e) => setRevisionNote(e.target.value)}
                    placeholder="e.g., Corrected typo on carton price / waived Uluwatu delivery fee"
                    className="field-input h-9 px-3 text-[12.5px]"
                  />
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2.5 border-t border-[#EAEBEB] pt-4">
                <div>
                  {existingMyQuote && isRevising && (
                    <button
                      type="button"
                      onClick={() => {
                        setIsRevising(false);
                        setRevisionNote("");
                      }}
                      className="q-btn-secondary"
                    >
                      Cancel
                    </button>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2.5">
                  <button
                    type="button"
                    disabled={checking}
                    onClick={() => runBuyerPreview()}
                    className="q-btn-secondary"
                  >
                    {checking && <Loader2 className="h-4 w-4 animate-spin" />}
                    Check Buyer Preview
                  </button>

                  <button
                    type="button"
                    disabled={
                      submitting ||
                      rfqLocked ||
                      (!existingMyQuote && (!selectedCatalogId || !productName.trim()))
                    }
                    onClick={handleSubmitToBuyer}
                    className="q-btn-primary"
                  >
                    {submitting ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : existingMyQuote ? (
                      <RotateCcw className="h-4 w-4" />
                    ) : (
                      <Send className="h-4 w-4" />
                    )}
                    {existingMyQuote
                      ? `Save Revision (v${(existingMyQuote.revision_count ?? 1) + 1})`
                      : "Send Quote"}
                  </button>
                </div>
              </div>
                </>
              )}
            </div>
          </div>

          {withdrawnBanner && (
            <div className="rounded-[10px] border border-[#EAEBEB] bg-[#F8F9F9] px-5 py-3 text-[13px] font-medium text-[#525252]">
              Your quotation was withdrawn and the buyer has been notified. You may submit a fresh
              quotation before the deadline if needed.
            </div>
          )}

          {existingMyQuote?.revisions && existingMyQuote.revisions.length > 0 && (
            <div className="q-card p-5">
              <div className="text-[13px] font-bold text-[#292929]">
                Revision History ({existingMyQuote.revisions.length})
              </div>
              <div className="mt-2 divide-y divide-[#EAEBEB] text-[12.5px]">
                {existingMyQuote.revisions.map((rev) => (
                  <div key={rev.revision} className="flex items-center justify-between py-2">
                    <div className="text-[#525252]">
                      <span className="font-mono font-semibold text-[#292929]">v{rev.revision}</span>{" "}
                      · {rev.pack_description} ·{" "}
                      <span className="font-semibold text-[#292929]">{formatIDR(rev.price)}</span>
                      {rev.note ? ` — "${rev.note}"` : ""}
                    </div>
                    <span className="text-[11.5px] text-[#929393]">
                      {formatShortDate(rev.revised_at)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {error && (
            <div className="rounded-[10px] border border-[#F6B7B7] bg-[#FCE7E7] px-5 py-3 text-[13px] font-semibold text-[#E41F1F]">
              {error}
            </div>
          )}

          {submittedQuoteId && (
            <div className="flex items-start gap-3 rounded-[10px] border border-[#A4EBC2] bg-[#E1F8EB] p-4 text-[13px] text-[#1D8348]">
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-[#27AE60]" />
              <div>
                <div className="font-bold">
                  Quote {submittedQuoteId} submitted to {rfq.buyer_company_name}
                </div>
                <p className="mt-0.5 text-[#292929]">
                  Your offer has been delivered to the buyer&apos;s procurement desk for comparison.
                </p>
              </div>
            </div>
          )}

          {/* Clean Buyer Preview Feedback */}
          {preview && (
            <div className="q-card p-6">
              <div className="text-[12.5px] font-medium text-[#777777]">
                How the buyer sees this
              </div>

              <h3
                className={`mt-1 font-display text-[20px] font-bold ${
                  preview.match === "yes"
                    ? "text-[#1D8348]"
                    : preview.match === "unsure"
                    ? "text-[#9A7405]"
                    : "text-[#E41F1F]"
                }`}
              >
                {preview.match === "yes"
                  ? "Ready to submit"
                  : preview.match === "unsure"
                  ? "Pack size needs clarification"
                  : "Product does not match request"}
              </h3>
              <p className="mt-1 text-[13px] text-[#525252]">{humanizeReason(preview.reason)}</p>

              {preview.converted_price_idr !== null && (
                <div className="mt-4 flex items-center justify-between rounded-[8px] border border-[#EAEBEB] bg-[#F8F9F9] px-4 py-3.5">
                  <div>
                    <div className="text-[12px] text-[#777777]">
                      Normalized price per {rfq.client_item.unit}
                    </div>
                    <div className="tabular-nums font-display text-[20px] font-bold text-[#292929]">
                      {formatIDR(preview.converted_price_idr)}
                    </div>
                  </div>
                  {preview.diff_pct !== null && (
                    <span
                      className={`tabular-nums font-mono text-[14px] font-bold ${
                        preview.diff_pct <= 0 ? "text-[#1D8348]" : "text-[#E41F1F]"
                      }`}
                    >
                      {preview.diff_pct > 0 ? "+" : ""}
                      {preview.diff_pct.toFixed(1)}% vs target
                    </span>
                  )}
                </div>
              )}

              {preview.clarification_question && (
                <div className="mt-4 rounded-[8px] border border-[#FAEBBC] bg-[#FDF8E9] p-4">
                  <div className="text-[12px] font-semibold text-[#9A7405]">Question for you</div>
                  <div className="mt-1 font-display text-[14.5px] font-bold text-[#292929]">
                    {preview.clarification_question}
                  </div>
                  {rfq.default_supplier_hint?.quick_fix_pack && (
                    <button
                      type="button"
                      onClick={handleQuickFix}
                      className="q-btn-primary mt-3 !px-3.5 !py-2 !text-[12.5px]"
                    >
                      {rfq.default_supplier_hint.quick_fix_label}
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
