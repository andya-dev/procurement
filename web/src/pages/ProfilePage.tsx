import React, { useState } from "react";
import { Building2, Check, Users } from "lucide-react";
import { updateCompanyRoles } from "../api";
import { QBreadcrumbs, QStatusBadge } from "../components/QCashPrimitives";
import type { CompanyAccount, CompanyRole, UserAccount } from "../types";

interface ProfilePageProps {
  activeUser: UserAccount;
  activeCompany: CompanyAccount;
  users: UserAccount[];
  companies: CompanyAccount[];
  onSwitchUser: (userId: string) => void;
  onRefresh: () => Promise<void>;
  navigate: (to: string) => void;
}

export const ProfilePage: React.FC<ProfilePageProps> = ({
  activeUser,
  activeCompany,
  users,
  companies,
  onSwitchUser,
  onRefresh,
  navigate,
}) => {
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const teammates = users.filter((u) => u.company_id === activeCompany.company_id);

  async function toggleRole(role: CompanyRole) {
    const has = activeCompany.roles.includes(role);
    const next: CompanyRole[] = has
      ? activeCompany.roles.filter((r) => r !== role)
      : [...activeCompany.roles, role];
    if (next.length === 0) {
      setErr("A company must keep at least one capability (Buying or Selling).");
      return;
    }
    setSaving(true);
    setErr(null);
    setMsg(null);
    try {
      await updateCompanyRoles(activeCompany.company_id, next);
      await onRefresh();
      setMsg(`Updated ${activeCompany.name} roles to: ${next.join(" + ").toUpperCase()}.`);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Failed to update roles");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <QBreadcrumbs items={[{ label: "Profile & Organization" }]} navigate={navigate} />
        <h1 className="font-display text-[22px] font-bold leading-[32px] text-[#292929]">
          Account &amp; Organization
        </h1>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left: Active User & Company Role Configuration (7 cols) */}
        <div className="space-y-5 lg:col-span-7">
          <div className="q-card p-6">
            <div className="flex items-center gap-4">
              <div className="flex h-14 w-14 items-center justify-center rounded-full bg-[#006CC7] font-display text-[18px] font-bold text-white">
                {activeUser.initials}
              </div>
              <div>
                <h2 className="font-display text-[20px] font-bold text-[#292929]">
                  {activeUser.full_name}
                </h2>
                <div className="text-[13px] text-[#666666]">
                  {activeUser.title} · {activeUser.email}
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-2 font-mono text-[11.5px]">
                  <span className="rounded-[6px] border border-[#EAEBEB] bg-[#F8F9F9] px-2.5 py-0.5 font-semibold text-[#292929]">
                    user_id: {activeUser.user_id}
                  </span>
                  <span className="rounded-[6px] bg-[#DDEFFC] px-2.5 py-0.5 font-semibold text-[#006CC7]">
                    company_id: {activeCompany.company_id}
                  </span>
                </div>
              </div>
            </div>

            <div className="mt-6 border-t border-[#EAEBEB] pt-5">
              <h3 className="text-[15px] font-bold text-[#292929]">
                Business Capabilities ({activeCompany.name})
              </h3>
              <p className="mt-1 text-[13px] text-[#777777]">
                Enable Buying, Selling, or <strong className="text-[#292929]">both</strong> for your
                company workspace.
              </p>

              <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                {(
                  [
                    {
                      role: "offeree" as const,
                      title: "Buying (Buyer)",
                      desc: "Create purchase requests, compare catalog & custom offers, and select suppliers.",
                    },
                    {
                      role: "supplier" as const,
                      title: "Selling (Supplier)",
                      desc: "List your products for automatic buyer matching and send custom quotes.",
                    },
                  ] as const
                ).map((item) => {
                  const enabled = activeCompany.roles.includes(item.role);
                  return (
                    <button
                      key={item.role}
                      type="button"
                      disabled={saving}
                      onClick={() => toggleRole(item.role)}
                      className={`flex cursor-pointer items-start justify-between gap-3 rounded-[8px] border p-4 text-left transition-colors ${
                        enabled
                          ? "border-[#006CC7] bg-[#DDEFFC]/45"
                          : "border-[#EAEBEB] bg-white hover:bg-[#F8F9F9]"
                      }`}
                    >
                      <div>
                        <div className="text-[13.5px] font-bold text-[#292929]">{item.title}</div>
                        <div className="mt-1 text-[12px] text-[#777777]">{item.desc}</div>
                      </div>
                      <div
                        className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-[4px] border ${
                          enabled
                            ? "border-[#006CC7] bg-[#006CC7] text-white"
                            : "border-[#D3D4D4] bg-white"
                        }`}
                      >
                        {enabled && <Check className="h-3.5 w-3.5" />}
                      </div>
                    </button>
                  );
                })}
              </div>

              {msg && <div className="mt-3 text-[13px] font-semibold text-[#1D8348]">{msg}</div>}
              {err && <div className="mt-3 text-[13px] font-semibold text-[#E41F1F]">{err}</div>}
            </div>
          </div>
        </div>

        {/* Right: Teammates + Organization Switcher (5 cols) */}
        <div className="space-y-5 lg:col-span-5">
          <div className="q-card p-6">
            <div className="flex items-center gap-2 text-[15px] font-bold text-[#292929]">
              <Users className="h-4 w-4 text-[#006CC7]" />
              Teammates in {activeCompany.short_name} ({teammates.length})
            </div>
            <div className="mt-3 divide-y divide-[#EAEBEB]">
              {teammates.map((tm) => (
                <button
                  key={tm.user_id}
                  type="button"
                  onClick={() => onSwitchUser(tm.user_id)}
                  className="flex w-full cursor-pointer items-center justify-between py-3 text-left transition-colors hover:bg-[#F8F9F9]"
                >
                  <div>
                    <div className="text-[13.5px] font-semibold text-[#292929]">{tm.full_name}</div>
                    <div className="text-[12px] text-[#777777]">
                      {tm.title} · <span className="font-mono">{tm.user_id}</span>
                    </div>
                  </div>
                  {tm.user_id === activeUser.user_id ? (
                    <QStatusBadge variant="info">Active</QStatusBadge>
                  ) : (
                    <span className="text-[12.5px] font-semibold text-[#006CC7]">Switch</span>
                  )}
                </button>
              ))}
            </div>
          </div>

          <div className="q-card p-6">
            <div className="flex items-center gap-2 text-[15px] font-bold text-[#292929]">
              <Building2 className="h-4 w-4 text-[#006CC7]" />
              Organizations
            </div>
            <div className="mt-3 space-y-2.5">
              {companies.map((c) => {
                const leadUser = users.find((u) => u.company_id === c.company_id);
                const isCurrent = c.company_id === activeCompany.company_id;
                return (
                  <button
                    key={c.company_id}
                    type="button"
                    disabled={!leadUser}
                    onClick={() => leadUser && onSwitchUser(leadUser.user_id)}
                    className={`flex w-full cursor-pointer items-center justify-between rounded-[8px] border p-3.5 text-left transition-colors ${
                      isCurrent
                        ? "border-[#006CC7] bg-[#DDEFFC]/45"
                        : "border-[#EAEBEB] bg-white hover:bg-[#F8F9F9]"
                    }`}
                  >
                    <div>
                      <div className="text-[13.5px] font-bold text-[#292929]">{c.name}</div>
                      <div className="mt-0.5 font-mono text-[11px] text-[#777777]">
                        {c.company_id} · {c.roles.join(" + ").toUpperCase()}
                      </div>
                    </div>
                    {isCurrent && <Check className="h-4 w-4 text-[#006CC7]" />}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
