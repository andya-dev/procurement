import React, { useEffect, useRef, useState } from "react";
import {
  Bell,
  Check,
  ChevronDown,
  Globe,
  Search,
  Settings,
  ShoppingBag,
  Store,
  User,
} from "lucide-react";
import { BuyamiaMark } from "./QCashPrimitives";
import type { CompanyAccount, LangCode, NotificationItem, UserAccount } from "../types";

interface TopHeaderProps {
  path: string;
  navigate: (to: string) => void;
  lang: LangCode;
  onChangeLang: (l: LangCode) => void;
  activeUser: UserAccount;
  activeCompany: CompanyAccount;
  users: UserAccount[];
  companies: CompanyAccount[];
  onSwitchUser: (userId: string) => void;
  notifications: NotificationItem[];
  unreadNotifications: number;
  sseConnected: boolean;
  onReadNotification: (notif: NotificationItem) => void;
  onMarkAllRead: () => void;
  onOpenSearch: () => void;
}

function formatClock(d: Date): string {
  const day = String(d.getDate()).padStart(2, "0");
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const mon = months[d.getMonth()];
  const yr = d.getFullYear();
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const ss = String(d.getSeconds()).padStart(2, "0");
  return `${day} ${mon} ${yr}, ${hh}:${mm}:${ss}`;
}

export const TopHeader: React.FC<TopHeaderProps> = ({
  path,
  navigate,
  lang,
  onChangeLang,
  activeUser,
  activeCompany,
  users,
  companies,
  onSwitchUser,
  notifications,
  unreadNotifications,
  sseConnected,
  onReadNotification,
  onMarkAllRead,
  onOpenSearch,
}) => {
  const [clock, setClock] = useState<string>(() => formatClock(new Date()));
  const [procOpen, setProcOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [userOpen, setUserOpen] = useState(false);

  const procRef = useRef<HTMLDivElement>(null);
  const notifRef = useRef<HTMLDivElement>(null);
  const userRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const id = window.setInterval(() => setClock(formatClock(new Date())), 1000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    function onDown(e: MouseEvent) {
      if (procRef.current && !procRef.current.contains(e.target as Node)) setProcOpen(false);
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) setNotifOpen(false);
      if (userRef.current && !userRef.current.contains(e.target as Node)) setUserOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setProcOpen(false);
        setNotifOpen(false);
        setUserOpen(false);
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        onOpenSearch();
      }
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [onOpenSearch]);

  const isHome = path === "/";
  const isBuying = path.startsWith("/buying") || path.startsWith("/procurement/offeree");
  const isSelling = path.startsWith("/selling") || path.startsWith("/procurement/supplier");
  const isProc = isBuying || isSelling || path.startsWith("/procurement");
  const isAnalytics = path.startsWith("/analytics") || path.startsWith("/clarifications");
  const isSettings = path.startsWith("/settings");
  const isProfile = path.startsWith("/profile");

  const hasOfferee = activeCompany.roles.includes("offeree");
  const hasSupplier = activeCompany.roles.includes("supplier");
  const isHybrid = hasOfferee && hasSupplier;

  return (
    <header className="sticky top-0 z-40 bg-white q-elev-1">
      {/* TIER 1: Official Q-Cash Clean White Brand & Utility Bar */}
      <div className="border-b border-[#EAEBEB] bg-white">
        <div className="mx-auto flex h-16 max-w-[1360px] items-center justify-between gap-4 px-4 sm:px-6">
          {/* Left: Dual-Tone Q-Cash Logo + Search Module Input */}
          <div className="flex items-center gap-6">
            <button
              type="button"
              onClick={() => navigate("/")}
              className="group flex cursor-pointer items-center gap-2.5 text-left focus:outline-none"
            >
              <BuyamiaMark className="h-7 w-7 shrink-0 transition-transform duration-150 group-hover:scale-[1.03]" />
              <span className="font-display text-[21px] font-extrabold tracking-[-0.03em] text-[#0F2744]">
                Buyamia
              </span>
            </button>

            <button
              type="button"
              onClick={onOpenSearch}
              className="hidden h-10 w-[330px] cursor-pointer items-center justify-between rounded-[8px] border border-[#D3D4D4] bg-white px-3.5 text-[13px] text-[#A3A3A3] transition-colors hover:border-[#006CC7] md:flex lg:w-[400px]"
            >
              <span className="inline-flex items-center gap-2.5">
                <Search className="h-4 w-4 text-[#292929]" />
                <span>Search module, RFQ, or product...</span>
              </span>
              <kbd className="rounded-[4px] border border-[#EAEBEB] bg-[#F8F9F9] px-1.5 py-0.5 font-mono text-[10.5px] font-semibold text-[#777777]">
                Ctrl K
              </kbd>
            </button>
          </div>

          {/* Right: Clock + Language + Real-Time SSE Notification Bell + Account Menu */}
          <div className="flex items-center gap-3">
            <span className="tabular-nums hidden font-mono text-[12px] text-[#777777] xl:inline">
              {clock}
            </span>

            <div className="hidden items-center gap-1 rounded-[8px] border border-[#EAEBEB] bg-[#F8F9F9] px-2 py-1 text-[12px] font-semibold sm:flex">
              <Globe className="mr-0.5 h-3.5 w-3.5 text-[#006CC7]" />
              <button
                type="button"
                onClick={() => onChangeLang("ID")}
                className={`cursor-pointer rounded-[4px] px-1.5 py-0.5 transition-colors ${
                  lang === "ID"
                    ? "bg-[#DDEFFC] text-[#006CC7]"
                    : "text-[#777777] hover:text-[#292929]"
                }`}
              >
                ID
              </button>
              <button
                type="button"
                onClick={() => onChangeLang("EN")}
                className={`cursor-pointer rounded-[4px] px-1.5 py-0.5 transition-colors ${
                  lang === "EN"
                    ? "bg-[#DDEFFC] text-[#006CC7]"
                    : "text-[#777777] hover:text-[#292929]"
                }`}
              >
                EN
              </button>
            </div>

            {/* Real-Time SSE Notifications Bell */}
            <div ref={notifRef} className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((v) => !v)}
                aria-label="Notifications"
                className="relative flex h-9 w-9 cursor-pointer items-center justify-center rounded-[8px] border border-[#EAEBEB] bg-white text-[#525252] transition-colors hover:border-[#006CC7] hover:bg-[#DDEFFC]/40 hover:text-[#006CC7] focus:outline-none"
              >
                <Bell className="h-4 w-4" />
                {unreadNotifications > 0 && (
                  <span className="tabular-nums absolute -top-1 -right-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#E84040] px-1 font-mono text-[10px] font-bold text-white">
                    {unreadNotifications > 9 ? "9+" : unreadNotifications}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="q-elev-2 absolute top-full right-0 z-50 mt-2 w-96 overflow-hidden rounded-[12px] border border-[#EAEBEB] bg-white text-[#292929]">
                  <div className="flex items-center justify-between border-b border-[#EAEBEB] bg-[#F8F9F9] px-4 py-3">
                    <div className="flex items-center gap-2">
                      <span className="text-[13px] font-bold text-[#292929]">Notifications</span>
                      <span
                        title={sseConnected ? "Live updates connected" : "Reconnecting..."}
                        className={`h-2 w-2 rounded-full ${
                          sseConnected ? "bg-[#27AE60]" : "bg-[#D3D4D4]"
                        }`}
                      />
                    </div>
                    {unreadNotifications > 0 && (
                      <button
                        type="button"
                        onClick={onMarkAllRead}
                        className="cursor-pointer text-[12px] font-semibold text-[#006CC7] hover:underline"
                      >
                        Mark all read
                      </button>
                    )}
                  </div>

                  <div className="max-h-80 divide-y divide-[#EAEBEB] overflow-y-auto">
                    {notifications.length === 0 ? (
                      <div className="px-4 py-10 text-center text-[13px] text-[#777777]">
                        No notifications for {activeCompany.short_name} yet.
                      </div>
                    ) : (
                      notifications.slice(0, 12).map((n) => (
                        <button
                          key={n.notif_id}
                          type="button"
                          onClick={() => {
                            onReadNotification(n);
                            setNotifOpen(false);
                          }}
                          className={`flex w-full cursor-pointer items-start gap-3 px-4 py-3 text-left transition-colors hover:bg-[#F4F9FE] ${
                            !n.read ? "bg-[#DDEFFC]/30" : "bg-white"
                          }`}
                        >
                          <span
                            className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
                              !n.read ? "bg-[#006CC7]" : "bg-transparent"
                            }`}
                          />
                          <div className="min-w-0 flex-1">
                            <div className="text-[13px] font-semibold text-[#292929]">
                              {n.title}
                            </div>
                            <div className="mt-0.5 text-[12px] leading-snug text-[#525252]">
                              {n.message}
                            </div>
                            <div className="mt-1 font-mono text-[10.5px] text-[#929393]">
                              {n.created_at?.slice(0, 16).replace("T", " ")}
                            </div>
                          </div>
                        </button>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Active User & Account Menu: Profile -> Settings -> Switch Account */}
            <div ref={userRef} className="relative">
              <button
                type="button"
                onClick={() => setUserOpen((v) => !v)}
                className="flex cursor-pointer items-center gap-2.5 rounded-[8px] border border-transparent px-2 py-1 text-left transition-colors hover:border-[#EAEBEB] hover:bg-[#F8F9F9] focus:outline-none"
              >
                <div className="flex h-9 w-9 items-center justify-center rounded-full bg-[#DDEFFC] text-[12.5px] font-bold text-[#00549B] ring-1 ring-[#BBDEFA]">
                  {activeUser.initials}
                </div>
                <div className="hidden leading-tight sm:block">
                  <div className="text-[13px] font-semibold text-[#292929]">
                    {activeUser.full_name}
                  </div>
                  <div className="text-[11px] font-medium text-[#777777]">
                    {activeCompany.short_name}
                  </div>
                </div>
                <ChevronDown
                  className={`h-4 w-4 text-[#777777] transition-transform ${
                    userOpen ? "rotate-180 text-[#006CC7]" : ""
                  }`}
                />
              </button>

              {userOpen && (
                <div className="q-elev-2 absolute top-full right-0 z-50 mt-2 w-80 overflow-hidden rounded-[12px] border border-[#EAEBEB] bg-white text-[#292929]">
                  <div className="p-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        setUserOpen(false);
                        navigate("/profile");
                      }}
                      className={`flex w-full cursor-pointer items-center gap-2.5 rounded-[8px] px-3 py-2 text-left text-[13px] font-semibold transition-colors ${
                        isProfile
                          ? "bg-[#DDEFFC] text-[#006CC7]"
                          : "text-[#292929] hover:bg-[#F8F9F9]"
                      }`}
                    >
                      <User className="h-4 w-4 text-[#006CC7]" />
                      <span>{lang === "ID" ? "Profil & Organisasi" : "Profile"}</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setUserOpen(false);
                        navigate("/settings");
                      }}
                      className={`mt-0.5 flex w-full cursor-pointer items-center gap-2.5 rounded-[8px] px-3 py-2 text-left text-[13px] font-semibold transition-colors ${
                        isSettings
                          ? "bg-[#DDEFFC] text-[#006CC7]"
                          : "text-[#292929] hover:bg-[#F8F9F9]"
                      }`}
                    >
                      <Settings className="h-4 w-4 text-[#006CC7]" />
                      <span>{lang === "ID" ? "Pengaturan" : "Settings"}</span>
                    </button>
                  </div>

                  <div className="border-t border-[#EAEBEB] bg-[#F8F9F9] px-4 py-2">
                    <div className="text-[10.5px] font-bold uppercase tracking-wider text-[#777777]">
                      Switch Account
                    </div>
                  </div>
                  <div className="max-h-64 divide-y divide-[#EAEBEB] overflow-y-auto p-1.5">
                    {users.map((u) => {
                      const comp = companies.find((c) => c.company_id === u.company_id);
                      const isCurrent = u.user_id === activeUser.user_id;
                      return (
                        <button
                          key={u.user_id}
                          type="button"
                          onClick={() => {
                            onSwitchUser(u.user_id);
                            setUserOpen(false);
                          }}
                          className={`flex w-full cursor-pointer items-start justify-between gap-2 rounded-[8px] px-3 py-2 text-left transition-colors ${
                            isCurrent ? "bg-[#DDEFFC]" : "hover:bg-[#F8F9F9]"
                          }`}
                        >
                          <div className="min-w-0">
                            <div className="flex items-center gap-1.5">
                              <span
                                className={`text-[13px] font-semibold ${
                                  isCurrent ? "text-[#006CC7]" : "text-[#292929]"
                                }`}
                              >
                                {u.full_name}
                              </span>
                              <span className="font-mono text-[10.5px] text-[#929393]">
                                {u.user_id}
                              </span>
                            </div>
                            <div className="mt-0.5 truncate text-[11.5px] text-[#666666]">
                              {comp?.name}
                            </div>
                            <div className="mt-1 flex gap-1.5">
                              {comp?.roles.map((r) => (
                                <span
                                  key={r}
                                  className={`rounded-[6px] px-2 py-0.5 text-[10px] font-semibold uppercase ${
                                    r === "offeree"
                                      ? "bg-[#DDEFFC] text-[#006CC7]"
                                      : "bg-[#E1F8EB] text-[#1D8348]"
                                  }`}
                                >
                                  {r === "offeree" ? "Buyer" : "Supplier"}
                                </span>
                              ))}
                            </div>
                          </div>
                          {isCurrent && <Check className="mt-1 h-4 w-4 shrink-0 text-[#006CC7]" />}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* TIER 2: Role-Aware Operational Navigation Bar */}
      <div className="border-b border-[#EAEBEB] bg-white">
        <div className="mx-auto flex h-12 max-w-[1360px] items-center gap-1 px-4 sm:px-6">
          {/* Home */}
          <button
            type="button"
            onClick={() => navigate("/")}
            className={`relative flex h-full cursor-pointer items-center px-3.5 text-[13.5px] transition-colors focus:outline-none ${
              isHome
                ? "font-semibold text-[#006CC7]"
                : "font-medium text-[#777777] hover:text-[#292929]"
            }`}
          >
            {lang === "ID" ? "Beranda" : "Home"}
            {isHome && (
              <span className="absolute inset-x-2 bottom-0 h-[2.5px] rounded-t bg-[#006CC7]" />
            )}
          </button>

          {/* Role-Aware Procurement Menu:
              - Hybrid (Buyer + Supplier) -> Procurement dropdown with Buying & Selling
              - Buyer Only -> Direct "Buying" link (Selling completely hidden!)
              - Supplier Only -> Direct "Selling" link (Buying completely hidden!) */}
          {isHybrid ? (
            <div ref={procRef} className="relative h-full">
              <button
                type="button"
                onClick={() => setProcOpen((v) => !v)}
                className={`relative flex h-full cursor-pointer items-center gap-1.5 px-3.5 text-[13.5px] transition-colors focus:outline-none ${
                  isProc
                    ? "font-semibold text-[#006CC7]"
                    : "font-medium text-[#777777] hover:text-[#292929]"
                }`}
              >
                <span>Procurement</span>
                <ChevronDown
                  className={`h-3.5 w-3.5 transition-transform ${
                    procOpen ? "rotate-180 text-[#006CC7]" : ""
                  }`}
                />
                {isProc && (
                  <span className="absolute inset-x-2 bottom-0 h-[2.5px] rounded-t bg-[#006CC7]" />
                )}
              </button>

              {procOpen && (
                <div className="q-elev-2 absolute top-full left-0 z-50 mt-1 w-[348px] overflow-hidden rounded-[8px] border border-[#EAEBEB] bg-white p-2 text-[#292929]">
                  <div className="px-2.5 pb-1.5 pt-1 text-[11px] font-semibold uppercase tracking-wider text-[#929393]">
                    Procurement Modules
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setProcOpen(false);
                      navigate("/buying");
                    }}
                    className={`flex min-h-[60px] w-full cursor-pointer items-center gap-3 rounded-[6px] px-3 py-2.5 text-left transition-colors ${
                      isBuying ? "bg-[#DDEFFC]" : "hover:bg-[#F8F9F9]"
                    }`}
                  >
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[8px] bg-[#DDEFFC] text-[#006CC7]">
                      <ShoppingBag className="h-4 w-4" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className={`text-[13px] font-semibold ${
                            isBuying ? "text-[#006CC7]" : "text-[#292929]"
                          }`}
                        >
                          Buying
                        </span>
                        <span className="rounded-[6px] bg-[#E1F8EB] px-1.5 py-0.5 text-[10.5px] font-semibold text-[#1D8348]">
                          Active
                        </span>
                      </div>
                      <div className="mt-0.5 truncate text-[11.5px] text-[#777777]">
                        Purchase requests &amp; price comparisons
                      </div>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setProcOpen(false);
                      navigate("/selling");
                    }}
                    className={`mt-1 flex min-h-[60px] w-full cursor-pointer items-center gap-3 rounded-[6px] px-3 py-2.5 text-left transition-colors ${
                      isSelling ? "bg-[#DDEFFC]" : "hover:bg-[#F8F9F9]"
                    }`}
                  >
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[8px] bg-[#E1F8EB] text-[#1D8348]">
                      <Store className="h-4 w-4" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className={`text-[13px] font-semibold ${
                            isSelling ? "text-[#006CC7]" : "text-[#292929]"
                          }`}
                        >
                          Selling
                        </span>
                        <span className="rounded-[6px] bg-[#E1F8EB] px-1.5 py-0.5 text-[10.5px] font-semibold text-[#1D8348]">
                          Active
                        </span>
                      </div>
                      <div className="mt-0.5 truncate text-[11.5px] text-[#777777]">
                        Supply products &amp; buyer requests
                      </div>
                    </div>
                  </button>
                </div>
              )}
            </div>
          ) : hasOfferee ? (
            <button
              type="button"
              onClick={() => navigate("/buying")}
              className={`relative flex h-full cursor-pointer items-center px-3.5 text-[13.5px] transition-colors focus:outline-none ${
                isBuying
                  ? "font-semibold text-[#006CC7]"
                  : "font-medium text-[#777777] hover:text-[#292929]"
              }`}
            >
              <span>Buying</span>
              {isBuying && (
                <span className="absolute inset-x-2 bottom-0 h-[2.5px] rounded-t bg-[#006CC7]" />
              )}
            </button>
          ) : hasSupplier ? (
            <button
              type="button"
              onClick={() => navigate("/selling")}
              className={`relative flex h-full cursor-pointer items-center px-3.5 text-[13.5px] transition-colors focus:outline-none ${
                isSelling
                  ? "font-semibold text-[#006CC7]"
                  : "font-medium text-[#777777] hover:text-[#292929]"
              }`}
            >
              <span>Selling</span>
              {isSelling && (
                <span className="absolute inset-x-2 bottom-0 h-[2.5px] rounded-t bg-[#006CC7]" />
              )}
            </button>
          ) : null}

          {/* Analytics */}
          <button
            type="button"
            onClick={() => navigate("/analytics")}
            className={`relative flex h-full cursor-pointer items-center px-3.5 text-[13.5px] transition-colors focus:outline-none ${
              isAnalytics
                ? "font-semibold text-[#006CC7]"
                : "font-medium text-[#777777] hover:text-[#292929]"
            }`}
          >
            <span>Analytics</span>
            {isAnalytics && (
              <span className="absolute inset-x-2 bottom-0 h-[2.5px] rounded-t bg-[#006CC7]" />
            )}
          </button>
        </div>
      </div>
    </header>
  );
};
