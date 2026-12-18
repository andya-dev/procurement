import React, { useEffect, useState } from "react";
import { ArrowRight, Check, Loader2 } from "lucide-react";
import { formatIDR, runPriceCheck } from "../api";
import { SELLER_RFQS, type SellerRFQ } from "../presets";
import type {
  ArchProfile,
  EngineKey,
  OfferEvaluationResult,
  SupplierOfferInput,
} from "../types";

interface SellerViewProps {
  engine: EngineKey;
  profile: ArchProfile;
  onTicketsChanged: () => void;
}

export const SellerView: React.FC<SellerViewProps> = ({
  engine,
  profile,
  onTicketsChanged,
}) => {
  const [selectedRfq, setSelectedRfq] = useState<SellerRFQ>(SELLER_RFQS[0]);
  const [quote, setQuote] = useState<SupplierOfferInput>({ ...SELLER_RFQS[0].default_quote });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<OfferEvaluationResult | null>(null);
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [submitted, setSubmitted] = useState(false);

  async function runPreview(rfq: SellerRFQ = selectedRfq, q: SupplierOfferInput = quote) {
    setLoading(true);
    setError(null);
    setSubmitted(false);
    try {
      const resp = await runPriceCheck(engine, profile, rfq.client_item, [q]);
      setPreview(resp.results[0] ?? null);
      setLatencyMs(resp.metrics.total_latency_ms);
      onTicketsChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Validation failed.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    runPreview(selectedRfq, quote);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [engine, profile]);

  function selectRfq(rfq: SellerRFQ) {
    const nextQuote = { ...rfq.default_quote };
    setSelectedRfq(rfq);
    setQuote(nextQuote);
    setSubmitted(false);
    runPreview(rfq, nextQuote);
  }

  async function applyQuickFix() {
    if (!selectedRfq.quick_fix_quote) return;
    const fixed = { ...selectedRfq.quick_fix_quote };
    setQuote(fixed);
    await runPreview(selectedRfq, fixed);
  }

  const targetPrice = selectedRfq.client_item.current_price ?? 0;
  const maxBar = Math.max(
    1,
    targetPrice * 1.35,
    preview?.converted_price_idr
      ? Math.min(preview.converted_price_idr * 1.15, Math.max(targetPrice * 2.2, preview.converted_price_idr))
      : 0
  );
  const targetPct = Math.min(90, Math.max(15, (targetPrice / maxBar) * 100));

  return (
    <div className="flex h-full overflow-hidden">
      {/* PANE 1: Open Hotel RFQs */}
      <aside className="hidden w-[256px] shrink-0 flex-col border-r border-zinc-200 bg-[#FAFAFA] md:flex">
        <div className="flex items-center justify-between border-b border-zinc-200 px-4 py-2.5">
          <span className="text-[11px] font-semibold text-zinc-500">Open RFQs</span>
          <span className="font-mono text-[11px] text-zinc-400">{SELLER_RFQS.length}</span>
        </div>

        <div className="min-h-0 flex-1 divide-y divide-zinc-200/70 overflow-y-auto">
          {SELLER_RFQS.map((rfq) => {
            const active = rfq.id === selectedRfq.id;
            return (
              <button
                key={rfq.id}
                type="button"
                onClick={() => selectRfq(rfq)}
                className={`relative block w-full cursor-pointer px-4 py-3 text-left transition-colors ${
                  active ? "bg-white" : "hover:bg-zinc-100/80"
                }`}
              >
                {active && <span className="absolute inset-y-0 left-0 w-[3px] bg-[#111315]" />}
                <div className="flex items-center justify-between text-[11px] text-zinc-500">
                  <span className="font-mono font-semibold text-[#111315]">{rfq.rfq_code}</span>
                  <span>{rfq.delivery_location}</span>
                </div>
                <div className="mt-1 truncate text-[13px] font-bold text-[#111315]">
                  {rfq.client_item.name}
                </div>
                <div className="mt-0.5 truncate text-[11px] text-zinc-500">{rfq.buyer_org}</div>
                <div className="mt-1.5 flex items-center justify-between font-mono text-[10.5px] text-zinc-500">
                  <span>
                    {rfq.client_item.quantity} × {rfq.client_item.unit}
                  </span>
                  <span className="tabular-nums font-semibold text-zinc-700">
                    {formatIDR(rfq.client_item.current_price)}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </aside>

      {/* PANE 2: Supplier Quote Composer */}
      <section className="flex min-w-0 flex-1 flex-col border-r border-zinc-200 bg-white lg:flex-[0.95]">
        <div className="border-b border-zinc-200 px-6 py-4">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span className="font-mono font-semibold text-[#111315]">{selectedRfq.rfq_code}</span>
            <span>{selectedRfq.due_label}</span>
          </div>
          <h1 className="mt-1 font-display text-xl font-bold tracking-tight text-[#111315]">
            {selectedRfq.client_item.name}
          </h1>
          <div className="mt-0.5 text-xs text-zinc-500">
            {selectedRfq.buyer_org} · Target {formatIDR(targetPrice)} per{" "}
            {selectedRfq.client_item.unit}
          </div>
        </div>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-5">
          <div>
            <label className="mb-1 block text-xs font-medium text-zinc-600">
              Your product name
            </label>
            <input
              type="text"
              value={quote.product_name}
              onChange={(e) => setQuote({ ...quote, product_name: e.target.value })}
              className="ctrl-input px-3 py-2 text-sm font-semibold"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-600">
                Pack description
              </label>
              <input
                type="text"
                value={quote.pack_description}
                onChange={(e) => setQuote({ ...quote, pack_description: e.target.value })}
                className="ctrl-input px-3 py-2 font-mono text-sm font-semibold"
                placeholder="1 dus isi 12 x 1L"
              />
              <p className="mt-1 text-[11px] text-zinc-500">
                Include inner count (e.g., <span className="font-mono text-[#111315]">12 x 1L</span>
                ) instead of just <span className="font-mono text-[#111315]">1 dus</span>.
              </p>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-600">
                Pack price (IDR)
              </label>
              <input
                type="number"
                min={0}
                step={500}
                value={quote.price}
                onChange={(e) => setQuote({ ...quote, price: Number(e.target.value) || 0 })}
                className="ctrl-input tabular-nums px-3 py-2 font-mono text-sm font-bold"
              />
            </div>
          </div>

          {error && (
            <div className="rounded-md bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-700">
              {error}
            </div>
          )}

          {submitted && (
            <div className="flex items-center gap-2 rounded-md bg-emerald-50 px-3.5 py-2.5 text-xs font-semibold text-emerald-900">
              <Check className="h-4 w-4 text-emerald-600" />
              Submitted to {selectedRfq.buyer_org}.
            </div>
          )}
        </div>

        <div className="flex items-center justify-between gap-2 border-t border-zinc-200 bg-[#FAFAFA] px-6 py-3">
          <button
            type="button"
            disabled={loading}
            onClick={() => runPreview()}
            className="inline-flex cursor-pointer items-center gap-2 rounded-md bg-[#111315] px-4 py-1.5 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-50"
          >
            {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            Check quote
            {!loading && <ArrowRight className="h-3.5 w-3.5" />}
          </button>

          {preview?.match === "yes" && !submitted && (
            <button
              type="button"
              onClick={() => setSubmitted(true)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-md bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
            >
              Submit quote
            </button>
          )}
        </div>
      </section>

      {/* PANE 3: Simple Clean Buyer Preview */}
      <section className="flex min-w-0 flex-1 flex-col bg-[#F8F9FA] lg:flex-[1.05]">
        <div className="min-h-0 flex-1 overflow-y-auto p-6">
          {!preview ? (
            <div className="flex h-full items-center justify-center text-xs text-zinc-400">
              {loading ? "Checking quote..." : "Preview how the buyer sees your quote."}
            </div>
          ) : (
            <div className="space-y-6">
              <div className="border-b border-zinc-200 pb-5">
                <div className="text-xs font-medium text-zinc-500">How the buyer sees this</div>
                <h2
                  className={`mt-1 font-display text-2xl font-bold tracking-tight ${
                    preview.match === "yes"
                      ? "text-emerald-700"
                      : preview.match === "unsure"
                      ? "text-amber-700"
                      : "text-red-600"
                  }`}
                >
                  {preview.match === "yes"
                    ? "Ready to submit"
                    : preview.match === "unsure"
                    ? "Pack size needs clarification"
                    : "Product does not match request"}
                </h2>
                <p className="mt-1.5 text-xs leading-relaxed text-zinc-600">{preview.reason}</p>
              </div>

              {preview.converted_price_idr !== null && (
                <div className="rounded-lg border border-zinc-200 bg-white p-5">
                  <div className="flex items-baseline justify-between">
                    <span className="text-xs font-medium text-zinc-500">
                      Your price per {selectedRfq.client_item.unit}
                    </span>
                    <span className="tabular-nums font-display text-2xl font-bold text-[#111315]">
                      {formatIDR(preview.converted_price_idr)}
                    </span>
                  </div>

                  <div className="relative mt-3 h-2.5 w-full overflow-hidden rounded-full bg-zinc-100">
                    <div
                      className="pointer-events-none absolute top-0 bottom-0 z-10 w-[2px] bg-[#111315]/50"
                      style={{ left: `${targetPct}%` }}
                    />
                    <div
                      className={`h-full rounded-full ${
                        (preview.diff_pct ?? 0) <= 0 ? "bg-emerald-500" : "bg-red-400"
                      }`}
                      style={{
                        width: `${Math.min(
                          100,
                          Math.max(10, (preview.converted_price_idr / maxBar) * 100)
                        )}%`,
                      }}
                    />
                  </div>

                  <div className="mt-2 flex items-center justify-between text-xs">
                    <span className="text-zinc-500">
                      Buyer target: {formatIDR(targetPrice)}
                    </span>
                    {preview.diff_pct !== null && (
                      <span
                        className={`font-mono font-semibold ${
                          preview.diff_pct <= 0 ? "text-emerald-700" : "text-red-600"
                        }`}
                      >
                        {preview.diff_pct > 0 ? "+" : ""}
                        {preview.diff_pct.toFixed(1)}%
                      </span>
                    )}
                  </div>
                </div>
              )}

              {preview.clarification_question && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-5">
                  <div className="text-xs font-medium text-amber-800">Question for you</div>
                  <div className="mt-1 font-display text-base font-bold text-amber-950">
                    {preview.clarification_question}
                  </div>
                  {selectedRfq.quick_fix_quote && (
                    <button
                      type="button"
                      onClick={applyQuickFix}
                      className="mt-4 inline-flex cursor-pointer items-center gap-1.5 rounded-md bg-[#111315] px-3.5 py-2 text-xs font-semibold text-white hover:bg-zinc-800"
                    >
                      {selectedRfq.quick_fix_label}
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              )}

              {preview.match === "no" && selectedRfq.quick_fix_quote && (
                <button
                  type="button"
                  onClick={applyQuickFix}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-md bg-[#111315] px-3.5 py-2 text-xs font-semibold text-white hover:bg-zinc-800"
                >
                  {selectedRfq.quick_fix_label}
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          )}
        </div>

        {latencyMs !== null && (
          <div className="border-t border-zinc-200 bg-white px-6 py-2 text-right font-mono text-[11px] text-zinc-400">
            Checked in {latencyMs}ms
          </div>
        )}
      </section>
    </div>
  );
};
