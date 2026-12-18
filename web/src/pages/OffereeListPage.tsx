import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  ChevronDown,
  Loader2,
  Lock,
  Plus,
  RefreshCw,
  Search,
  X,
} from "lucide-react";
import {
  createRFQ,
  deleteRFQ,
  formatIDR,
  listClarifications,
  matchClarificationsToCompanyRfqs,
  resolveClarification,
  updateQuote,
  type EnrichedClarification,
} from "../api";
import { ImageUploadField } from "../components/ImageUploadField";
import {
  QBreadcrumbs,
  QEyeIcon,
  QPagination,
  QSortHeader,
  QStatusBadge,
  QTrashIcon,
  type SortDirection,
} from "../components/QCashPrimitives";
import type {
  ClarificationTicket,
  CompanyAccount,
  EngineKey,
  MarketplaceRFQ,
  UserAccount,
} from "../types";

interface OffereeListPageProps {
  activeUser: UserAccount;
  activeCompany: CompanyAccount;
  rfqs: MarketplaceRFQ[];
  engine: EngineKey;
  onRefresh: () => Promise<void>;
  onTicketsChanged: () => void;
  navigate: (to: string) => void;
}

type StatusChip = "all" | "ready" | "single" | "none";
type SortCol = "rfq_id" | "name" | "quantity" | "current_price" | "quotes" | null;

export const OffereeListPage: React.FC<OffereeListPageProps> = ({
  activeUser,
  activeCompany,
  rfqs,
  engine,
  onRefresh,
  onTicketsChanged,
  navigate,
}) => {
  const [search, setSearch] = useState("");
  const [activeTab, setActiveTab] = useState<"active" | "clarifications" | "history">("active");
  const [chip, setChip] = useState<StatusChip>("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("ALL");
  const [catPopoverOpen, setCatPopoverOpen] = useState(false);
  const [sortCol, setSortCol] = useState<SortCol>(null);
  const [sortDir, setSortDir] = useState<SortDirection>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [refreshing, setRefreshing] = useState(false);

  // Company-scoped Clarifications (live PG16 joined to active company's RFQs)
  const [rawTickets, setRawTickets] = useState<ClarificationTicket[]>([]);
  const [loadingTickets, setLoadingTickets] = useState(false);

  // Clean Resolve Clarification Modal
  const [resolveTarget, setResolveTarget] = useState<EnrichedClarification | null>(null);
  const [resolveInput, setResolveInput] = useState("");
  const [resolveErr, setResolveErr] = useState<string | null>(null);
  const [resolving, setResolving] = useState(false);

  // Clean Delete Request Confirmation Modal
  const [deleteTarget, setDeleteTarget] = useState<MarketplaceRFQ | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteErr, setDeleteErr] = useState<string | null>(null);

  // Create Request Modal (strictly immutable once published)
  const [modalOpen, setModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [form, setForm] = useState({
    name: "",
    unit: "1 L",
    quantity: 20,
    current_price: 25000,
    property_unit: activeCompany.name,
    delivery_location: activeCompany.city,
    category: "Beverage & Dairy",
    closes_in_days: 3,
    image_url: "",
  });

  const catRef = useRef<HTMLDivElement>(null);
  const canBuy = activeCompany.roles.includes("offeree");

  const activeRfqs = useMemo(() => rfqs.filter((r) => r.status !== "AWARDED"), [rfqs]);
  const awardedRfqs = useMemo(() => rfqs.filter((r) => r.status === "AWARDED"), [rfqs]);

  const enrichedClarifications: EnrichedClarification[] = useMemo(
    () => matchClarificationsToCompanyRfqs(rawTickets, activeRfqs),
    [rawTickets, activeRfqs]
  );

  async function loadTickets() {
    setLoadingTickets(true);
    try {
      const res = await listClarifications(engine, "OPEN");
      setRawTickets(res.tickets ?? []);
    } catch {
      setRawTickets([]);
    } finally {
      setLoadingTickets(false);
    }
  }

  useEffect(() => {
    loadTickets();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [engine, activeCompany.company_id]);

  const categories = useMemo(
    () => Array.from(new Set(rfqs.map((r) => r.category))).sort(),
    [rfqs]
  );

  const counts = useMemo(
    () => ({
      all: activeRfqs.length,
      ready: activeRfqs.filter((r) => r.quotes.length >= 2).length,
      single: activeRfqs.filter((r) => r.quotes.length === 1).length,
      none: activeRfqs.filter((r) => r.quotes.length === 0).length,
    }),
    [activeRfqs]
  );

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

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = rfqs.filter((r) => {
      if (activeTab === "active") {
        if (r.status === "AWARDED") return false;
        if (chip === "ready" && r.quotes.length < 2) return false;
        if (chip === "single" && r.quotes.length !== 1) return false;
        if (chip === "none" && r.quotes.length > 0) return false;
      } else if (activeTab === "history") {
        if (r.status !== "AWARDED") return false;
      }
      if (categoryFilter !== "ALL" && r.category !== categoryFilter) return false;
      if (q) {
        const hay = `${r.rfq_id} ${r.client_item.name} ${r.property_unit} ${r.category}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (sortCol && sortDir) {
      const mul = sortDir === "asc" ? 1 : -1;
      list = [...list].sort((a, b) => {
        if (sortCol === "rfq_id") return a.rfq_id.localeCompare(b.rfq_id) * mul;
        if (sortCol === "name") return a.client_item.name.localeCompare(b.client_item.name) * mul;
        if (sortCol === "quantity") return (a.client_item.quantity - b.client_item.quantity) * mul;
        if (sortCol === "current_price")
          return ((a.client_item.current_price ?? 0) - (b.client_item.current_price ?? 0)) * mul;
        if (sortCol === "quotes") return (a.quotes.length - b.quotes.length) * mul;
        return 0;
      });
    }
    return list;
  }, [rfqs, activeTab, chip, categoryFilter, search, sortCol, sortDir]);

  const paginated = useMemo(() => {
    const start = (page - 1) * pageSize;
    return filtered.slice(start, start + pageSize);
  }, [filtered, page, pageSize]);

  async function handleManualRefresh() {
    setRefreshing(true);
    try {
      await Promise.all([onRefresh(), loadTickets()]);
    } finally {
      setRefreshing(false);
    }
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!form.name.trim() || !form.unit.trim() || Number(form.quantity) < 1 || Number(form.current_price) <= 0) {
      setErr("Please enter a valid item name, unit, quantity (>= 1), and current price (> 0).");
      return;
    }
    setSubmitting(true);
    setErr(null);
    try {
      const created = await createRFQ({
        buyer_company_id: activeCompany.company_id,
        created_by_user_id: activeUser.user_id,
        name: form.name.trim(),
        unit: form.unit.trim(),
        quantity: Number(form.quantity),
        current_price: Number(form.current_price),
        property_unit: form.property_unit.trim() || activeCompany.name,
        delivery_location: form.delivery_location.trim() || activeCompany.city,
        category: form.category.trim() || "Hospitality Supply",
        closes_in_days: Number(form.closes_in_days) || 3,
        image_url: form.image_url || undefined,
      });
      await onRefresh();
      setModalOpen(false);
      navigate(`/buying/${created.rfq_id}`);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Failed to create request");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    setDeleteErr(null);
    try {
      await deleteRFQ(deleteTarget.rfq_id, activeCompany.company_id);
      setDeleteTarget(null);
      await Promise.all([onRefresh(), loadTickets()]);
      onTicketsChanged();
    } catch (ex) {
      setDeleteErr(ex instanceof Error ? ex.message : "Failed to delete request");
    } finally {
      setDeleting(false);
    }
  }

  async function handleConfirmClarification(decision: "yes" | "no") {
    if (!resolveTarget) return;
    const trimmed = resolveInput.trim();
    if (decision === "yes") {
      if (!trimmed) {
        setResolveErr("Enter the confirmed pack size (e.g., 1 dus isi 12 x 1L) before confirming.");
        return;
      }
      if (
        resolveTarget.quote &&
        trimmed.toLowerCase() === resolveTarget.quote.pack_description.trim().toLowerCase()
      ) {
        setResolveErr(
          `Pack size is still '${trimmed}'. Please specify exact count, weight, or volume.`
        );
        return;
      }
    }
    setResolving(true);
    setResolveErr(null);
    try {
      const answerText = decision === "yes" ? trimmed : "Confirmed not a matching product.";
      await resolveClarification(engine, resolveTarget.ticket.ticket_id, {
        approved_match: decision,
        human_answer: answerText,
        resolved_by: activeUser.full_name,
      });
      if (decision === "yes" && resolveTarget.quote && resolveTarget.quote.source !== "catalog") {
        await updateQuote(resolveTarget.rfq.rfq_id, resolveTarget.quote.quote_id, {
          pack_description: answerText,
        });
      }
      setResolveTarget(null);
      setResolveInput("");
      await Promise.all([loadTickets(), onRefresh()]);
      onTicketsChanged();
    } catch (ex) {
      setResolveErr(ex instanceof Error ? ex.message : "Failed to save clarification");
    } finally {
      setResolving(false);
    }
  }

  if (!canBuy) {
    return (
      <div>
        <QBreadcrumbs items={[{ label: "Procurement" }, { label: "Buying" }]} navigate={navigate} />
        <div className="q-card p-10 text-center">
          <h1 className="font-display text-[20px] font-bold text-[#292929]">
            Buying is disabled for {activeCompany.name}
          </h1>
          <p className="mx-auto mt-2 max-w-md text-[13.5px] text-[#777777]">
            This company is currently set to Selling only. Enable Buying in Profile to create
            purchase requests and compare supplier offers.
          </p>
          <button
            type="button"
            onClick={() => navigate("/profile")}
            className="q-btn-primary mt-5"
          >
            Open Profile Settings
          </button>
        </div>
      </div>
    );
  }

  return (
    <div>
      <QBreadcrumbs
        items={[{ label: "Procurement" }, { label: "Buying" }]}
        navigate={navigate}
      />

      <div className="q-card overflow-hidden">
        {/* Card Header Row */}
        <div className="flex flex-col justify-between gap-4 px-6 pt-5 pb-3 sm:flex-row sm:items-center">
          <div>
            <h1 className="font-display text-[20px] font-bold leading-[28px] text-[#292929]">
              My Purchase Requests
            </h1>
            <div className="mt-0.5 flex items-center gap-2 text-[12px] text-[#929393]">
              <span>{activeCompany.name}</span>
              <span>·</span>
              <button
                type="button"
                onClick={handleManualRefresh}
                className="inline-flex cursor-pointer items-center gap-1 font-semibold text-[#006CC7] hover:text-[#00549B] focus:outline-none"
              >
                <RefreshCw className={`h-3 w-3 ${refreshing ? "animate-spin" : ""}`} />
                Refresh
              </button>
            </div>
          </div>

          <button type="button" onClick={() => setModalOpen(true)} className="q-btn-primary">
            <Plus className="h-4 w-4" />
            New Purchase Request
          </button>
        </div>

        {/* Clean Underline Tabs (zero ugly browser black focus ring) */}
        <div className="flex items-center gap-6 border-b border-[#EAEBEB] px-6">
          <button
            type="button"
            onClick={() => {
              setActiveTab("active");
              setPage(1);
            }}
            className={`relative cursor-pointer py-3 text-[13.5px] transition-colors focus:outline-none focus-visible:text-[#00549B] ${
              activeTab === "active"
                ? "font-semibold text-[#006CC7]"
                : "font-medium text-[#777777] hover:text-[#292929]"
            }`}
          >
            Active Requests ({activeRfqs.length})
            {activeTab === "active" && (
              <span className="absolute inset-x-0 bottom-0 h-[2.5px] rounded-t bg-[#006CC7]" />
            )}
          </button>

          <button
            type="button"
            onClick={() => {
              setActiveTab("clarifications");
              loadTickets();
            }}
            className={`relative inline-flex cursor-pointer items-center gap-1.5 py-3 text-[13.5px] transition-colors focus:outline-none focus-visible:text-[#00549B] ${
              activeTab === "clarifications"
                ? "font-semibold text-[#006CC7]"
                : "font-medium text-[#777777] hover:text-[#292929]"
            }`}
          >
            <span>Needs Clarification</span>
            {enrichedClarifications.length > 0 && (
              <span className="tabular-nums rounded-full bg-[#FDF8E9] px-2 py-0.5 font-mono text-[11px] font-bold text-[#9A7405]">
                {enrichedClarifications.length}
              </span>
            )}
            {activeTab === "clarifications" && (
              <span className="absolute inset-x-0 bottom-0 h-[2.5px] rounded-t bg-[#006CC7]" />
            )}
          </button>

          <button
            type="button"
            onClick={() => {
              setActiveTab("history");
              setPage(1);
            }}
            className={`relative cursor-pointer py-3 text-[13.5px] transition-colors focus:outline-none focus-visible:text-[#00549B] ${
              activeTab === "history"
                ? "font-semibold text-[#006CC7]"
                : "font-medium text-[#777777] hover:text-[#292929]"
            }`}
          >
            Awarded ({awardedRfqs.length})
            {activeTab === "history" && (
              <span className="absolute inset-x-0 bottom-0 h-[2.5px] rounded-t bg-[#006CC7]" />
            )}
          </button>
        </div>

        {/* =================================================================
            TAB 2: NEEDS CLARIFICATION — CRISP Q-CASH TABLE (matches Active!)
            ================================================================= */}
        {activeTab === "clarifications" ? (
          <div className="overflow-x-auto">
            <table className="q-table w-full border-collapse text-left text-[13.5px]">
              <thead>
                <tr>
                  <th className="py-3.5 pr-4 pl-6 font-semibold text-[#292929]">Request ID</th>
                  <th className="px-4 py-3.5 font-semibold text-[#292929]">Item &amp; Offer</th>
                  <th className="px-4 py-3.5 font-semibold text-[#292929]">
                    Question to Confirm
                  </th>
                  <th className="px-4 py-3.5 text-right font-semibold text-[#292929]">
                    Quoted Price
                  </th>
                  <th className="px-6 py-3.5 text-right font-semibold text-[#292929]">Actions</th>
                </tr>
              </thead>
              <tbody>
                {loadingTickets && enrichedClarifications.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-6 py-14 text-center text-[13px] text-[#777777]">
                      <span className="inline-flex items-center gap-2">
                        <Loader2 className="h-4 w-4 animate-spin text-[#006CC7]" />
                        Loading pending clarifications...
                      </span>
                    </td>
                  </tr>
                ) : enrichedClarifications.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-6 py-14 text-center text-[13.5px] text-[#777777]">
                      All supplier offers for {activeCompany.name} have clear pack sizes.
                    </td>
                  </tr>
                ) : (
                  enrichedClarifications.map((item) => {
                    const { ticket: tk, rfq, quote } = item;
                    const photo = quote?.image_url || rfq.image_url || "/uploads/seed_coffee.jpg";
                    return (
                      <tr key={tk.ticket_id}>
                        <td className="py-3.5 pr-4 pl-6 align-middle">
                          <button
                            type="button"
                            onClick={() => navigate(`/buying/${rfq.rfq_id}`)}
                            className="cursor-pointer font-mono text-[13px] font-semibold text-[#006CC7] hover:underline"
                          >
                            {rfq.rfq_id}
                          </button>
                          <div className="mt-0.5 text-[11.5px] text-[#777777]">
                            {rfq.property_unit}
                          </div>
                        </td>
                        <td className="px-4 py-3.5 align-middle">
                          <div className="flex items-center gap-3">
                            <img
                              src={photo}
                              alt=""
                              className="h-10 w-10 shrink-0 rounded-[8px] border border-[#EAEBEB] object-cover"
                            />
                            <div className="min-w-0">
                              <div className="font-semibold text-[#292929]">
                                {rfq.client_item.name}
                              </div>
                              {quote && (
                                <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[12px] text-[#777777]">
                                  <span>{quote.supplier_name}</span>
                                  <span>·</span>
                                  <span className="font-mono font-medium text-[#292929]">
                                    {quote.pack_description}
                                  </span>
                                  <QStatusBadge
                                    variant={
                                      quote.source === "catalog"
                                        ? "info"
                                        : quote.source === "portal"
                                        ? "orange"
                                        : "success"
                                    }
                                    className="!px-1.5 !py-0.5 !text-[10.5px]"
                                  >
                                    {quote.source === "catalog"
                                      ? "Catalog"
                                      : quote.source === "portal"
                                      ? "Quote"
                                      : "WhatsApp"}
                                  </QStatusBadge>
                                </div>
                              )}
                            </div>
                          </div>
                        </td>
                        <td className="max-w-sm px-4 py-3.5 align-middle text-[12.5px] leading-snug text-[#525252]">
                          {tk.question}
                        </td>
                        <td className="tabular-nums px-4 py-3.5 text-right align-middle">
                          {quote ? (
                            <>
                              <div className="font-semibold text-[#292929]">
                                {formatIDR(quote.price)}
                              </div>
                              <div className="text-[11.5px] text-[#777777]">
                                {rfq.client_item.current_price != null && rfq.client_item.current_price > 0
                                  ? `vs ${formatIDR(rfq.client_item.current_price)}/${rfq.client_item.unit}`
                                  : "No baseline price"}
                              </div>
                            </>
                          ) : (
                            <span className="text-[#929393]">—</span>
                          )}
                        </td>
                        <td className="px-6 py-3.5 text-right align-middle">
                          <div className="inline-flex items-center justify-end gap-1.5">
                            <button
                              type="button"
                              onClick={() => navigate(`/buying/${rfq.rfq_id}`)}
                              title="View full comparison"
                              className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-[8px] border border-[#EAEBEB] bg-white text-[#525252] transition-colors hover:border-[#006CC7] hover:bg-[#DDEFFC]/40 hover:text-[#006CC7]"
                            >
                              <QEyeIcon className="h-4 w-4" />
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setResolveTarget(item);
                                setResolveInput(rfq.default_supplier_hint?.quick_fix_pack || "");
                                setResolveErr(null);
                              }}
                              className="q-btn-primary !px-3 !py-1.5 !text-[12.5px]"
                            >
                              Resolve
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        ) : (
          /* =================================================================
             TABS 1 & 3: ACTIVE REQUESTS & AWARDED TABLE
             ================================================================= */
          <>
            {activeTab === "active" && (
              <div className="flex flex-wrap items-center gap-2 px-6 pt-4">
                {(
                  [
                    { key: "all", label: "All", count: counts.all },
                    { key: "ready", label: "Ready to Compare", count: counts.ready },
                    { key: "single", label: "1 Offer In", count: counts.single },
                    { key: "none", label: "Waiting for Offers", count: counts.none },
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
            )}

            {/* Dashed Category Filter Pill + Search */}
            <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-4">
              <div className="flex flex-wrap items-center gap-2">
                <div ref={catRef} className="relative">
                  <button
                    type="button"
                    onClick={() => setCatPopoverOpen((v) => !v)}
                    className={`q-chip-dashed ${
                      categoryFilter !== "ALL" ? "q-chip-dashed-active" : ""
                    }`}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    <span>{categoryFilter === "ALL" ? "Category" : categoryFilter}</span>
                    <ChevronDown className="h-3.5 w-3.5" />
                  </button>

                  {catPopoverOpen && (
                    <div className="q-elev-2 absolute top-full left-0 z-30 mt-1.5 w-56 rounded-[10px] border border-[#EAEBEB] bg-white p-2">
                      <div className="px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-[#929393]">
                        Filter Category
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          setCategoryFilter("ALL");
                          setCatPopoverOpen(false);
                          setPage(1);
                        }}
                        className={`mt-1 block w-full cursor-pointer rounded-[6px] px-2.5 py-1.5 text-left text-[13px] ${
                          categoryFilter === "ALL"
                            ? "bg-[#DDEFFC] font-semibold text-[#006CC7]"
                            : "text-[#292929] hover:bg-[#F8F9F9]"
                        }`}
                      >
                        All Categories
                      </button>
                      {categories.map((cat) => (
                        <button
                          key={cat}
                          type="button"
                          onClick={() => {
                            setCategoryFilter(cat);
                            setCatPopoverOpen(false);
                            setPage(1);
                          }}
                          className={`mt-0.5 block w-full cursor-pointer rounded-[6px] px-2.5 py-1.5 text-left text-[13px] ${
                            categoryFilter === cat
                              ? "bg-[#DDEFFC] font-semibold text-[#006CC7]"
                              : "text-[#292929] hover:bg-[#F8F9F9]"
                          }`}
                        >
                          {cat}
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                {(categoryFilter !== "ALL" ||
                  (activeTab === "active" && chip !== "all") ||
                  search.trim() !== "") && (
                  <button
                    type="button"
                    onClick={() => {
                      setCategoryFilter("ALL");
                      setChip("all");
                      setSearch("");
                      setPage(1);
                    }}
                    className="cursor-pointer px-2 text-[12.5px] font-semibold text-[#006CC7] hover:underline"
                  >
                    Reset filters
                  </button>
                )}
              </div>

              <div className="relative w-full sm:w-72">
                <input
                  type="text"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Search..."
                  className="field-input h-9 pr-9 pl-3.5 text-[13px]"
                />
                <Search className="pointer-events-none absolute top-1/2 right-3 h-4 w-4 -translate-y-1/2 text-[#777777]" />
              </div>
            </div>

            {/* Enterprise Table with Eye & Delete Action Column */}
            <div className="overflow-x-auto border-t border-[#EAEBEB]">
              <table className="q-table w-full border-collapse text-left text-[13.5px]">
                <thead>
                  <tr>
                    <QSortHeader
                      label="Request ID"
                      align="left"
                      activeDirection={sortCol === "rfq_id" ? sortDir : null}
                      onToggle={() => toggleSort("rfq_id")}
                      className="pl-6"
                    />
                    <QSortHeader
                      label="Item & Property"
                      align="left"
                      activeDirection={sortCol === "name" ? sortDir : null}
                      onToggle={() => toggleSort("name")}
                    />
                    <QSortHeader
                      label="Monthly Qty"
                      align="right"
                      activeDirection={sortCol === "quantity" ? sortDir : null}
                      onToggle={() => toggleSort("quantity")}
                    />
                    <QSortHeader
                      label="Current Price"
                      align="right"
                      activeDirection={sortCol === "current_price" ? sortDir : null}
                      onToggle={() => toggleSort("current_price")}
                    />
                    <QSortHeader
                      label="Offers"
                      align="center"
                      activeDirection={sortCol === "quotes" ? sortDir : null}
                      onToggle={() => toggleSort("quotes")}
                    />
                    <th className="px-4 py-3.5 text-center font-semibold text-[#292929]">Status</th>
                    <th className="px-6 py-3.5 text-right font-semibold text-[#292929]">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {paginated.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-6 py-14 text-center text-[13.5px] text-[#777777]">
                        {activeTab === "history"
                          ? "No awarded purchase requests yet."
                          : "No matching purchase requests found."}
                      </td>
                    </tr>
                  ) : (
                    paginated.map((rfq) => {
                      const catalogCount = rfq.quotes.filter((q) => q.source === "catalog").length;
                      const portalCount = rfq.quotes.filter((q) => q.source === "portal").length;
                      const waCount = rfq.quotes.filter((q) => q.source === "whatsapp").length;
                      const breakdownParts = [
                        catalogCount > 0 ? `${catalogCount} Catalog` : null,
                        portalCount > 0 ? `${portalCount} Quote` : null,
                        waCount > 0 ? `${waCount} WA` : null,
                      ].filter(Boolean);
                      const isAwarded = rfq.status === "AWARDED";

                      return (
                        <tr key={rfq.rfq_id}>
                          <td className="py-3.5 pr-4 pl-6">
                            <button
                              type="button"
                              onClick={() => navigate(`/buying/${rfq.rfq_id}`)}
                              className="cursor-pointer font-mono text-[13px] font-semibold text-[#006CC7] hover:underline"
                            >
                              {rfq.rfq_id}
                            </button>
                          </td>
                          <td
                            onClick={() => navigate(`/buying/${rfq.rfq_id}`)}
                            className="cursor-pointer px-4 py-3.5"
                          >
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
                                <div className="mt-0.5 text-[12px] text-[#777777]">
                                  {rfq.property_unit} · {rfq.category}
                                </div>
                              </div>
                            </div>
                          </td>
                          <td className="tabular-nums px-4 py-3.5 text-right font-mono text-[13px] text-[#292929]">
                            {rfq.client_item.quantity} × {rfq.client_item.unit}
                          </td>
                          <td className="tabular-nums px-4 py-3.5 text-right">
                            <div className="font-semibold text-[#292929]">
                              {rfq.client_item.current_price != null && rfq.client_item.current_price > 0
                                ? formatIDR(rfq.client_item.current_price)
                                : "No baseline"}
                            </div>
                            <div className="text-[11.5px] text-[#777777]">
                              per {rfq.client_item.unit}
                            </div>
                          </td>
                          <td className="px-4 py-3.5 text-center">
                            <div className="font-semibold text-[#292929]">
                              {rfq.quotes.length} {rfq.quotes.length === 1 ? "offer" : "offers"}
                            </div>
                            <div className="text-[11.5px] text-[#777777]">
                              {breakdownParts.length > 0 ? breakdownParts.join(" · ") : "None yet"}
                            </div>
                          </td>
                          <td className="px-4 py-3.5 text-center">
                            {isAwarded ? (
                              <QStatusBadge variant="info">
                                {rfq.awarded_supplier_name ? "Awarded" : "Completed"}
                              </QStatusBadge>
                            ) : (
                              <QStatusBadge
                                variant={
                                  rfq.quotes.length >= 2
                                    ? "success"
                                    : rfq.quotes.length === 1
                                    ? "warning"
                                    : "neutral"
                                }
                              >
                                {rfq.quotes.length >= 2
                                  ? "Comparing"
                                  : rfq.quotes.length === 1
                                  ? "1 Offer In"
                                  : "Waiting"}
                              </QStatusBadge>
                            )}
                          </td>
                          <td className="px-6 py-3.5 text-right">
                            <div className="inline-flex items-center justify-end gap-1.5">
                              <button
                                type="button"
                                onClick={() => navigate(`/buying/${rfq.rfq_id}`)}
                                title="View & compare offers"
                                className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-[8px] border border-[#EAEBEB] bg-white text-[#525252] transition-colors hover:border-[#006CC7] hover:bg-[#DDEFFC]/40 hover:text-[#006CC7]"
                              >
                                <QEyeIcon className="h-4 w-4" />
                              </button>
                              <button
                                type="button"
                                disabled={isAwarded}
                                onClick={() => {
                                  setDeleteTarget(rfq);
                                  setDeleteErr(null);
                                }}
                                title={
                                  isAwarded
                                    ? "Awarded requests are locked and cannot be deleted"
                                    : "Delete request"
                                }
                                className={`inline-flex h-8 w-8 items-center justify-center rounded-[8px] border transition-colors ${
                                  isAwarded
                                    ? "cursor-not-allowed border-[#EAEBEB] bg-[#F8F9F9] text-[#D3D4D4]"
                                    : "cursor-pointer border-[#EAEBEB] bg-white text-[#777777] hover:border-[#F6B7B7] hover:bg-[#FCE7E7] hover:text-[#E84040]"
                                }`}
                              >
                                <QTrashIcon className="h-4 w-4" />
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            <QPagination
              totalItems={filtered.length}
              pageSize={pageSize}
              currentPage={page}
              onPageChange={setPage}
              onPageSizeChange={setPageSize}
              itemLabel="requests"
            />
          </>
        )}
      </div>

      {/* =====================================================================
          MODAL 1: CREATE IMMUTABLE PURCHASE REQUEST
          ===================================================================== */}
      {modalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#292929]/40 p-4 backdrop-blur-[1px]"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setModalOpen(false);
          }}
        >
          <form
            onSubmit={handleCreate}
            className="q-elev-3 w-full max-w-lg overflow-hidden rounded-[12px] border border-[#EAEBEB] bg-white"
          >
            <div className="flex items-center justify-between border-b border-[#EAEBEB] px-6 py-4">
              <div>
                <h2 className="font-display text-[18px] font-bold text-[#292929]">
                  New Purchase Request
                </h2>
                <p className="mt-0.5 text-[12px] text-[#777777]">
                  Publish a new item request to receive supplier quotations
                </p>
              </div>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="cursor-pointer rounded-[6px] p-1 text-[#777777] hover:bg-[#F8F9F9] hover:text-[#292929]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-4 p-6">
              <ImageUploadField
                label="Item Reference Photo"
                value={form.image_url}
                onChange={(url) => setForm({ ...form, image_url: url })}
              />

              <div>
                <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                  Item Name <span className="text-[#E84040]">*</span>
                </label>
                <input
                  required
                  type="text"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="e.g., Susu UHT Full Cream Greenfields"
                  className="field-input h-10 px-3.5"
                />
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Target Unit <span className="text-[#E84040]">*</span>
                  </label>
                  <input
                    required
                    type="text"
                    value={form.unit}
                    onChange={(e) => setForm({ ...form, unit: e.target.value })}
                    className="field-input h-10 px-3 font-mono text-[13px]"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Monthly Qty <span className="text-[#E84040]">*</span>
                  </label>
                  <input
                    required
                    type="number"
                    min={1}
                    value={form.quantity}
                    onChange={(e) => setForm({ ...form, quantity: Number(e.target.value) || 1 })}
                    className="field-input tabular-nums h-10 px-3"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Current Price <span className="text-[#E84040]">*</span>
                  </label>
                  <input
                    required
                    type="number"
                    min={1}
                    step={500}
                    value={form.current_price}
                    onChange={(e) =>
                      setForm({ ...form, current_price: Number(e.target.value) || 0 })
                    }
                    className="field-input tabular-nums h-10 px-3 font-semibold"
                  />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                    Property / Outlet
                  </label>
                  <input
                    type="text"
                    value={form.property_unit}
                    onChange={(e) => setForm({ ...form, property_unit: e.target.value })}
                    className="field-input h-10 px-3"
                  />
                </div>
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
                    Quote Deadline
                  </label>
                  <select
                    value={form.closes_in_days}
                    onChange={(e) =>
                      setForm({ ...form, closes_in_days: Number(e.target.value) || 3 })
                    }
                    className="field-input h-10 px-3"
                  >
                    <option value={1}>1 day</option>
                    <option value={3}>3 days</option>
                    <option value={7}>7 days</option>
                    <option value={14}>14 days</option>
                  </select>
                </div>
              </div>

              <div className="flex items-start gap-2 rounded-[8px] border border-[#EAEBEB] bg-[#F8F9F9] px-3.5 py-2.5 text-[12px] text-[#666666]">
                <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#777777]" />
                <span>
                  Item specifications are locked after publishing so incoming supplier quotes stay
                  consistent. Delete and create a new request if specs change.
                </span>
              </div>

              {err && <div className="text-[12.5px] font-medium text-[#E84040]">{err}</div>}
            </div>

            <div className="flex items-center justify-end gap-2.5 border-t border-[#EAEBEB] bg-[#F8F9F9] px-6 py-3.5">
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="q-btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" disabled={submitting} className="q-btn-primary">
                {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                Publish Request
              </button>
            </div>
          </form>
        </div>
      )}

      {/* =====================================================================
          MODAL 2: RESOLVE CLARIFICATION MODAL
          ===================================================================== */}
      {resolveTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#292929]/40 p-4 backdrop-blur-[1px]"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setResolveTarget(null);
          }}
        >
          <div className="q-elev-3 w-full max-w-lg overflow-hidden rounded-[12px] border border-[#EAEBEB] bg-white">
            <div className="flex items-center justify-between border-b border-[#EAEBEB] px-6 py-4">
              <div>
                <h2 className="font-display text-[18px] font-bold text-[#292929]">
                  Confirm Pack Details
                </h2>
                <p className="mt-0.5 font-mono text-[12px] text-[#006CC7]">
                  {resolveTarget.rfq.rfq_id} · {resolveTarget.rfq.client_item.name}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setResolveTarget(null)}
                className="cursor-pointer rounded-[6px] p-1 text-[#777777] hover:bg-[#F8F9F9] hover:text-[#292929]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-4 p-6">
              {resolveTarget.quote && (
                <div className="flex items-center gap-3.5 rounded-[8px] border border-[#EAEBEB] bg-[#F8F9F9] p-3.5">
                  <img
                    src={
                      resolveTarget.quote.image_url ||
                      resolveTarget.rfq.image_url ||
                      "/uploads/seed_coffee.jpg"
                    }
                    alt=""
                    className="h-12 w-12 shrink-0 rounded-[8px] border border-[#EAEBEB] object-cover"
                  />
                  <div className="min-w-0 text-[13px]">
                    <div className="font-bold text-[#292929]">
                      {resolveTarget.quote.supplier_name}
                    </div>
                    <div className="text-[#525252]">
                      {resolveTarget.quote.product_name} ·{" "}
                      <span className="font-mono font-semibold text-[#292929]">
                        {resolveTarget.quote.pack_description}
                      </span>{" "}
                      ({formatIDR(resolveTarget.quote.price)})
                    </div>
                  </div>
                </div>
              )}

              <div className="rounded-[8px] border border-[#FAEBBC] bg-[#FDF8E9] px-4 py-3 text-[13px] font-medium text-[#292929]">
                {resolveTarget.ticket.question}
              </div>

              <div>
                <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">
                  Confirmed pack size <span className="text-[#E84040]">*</span>
                </label>
                <input
                  autoFocus
                  type="text"
                  value={resolveInput}
                  onChange={(e) => {
                    setResolveInput(e.target.value);
                    setResolveErr(null);
                  }}
                  placeholder={resolveTarget.suggestedPlaceholder}
                  className="field-input h-10 px-3.5 font-mono text-[13px]"
                />
                <p className="mt-1 text-[11.5px] text-[#777777]">
                  Include exact inner count, weight, or volume so unit prices recalculate
                  automatically.
                </p>
              </div>

              {resolveErr && (
                <div className="text-[12.5px] font-medium text-[#E84040]">{resolveErr}</div>
              )}
            </div>

            <div className="flex items-center justify-between gap-2.5 border-t border-[#EAEBEB] bg-[#F8F9F9] px-6 py-3.5">
              <button
                type="button"
                disabled={resolving}
                onClick={() => handleConfirmClarification("no")}
                className="q-btn-secondary !border-[#E84040] !text-[#E84040] hover:!bg-[#FCE7E7]"
              >
                <X className="h-4 w-4" />
                Not a match
              </button>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setResolveTarget(null)}
                  className="q-btn-secondary"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={resolving}
                  onClick={() => handleConfirmClarification("yes")}
                  className="q-btn-primary"
                >
                  {resolving ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Check className="h-4 w-4" />
                  )}
                  Confirm &amp; Update
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* =====================================================================
          MODAL 3: DELETE REQUEST CONFIRMATION MODAL
          ===================================================================== */}
      {deleteTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#292929]/40 p-4 backdrop-blur-[1px]"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setDeleteTarget(null);
          }}
        >
          <div className="q-elev-3 w-full max-w-md overflow-hidden rounded-[12px] border border-[#EAEBEB] bg-white">
            <div className="border-b border-[#EAEBEB] px-6 py-4">
              <h2 className="font-display text-[18px] font-bold text-[#292929]">
                Delete Purchase Request?
              </h2>
              <p className="mt-1 text-[13px] text-[#525252]">
                Are you sure you want to delete{" "}
                <strong className="font-mono text-[#292929]">{deleteTarget.rfq_id}</strong> (
                {deleteTarget.client_item.name})? Any open clarifications for this request will also
                be closed.
              </p>
              {deleteErr && (
                <div className="mt-2 text-[12.5px] font-medium text-[#E84040]">{deleteErr}</div>
              )}
            </div>
            <div className="flex items-center justify-end gap-2.5 bg-[#F8F9F9] px-6 py-3.5">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="q-btn-secondary"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={handleConfirmDelete}
                className="q-btn-danger"
              >
                {deleting ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <QTrashIcon className="h-4 w-4" />
                )}
                Delete Request
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
