import React from "react";
import { ArrowRight, ShoppingBag, Store } from "lucide-react";
import { formatIDR } from "../api";
import { QStatusBadge } from "../components/QCashPrimitives";
import type {
  CompanyAccount,
  MarketplaceRFQ,
  SupplyCatalogItem,
  UserAccount,
} from "../types";

interface HomePageProps {
  activeUser: UserAccount;
  activeCompany: CompanyAccount;
  offereeRfqs: MarketplaceRFQ[];
  supplierRfqs: MarketplaceRFQ[];
  myCatalog: SupplyCatalogItem[];
  openClarifications: number;
  navigate: (to: string) => void;
}

export const HomePage: React.FC<HomePageProps> = ({
  activeUser,
  activeCompany,
  offereeRfqs,
  supplierRfqs,
  myCatalog,
  openClarifications,
  navigate,
}) => {
  const activeBuyingRfqs = offereeRfqs.filter((r) => r.status !== "AWARDED");
  const totalOffersReceived = activeBuyingRfqs.reduce((acc, r) => acc + r.quotes.length, 0);
  const totalMonthlyBaseline = activeBuyingRfqs.reduce(
    (acc, r) => acc + (r.client_item.current_price ?? 0) * r.client_item.quantity,
    0
  );

  const canBuy = activeCompany.roles.includes("offeree");
  const canSell = activeCompany.roles.includes("supplier");

  return (
    <div className="space-y-5">
      {/* Greeting Banner — strictly shows buttons only for enabled roles */}
      <div className="q-card flex flex-col justify-between gap-4 px-6 py-5 sm:flex-row sm:items-center">
        <div>
          <h1 className="font-display text-[22px] font-bold leading-[32px] text-[#292929]">
            Welcome back, {activeUser.full_name}
          </h1>
          <p className="mt-0.5 text-[13px] text-[#777777]">
            {activeCompany.name} · {activeCompany.city}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {canBuy && (
            <button
              type="button"
              onClick={() => navigate("/buying")}
              className="q-btn-primary"
            >
              <ShoppingBag className="h-4 w-4" />
              Buying
            </button>
          )}
          {canSell && (
            <button
              type="button"
              onClick={() => navigate("/selling")}
              className={canBuy ? "q-btn-secondary" : "q-btn-primary"}
            >
              <Store className="h-4 w-4" />
              Selling
            </button>
          )}
        </div>
      </div>

      {/* Role-Aware KPI Strip (hides Buying metrics when Seller-only & Selling metrics when Buyer-only!) */}
      <div
        className={`grid grid-cols-1 gap-4 sm:grid-cols-2 ${
          canBuy && canSell ? "lg:grid-cols-4" : "lg:grid-cols-3"
        }`}
      >
        {canBuy && (
          <>
            <div className="q-card p-5">
              <div className="text-[12.5px] font-medium text-[#777777]">
                Active Purchase Requests
              </div>
              <div className="tabular-nums mt-2 font-display text-[28px] font-bold leading-[36px] text-[#292929]">
                {activeBuyingRfqs.length}
              </div>
              <div className="mt-1.5 text-[12px] text-[#777777]">
                {totalOffersReceived} matched {totalOffersReceived === 1 ? "offer" : "offers"}
              </div>
            </div>

            <div className="q-card p-5">
              <div className="text-[12.5px] font-medium text-[#777777]">Monthly Spend Tracked</div>
              <div className="tabular-nums mt-2 font-display text-[24px] font-bold leading-[36px] text-[#292929]">
                {formatIDR(totalMonthlyBaseline)}
              </div>
              <div className="mt-1.5 text-[12px] text-[#777777]">
                Across active purchase requests
              </div>
            </div>
          </>
        )}

        {canSell && (
          <div className="q-card p-5">
            <div className="text-[12.5px] font-medium text-[#777777]">My Products Listed</div>
            <div className="tabular-nums mt-2 font-display text-[28px] font-bold leading-[36px] text-[#006CC7]">
              {myCatalog.length}
            </div>
            <div className="mt-1.5 text-[12px] text-[#777777]">
              {supplierRfqs.length} open buyer {supplierRfqs.length === 1 ? "request" : "requests"}
            </div>
          </div>
        )}

        {canSell && !canBuy && (
          <>
            <div className="q-card p-5">
              <div className="text-[12.5px] font-medium text-[#777777]">Open Buyer Requests</div>
              <div className="tabular-nums mt-2 font-display text-[28px] font-bold leading-[36px] text-[#292929]">
                {supplierRfqs.length}
              </div>
              <div className="mt-1.5 text-[12px] text-[#777777]">Available to quote right now</div>
            </div>

            <div className="q-card p-5">
              <div className="text-[12.5px] font-medium text-[#777777]">Quotes Submitted</div>
              <div className="tabular-nums mt-2 font-display text-[28px] font-bold leading-[36px] text-[#27AE60]">
                {supplierRfqs.reduce(
                  (acc, r) =>
                    acc +
                    r.quotes.filter((q) => q.supplier_company_id === activeCompany.company_id)
                      .length,
                  0
                )}
              </div>
              <div className="mt-1.5 text-[12px] text-[#777777]">Active buyer negotiations</div>
            </div>
          </>
        )}

        {canBuy && (
          <div className="q-card p-5">
            <div className="text-[12.5px] font-medium text-[#777777]">Needs Clarification</div>
            <div className="tabular-nums mt-2 font-display text-[28px] font-bold leading-[36px] text-[#D16104]">
              {openClarifications}
            </div>
            <button
              type="button"
              onClick={() => navigate("/buying")}
              className="mt-1.5 inline-flex cursor-pointer items-center gap-1 text-[12px] font-semibold text-[#006CC7] hover:text-[#00549B] hover:underline"
            >
              Review in Buying
              <ArrowRight className="h-3 w-3" />
            </button>
          </div>
        )}
      </div>

      {/* Role-Aware Overview Cards */}
      <div className={`grid grid-cols-1 gap-5 ${canBuy && canSell ? "lg:grid-cols-2" : ""}`}>
        {canBuy && (
          <div className="q-card overflow-hidden">
            <div className="flex items-center justify-between border-b border-[#EAEBEB] px-5 py-4">
              <h2 className="text-[15px] font-bold text-[#292929]">Buying · Purchase Requests</h2>
              <button
                type="button"
                onClick={() => navigate("/buying")}
                className="inline-flex cursor-pointer items-center gap-1 text-[13px] font-semibold text-[#006CC7] hover:text-[#00549B] hover:underline"
              >
                View all
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>
            {activeBuyingRfqs.length === 0 ? (
              <div className="p-8 text-center text-[13px] text-[#777777]">
                No active purchase requests under {activeCompany.name}.
              </div>
            ) : (
              <div className="divide-y divide-[#EAEBEB]">
                {activeBuyingRfqs.slice(0, 4).map((r) => (
                  <button
                    key={r.rfq_id}
                    type="button"
                    onClick={() => navigate(`/buying/${r.rfq_id}`)}
                    className="flex w-full cursor-pointer items-center justify-between gap-3 px-5 py-3.5 text-left transition-colors hover:bg-[#F4F9FE]"
                  >
                    <div className="flex min-w-0 items-center gap-3.5">
                      <img
                        src={r.image_url || "/uploads/seed_coffee.jpg"}
                        alt=""
                        className="h-11 w-11 shrink-0 rounded-[8px] border border-[#EAEBEB] object-cover"
                      />
                      <div className="min-w-0">
                        <div className="truncate text-[13.5px] font-semibold text-[#292929]">
                          {r.client_item.name}
                        </div>
                        <div className="mt-0.5 truncate text-[12px] text-[#777777]">
                          <span className="font-mono font-semibold text-[#006CC7]">{r.rfq_id}</span>{" "}
                          · {r.property_unit}
                        </div>
                      </div>
                    </div>
                    <div className="shrink-0 text-right">
                      <QStatusBadge variant={r.quotes.length >= 2 ? "success" : "info"}>
                        {r.quotes.length} {r.quotes.length === 1 ? "offer" : "offers"}
                      </QStatusBadge>
                      <div className="tabular-nums mt-1 font-mono text-[11.5px] text-[#777777]">
                        {r.client_item.current_price != null && r.client_item.current_price > 0
                          ? `${formatIDR(r.client_item.current_price)}/${r.client_item.unit}`
                          : `No baseline / ${r.client_item.unit}`}
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {canSell && (
          <div className="q-card overflow-hidden">
            <div className="flex items-center justify-between border-b border-[#EAEBEB] px-5 py-4">
              <h2 className="text-[15px] font-bold text-[#292929]">
                Selling · Open Buyer Requests
              </h2>
              <button
                type="button"
                onClick={() => navigate("/selling")}
                className="inline-flex cursor-pointer items-center gap-1 text-[13px] font-semibold text-[#006CC7] hover:text-[#00549B] hover:underline"
              >
                Open Selling Hub
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>
            {supplierRfqs.length === 0 ? (
              <div className="p-8 text-center text-[13px] text-[#777777]">
                No open buyer requests right now.
              </div>
            ) : (
              <div className="divide-y divide-[#EAEBEB]">
                {supplierRfqs.slice(0, 4).map((r) => (
                  <button
                    key={r.rfq_id}
                    type="button"
                    onClick={() => navigate(`/selling/${r.rfq_id}`)}
                    className="flex w-full cursor-pointer items-center justify-between gap-3 px-5 py-3.5 text-left transition-colors hover:bg-[#F4F9FE]"
                  >
                    <div className="flex min-w-0 items-center gap-3.5">
                      <img
                        src={r.image_url || "/uploads/seed_coffee.jpg"}
                        alt=""
                        className="h-11 w-11 shrink-0 rounded-[8px] border border-[#EAEBEB] object-cover"
                      />
                      <div className="min-w-0">
                        <div className="truncate text-[13.5px] font-semibold text-[#292929]">
                          {r.client_item.name}
                        </div>
                        <div className="mt-0.5 truncate text-[12px] text-[#777777]">
                          {r.buyer_company_name} · {r.delivery_location}
                        </div>
                      </div>
                    </div>
                    <div className="shrink-0 text-right">
                      <div className="tabular-nums font-mono text-[13px] font-bold text-[#006CC7]">
                        {r.client_item.current_price != null && r.client_item.current_price > 0
                          ? `≤ ${formatIDR(r.client_item.current_price)}`
                          : "Open budget"}
                      </div>
                      <div className="mt-0.5 text-[11.5px] text-[#777777]">
                        {r.client_item.quantity} × {r.client_item.unit}
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
