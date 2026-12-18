import React from "react";
import { Check, Lock, RefreshCw } from "lucide-react";
import { ENGINE_META, PROFILE_META } from "../api";
import { QBreadcrumbs, QStatusBadge } from "../components/QCashPrimitives";
import type { ArchProfile, EngineKey, FleetHealth } from "../types";

interface SettingsPageProps {
  engine: EngineKey;
  onChangeEngine: (e: EngineKey) => void;
  profile: ArchProfile;
  onChangeProfile: (p: ArchProfile) => void;
  health: FleetHealth | null;
  onRefreshHealth: () => void;
  navigate: (to: string) => void;
}

const AI_MODELS = [
  {
    id: "gemini-3.5-flash-lite",
    provider: "Google Gemini",
    name: "Gemini 3.5-Flash-Lite",
    role: "Active Default · Fast Batched Matching",
    pricing: "$0.075 / 1M input · $0.30 / 1M output",
    enabled: true,
    badge: "Default Active",
  },
  {
    id: "gemini-3.5-flash",
    provider: "Google Gemini",
    name: "Gemini 3.5-Flash",
    role: "Tier-2 High-Reasoning Cascade",
    pricing: "$0.30 / 1M input · $2.50 / 1M output",
    enabled: false,
    badge: "Locked · Enterprise",
  },
  {
    id: "claude-4.5-sonnet",
    provider: "Anthropic",
    name: "Claude 4.5 Sonnet",
    role: "Complex Multi-SKU Tender Analysis",
    pricing: "$3.00 / 1M input · $15.00 / 1M output",
    enabled: false,
    badge: "Disabled",
  },
  {
    id: "gpt-4o",
    provider: "OpenAI",
    name: "GPT-4o",
    role: "General Structured Extraction",
    pricing: "$2.50 / 1M input · $10.00 / 1M output",
    enabled: false,
    badge: "Disabled",
  },
  {
    id: "deepseek-v3",
    provider: "DeepSeek",
    name: "DeepSeek-V3",
    role: "Low-Cost Open Weights Cloud",
    pricing: "$0.27 / 1M input · $1.10 / 1M output",
    enabled: false,
    badge: "Disabled",
  },
  {
    id: "ollama-qwen2.5",
    provider: "Local Runtime",
    name: "Ollama · qwen2.5:7b",
    role: "On-Premise Air-Gapped Inference",
    pricing: "$0 API (requires GPU host)",
    enabled: false,
    badge: "Disabled · Cloud Mode",
  },
];

export const SettingsPage: React.FC<SettingsPageProps> = ({
  engine,
  onChangeEngine,
  profile,
  onChangeProfile,
  health,
  onRefreshHealth,
  navigate,
}) => {
  return (
    <div className="space-y-5">
      <div>
        <QBreadcrumbs items={[{ label: "Settings" }]} navigate={navigate} />
        <h1 className="font-display text-[22px] font-bold leading-[32px] text-[#292929]">
          AI Model &amp; Platform Engine Configuration
        </h1>
      </div>

      {/* 1. AI Model Registry (Gemini Default Active, Others Listed & Disabled) */}
      <div className="q-card overflow-hidden">
        <div className="border-b border-[#EAEBEB] px-6 py-4">
          <h2 className="font-display text-[17px] font-bold text-[#292929]">
            Language Model Provider
          </h2>
          <p className="mt-0.5 text-[12.5px] text-[#777777]">
            Default language model used for semantic product matching.
          </p>
        </div>

        <div className="divide-y divide-[#EAEBEB]">
          {AI_MODELS.map((m) => (
            <label
              key={m.id}
              className={`flex flex-wrap items-center justify-between gap-4 px-6 py-4 ${
                m.enabled ? "bg-[#DDEFFC]/35" : "cursor-not-allowed bg-white opacity-60"
              }`}
            >
              <div className="flex items-start gap-3.5">
                <input
                  type="radio"
                  name="ai_model"
                  checked={m.enabled}
                  disabled={!m.enabled}
                  readOnly
                  className="mt-1 h-4 w-4 accent-[#006CC7]"
                />
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[14px] font-bold text-[#292929]">{m.name}</span>
                    <span className="font-mono text-[11.5px] text-[#777777]">{m.provider}</span>
                  </div>
                  <div className="mt-0.5 text-[12.5px] text-[#525252]">{m.role}</div>
                  <div className="mt-0.5 font-mono text-[11.5px] text-[#929393]">{m.pricing}</div>
                </div>
              </div>

              <QStatusBadge variant={m.enabled ? "success" : "neutral"}>
                {m.enabled ? <Check className="h-3.5 w-3.5" /> : <Lock className="h-3 w-3" />}
                {m.badge}
              </QStatusBadge>
            </label>
          ))}
        </div>
      </div>

      {/* 2. Backend Execution Engine & Architecture Profile */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="q-card p-6">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-[17px] font-bold text-[#292929]">
                Execution Runtime Engine
              </h2>
              <p className="mt-0.5 text-[12.5px] text-[#777777]">
                Switch live traffic between Go, Rust, and Python with identical contract
              </p>
            </div>
            <button
              type="button"
              onClick={onRefreshHealth}
              className="q-btn-secondary !px-3 !py-1.5 !text-[12.5px]"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Probe
            </button>
          </div>

          <div className="mt-4 space-y-2.5">
            {(["c", "b", "a"] as EngineKey[]).map((k) => {
              const active = engine === k;
              const info = health?.backends?.[k.toUpperCase()];
              const ok = info?.status === "ok";
              return (
                <button
                  key={k}
                  type="button"
                  onClick={() => onChangeEngine(k)}
                  className={`flex w-full cursor-pointer items-center justify-between rounded-[8px] border p-4 text-left transition-colors ${
                    active
                      ? "border-[#006CC7] bg-[#DDEFFC]/45"
                      : "border-[#EAEBEB] bg-white hover:bg-[#F8F9F9]"
                  }`}
                >
                  <div>
                    <div className="text-[14px] font-bold text-[#292929]">
                      {ENGINE_META[k].name}
                    </div>
                    <div className="mt-0.5 font-mono text-[11.5px] text-[#777777]">
                      {ENGINE_META[k].badge} · {ENGINE_META[k].stack}
                    </div>
                  </div>
                  <div className="text-right font-mono text-[11.5px]">
                    <QStatusBadge variant={ok ? "success" : "danger"}>
                      {ok ? "LIVE" : "OFFLINE"}
                    </QStatusBadge>
                    {info?.rss_memory_mb && (
                      <div className="mt-1 text-[#929393]">{info.rss_memory_mb.toFixed(1)} MB</div>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        <div className="q-card p-6">
          <h2 className="font-display text-[17px] font-bold text-[#292929]">
            Caching &amp; AI Funnel Profile
          </h2>
          <p className="mt-0.5 text-[12.5px] text-[#777777]">
            Control exact Redis L1, Qdrant L2 paraphrase cache, and Tier-2 escalation
          </p>

          <div className="mt-4 space-y-2.5">
            {(Object.keys(PROFILE_META) as ArchProfile[]).map((p) => {
              const active = profile === p;
              return (
                <button
                  key={p}
                  type="button"
                  onClick={() => onChangeProfile(p)}
                  className={`flex w-full cursor-pointer items-center justify-between rounded-[8px] border p-4 text-left transition-colors ${
                    active
                      ? "border-[#006CC7] bg-[#DDEFFC]/45"
                      : "border-[#EAEBEB] bg-white hover:bg-[#F8F9F9]"
                  }`}
                >
                  <div>
                    <div className="text-[14px] font-bold text-[#292929]">
                      {PROFILE_META[p].label}
                    </div>
                    <div className="mt-0.5 text-[12.5px] text-[#777777]">{PROFILE_META[p].hint}</div>
                  </div>
                  {active && <Check className="h-4 w-4 shrink-0 text-[#006CC7]" />}
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
