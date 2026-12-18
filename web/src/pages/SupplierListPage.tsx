import React, { useMemo, useState } from "react";
import { ArrowRight, Loader2, PackagePlus, Search, X } from "lucide-react";
import { createCatalogItem, deleteCatalogItem, formatIDR } from "../api";
import { formatShortDate } from "../commercial";
import { ImageUploadField } from "../components/ImageUploadField";
import {
  QBreadcrumbs,
  QPagination,
  QSortHeader,
  QStatusBadge,
  QTrashIcon,
  type SortDirection,
} from "../components/QCashPrimitives";
import type {
  CompanyAccount,
  MarketplaceRFQ,
  SupplierQuoteHistoryItem,
  SupplyCatalogItem,
  UserAccount,
} from "../types";

interface SupplierListPageProps {
  activeUser: UserAccount;
  activeCompany: CompanyAccount;
  rfqs: MarketplaceRFQ[];
  myCatalog: SupplyCatalogItem[];
  quoteHistory: SupplierQuoteHistoryItem[];
  onRefresh: () => Promise<void>;
  navigate: (to: string) => void;
}

type MainTab = "rfqs" | "catalog" | "history";
type FilterChip = "all" | "open" | "quoted";
type SortCol = "rfq_id" | "name" | "buyer" | "quantity" | "target" | null;

export const SupplierListPage: React.FC<SupplierListPageProps> = ({
  activeUser,
  activeCompany,
  rfqs,
  myCatalog,
  quoteHistory,
  onRefresh,
  navigate,
}) => {
  const [mainTab, setMainTab] = useState<MainTab>("catalog");
  const [search, setSearch] = useState("");
  const [chip, setChip] = useState<FilterChip>("all");
  const [sortCol, setSortCol] = useState<SortCol>(null);
  const [sortDir, setSortDir] = useState<SortDirection>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  // Add Supply Product Modal
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [form, setForm] = useState({
    product_name: "",
    sku: "",
    category: "Beverage & Dairy",
    pack_description: "karton 12 x 1L",
    price: 240000,
    tax_mode: "include" as "include" | "exclude",
    shipping_fee_idr: 0,
    moq: 2,
    lead_time_days: 1,
    stock_status: "IN_STOCK" as "IN_STOCK" | "LOW_STOCK" | "PREORDER",
    image_url: "",
  });

  const canSell = activeCompany.roles.includes("supplier");

  const counts = useMemo(() => {
    const quoted = rfqs.filter((r) =>
      r.quotes.some((q) => q.supplier_company_id === activeCompany.company_id)
    ).length;
    return {
      all: rfqs.length,
      open: rfqs.length - quoted,
      quoted,
    };
  }, [rfqs, activeCompany.company_id]);

  const toggleSort = (col: Exclude<SortCol, null>) => {
    if (sortCol !== col) {
      setSortCol(col);
      setSortDir("asc");
    } else if (sortDir === "asc") {
      setSortDir("desc");
    } else {
      setSortCol(null);
      setSortDir(null);
    }
  };

  const filteredRfqs = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = rfqs.filter((r) => {
      const hasMyQuote = r.quotes.some(
        (x) => x.supplier_company_id === activeCompany.company_id
      );
      if (chip === "open" && hasMyQuote) return false;
      if (chip === "quoted" && !hasMyQuote) return false;
      if (q) {
        const hay = `${r.rfq_id} ${r.client_item.name} ${r.buyer_company_name} ${r.delivery_location}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (sortCol && sortDir) {
      const mul = sortDir === "asc" ? 1 : -1;
      list = [...list].sort((a, b) => {
        if (sortCol === "rfq_id") return a.rfq_id.localeCompare(b.rfq_id) * mul;
        if (sortCol === "name") return a.client_item.name.localeCompare(b.client_item.name) * mul;
        if (sortCol === "buyer")
          return a.buyer_company_name.localeCompare(b.buyer_company_name) * mul;
        if (sortCol === "quantity") return (a.client_item.quantity - b.client_item.quantity) * mul;
        if (sortCol === "target")
          return ((a.client_item.current_price ?? 0) - (b.client_item.current_price ?? 0)) * mul;
        return 0;
      });
    }
    return list;
  }, [rfqs, activeCompany.company_id, chip, search, sortCol, sortDir]);

  const filteredCatalog = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return myCatalog;
    return myCatalog.filter(
      (c) =>
        c.product_name.toLowerCase().includes(q) ||
        c.sku.toLowerCase().includes(q) ||
        c.category.toLowerCase().includes(q)
    );
  }, [myCatalog, search]);

  const filteredHistory = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return quoteHistory;
    return quoteHistory.filter((h) => {
      const hay = `${h.rfq_id} ${h.buyer_company_name} ${h.requested_item_name} ${h.quote.product_name} ${h.outcome}`.toLowerCase();
      return hay.includes(q);
    });
  }, [quoteHistory, search]);

  const paginatedRfqs = useMemo(() => {
    const start = (page - 1) * pageSize;
    return filteredRfqs.slice(start, start + pageSize);
  }, [filteredRfqs, page, pageSize]);

  async function handleAddSupply(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setErr(null);
    try {
      await createCatalogItem({
        supplier_company_id: activeCompany.company_id,
        created_by_user_id: activeUser.user_id,
        sku: form.sku || undefined,
        product_name: form.product_name,
        category: form.category,
        pack_description: form.pack_description,
        price: Number(form.price) || 0,
        tax_mode: form.tax_mode,
        shipping_fee_idr: Number(form.shipping_fee_idr) || 0,
        moq: Number(form.moq) || 1,
        lead_time_days: Math.max(0, Number(form.lead_time_days) || 0),
        stock_status: form.stock_status,
        image_url: form.image_url || undefined,
      });
      await onRefresh();
      setForm({
        product_name: "",
        sku: "",
        category: "Beverage & Dairy",
        pack_description: "karton 12 x 1L",
        price: 240000,
        tax_mode: "include",
        shipping_fee_idr: 0,
        moq: 2,
        lead_time_days: 1,
        stock_status: "IN_STOCK",
        image_url: "",
      });
      setAddModalOpen(false);
      setMainTab("catalog");
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Failed to add supply product");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDeleteCatalog(catalogId: string) {
    await deleteCatalogItem(catalogId);
    await onRefresh();
  }

  if (!canSell) {
    return (
      <div>
        <QBreadcrumbs items={[{ label: "Procurement" }, { label: "Selling" }]} navigate={navigate} />
        <div className="q-card p-10 text-center">
          <h1 className="font-display text-[20px] font-bold text-[#292929]">
            Selling is disabled for {activeCompany.name}
          </h1>
          <p className="mx-auto mt-2 max-w-md text-[13.5px] text-[#777777]">
            This company is currently set to Buying only. Enable Selling in Profile to list your
            products and send custom quotes to buyers.
          </p>
          <button
            type="button"
            onClick={() => navigate("/profile")}
            className="q-btn-primary mt-5"
          >
            Manage Roles in Profile →
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <QBreadcrumbs
        items={[{ label: "Procurement" }, { label: "Selling" }]}
        navigate={navigate}
      />

      {/* Q-Cash Selling Hub Card */}
      <div className="q-card overflow-hidden">
        <div className="flex flex-col justify-between gap-3 px-6 pt-5 pb-3 sm:flex-row sm:items-center">
          <div>
            <h1 className="font-display text-[20px] font-bold leading-[28px] text-[#292929]">
              Selling Hub
            </h1>
            <p className="mt-0.5 text-[12.5px] text-[#777777]">
              {activeCompany.name} · Manage your products and send quotations to buyers
            </p>
          </div>

          <button
            type="button"
            onClick={() => setAddModalOpen(true)}
            className="q-btn-primary"
          >
            <PackagePlus className="h-4 w-4" />
            Add Product
          </button>
        </div>

        {/* Underline Tabs: My Products (Default) vs Open Buyer Requests */}
        <div className="flex items-center gap-6 border-b border-[#EAEBEB] px-6">
          <button
            type="button"
            onClick={() => {
              setMainTab("catalog");
              setPage(1);
            }}
            className={`relative cursor-pointer py-3 text-[13.5px] transition-colors focus:outline-none focus-visible:text-[#00549B] ${
              mainTab === "catalog"
                ? "font-semibold text-[#006CC7]"
                : "font-medium text-[#777777] hover:text-[#292929]"
            }`}
          >
            My Products ({myCatalog.length})
            {mainTab === "catalog" && (
              <span className="absolute inset-x-0 bottom-0 h-[2.5px] rounded-t bg-[#006CC7]" />
            )}
          </button>

          <button
            type="button"
            onClick={() => {
              setMainTab("rfqs");
              setPage(1);
            }}
            className={`relative cursor-pointer py-3 text-[13.5px] transition-colors focus:outline-none focus-visible:text-[#00549B] ${
              mainTab === "rfqs"
                ? "font-semibold text-[#006CC7]"
                : "font-medium text-[#777777] hover:text-[#292929]"
            }`}
          >
            Open Buyer Requests ({rfqs.length})
            {mainTab === "rfqs" && (
              <span className="absolute inset-x-0 bottom-0 h-[2.5px] rounded-t bg-[#006CC7]" />
            )}
          </button>

          <button
            type="button"
            onClick={() => {
              setMainTab("history");
              setPage(1);
            }}
            className={`relative cursor-pointer py-3 text-[13.5px] transition-colors focus:outline-none focus-visible:text-[#00549B] ${
              mainTab === "history"
                ? "font-semibold text-[#006CC7]"
                : "font-medium text-[#777777] hover:text-[#292929]"
            }`}
          >
            Quote History ({quoteHistory.length})
            {mainTab === "history" && (
              <span className="absolute inset-x-0 bottom-0 h-[2.5px] rounded-t bg-[#006CC7]" />
            )}
          </button>
        </div>

        {/* Filter Chips & Search Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-4">
          {mainTab === "rfqs" ? (
            <div className="flex flex-wrap items-center gap-2">
              {(
                [
                  { key: "all", label: "Matched to My Products", count: counts.all },
                  { key: "open", label: "Not Quoted Yet", count: counts.open },
                  { key: "quoted", label: "Already Quoted", count: counts.quoted },
                ] as const
              ).map((item) => (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => {
                    setChip(item.key);
                    setPage(1);
                  }}
                  className={`q-chip ${chip === item.key ? "q-chip-active" : ""}`}
                >
                  <span>{item.label}</span>
                  <span
                    className={`tabular-nums text-[12px] ${
                      chip === item.key ? "text-[#006CC7]" : "text-[#929393]"
                    }`}
                  >
                    ({item.count})
                  </span>
                </button>
              ))}
            </div>
          ) : mainTab === "catalog" ? (
            <div className="text-[13px] text-[#777777]">
              Only buyer requests matching products in this catalog appear under Open Buyer
              Requests.
            </div>
          ) : (
            <div className="text-[13px] text-[#777777]">
              Complete history of quotations submitted by {activeCompany.name} — including Won,
              Active, and Closed requests.
            </div>
          )}

          <div className="relative w-full sm:w-72">
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder={
                mainTab === "rfqs"
                  ? "Search buyer or item..."
                  : mainTab === "catalog"
                  ? "Search SKU or product..."
                  : "Search quote history..."
              }
              className="field-input h-9 pr-9 pl-3.5 text-[13px]"
            />
            <Search className="pointer-events-none absolute top-1/2 right-3 h-4 w-4 -translate-y-1/2 text-[#777777]" />
          </div>
        </div>

        {/* TAB 1: BUYER REQUESTS TABLE */}
        {mainTab === "rfqs" && (
          <>
            <div className="overflow-x-auto border-t border-[#EAEBEB]">
              <table className="q-table w-full border-collapse text-left text-[13.5px]">
                <thead>
                  <tr>
                    <QSortHeader
                      label="RFQ ID"
                      align="left"
                      activeDirection={sortCol === "rfq_id" ? sortDir : null}
                      onToggle={() => toggleSort("rfq_id")}
                      className="pl-6"
                    />
                    <QSortHeader
                      label="Requested Item"
                      align="left"
                      activeDirection={sortCol === "name" ? sortDir : null}
                      onToggle={() => toggleSort("name")}
                    />
                    <QSortHeader
                      label="Buyer Company"
                      align="left"
                      activeDirection={sortCol === "buyer" ? sortDir : null}
                      onToggle={() => toggleSort("buyer")}
                    />
                    <QSortHeader
                      label="Qty & Unit"
                      align="right"
                      activeDirection={sortCol === "quantity" ? sortDir : null}
                      onToggle={() => toggleSort("quantity")}
                    />
                    <QSortHeader
                      label="Buyer's Budget"
                      align="right"
                      activeDirection={sortCol === "target" ? sortDir : null}
                      onToggle={() => toggleSort("target")}
                    />
                    <th className="px-4 py-3.5 text-center font-semibold text-[#292929]">Status</th>
                    <th className="px-6 py-3.5 text-right font-semibold text-[#292929]">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {paginatedRfqs.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-6 py-14 text-center text-[13.5px] text-[#777777]">
                        No open buyer requests match your current products. Add products in{" "}
                        <strong>My Products</strong> to see matching buyer requests.
                      </td>
                    </tr>
                  ) : (
                    paginatedRfqs.map((rfq) => {
                      const myQuotes = rfq.quotes.filter(
                        (q) =>
                          q.source === "portal" &&
                          q.supplier_company_id === activeCompany.company_id
                      );
                      const matchedName = rfq.matched_catalog_names?.[0];
                      return (
                        <tr
                          key={rfq.rfq_id}
                          onClick={() => navigate(`/selling/${rfq.rfq_id}`)}
                          className="cursor-pointer"
                        >
                          <td className="py-3.5 pr-4 pl-6 font-mono text-[13px] font-semibold text-[#006CC7]">
                            {rfq.rfq_id}
                          </td>
                          <td className="px-4 py-3.5">
                            <div className="flex items-center gap-3">
                              <img
                                src={rfq.image_url || "/uploads/seed_coffee.jpg"}
                                alt=""
                                className="h-10 w-10 shrink-0 rounded-[8px] border border-[#EAEBEB] object-cover"
                              />
                              <div>
                                <div className="font-semibold text-[#292929]">
                                  {rfq.client_item.name}
                                </div>
                                <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[12px] text-[#777777]">
                                  <span>{rfq.due_label}</span>
                                  {matchedName && (
                                    <>
                                      <span>·</span>
                                      <span className="font-medium text-[#006CC7]">
                                        Matches {matchedName}
                                      </span>
                                    </>
                                  )}
                                </div>
                              </div>
                            </div>
                          </td>
                          <td className="px-4 py-3.5">
                            <div className="font-semibold text-[#292929]">
                              {rfq.buyer_company_name}
                            </div>
                            <div className="text-[12px] text-[#777777]">
                              {rfq.delivery_location}
                            </div>
                          </td>
                          <td className="tabular-nums px-4 py-3.5 text-right font-mono text-[13px] text-[#292929]">
                            {rfq.client_item.quantity} × {rfq.client_item.unit}
                          </td>
                          <td className="tabular-nums px-4 py-3.5 text-right">
                            <div className="font-semibold text-[#292929]">
                              {rfq.client_item.current_price != null && rfq.client_item.current_price > 0
                                ? `≤ ${formatIDR(rfq.client_item.current_price)}`
                                : "Open budget"}
                            </div>
                            <div className="text-[11.5px] text-[#777777]">
                              per {rfq.client_item.unit}
                            </div>
                          </td>
                          <td className="px-4 py-3.5 text-center">
                            {myQuotes.length > 0 ? (
                              <QStatusBadge variant="success">
                                Quoted ({myQuotes.length})
                              </QStatusBadge>
                            ) : (
                              <QStatusBadge variant="info">Open</QStatusBadge>
                            )}
                          </td>
                          <td className="px-6 py-3.5 text-right">
                            <span className="inline-flex items-center gap-1 text-[13px] font-semibold text-[#006CC7]">
                              {myQuotes.length > 0 ? "Revise / Withdraw" : "Send quote"}
                              <ArrowRight className="h-3.5 w-3.5" />
                            </span>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            <QPagination
              totalItems={filteredRfqs.length}
              pageSize={pageSize}
              currentPage={page}
              onPageChange={setPage}
              onPageSizeChange={setPageSize}
              itemLabel="buyer requests"
            />
          </>
        )}

        {/* TAB 2: MY SUPPLY CATALOG TABLE */}
        {mainTab === "catalog" && (
          <div className="overflow-x-auto border-t border-[#EAEBEB]">
            <table className="q-table w-full border-collapse text-left text-[13.5px]">
              <thead>
                <tr>
                  <th className="py-3.5 pr-4 pl-6 font-semibold text-[#292929]">SKU</th>
                  <th className="px-4 py-3.5 font-semibold text-[#292929]">Supply Product</th>
                  <th className="px-4 py-3.5 font-semibold text-[#292929]">Pack Size</th>
                  <th className="px-4 py-3.5 text-right font-semibold text-[#292929]">MOQ</th>
                  <th className="px-4 py-3.5 text-right font-semibold text-[#292929]">
                    List Price
                  </th>
                  <th className="px-4 py-3.5 text-center font-semibold text-[#292929]">Stock</th>
                  <th className="px-6 py-3.5 text-right font-semibold text-[#292929]">Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredCatalog.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-6 py-14 text-center text-[13.5px] text-[#777777]">
                      No supply products listed yet. Click <strong>Add Supply Product</strong> to
                      add items your company sells.
                    </td>
                  </tr>
                ) : (
                  filteredCatalog.map((item) => (
                    <tr key={item.catalog_id}>
                      <td className="py-3.5 pr-4 pl-6 font-mono text-[12.5px] font-semibold text-[#006CC7]">
                        {item.sku}
                      </td>
                      <td className="px-4 py-3.5">
                        <div className="flex items-center gap-3">
                          <img
                            src={item.image_url || "/uploads/seed_coffee.jpg"}
                            alt=""
                            className="h-10 w-10 shrink-0 rounded-[8px] border border-[#EAEBEB] object-cover"
                          />
                          <div>
                            <div className="font-semibold text-[#292929]">{item.product_name}</div>
                            <div className="mt-0.5 text-[12px] text-[#777777]">{item.category}</div>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3.5 font-mono text-[13px] text-[#292929]">
                        {item.pack_description}
                      </td>
                      <td className="tabular-nums px-4 py-3.5 text-right font-mono text-[13px] text-[#292929]">
                        {item.moq}
                      </td>
                      <td className="tabular-nums px-4 py-3.5 text-right font-semibold text-[#292929]">
                        {formatIDR(item.price)}
                      </td>
                      <td className="px-4 py-3.5 text-center">
                        <QStatusBadge
                          variant={
                            item.stock_status === "IN_STOCK"
                              ? "success"
                              : item.stock_status === "LOW_STOCK"
                              ? "warning"
                              : "info"
                          }
                        >
                          {item.stock_status === "IN_STOCK"
                            ? "In Stock"
                            : item.stock_status === "LOW_STOCK"
                            ? "Low Stock"
                            : "Pre-Order"}
                        </QStatusBadge>
                      </td>
                      <td className="px-6 py-3.5 text-right">
                        <button
                          type="button"
                          onClick={() => handleDeleteCatalog(item.catalog_id)}
                          title="Remove supply product"
                          className="cursor-pointer rounded-[6px] p-1.5 text-[#B5B6B6] transition-colors hover:bg-[#FCE7E7] hover:text-[#E84040]"
                        >
                          <QTrashIcon className="h-4 w-4" />
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}

        {/* TAB 3: SUPPLIER QUOTE HISTORY TABLE (Won / Active / Not Selected) */}
        {mainTab === "history" && (
          <div className="overflow-x-auto border-t border-[#EAEBEB]">
            <table className="q-table w-full border-collapse text-left text-[13.5px]">
              <thead>
                <tr>
                  <th className="py-3.5 pr-4 pl-6 font-semibold text-[#292929]">RFQ ID</th>
                  <th className="px-4 py-3.5 font-semibold text-[#292929]">Buyer &amp; Request</th>
                  <th className="px-4 py-3.5 font-semibold text-[#292929]">Your Quoted Offer</th>
                  <th className="px-4 py-3.5 text-right font-semibold text-[#292929]">
                    Quoted Price
                  </th>
                  <th className="px-4 py-3.5 text-center font-semibold text-[#292929]">Outcome</th>
                  <th className="px-6 py-3.5 text-right font-semibold text-[#292929]">Date</th>
                </tr>
              </thead>
              <tbody>
                {filteredHistory.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-6 py-14 text-center text-[13.5px] text-[#777777]">
                      No quotations submitted yet.
                    </td>
                  </tr>
                ) : (
                  filteredHistory.map((item) => (
                    <tr
                      key={`${item.rfq_id}-${item.quote.quote_id}`}
                      onClick={() =>
                        item.outcome === "ACTIVE" ? navigate(`/selling/${item.rfq_id}`) : undefined
                      }
                      className={item.outcome === "ACTIVE" ? "cursor-pointer" : ""}
                    >
                      <td className="py-3.5 pr-4 pl-6 font-mono text-[13px] font-semibold text-[#006CC7]">
                        <div>{item.rfq_id}</div>
                        <div className="text-[11px] font-normal text-[#929393]">
                          {item.quote.quote_id}
                          {(item.quote.revision_count ?? 1) > 1
                            ? ` · v${item.quote.revision_count}`
                            : ""}
                        </div>
                      </td>
                      <td className="px-4 py-3.5">
                        <div className="flex items-center gap-3">
                          <img
                            src={
                              item.quote.image_url ||
                              item.rfq_image_url ||
                              "/uploads/seed_coffee.jpg"
                            }
                            alt=""
                            className="h-10 w-10 shrink-0 rounded-[8px] border border-[#EAEBEB] object-cover"
                          />
                          <div>
                            <div className="font-semibold text-[#292929]">
                              {item.requested_item_name}
                            </div>
                            <div className="mt-0.5 text-[12px] text-[#777777]">
                              {item.buyer_company_name} · {item.requested_qty} ×{" "}
                              {item.requested_unit}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3.5">
                        <div className="font-medium text-[#292929]">{item.quote.product_name}</div>
                        <div className="mt-0.5 font-mono text-[12px] text-[#777777]">
                          {item.quote.pack_description} ·{" "}
                          {item.quote.tax_mode === "exclude" ? "Excl. PPN" : "Incl. PPN"}
                        </div>
                      </td>
                      <td className="tabular-nums px-4 py-3.5 text-right font-semibold text-[#292929]">
                        {formatIDR(item.quote.price)}
                      </td>
                      <td className="px-4 py-3.5 text-center">
                        {item.outcome === "WON" ? (
                          <QStatusBadge variant="success">Won</QStatusBadge>
                        ) : item.outcome === "ACTIVE" ? (
                          <QStatusBadge variant="info">Active · Revise</QStatusBadge>
                        ) : (
                          <QStatusBadge variant="neutral">Not Selected</QStatusBadge>
                        )}
                      </td>
                      <td className="px-6 py-3.5 text-right text-[12.5px] text-[#777777]">
                        {formatShortDate(
                          item.outcome === "WON"
                            ? item.awarded_at || item.quote.created_at
                            : item.quote.updated_at || item.quote.created_at
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add Supply Product Modal */}
      {addModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#292929]/40 p-4 backdrop-blur-[1px]"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setAddModalOpen(false);
          }}
        >
          <form
            onSubmit={handleAddSupply}
            className="q-elev-3 w-full max-w-lg overflow-hidden rounded-[12px] border border-[#EAEBEB] bg-white"
          >
            <div className="flex items-center justify-between border-b border-[#EAEBEB] px-6 py-4">
              <div>
                <h2 className="font-display text-[18px] font-bold text-[#292929]">
                  Add Supply Product
                </h2>
                <p className="mt-0.5 text-[12px] text-[#777777]">
                  Add a product that {activeCompany.name} supplies to B2B buyers
                </p>
              </div>
              <button
                type="button"
                onClick={() => setAddModalOpen(false)}
                className="cursor-pointer rounded-[6px] p-1 text-[#777777] hover:bg-[#F8F9F9] hover:text-[#292929]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-4 p-6">
              <ImageUploadField
                label="Product Photo"
                value={form.image_url}
                onChange={(url) => setForm({ ...form, image_url: url })}
              />

              <div className="grid grid-cols-3 gap-3">
                <div className="col-span-2">
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Product Name <span className="text-[#E84040]">*</span>
                  </label>
                  <input
                    required
                    type="text"
                    value={form.product_name}
                    onChange={(e) => setForm({ ...form, product_name: e.target.value })}
                    placeholder="e.g., Greenfields Fresh UHT Milk Full Cream"
                    className="field-input h-10 px-3.5"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    SKU Code
                  </label>
                  <input
                    type="text"
                    value={form.sku}
                    onChange={(e) => setForm({ ...form, sku: e.target.value })}
                    placeholder="e.g., GF-UHT-12"
                    className="field-input h-10 px-3 font-mono text-[13px]"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Pack Description <span className="text-[#E84040]">*</span>
                  </label>
                  <input
                    required
                    type="text"
                    value={form.pack_description}
                    onChange={(e) => setForm({ ...form, pack_description: e.target.value })}
                    placeholder="e.g., karton 12 x 1L"
                    className="field-input h-10 px-3 font-mono text-[13px]"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    List Price (IDR) <span className="text-[#E84040]">*</span>
                  </label>
                  <input
                    required
                    type="number"
                    min={0}
                    step={500}
                    value={form.price}
                    onChange={(e) => setForm({ ...form, price: Number(e.target.value) || 0 })}
                    className="field-input tabular-nums h-10 px-3 font-semibold"
                  />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Category
                  </label>
                  <input
                    type="text"
                    value={form.category}
                    onChange={(e) => setForm({ ...form, category: e.target.value })}
                    className="field-input h-10 px-3"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    MOQ (Packs)
                  </label>
                  <input
                    type="number"
                    min={1}
                    value={form.moq}
                    onChange={(e) => setForm({ ...form, moq: Number(e.target.value) || 1 })}
                    className="field-input tabular-nums h-10 px-3"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Stock Status
                  </label>
                  <select
                    value={form.stock_status}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        stock_status: e.target.value as "IN_STOCK" | "LOW_STOCK" | "PREORDER",
                      })
                    }
                    className="field-input h-10 px-3"
                  >
                    <option value="IN_STOCK">In Stock</option>
                    <option value="LOW_STOCK">Low Stock</option>
                    <option value="PREORDER">Pre-Order</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    PPN 11%
                  </label>
                  <select
                    value={form.tax_mode}
                    onChange={(e) =>
                      setForm({ ...form, tax_mode: e.target.value as "include" | "exclude" })
                    }
                    className="field-input h-10 px-3"
                  >
                    <option value="include">Incl. PPN 11%</option>
                    <option value="exclude">Excl. PPN 11%</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Delivery Fee (IDR)
                  </label>
                  <input
                    type="number"
                    min={0}
                    step={5000}
                    value={form.shipping_fee_idr}
                    onChange={(e) =>
                      setForm({ ...form, shipping_fee_idr: Number(e.target.value) || 0 })
                    }
                    className="field-input tabular-nums h-10 px-3"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Lead Time (H+ days)
                  </label>
                  <input
                    type="number"
                    min={0}
                    value={form.lead_time_days}
                    onChange={(e) =>
                      setForm({ ...form, lead_time_days: Math.max(0, Number(e.target.value) || 0) })
                    }
                    className="field-input tabular-nums h-10 px-3"
                  />
                </div>
              </div>

              {err && <div className="text-[12.5px] font-medium text-[#E84040]">{err}</div>}
            </div>

            <div className="flex items-center justify-end gap-2.5 border-t border-[#EAEBEB] bg-[#F8F9F9] px-6 py-3.5">
              <button
                type="button"
                onClick={() => setAddModalOpen(false)}
                className="q-btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" disabled={submitting} className="q-btn-primary">
                {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                Save Supply Product
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
