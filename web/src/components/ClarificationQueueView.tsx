import React, { useEffect, useState } from "react";
import { Check, Loader2, RefreshCw, X } from "lucide-react";
import { listClarifications, resolveClarification } from "../api";
import type { ClarificationTicket, EngineKey } from "../types";

interface ClarificationQueueViewProps {
  engine: EngineKey;
  onTicketsChanged: () => void;
}

export const ClarificationQueueView: React.FC<ClarificationQueueViewProps> = ({
  engine,
  onTicketsChanged,
}) => {
  const [tab, setTab] = useState<"OPEN" | "RESOLVED">("OPEN");
  const [tickets, setTickets] = useState<ClarificationTicket[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [resolvingId, setResolvingId] = useState<string | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState<string | null>(null);

  async function load(status: "OPEN" | "RESOLVED" = tab) {
    setLoading(true);
    try {
      const data = await listClarifications(engine, status);
      const list = data.tickets ?? [];
      setTickets(list);
      if (list.length > 0 && !list.some((t) => t.ticket_id === selectedId)) {
        setSelectedId(list[0].ticket_id);
      } else if (list.length === 0) {
        setSelectedId(null);
      }
    } catch {
      setTickets([]);
      setSelectedId(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load(tab);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [engine, tab]);

  async function handleResolve(ticket: ClarificationTicket, decision: "yes" | "no") {
    const answerText =
      answers[ticket.ticket_id]?.trim() ||
      (decision === "yes"
        ? "Confirmed equivalent with supplier via WhatsApp."
        : "Confirmed not like-for-like.");
    setResolvingId(ticket.ticket_id);
    setNotice(null);
    try {
      await resolveClarification(engine, ticket.ticket_id, {
        approved_match: decision,
        human_answer: answerText,
        resolved_by: "Sinta Dewi · Head of Procurement",
      });
      setNotice("Saved confirmation. Buyamia will remember this pack automatically next time.");
      await load(tab);
      onTicketsChanged();
    } finally {
      setResolvingId(null);
    }
  }

  const activeTicket = tickets.find((t) => t.ticket_id === selectedId) ?? tickets[0] ?? null;

  function ticketLabels(tk: ClarificationTicket) {
    const clientLabel = tk.client_signature || tk.client_item_name || "Buyer item";
    const supplierLabel =
      tk.supplier_signature ||
      (tk.supplier_product_name
        ? `${tk.supplier_product_name}${
            tk.supplier_pack_description ? ` (${tk.supplier_pack_description})` : ""
          }`
        : "Supplier quote");
    return { clientLabel, supplierLabel };
  }

  return (
    <div className="flex h-full overflow-hidden">
      {/* LEFT PANE: Clean Ticket List */}
      <aside className="flex w-[320px] shrink-0 flex-col border-r border-zinc-200 bg-[#FAFAFA]">
        <div className="flex items-center justify-between border-b border-zinc-200 px-3.5 py-2.5">
          <div className="flex items-center gap-1">
            {(["OPEN", "RESOLVED"] as const).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => setTab(t)}
                className={`cursor-pointer rounded px-2.5 py-1 text-xs font-semibold transition-colors ${
                  tab === t ? "bg-[#111315] text-white" : "text-zinc-600 hover:bg-zinc-200/70"
                }`}
              >
                {t === "OPEN" ? "Open" : "Resolved"}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => load(tab)}
            aria-label="Refresh"
            className="cursor-pointer rounded p-1.5 text-zinc-500 hover:bg-zinc-200/70 hover:text-[#111315]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>

        <div className="min-h-0 flex-1 divide-y divide-zinc-200/70 overflow-y-auto">
          {loading && tickets.length === 0 ? (
            <div className="flex items-center justify-center gap-2 py-12 text-xs text-zinc-400">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Loading...
            </div>
          ) : tickets.length === 0 ? (
            <div className="px-4 py-12 text-center text-xs text-zinc-500">
              No {tab.toLowerCase()} items.
            </div>
          ) : (
            tickets.slice(0, 30).map((tk) => {
              const active = activeTicket?.ticket_id === tk.ticket_id;
              const { clientLabel, supplierLabel } = ticketLabels(tk);
              return (
                <button
                  key={tk.ticket_id}
                  type="button"
                  onClick={() => setSelectedId(tk.ticket_id)}
                  className={`relative block w-full cursor-pointer px-4 py-3 text-left transition-colors ${
                    active ? "bg-white" : "hover:bg-zinc-100/80"
                  }`}
                >
                  {active && <span className="absolute inset-y-0 left-0 w-[3px] bg-[#111315]" />}
                  <div className="flex items-center justify-between text-[11px] text-zinc-400">
                    <span className="truncate font-semibold text-[#111315]">{clientLabel}</span>
                    <span className="ml-2 shrink-0 font-mono">
                      {tk.created_at?.slice(11, 16) ?? ""}
                    </span>
                  </div>
                  <div className="mt-0.5 truncate text-xs text-zinc-500">{supplierLabel}</div>
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* RIGHT PANE: Calm Resolution Desk */}
      <section className="flex min-w-0 flex-1 flex-col bg-white">
        {notice && (
          <div className="flex items-center justify-between border-b border-emerald-200 bg-emerald-50 px-6 py-2.5 text-xs font-medium text-emerald-900">
            <span>{notice}</span>
            <button
              type="button"
              onClick={() => setNotice(null)}
              className="cursor-pointer text-emerald-700 hover:text-emerald-950"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        <div className="min-h-0 flex-1 overflow-y-auto p-7">
          {!activeTicket ? (
            <div className="flex h-full items-center justify-center text-xs text-zinc-400">
              Select a ticket to resolve.
            </div>
          ) : (() => {
              const { clientLabel, supplierLabel } = ticketLabels(activeTicket);
              return (
                <div className="max-w-2xl space-y-6">
                  <div className="border-b border-zinc-200 pb-4">
                    <div className="text-xs font-medium text-zinc-500">Buyer request</div>
                    <h2 className="mt-1 font-display text-2xl font-bold tracking-tight text-[#111315]">
                      {clientLabel}
                    </h2>
                    <div className="mt-1 text-sm text-zinc-500">
                      Supplier sent <span className="font-semibold text-[#111315]">{supplierLabel}</span>
                    </div>
                  </div>

                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-4">
                    <div className="text-xs font-medium text-amber-800">Clarification needed</div>
                    <div className="mt-1 font-display text-base font-bold text-amber-950">
                      {activeTicket.question}
                    </div>
                  </div>

                  {activeTicket.status === "OPEN" ? (
                    <div className="space-y-3">
                      <div>
                        <label className="mb-1.5 block text-xs font-medium text-zinc-600">
                          Supplier answer / note
                        </label>
                        <input
                          type="text"
                          value={answers[activeTicket.ticket_id] ?? ""}
                          onChange={(e) =>
                            setAnswers((prev) => ({
                              ...prev,
                              [activeTicket.ticket_id]: e.target.value,
                            }))
                          }
                          placeholder="e.g., Confirmed via WhatsApp: 1 dus = 12 x 1L"
                          className="ctrl-input px-3 py-2.5 text-sm font-medium"
                        />
                      </div>

                      <div className="flex items-center gap-3">
                        <button
                          type="button"
                          disabled={resolvingId === activeTicket.ticket_id}
                          onClick={() => handleResolve(activeTicket, "yes")}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded-md bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                        >
                          <Check className="h-3.5 w-3.5" />
                          Approve &amp; remember
                        </button>
                        <button
                          type="button"
                          disabled={resolvingId === activeTicket.ticket_id}
                          onClick={() => handleResolve(activeTicket, "no")}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-zinc-300 bg-white px-4 py-2 text-xs font-semibold text-zinc-700 hover:bg-zinc-50 disabled:opacity-50"
                        >
                          <X className="h-3.5 w-3.5" />
                          Not a match
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-xs">
                      <div className="font-semibold text-emerald-800">
                        Resolved ({activeTicket.approved_match})
                      </div>
                      <div className="mt-1 text-sm font-medium text-emerald-950">
                        {activeTicket.human_answer}
                      </div>
                      <div className="mt-1 text-[11px] text-emerald-700">
                        By {activeTicket.resolved_by}
                      </div>
                    </div>
                  )}
                </div>
              );
            })()}
        </div>

        {activeTicket && (
          <div className="border-t border-zinc-200 bg-[#FAFAFA] px-7 py-2 font-mono text-[11px] text-zinc-400">
            {activeTicket.ticket_id} · {activeTicket.trace_id}
          </div>
        )}
      </section>
    </div>
  );
};
