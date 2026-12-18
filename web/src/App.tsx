import React, { useCallback, useEffect, useState } from "react";
import { Bell, Loader2, X } from "lucide-react";
import {
  fetchFleetHealth,
  fetchMarketplaceState,
  fetchNotifications,
  listClarifications,
  markAllNotificationsRead,
  markNotificationRead,
  matchClarificationsToCompanyRfqs,
} from "./api";
import { CommandPalette } from "./components/CommandPalette";
import { TopHeader } from "./components/TopHeader";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { HomePage } from "./pages/HomePage";
import { OffereeDetailPage } from "./pages/OffereeDetailPage";
import { OffereeListPage } from "./pages/OffereeListPage";
import { ProfilePage } from "./pages/ProfilePage";
import { SettingsPage } from "./pages/SettingsPage";
import { SupplierDetailPage } from "./pages/SupplierDetailPage";
import { SupplierListPage } from "./pages/SupplierListPage";
import type {
  ArchProfile,
  ClarificationTicket,
  EngineKey,
  FleetHealth,
  LangCode,
  MarketplaceState,
  NotificationItem,
} from "./types";

const BASE_PREFIX = (import.meta.env.BASE_URL || "/").replace(/\/+$/, "");

function stripBase(rawPath: string): string {
  if (BASE_PREFIX && rawPath.startsWith(BASE_PREFIX)) {
    const rest = rawPath.slice(BASE_PREFIX.length);
    return rest.startsWith("/") ? rest : `/${rest}`;
  }
  return rawPath || "/";
}

export default function App() {
  const [path, setPath] = useState<string>(() => stripBase(window.location.pathname || "/"));
  const [lang, setLang] = useState<LangCode>("EN");
  const [engine, setEngine] = useState<EngineKey>("c");
  const [profile, setProfile] = useState<ArchProfile>("P1_HYBRID_L1");
  const [activeUserId, setActiveUserId] = useState<string>("USR-SINTA");
  const [market, setMarket] = useState<MarketplaceState | null>(null);
  const [health, setHealth] = useState<FleetHealth | null>(null);
  const [rawOpenTickets, setRawOpenTickets] = useState<ClarificationTicket[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadNotifications, setUnreadNotifications] = useState<number>(0);
  const [sseConnected, setSseConnected] = useState<boolean>(false);
  const [toast, setToast] = useState<NotificationItem | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);

  const navigate = useCallback((to: string) => {
    const clean = to.startsWith("/") ? to : `/${to}`;
    const full = BASE_PREFIX ? `${BASE_PREFIX}${clean}` : clean;
    if (window.location.pathname !== full) {
      window.history.pushState({}, "", full);
    }
    setPath(clean);
    window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
  }, []);

  useEffect(() => {
    function onPop() {
      setPath(stripBase(window.location.pathname || "/"));
    }
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const refreshMarket = useCallback(async (companyId?: string) => {
    const state = await fetchMarketplaceState(companyId);
    setMarket(state);
    return state;
  }, []);

  const refreshTelemetry = useCallback(async () => {
    try {
      const [h, c] = await Promise.all([
        fetchFleetHealth(),
        listClarifications(engine, "OPEN"),
      ]);
      setHealth(h);
      setRawOpenTickets(c.tickets ?? []);
    } catch {
      // ignore offline race
    }
  }, [engine]);

  // Initial load + reload whenever active user switches company
  useEffect(() => {
    let cancelled = false;
    async function boot() {
      const base = await fetchMarketplaceState();
      if (cancelled) return;
      const usr = base.users.find((u) => u.user_id === activeUserId) ?? base.users[0];
      const scoped = await fetchMarketplaceState(usr.company_id);
      if (!cancelled) setMarket(scoped);
    }
    boot();
    return () => {
      cancelled = true;
    };
  }, [activeUserId]);

  useEffect(() => {
    refreshTelemetry();
  }, [refreshTelemetry]);

  const activeUser = market
    ? market.users.find((u) => u.user_id === activeUserId) ?? market.users[0]
    : null;
  const activeCompany =
    market && activeUser
      ? market.companies.find((c) => c.company_id === activeUser.company_id) ?? market.companies[0]
      : null;

  const activeCompanyId = activeCompany?.company_id;
  const canBuy = activeCompany ? activeCompany.roles.includes("offeree") : false;
  const canSell = activeCompany ? activeCompany.roles.includes("supplier") : false;

  // Auto-redirect away from disabled role routes when switching company/roles
  useEffect(() => {
    if (!activeCompany) return;
    const onBuying = path.startsWith("/buying") || path.startsWith("/procurement/offeree");
    const onSelling = path.startsWith("/selling") || path.startsWith("/procurement/supplier");
    if (onBuying && !canBuy) {
      navigate(canSell ? "/selling" : "/");
    } else if (onSelling && !canSell) {
      navigate(canBuy ? "/buying" : "/");
    }
  }, [activeCompany, canBuy, canSell, path, navigate]);

  // Real-Time Server-Sent Events (SSE) Notifications scoped strictly to activeCompanyId
  useEffect(() => {
    if (!activeCompanyId) return;
    let cancelled = false;

    async function loadInitialNotifs() {
      try {
        const res = await fetchNotifications(activeCompanyId!);
        if (!cancelled) {
          setNotifications(res.notifications ?? []);
          setUnreadNotifications(res.unread_count ?? 0);
        }
      } catch {
        // ignore
      }
    }
    loadInitialNotifs();

    const es = new EventSource(
      `/api/notifications/stream?company_id=${encodeURIComponent(activeCompanyId)}`
    );
    es.addEventListener("connected", () => {
      if (!cancelled) setSseConnected(true);
    });
    es.addEventListener("notification", (evt) => {
      if (cancelled) return;
      try {
        const notif: NotificationItem = JSON.parse((evt as MessageEvent).data);
        setNotifications((prev) => [
          notif,
          ...prev.filter((x) => x.notif_id !== notif.notif_id),
        ]);
        setUnreadNotifications((u) => u + 1);
        setToast(notif);
        // Live state sync: immediately refresh marketplace data when a new quote/RFQ/award arrives!
        refreshMarket(activeCompanyId);
      } catch {
        // ignore malformed event
      }
    });
    es.onerror = () => {
      if (!cancelled) setSseConnected(false);
    };

    return () => {
      cancelled = true;
      setSseConnected(false);
      es.close();
    };
  }, [activeCompanyId, refreshMarket]);

  // Auto-dismiss Q-Cash Snackbar Toast after 5 seconds
  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(null), 5000);
    return () => window.clearTimeout(t);
  }, [toast]);

  if (!market || !activeUser || !activeCompany) {
    return (
      <div className="flex min-h-dvh items-center justify-center gap-2.5 bg-[#F8F9F9] text-[14px] font-medium text-[#777777]">
        <Loader2 className="h-4 w-4 animate-spin text-[#006CC7]" />
        Loading Buyamia...
      </div>
    );
  }

  const scopedOpenClarifications = matchClarificationsToCompanyRfqs(
    rawOpenTickets,
    market.offeree_rfqs.filter((r) => r.status !== "AWARDED")
  ).length;

  const handleRefreshScoped = async () => {
    await refreshMarket(activeCompany.company_id);
  };

  const handleReadNotification = async (notif: NotificationItem) => {
    if (!notif.read) {
      setNotifications((prev) =>
        prev.map((x) => (x.notif_id === notif.notif_id ? { ...x, read: true } : x))
      );
      setUnreadNotifications((u) => Math.max(0, u - 1));
      await markNotificationRead(notif.notif_id);
    }
    if (notif.link) navigate(notif.link);
  };

  const handleMarkAllRead = async () => {
    setNotifications((prev) => prev.map((x) => ({ ...x, read: true })));
    setUnreadNotifications(0);
    await markAllNotificationsRead(activeCompany.company_id);
  };

  const buyingListMatch = path === "/buying" || path === "/procurement/offeree";
  const buyingDetailMatch =
    path.match(/^\/buying\/([^/]+)$/) || path.match(/^\/procurement\/offeree\/([^/]+)$/);
  const sellingListMatch = path === "/selling" || path === "/procurement/supplier";
  const sellingDetailMatch =
    path.match(/^\/selling\/([^/]+)$/) || path.match(/^\/procurement\/supplier\/([^/]+)$/);
  const analyticsMatch = path === "/analytics" || path === "/clarifications";

  return (
    <div className="flex min-h-dvh flex-col bg-[#F8F9F9] text-[#292929]">
      <TopHeader
        path={path}
        navigate={navigate}
        lang={lang}
        onChangeLang={setLang}
        activeUser={activeUser}
        activeCompany={activeCompany}
        users={market.users}
        companies={market.companies}
        onSwitchUser={(uid) => {
          setActiveUserId(uid);
        }}
        notifications={notifications}
        unreadNotifications={unreadNotifications}
        sseConnected={sseConnected}
        onReadNotification={handleReadNotification}
        onMarkAllRead={handleMarkAllRead}
        onOpenSearch={() => setSearchOpen(true)}
      />

      <CommandPalette
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
        navigate={navigate}
        canBuy={canBuy}
        canSell={canSell}
        offereeRfqs={market.offeree_rfqs}
        supplierRfqs={market.supplier_rfqs}
      />

      <main className="mx-auto w-full max-w-[1360px] flex-1 px-4 py-6 sm:px-6">
        {path === "/" && (
          <HomePage
            activeUser={activeUser}
            activeCompany={activeCompany}
            offereeRfqs={market.offeree_rfqs}
            supplierRfqs={market.supplier_rfqs}
            myCatalog={market.my_catalog ?? []}
            openClarifications={scopedOpenClarifications}
            navigate={navigate}
          />
        )}

        {buyingListMatch && (
          <OffereeListPage
            activeUser={activeUser}
            activeCompany={activeCompany}
            rfqs={market.offeree_rfqs}
            engine={engine}
            onRefresh={handleRefreshScoped}
            onTicketsChanged={refreshTelemetry}
            navigate={navigate}
          />
        )}

        {buyingDetailMatch && (
          <OffereeDetailPage
            rfq={market.offeree_rfqs.find(
              (r) => r.rfq_id.toUpperCase() === buyingDetailMatch[1].toUpperCase()
            )}
            activeUser={activeUser}
            activeCompany={activeCompany}
            engine={engine}
            profile={profile}
            onRefresh={handleRefreshScoped}
            onTicketsChanged={refreshTelemetry}
            navigate={navigate}
          />
        )}

        {sellingListMatch && (
          <SupplierListPage
            activeUser={activeUser}
            activeCompany={activeCompany}
            rfqs={market.supplier_rfqs}
            myCatalog={market.my_catalog ?? []}
            quoteHistory={market.supplier_quote_history ?? []}
            onRefresh={handleRefreshScoped}
            navigate={navigate}
          />
        )}

        {sellingDetailMatch && (
          <SupplierDetailPage
            rfq={market.all_rfqs.find(
              (r) => r.rfq_id.toUpperCase() === sellingDetailMatch[1].toUpperCase()
            )}
            activeUser={activeUser}
            activeCompany={activeCompany}
            myCatalog={market.my_catalog ?? []}
            engine={engine}
            profile={profile}
            onRefresh={handleRefreshScoped}
            onTicketsChanged={refreshTelemetry}
            navigate={navigate}
          />
        )}

        {analyticsMatch && (
          <AnalyticsPage
            activeCompany={activeCompany}
            offereeRfqs={market.offeree_rfqs}
            supplierRfqs={market.supplier_rfqs}
            myCatalog={market.my_catalog ?? []}
            navigate={navigate}
          />
        )}

        {path === "/settings" && (
          <SettingsPage
            engine={engine}
            onChangeEngine={setEngine}
            profile={profile}
            onChangeProfile={setProfile}
            health={health}
            onRefreshHealth={refreshTelemetry}
            navigate={navigate}
          />
        )}

        {path === "/profile" && (
          <ProfilePage
            activeUser={activeUser}
            activeCompany={activeCompany}
            users={market.users}
            companies={market.companies}
            onSwitchUser={(uid) => setActiveUserId(uid)}
            onRefresh={handleRefreshScoped}
            navigate={navigate}
          />
        )}
      </main>

      {/* Live Q-Cash SSE Notification Snackbar */}
      {toast && (
        <div className="q-elev-3 fixed right-5 bottom-5 z-50 flex max-w-sm items-start gap-3 rounded-[10px] border border-[#BBDEFA] bg-white px-4 py-3.5 text-[#292929]">
          <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] bg-[#DDEFFC] text-[#006CC7]">
            <Bell className="h-4 w-4" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-bold text-[#292929]">{toast.title}</div>
            <div className="mt-0.5 text-[12px] leading-snug text-[#525252]">{toast.message}</div>
            <button
              type="button"
              onClick={() => {
                handleReadNotification(toast);
                setToast(null);
              }}
              className="mt-1.5 cursor-pointer text-[12px] font-semibold text-[#006CC7] hover:underline"
            >
              Open →
            </button>
          </div>
          <button
            type="button"
            onClick={() => setToast(null)}
            className="cursor-pointer rounded p-0.5 text-[#929393] hover:bg-[#F8F9F9] hover:text-[#292929]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      <footer className="mt-10 border-t border-[#EAEBEB] bg-white py-4 text-center text-[12px] text-[#929393]">
        © 2026 Buyamia · All Rights Reserved.
      </footer>
    </div>
  );
}
