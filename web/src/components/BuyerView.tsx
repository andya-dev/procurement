import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  ChevronDown,
  ChevronUp,
  Loader2,
  Plus,
  Trash2,
} from "lucide-react";
import {
  formatIDR,
  formatUSD,
  runPriceCheck,
  runShadowCompare,
} from "../api";
import { BUYER_SCENARIOS, type BuyerScenario } from "../presets";
import type {
  ArchProfile,
  ClientItemInput,
  EngineKey,
  OfferEvaluationResult,
  PriceCheckResponse,
  ShadowCompareResponse,
  SupplierOfferInput,
} from "../types";

interface BuyerViewProps {
  engine: EngineKey;
  profile: ArchProfile;
  onTicketsChanged: () => void;
  onGoToQueue: () => void;
}

export const BuyerView: React.FC<BuyerViewProps> = ({
  engine,
  profile,
  onTicketsChanged,
  onGoToQueue,
}) => {
  const [activePresetId, setActivePresetId] = useState<string>(BUYER_SCENARIOS[0].id);
  const [propertyName, setPropertyName] = useState<string>(BUYER_SCENARIOS[0].property);
  const [clientItem, setClientItem] = useState<ClientItemInput>({
    ...BUYER_SCENARIOS[0].client_item,
  });
  const [offers, setOffers] = useState<SupplierOfferInput[]>(
    BUYER_SCENARIOS[0].offers.map((o) => ({ ...o }))
  );

  const [loading, setLoading] = useState(false);
  const [shadowLoading, setShadowLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PriceCheckResponse | null>(null);
  const [shadow, setShadow] = useState<ShadowCompareResponse | null>(null);
  const [expandedRows, setExpandedRows] = useState<Record<number, boolean>>({});

  async function executeCheck(
    item: ClientItemInput,
    quoteList: SupplierOfferInput[],
    eng: EngineKey = engine,
    prof: ArchProfile = profile
  ) {
    setLoading(true);
    setError(null);
    setShadow(null);
    try {
      const resp = await runPriceCheck(eng, prof, item, quoteList);
      setResult(resp);
      onTicketsChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Comparison failed.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    executeCheck(clientItem, offers, engine, profile);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [engine, profile]);

  function selectScenario(s: BuyerScenario) {
    const nextItem = { ...s.client_item };
    const nextOffers = s.offers.map((o) => ({ ...o }));
    setActivePresetId(s.id);
    setPropertyName(s.property);
    setClientItem(nextItem);
    setOffers(nextOffers);
    setExpandedRows({});
    executeCheck(nextItem, nextOffers);
  }

  function updateOffer(idx: number, patch: Partial<SupplierOfferInput>) {
    setOffers((prev) => prev.map((o, i) => (i === idx ? { ...o, ...patch } : o)));
  }

  function addOffer() {
    setOffers((prev) => [
      ...prev,
      {
        supplier_name: `Bali Supplier #${prev.length + 1}`,
        product_name: clientItem.name,
        pack_description: clientItem.unit,
        price: clientItem.current_price ?? 0,
      },
    ]);
  }

  function removeOffer(idx: number) {
    if (offers.length <= 1) return;
    setOffers((prev) => prev.filter((_, i) => i !== idx));
  }

  async function handleShadowCompare() {
    setShadowLoading(true);
    setError(null);
    try {
      const cmp = await runShadowCompare(profile, clientItem, offers);
      setShadow(cmp);
      const preferred = cmp.raw[engine.toUpperCase()]?.body;
      if (preferred) setResult(preferred);
      onTicketsChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Parity check failed.");
    } finally {
      setShadowLoading(false);
    }
  }

  const sortedResults = result
    ? [...result.results].sort((a, b) => {
        const rankA = a.rank ?? (a.match === "yes" ? 900 : a.match === "unsure" ? 950 : 999);
        const rankB = b.rank ?? (b.match === "yes" ? 900 : b.match === "unsure" ? 950 : 999);
        if (rankA !== rankB) return rankA - rankB;
        return a.offer_index - b.offer_index;
      })
    : [];

  const winner = sortedResults.find((r) => r.match === "yes" && r.converted_price_idr !== null);
  const comparablePrices = sortedResults
    .filter((r) => r.match === "yes" && r.converted_price_idr !== null)
    .map((r) => r.converted_price_idr as number);
  const basePrice = clientItem.current_price ?? 0;
  const scaleMax = Math.max(
    1,
    basePrice * 1.35,
    ...comparablePrices.map((p) => (basePrice > 0 ? Math.min(p * 1.15, basePrice * 2.2) : p * 1.25))
  );
  const baselinePct = basePrice > 0 ? Math.min(90, Math.max(15, (basePrice / scaleMax) * 100)) : 0;

  const conclusion = result?.conclusion;
  const hasSavings =
    conclusion?.status === "SAVINGS_FOUND" &&
    conclusion.estimated_monthly_savings_idr !== null &&
    conclusion.estimated_monthly_savings_idr > 0;

  return (
    <div className="flex h-full overflow-hidden">
      {/* PANE 1 (LEFT · 248px): Hotel Requests Inbox */}
      <aside className="hidden w-[248px] shrink-0 flex-col border-r border-zinc-200 bg-[#FAFAFA] md:flex">
        <div className="flex items-center justify-between border-b border-zinc-200 px-4 py-2.5">
          <span className="text-[11px] font-semibold text-zinc-500">Hotel requests</span>
          <span className="font-mono text-[11px] text-zinc-400">{BUYER_SCENARIOS.length}</span>
        </div>

        <div className="min-h-0 flex-1 divide-y divide-zinc-200/70 overflow-y-auto">
          {BUYER_SCENARIOS.map((s) => {
            const active = s.id === activePresetId;
            return (
              <button
                key={s.id}
                type="button"
                onClick={() => selectScenario(s)}
                className={`relative block w-full cursor-pointer px-4 py-3 text-left transition-colors ${
                  active ? "bg-white" : "hover:bg-zinc-100/80"
                }`}
              >
                {active && <span className="absolute inset-y-0 left-0 w-[3px] bg-[#111315]" />}
                <div className="truncate text-[11px] font-medium text-zinc-500">{s.property}</div>
                <div
                  className={`mt-0.5 truncate text-[13px] ${
                    active ? "font-bold text-[#111315]" : "font-semibold text-zinc-800"
                  }`}
                >
                  {s.client_item.name}
                </div>
                <div className="mt-1 flex items-center justify-between font-mono text-[10.5px] text-zinc-500">
                  <span>{s.client_item.unit}</span>
                  <span className="tabular-nums text-zinc-700">
                    {formatIDR(s.client_item.current_price)}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </aside>

      {/* PANE 2 (CENTER): Clean Inline Baseline & Quote Table */}
      <section className="flex min-w-0 flex-1 flex-col border-r border-zinc-200 bg-white lg:flex-[0.95]">
        <div className="border-b border-zinc-200 px-5 py-4">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span className="font-medium">{propertyName}</span>
            <span className="tabular-nums font-mono font-semibold text-[#111315]">
              {formatIDR((clientItem.current_price ?? 0) * clientItem.quantity)}/mo
            </span>
          </div>

          <input
            type="text"
            aria-label="Baseline item name"
            value={clientItem.name}
            onChange={(e) => setClientItem({ ...clientItem, name: e.target.value })}
            className="mt-1 w-full border-0 bg-transparent p-0 font-display text-xl font-bold tracking-tight text-[#111315] focus:outline-none"
          />

          <div className="mt-3 grid grid-cols-3 gap-2.5">
            <div>
              <label className="mb-1 block text-[11px] font-medium text-zinc-500">Unit</label>
              <input
                type="text"
                value={clientItem.unit}
                onChange={(e) => setClientItem({ ...clientItem, unit: e.target.value })}
                className="ctrl-input px-2.5 py-1.5 font-mono text-xs font-semibold"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-medium text-zinc-500">Monthly qty</label>
              <input
                type="number"
                min={1}
                value={clientItem.quantity}
                onChange={(e) =>
                  setClientItem({ ...clientItem, quantity: Number(e.target.value) || 1 })
                }
                className="ctrl-input tabular-nums px-2.5 py-1.5 text-xs font-semibold"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-medium text-zinc-500">
                Current price
              </label>
              <input
                type="number"
                min={0}
                step={500}
                value={clientItem.current_price ?? 0}
                onChange={(e) =>
                  setClientItem({ ...clientItem, current_price: Number(e.target.value) || 0 })
                }
                className="ctrl-input tabular-nums px-2.5 py-1.5 text-xs font-bold"
              />
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between border-b border-zinc-200 bg-[#FAFAFA] px-5 py-2">
          <span className="text-[11px] font-semibold text-zinc-500">
            Supplier quotes ({offers.length})
          </span>
          <button
            type="button"
            onClick={addOffer}
            className="inline-flex cursor-pointer items-center gap-1 text-xs font-semibold text-[#111315] hover:text-emerald-700"
          >
            <Plus className="h-3.5 w-3.5" />
            Add quote
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto px-3 py-2">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-zinc-200 text-[11px] font-medium text-zinc-400">
                <th className="px-2 py-2 w-[47%]">Supplier &amp; item</th>
                <th className="px-2 py-2 w-[26%]">Pack</th>
                <th className="px-2 py-2 text-right w-[22%]">Price (IDR)</th>
                <th className="w-[5%]" aria-label="Remove" />
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {offers.map((offer, idx) => (
                <tr key={idx} className="group align-top">
                  <td className="px-1 py-2">
                    <input
                      type="text"
                      value={offer.product_name}
                      onChange={(e) => updateOffer(idx, { product_name: e.target.value })}
                      className="cell-input px-1.5 py-1 text-xs font-semibold"
                      placeholder="Product name"
                    />
                    <input
                      type="text"
                      value={offer.supplier_name ?? ""}
                      onChange={(e) => updateOffer(idx, { supplier_name: e.target.value })}
                      className="cell-input mt-0.5 px-1.5 py-0.5 text-[11px] text-zinc-500"
                      placeholder="Supplier"
                    />
                  </td>
                  <td className="px-1 py-2">
                    <input
                      type="text"
                      value={offer.pack_description}
                      onChange={(e) => updateOffer(idx, { pack_description: e.target.value })}
                      className="cell-input px-1.5 py-1 font-mono text-xs font-medium"
                      placeholder="1 dus / 55ml"
                    />
                  </td>
                  <td className="px-1 py-2">
                    <input
                      type="number"
                      min={0}
                      step={500}
                      value={offer.price}
                      onChange={(e) =>
                        updateOffer(idx, { price: Number(e.target.value) || 0 })
                      }
                      className="cell-input tabular-nums px-1.5 py-1 text-right font-mono text-xs font-semibold"
                    />
                  </td>
                  <td className="py-2.5 text-right">
                    {offers.length > 1 && (
                      <button
                        type="button"
                        onClick={() => removeOffer(idx)}
                        aria-label="Remove quote"
                        className="cursor-pointer p-1 text-zinc-300 opacity-0 transition-opacity group-hover:opacity-100 hover:text-red-600"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between gap-2 border-t border-zinc-200 bg-[#FAFAFA] px-5 py-3">
          <button
            type="button"
            disabled={loading || shadowLoading}
            onClick={handleShadowCompare}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-xs font-semibold text-[#111315] transition-colors hover:bg-zinc-100 disabled:opacity-50"
          >
            {shadowLoading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            Verify 3 engines
          </button>
          <button
            type="button"
            disabled={loading || shadowLoading}
            onClick={() => executeCheck(clientItem, offers)}
            className="inline-flex cursor-pointer items-center gap-2 rounded-md bg-[#111315] px-4 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 disabled:opacity-50"
          >
            {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            Compare
            {!loading && <ArrowRight className="h-3.5 w-3.5" />}
          </button>
        </div>
      </section>

      {/* PANE 3 (RIGHT): RADICALLY SIMPLIFIED DECISION VIEW (SAY IT ONCE!) */}
      <section className="flex min-w-0 flex-1 flex-col bg-[#F8F9FA] lg:flex-[1.15]">
        {error && (
          <div className="border-b border-red-200 bg-red-50 px-6 py-3 text-xs font-medium text-red-700">
            {error}
          </div>
        )}

        <div className="min-h-0 flex-1 overflow-y-auto">
          {!result ? (
            <div className="flex h-full items-center justify-center text-xs text-zinc-400">
              {loading ? "Comparing quotes..." : "Select a request to compare."}
            </div>
          ) : (
            <div className="space-y-6 p-6">
              {/* 1. Clean 3-Line Executive Decision (Zero Tech Clutter, Zero Dots) */}
              <div className="flex flex-col justify-between gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-end">
                <div>
                  <div className="text-xs font-medium text-zinc-500">
                    {hasSavings
                      ? "Best supplier"
                      : conclusion?.status === "PENDING_CLARIFICATION"
                      ? "Action needed before ranking"
                      : conclusion?.status === "NO_SAVINGS_BASELINE_BEST"
                      ? "Keep current supplier"
                      : "No matching offer"}
                  </div>
                  <h2 className="mt-1 font-display text-2xl font-bold tracking-tight text-[#111315]">
                    {hasSavings && winner
                      ? winner.supplier_name ||
                        offers[winner.offer_index]?.supplier_name ||
                        winner.product_name
                      : conclusion?.status === "PENDING_CLARIFICATION"
                      ? "Ask supplier to confirm pack size"
                      : conclusion?.status === "NO_SAVINGS_BASELINE_BEST"
                      ? "Your current price is still lowest"
                      : "None of these quotes match"}
                  </h2>
                  <p className="mt-1 text-xs text-zinc-600">
                    {hasSavings && winner && winner.converted_price_idr !== null
                      ? `${formatIDR(winner.converted_price_idr)} per ${clientItem.unit} vs your current ${formatIDR(clientItem.current_price)} (${winner.diff_pct?.toFixed(1)}%)`
                      : conclusion?.status === "PENDING_CLARIFICATION"
                      ? "Buyamia will not guess missing pack quantities or weights."
                      : `Current invoice baseline is ${formatIDR(clientItem.current_price)} per ${clientItem.unit}.`}
                  </p>
                </div>

                {hasSavings && conclusion?.estimated_monthly_savings_idr ? (
                  <div className="shrink-0 sm:text-right">
                    <div className="text-xs font-medium text-emerald-700">Estimated savings</div>
                    <div className="tabular-nums font-display text-3xl font-bold tracking-tight text-emerald-600">
                      {formatIDR(conclusion.estimated_monthly_savings_idr)}
                      <span className="text-sm font-medium text-zinc-500">/mo</span>
                    </div>
                  </div>
                ) : null}
              </div>

              {/* 2. ONE Unified Clean Comparison List (Bar + Details Combined — Zero Repetition!) */}
              <div className="space-y-3">
                <div className="flex items-center justify-between text-xs text-zinc-500">
                  <span className="font-semibold text-[#111315]">
                    Quotes compared per {clientItem.unit}
                  </span>
                  <span className="tabular-nums font-mono text-[11px]">
                    Current baseline: {formatIDR(clientItem.current_price)}
                  </span>
                </div>

                <div className="divide-y divide-zinc-200 overflow-hidden rounded-lg border border-zinc-200 bg-white">
                  {sortedResults.map((row: OfferEvaluationResult) => {
                    const isOpen = !!expandedRows[row.offer_index];
                    const supName =
                      row.supplier_name ||
                      offers[row.offer_index]?.supplier_name ||
                      `Supplier #${row.offer_index + 1}`;
                    const rawPrice =
                      row.supplier_price_idr ??
                      row.raw_price_idr ??
                      offers[row.offer_index]?.price;
                    const prov = row.trace?.semantic_provenance;
                    const cheaper = (row.diff_idr ?? 0) <= 0;

                    return (
                      <div key={row.offer_index} className="px-5 py-4">
                        {/* Top Line: Supplier + Normalized Price */}
                        <div className="flex items-start justify-between gap-4">
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-baseline gap-2">
                              {row.rank === 1 && (
                                <span className="font-mono text-xs font-bold text-emerald-700">
                                  #1
                                </span>
                              )}
                              {row.rank && row.rank > 1 && (
                                <span className="font-mono text-xs font-semibold text-zinc-400">
                                  #{row.rank}
                                </span>
                              )}
                              <span
                                className={`text-sm font-bold ${
                                  row.match === "no"
                                    ? "text-zinc-400 line-through"
                                    : "text-[#111315]"
                                }`}
                              >
                                {supName}
                              </span>
                            </div>
                            <div className="mt-0.5 text-xs text-zinc-500">
                              {row.product_name} ·{" "}
                              <span className="font-mono text-zinc-700">
                                {row.pack_description}
                              </span>{" "}
                              ({formatIDR(rawPrice)})
                            </div>
                          </div>

                          <div className="shrink-0 text-right">
                            {row.match === "yes" && row.converted_price_idr !== null ? (
                              <>
                                <div className="tabular-nums font-display text-lg font-bold leading-none text-[#111315]">
                                  {formatIDR(row.converted_price_idr)}
                                </div>
                                {row.diff_pct !== null && (
                                  <div
                                    className={`tabular-nums mt-1 font-mono text-[11px] font-semibold ${
                                      cheaper ? "text-emerald-700" : "text-red-600"
                                    }`}
                                  >
                                    {row.diff_pct > 0 ? "+" : ""}
                                    {row.diff_pct.toFixed(1)}% vs current
                                  </div>
                                )}
                              </>
                            ) : row.match === "unsure" ? (
                              <span className="text-xs font-semibold text-amber-700">
                                Needs pack info
                              </span>
                            ) : (
                              <span className="text-xs font-medium text-zinc-400">
                                Different product
                              </span>
                            )}
                          </div>
                        </div>

                        {/* Clean Visual Bar (Only for Comparable Quotes) */}
                        {row.match === "yes" && row.converted_price_idr !== null && (
                          <div className="relative mt-3 h-2 w-full overflow-hidden rounded-full bg-zinc-100">
                            <div
                              className="pointer-events-none absolute top-0 bottom-0 z-10 w-[2px] bg-[#111315]/50"
                              style={{ left: `${baselinePct}%` }}
                              title={`Baseline: ${formatIDR(clientItem.current_price)}`}
                            />
                            <div
                              className={`h-full rounded-full ${
                                cheaper ? "bg-emerald-500" : "bg-red-400"
                              }`}
                              style={{
                                width: `${Math.min(
                                  100,
                                  Math.max(8, (row.converted_price_idr / scaleMax) * 100)
                                )}%`,
                              }}
                            />
                          </div>
                        )}

                        {/* Clean Actionable Question (Only When Unsure) */}
                        {row.clarification_question && (
                          <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-md bg-amber-50 px-3.5 py-2.5 text-xs">
                            <span className="min-w-0 flex-1 font-medium text-amber-950">
                              {row.clarification_question}
                            </span>
                            <button
                              type="button"
                              onClick={onGoToQueue}
                              className="inline-flex shrink-0 cursor-pointer items-center gap-1 rounded bg-[#111315] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-zinc-800"
                            >
                              Answer
                              <ArrowRight className="h-3 w-3" />
                            </button>
                          </div>
                        )}

                        {/* Quiet On-Demand Proof Drawer (Hidden Until Clicked!) */}
                        <div className="mt-2.5 flex items-center justify-between">
                          <span className="truncate text-[11.5px] text-zinc-500">
                            {row.match === "no"
                              ? row.reason
                              : row.flags.includes("different_size") && row.match === "yes"
                              ? `Normalized from ${row.pack_description} to ${clientItem.unit}`
                              : row.flags.includes("price_looks_like_error")
                              ? "Price looks unusually high for this unit"
                              : ""}
                          </span>
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedRows((prev) => ({
                                ...prev,
                                [row.offer_index]: !isOpen,
                              }))
                            }
                            className="inline-flex shrink-0 cursor-pointer items-center gap-0.5 text-[11px] font-medium text-zinc-400 hover:text-[#111315]"
                          >
                            {isOpen ? "Hide details" : "Math & details"}
                            {isOpen ? (
                              <ChevronUp className="h-3 w-3" />
                            ) : (
                              <ChevronDown className="h-3 w-3" />
                            )}
                          </button>
                        </div>

                        {isOpen && (
                          <div className="mt-3 space-y-2 border-t border-zinc-100 pt-3 text-xs text-zinc-600">
                            <p>{row.reason}</p>
                            <div className="grid grid-cols-1 gap-2 rounded bg-zinc-50 p-2.5 font-mono text-[11px] sm:grid-cols-3">
                              <div>
                                <span className="text-zinc-400">Formula: </span>
                                <span className="text-[#111315]">
                                  {row.trace?.conversion_formula || "n/a"}
                                </span>
                              </div>
                              <div>
                                <span className="text-zinc-400">Source: </span>
                                <span className="text-[#111315]">
                                  {prov?.source || "rules"}
                                </span>
                              </div>
                              <div className="truncate">
                                <span className="text-zinc-400">Trace: </span>
                                <span className="text-[#111315]">{result.trace_id}</span>
                              </div>
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Quiet Single-Line Technical Footer (Completely Out of the Business Reading Zone) */}
        {result && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-zinc-200 bg-white px-6 py-2 font-mono text-[11px] text-zinc-400">
            <span>
              Engine {result.architecture_option} · {result.metrics.total_latency_ms}ms ·{" "}
              {result.metrics.llm_calls} AI calls · {formatUSD(result.metrics.estimated_cost_usd)}
            </span>
            {shadow && (
              <span className="font-semibold text-emerald-700">
                3-Engine parity: {shadow.all_agree ? "100% match" : "diff"} (Go{" "}
                {shadow.latency_ms.C}ms · Rust {shadow.latency_ms.B}ms · Py {shadow.latency_ms.A}ms)
              </span>
            )}
          </div>
        )}
      </section>
    </div>
  );
};
