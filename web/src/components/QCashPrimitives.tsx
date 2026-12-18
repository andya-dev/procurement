import React from "react";
import {
  ArrowDown,
  ArrowUp,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  Home,
} from "lucide-react";

/* =========================================================================
 * Q-Cash Breadcrumbs (breadcrumbs.txt exact spec)
 * Home icon #006CC7, active link #006CC7, separator '/' #B5B6B6, leaf #292929
 * ========================================================================= */
export interface BreadcrumbItem {
  label: string;
  to?: string;
}

export const QBreadcrumbs: React.FC<{
  items: BreadcrumbItem[];
  navigate: (to: string) => void;
}> = ({ items, navigate }) => {
  return (
    <nav aria-label="Breadcrumb" className="mb-3 flex flex-wrap items-center gap-1.5 text-[13.5px]">
      <button
        type="button"
        onClick={() => navigate("/")}
        className="inline-flex cursor-pointer items-center gap-1.5 font-medium text-[#006CC7] transition-colors hover:text-[#00549B] hover:underline"
      >
        <Home className="h-3.5 w-3.5 text-[#006CC7]" />
        <span>Home</span>
      </button>

      {items.map((item, idx) => {
        const isLast = idx === items.length - 1;
        return (
          <React.Fragment key={`${item.label}-${idx}`}>
            <span className="px-1 text-[#B5B6B6]">/</span>
            {item.to && !isLast ? (
              <button
                type="button"
                onClick={() => navigate(item.to!)}
                className="cursor-pointer font-medium text-[#777777] transition-colors hover:text-[#006CC7] hover:underline"
              >
                {item.label}
              </button>
            ) : (
              <span className={isLast ? "font-semibold text-[#292929]" : "font-medium text-[#777777]"}>
                {item.label}
              </span>
            )}
          </React.Fragment>
        );
      })}
    </nav>
  );
};

/* =========================================================================
 * Q-Cash 3-State Sortable Table Header (Frame 1321314594.jpg exact spec)
 * Flow: Default -> Ascending -> Descending -> Default
 * Alignment: Text LEFT (arrow right-aligned auto), Numbers RIGHT (8px gap)
 * ========================================================================= */
export type SortDirection = "asc" | "desc" | null;

export const QSortHeader: React.FC<{
  label: string;
  align?: "left" | "right" | "center";
  activeDirection: SortDirection;
  onToggle: () => void;
  className?: string;
}> = ({ label, align = "left", activeDirection, onToggle, className = "" }) => {
  const isSorted = activeDirection !== null;
  const Icon = activeDirection === "desc" ? ArrowDown : ArrowUp;

  return (
    <th
      onClick={onToggle}
      className={`group cursor-pointer select-none px-4 py-3.5 transition-colors hover:bg-[#F0F3F6] ${
        align === "right" ? "text-right" : align === "center" ? "text-center" : "text-left"
      } ${className}`}
    >
      <div
        className={`flex items-center gap-2 ${
          align === "right"
            ? "justify-end"
            : align === "center"
            ? "justify-center"
            : "justify-between"
        }`}
      >
        <span className={isSorted ? "font-semibold text-[#006CC7]" : "font-semibold text-[#292929]"}>
          {label}
        </span>
        <span
          className={`inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full transition-colors ${
            isSorted
              ? "text-[#006CC7] group-hover:bg-[#DDEFFC]"
              : "text-[#A3A3A3] group-hover:bg-[#EAEBEB] group-hover:text-[#525252]"
          }`}
        >
          <Icon className="h-3.5 w-3.5" />
        </span>
      </div>
    </th>
  );
};

/* =========================================================================
 * Q-Cash Table Footer Pagination (Example of Input Keywords Only.png spec)
 * ========================================================================= */
export const QPagination: React.FC<{
  totalItems: number;
  pageSize: number;
  currentPage: number;
  onPageChange: (page: number) => void;
  onPageSizeChange: (size: number) => void;
  itemLabel?: string;
}> = ({
  totalItems,
  pageSize,
  currentPage,
  onPageChange,
  onPageSizeChange,
  itemLabel = "requests",
}) => {
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const pages: number[] = [];
  for (let i = 1; i <= totalPages; i++) pages.push(i);

  const canPrev = currentPage > 1;
  const canNext = currentPage < totalPages;

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#EAEBEB] bg-white px-5 py-3.5 text-[13px] text-[#525252]">
      <div className="flex items-center gap-2.5">
        <select
          value={pageSize}
          onChange={(e) => {
            onPageSizeChange(Number(e.target.value));
            onPageChange(1);
          }}
          aria-label="Rows per page"
          className="h-8 cursor-pointer rounded-[8px] border border-[#D3D4D4] bg-white px-2.5 text-[13px] font-medium text-[#292929] focus:border-[#006CC7] focus:outline-none"
        >
          <option value={5}>5</option>
          <option value={10}>10</option>
          <option value={20}>20</option>
        </select>
        <span className="tabular-nums text-[#777777]">
          of <span className="font-semibold text-[#292929]">{totalItems}</span> {itemLabel}
        </span>
      </div>

      <div className="flex items-center gap-1.5">
        <button
          type="button"
          disabled={!canPrev}
          onClick={() => onPageChange(1)}
          className={`inline-flex h-8 w-8 items-center justify-center rounded-[6px] border text-xs transition-colors ${
            canPrev
              ? "cursor-pointer border-[#006CC7] text-[#006CC7] hover:bg-[#DDEFFC]"
              : "cursor-not-allowed border-[#EAEBEB] text-[#B5B6B6]"
          }`}
          title="First page"
        >
          <ChevronsLeft className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          disabled={!canPrev}
          onClick={() => onPageChange(currentPage - 1)}
          className={`inline-flex h-8 w-8 items-center justify-center rounded-[6px] border text-xs transition-colors ${
            canPrev
              ? "cursor-pointer border-[#006CC7] text-[#006CC7] hover:bg-[#DDEFFC]"
              : "cursor-not-allowed border-[#EAEBEB] text-[#B5B6B6]"
          }`}
          title="Previous page"
        >
          <ChevronLeft className="h-3.5 w-3.5" />
        </button>

        {pages.map((p) => (
          <button
            key={p}
            type="button"
            onClick={() => onPageChange(p)}
            className={`tabular-nums inline-flex h-8 min-w-[32px] cursor-pointer items-center justify-center rounded-[6px] px-2 text-[13px] font-semibold transition-colors ${
              p === currentPage
                ? "bg-[#DDEFFC] text-[#006CC7]"
                : "text-[#525252] hover:bg-[#F8F9F9] hover:text-[#292929]"
            }`}
          >
            {p}
          </button>
        ))}

        <button
          type="button"
          disabled={!canNext}
          onClick={() => onPageChange(currentPage + 1)}
          className={`inline-flex h-8 w-8 items-center justify-center rounded-[6px] border text-xs transition-colors ${
            canNext
              ? "cursor-pointer border-[#006CC7] text-[#006CC7] hover:bg-[#DDEFFC]"
              : "cursor-not-allowed border-[#EAEBEB] text-[#B5B6B6]"
          }`}
          title="Next page"
        >
          <ChevronRight className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          disabled={!canNext}
          onClick={() => onPageChange(totalPages)}
          className={`inline-flex h-8 w-8 items-center justify-center rounded-[6px] border text-xs transition-colors ${
            canNext
              ? "cursor-pointer border-[#006CC7] text-[#006CC7] hover:bg-[#DDEFFC]"
              : "cursor-not-allowed border-[#EAEBEB] text-[#B5B6B6]"
          }`}
          title="Last page"
        >
          <ChevronsRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
};

/* =========================================================================
 * Q-Cash Status Badge (chip & badge.txt exact semantic tokens)
 * ========================================================================= */
export type QBadgeVariant = "success" | "warning" | "danger" | "info" | "neutral" | "orange";

const BADGE_CLASSES: Record<QBadgeVariant, string> = {
  success: "bg-[#E1F8EB] text-[#1D8348]",
  warning: "bg-[#FDF8E9] text-[#9A7405]",
  danger: "bg-[#FCE7E7] text-[#E41F1F]",
  info: "bg-[#DDEFFC] text-[#006CC7]",
  orange: "bg-[#FEEDDF] text-[#D16104]",
  neutral: "bg-[#F8F9F9] text-[#666666] border border-[#EAEBEB]",
};

export const QStatusBadge: React.FC<{
  variant: QBadgeVariant;
  children: React.ReactNode;
  className?: string;
}> = ({ variant, children, className = "" }) => (
  <span
    className={`inline-flex items-center gap-1 rounded-[8px] px-2.5 py-1 text-[12px] font-semibold leading-none ${BADGE_CLASSES[variant]} ${className}`}
  >
    {children}
  </span>
);

/* =========================================================================
 * Bespoke Swiss Geometric Monogram for Buyamia
 * Engineered on a 32x32 modular grid with strict negative-space channels,
 * true circular arcs, and zero enclosing box or AI-slop gradients.
 * ========================================================================= */
export const BuyamiaMark: React.FC<{ className?: string }> = ({ className = "h-7 w-7" }) => (
  <svg
    viewBox="0 0 32 32"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className={className}
    aria-hidden="true"
  >
    {/* Top-left architectural keystone */}
    <path d="M4 3H9.4V8.4H4V3Z" fill="#F87304" />
    {/* Upper geometric bowl */}
    <path
      fillRule="evenodd"
      clipRule="evenodd"
      d="M11.6 3H18.4C22.045 3 25 5.686 25 9C25 12.314 22.045 15 18.4 15H11.6V3ZM15.6 6.8V11.2H18.1C19.591 11.2 20.8 10.215 20.8 9C20.8 7.785 19.591 6.8 18.1 6.8H15.6Z"
      fill="#006CC7"
    />
    {/* Structural spine + lower balanced bowl */}
    <path
      fillRule="evenodd"
      clipRule="evenodd"
      d="M4 10.6H9.4V24.6H19.1C21.143 24.6 22.8 23.302 22.8 21.7C22.8 20.098 21.143 18.8 19.1 18.8H11.6V14.6H19.4C23.818 14.6 27.4 17.779 27.4 21.7C27.4 25.621 23.818 28.8 19.4 28.8H4V10.6Z"
      fill="#00549B"
    />
  </svg>
);

/* =========================================================================
 * Official Q-Cash Action Icons (from assets/Q-Cash Design System (3).zip -> Icon/Action.png)
 * Matches Q-Cash Eye Visible (filled almond + pupil ring) and Trash (tapered bin + lid)
 * ========================================================================= */
export const QEyeIcon: React.FC<{ className?: string }> = ({ className = "h-4 w-4" }) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className={className}
    aria-hidden="true"
  >
    {/* Q-Cash Action / Eye Visible — Duotone-ready geometry */}
    <path
      d="M12 5C6.8 5 2.7 8.4 1.5 12C2.7 15.6 6.8 19 12 19C17.2 19 21.3 15.6 22.5 12C21.3 8.4 17.2 5 12 5Z"
      fill="currentColor"
      fillOpacity="0.16"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
    <circle cx="12" cy="12" r="3.2" fill="currentColor" />
  </svg>
);

export const QTrashIcon: React.FC<{ className?: string }> = ({ className = "h-4 w-4" }) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className={className}
    aria-hidden="true"
  >
    {/* Q-Cash Action / Trash — Tapered bin body + crisp lid handle */}
    <path
      d="M4 6.5H20"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
    />
    <path
      d="M9.5 4H14.5C15.05 4 15.5 4.45 15.5 5V6.5H8.5V5C8.5 4.45 8.95 4 9.5 4Z"
      fill="currentColor"
      fillOpacity="0.22"
      stroke="currentColor"
      strokeWidth="1.6"
    />
    <path
      d="M6.2 6.5L7.1 18.6C7.18 19.68 8.08 20.5 9.16 20.5H14.84C15.92 20.5 16.82 19.68 16.9 18.6L17.8 6.5H6.2Z"
      fill="currentColor"
      fillOpacity="0.14"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinejoin="round"
    />
  </svg>
);
