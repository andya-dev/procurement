import React from "react";
import { ArrowRight } from "lucide-react";
import { formatIDR } from "../api";
import { QBreadcrumbs, QStatusBadge } from "../components/QCashPrimitives";
import type {
  CompanyAccount,
  MarketplaceRFQ,
  SupplyCatalogItem,
} from "../types";

interface AnalyticsPageProps {
  activeCompany: CompanyAccount;
  offereeRfqs: MarketplaceRFQ[];
  supplierRfqs: MarketplaceRFQ[];
  myCatalog: SupplyCatalogItem[];
  navigate: (to: string) => void;
}

export const AnalyticsPage: React.FC<AnalyticsPageProps> = ({
  activeCompany,
  offereeRfqs,
  supplierRfqs,
  myCatalog,
  navigate,
}) => {
  const totalSpend = offereeRfqs.reduce(
    (sum, r) => sum + (r.client_item.current_price ?? 0) * r.client_item.quantity,
    0
  );
  const totalOffers = offereeRfqs.reduce((sum, r) => sum + r.quotes.length, 0);
  const catalogOffers = offereeRfqs.reduce(
    (sum, r) => sum + r.quotes.filter((q) => q.source === "catalog").length,
    0
  );
  const quoteOffers = offereeRfqs.reduce(
    (sum, r) => sum + r.quotes.filter((q) => q.source === "portal").length,
    0
  );
  const waOffers = totalOffers - catalogOffers - quoteOffers;
  const awardedCount = offereeRfqs.filter((r) => r.status === "AWARDED").length;

  // Spend breakdown by category
  const byCatMap = new Map<string, { spend: number; requests: number; offers: number }>();
  for (const r of offereeRfqs) {
    const prev = byCatMap.get(r.category) ?? { spend: 0, requests: 0, offers: 0 };
    byCatMap.set(r.category, {
      spend: prev.spend + (r.client_item.current_price ?? 0) * r.client_item.quantity,
      requests: prev.requests + 1,
      offers: prev.offers + r.quotes.length,
    });
  }
  const byCategory = Array.from(byCatMap.entries())
    .map(([category, v]) => ({ category, ...v }))
    .sort((a, b) => b.spend - a.spend);
  const maxCatSpend = Math.max(1, ...byCategory.map((c) => c.spend));

  const sourceRows = [
    { label: "Supplier Catalog (Auto-Matched)", count: catalogOffers, color: "bg-[#006CC7]" },
    { label: "Direct Supplier Quotes", count: quoteOffers, color: "bg-[#F87304]" },
    { label: "WhatsApp / Offline Quotes", count: waOffers, color: "bg-[#27AE60]" },
  ];

  return (
    <div className="space-y-5">
      <div>
        <QBreadcrumbs items={[{ label: "Analytics" }]} navigate={navigate} />
        <h1 className="font-display text-[22px] font-bold leading-[32px] text-[#292929]">
          Spend &amp; Procurement Analytics
        </h1>
        <p className="mt-0.5 text-[13px] text-[#777777]">
          Monthly purchasing volume, offer coverage, and category spend for {activeCompany.name}
        </p>
      </div>

      {/* Clean 4-KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="q-card p-5">
          <div className="text-[12.5px] font-medium text-[#777777]">Monthly Spend Tracked</div>
          <div className="tabular-nums mt-2 font-display text-[24px] font-bold leading-[34px] text-[#292929]">
            {formatIDR(totalSpend)}
          </div>
          <div className="mt-1 text-[12px] text-[#777777]">
            Across {offereeRfqs.length} purchase requests
          </div>
        </div>

        <div className="q-card p-5">
          <div className="text-[12.5px] font-medium text-[#777777]">Total Supplier Offers</div>
          <div className="tabular-nums mt-2 font-display text-[24px] font-bold leading-[34px] text-[#006CC7]">
            {totalOffers}
          </div>
          <div className="mt-1 text-[12px] text-[#777777]">
            {catalogOffers} Catalog · {quoteOffers} Quote · {waOffers} WA
          </div>
        </div>

        <div className="q-card p-5">
          <div className="text-[12.5px] font-medium text-[#777777]">Awarded Requests</div>
          <div className="tabular-nums mt-2 font-display text-[24px] font-bold leading-[34px] text-[#27AE60]">
            {awardedCount} / {offereeRfqs.length}
          </div>
          <div className="mt-1 text-[12px] text-[#777777]">
            {offereeRfqs.length - awardedCount} still comparing offers
          </div>
        </div>

        <div className="q-card p-5">
          <div className="text-[12.5px] font-medium text-[#777777]">Selling Pipeline</div>
          <div className="tabular-nums mt-2 font-display text-[24px] font-bold leading-[34px] text-[#292929]">
            {myCatalog.length} Products
          </div>
          <div className="mt-1 text-[12px] text-[#777777]">
            {supplierRfqs.length} open buyer requests
          </div>
        </div>
      </div>

      {/* Category Spend & Offer Source Breakdown */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="q-card p-6 lg:col-span-7">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-[17px] font-bold text-[#292929]">
              Monthly Spend by Category
            </h2>
            <button
              type="button"
              onClick={() => navigate("/buying")}
              className="inline-flex cursor-pointer items-center gap-1 text-[12.5px] font-semibold text-[#006CC7] hover:underline"
            >
              View Buying
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>

          {byCategory.length === 0 ? (
            <div className="py-12 text-center text-[13px] text-[#777777]">
              No purchase requests tracked under this company yet.
            </div>
          ) : (
            <div className="mt-5 space-y-4">
              {byCategory.map((row) => {
                const pct = Math.max(8, Math.round((row.spend / maxCatSpend) * 100));
                return (
                  <div key={row.category}>
                    <div className="flex items-baseline justify-between text-[13px]">
                      <span className="font-semibold text-[#292929]">{row.category}</span>
                      <span className="tabular-nums font-bold text-[#292929]">
                        {formatIDR(row.spend)}
                      </span>
                    </div>
                    <div className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-[#EAEBEB]">
                      <div
                        className="h-full rounded-full bg-[#006CC7]"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <div className="mt-1 text-[11.5px] text-[#777777]">
                      {row.requests} {row.requests === 1 ? "request" : "requests"} · {row.offers}{" "}
                      {row.offers === 1 ? "offer" : "offers"} received
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="q-card p-6 lg:col-span-5">
          <h2 className="font-display text-[17px] font-bold text-[#292929]">Offer Channels</h2>
          <p className="mt-0.5 text-[12.5px] text-[#777777]">
            Where incoming supplier prices originate across your requests
          </p>

          <div className="mt-5 space-y-4">
            {sourceRows.map((s) => {
              const share = totalOffers > 0 ? Math.round((s.count / totalOffers) * 100) : 0;
              return (
                <div key={s.label}>
                  <div className="flex items-center justify-between text-[13px]">
                    <span className="font-medium text-[#292929]">{s.label}</span>
                    <span className="tabular-nums font-semibold text-[#525252]">
                      {s.count} ({share}%)
                    </span>
                  </div>
                  <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-[#EAEBEB]">
                    <div
                      className={`h-full rounded-full ${s.color}`}
                      style={{ width: `${Math.max(share, s.count > 0 ? 6 : 0)}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          <div className="mt-6 border-t border-[#EAEBEB] pt-4">
            <div className="flex items-center justify-between text-[13px]">
              <span className="text-[#777777]">Average offers per request</span>
              <QStatusBadge variant="info">
                {offereeRfqs.length > 0 ? (totalOffers / offereeRfqs.length).toFixed(1) : "0.0"} offers
              </QStatusBadge>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
