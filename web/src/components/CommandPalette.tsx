import React, { useMemo, useState } from "react";
import { ArrowRight, Search, X } from "lucide-react";
import type { MarketplaceRFQ } from "../types";

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  navigate: (to: string) => void;
  canBuy: boolean;
  canSell: boolean;
  offereeRfqs: MarketplaceRFQ[];
  supplierRfqs: MarketplaceRFQ[];
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  open,
  onClose,
  navigate,
  canBuy,
  canSell,
  offereeRfqs,
  supplierRfqs,
}) => {
  const [query, setQuery] = useState("");

  const items = useMemo(() => {
    const q = query.trim().toLowerCase();
    const base = [
      { label: "Home Dashboard", sub: "/", to: "/" },
      ...(canBuy ? [{ label: "Buying · My Purchase Requests", sub: "/buying", to: "/buying" }] : []),
      ...(canSell ? [{ label: "Selling · My Products & Buyer Requests", sub: "/selling", to: "/selling" }] : []),
      { label: "Analytics · Spend & Procurement Reports", sub: "/analytics", to: "/analytics" },
      { label: "Settings · AI Model & Runtime Engine", sub: "/settings", to: "/settings" },
      { label: "Profile · Account & Organization", sub: "/profile", to: "/profile" },
      ...(canBuy
        ? offereeRfqs.map((r) => ({
            label: `${r.rfq_id} · ${r.client_item.name}`,
            sub: `Buying · ${r.property_unit}`,
            to: `/buying/${r.rfq_id}`,
          }))
        : []),
      ...(canSell
        ? supplierRfqs.map((r) => ({
            label: `${r.rfq_id} · ${r.client_item.name}`,
            sub: `Open Buyer Request · ${r.buyer_company_name}`,
            to: `/selling/${r.rfq_id}`,
          }))
        : []),
    ];
    if (!q) return base.slice(0, 10);
    return base.filter(
      (i) => i.label.toLowerCase().includes(q) || i.sub.toLowerCase().includes(q)
    );
  }, [query, canBuy, canSell, offereeRfqs, supplierRfqs]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-[#292929]/35 px-4 pt-24 backdrop-blur-[1px]"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="q-elev-3 w-full max-w-xl overflow-hidden rounded-[12px] border border-[#EAEBEB] bg-white">
        <div className="flex items-center gap-3 border-b border-[#EAEBEB] px-4 py-3.5">
          <Search className="h-4 w-4 text-[#006CC7]" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to menu, RFQ ID, or product..."
            className="w-full text-[14px] text-[#292929] placeholder-[#A3A3A3] focus:outline-none"
          />
          <button
            type="button"
            onClick={onClose}
            className="cursor-pointer rounded-[6px] p-1 text-[#777777] hover:bg-[#F8F9F9] hover:text-[#292929]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-80 overflow-y-auto p-2">
          {items.length === 0 ? (
            <div className="px-4 py-8 text-center text-[13px] text-[#777777]">
              No matching menu or RFQ found.
            </div>
          ) : (
            items.map((item) => (
              <button
                key={`${item.to}-${item.label}`}
                type="button"
                onClick={() => {
                  navigate(item.to);
                  setQuery("");
                  onClose();
                }}
                className="flex w-full cursor-pointer items-center justify-between rounded-[8px] px-3 py-2.5 text-left transition-colors hover:bg-[#DDEFFC]/60"
              >
                <div>
                  <div className="text-[13.5px] font-semibold text-[#292929]">{item.label}</div>
                  <div className="text-[11.5px] text-[#777777]">{item.sub}</div>
                </div>
                <ArrowRight className="h-4 w-4 text-[#006CC7]" />
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
