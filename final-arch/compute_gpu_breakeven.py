"""
Experiment 4 — Cloud API vs Self-Hosted Cloud GPU Breakeven Calculator (final-arch)
===================================================================================
Computes exact monthly TCO, per-item marginal cost, and exact breakeven thresholds
in BOTH `items/month` and sustained `req/s` (plus peak `req/s` at 5x business-hour burst)
comparing:
  - Base Architecture (Cloud Gemini 3.5-flash-lite P1 / P2)
  - Tuned Hybrid Final-Arch (Local Tuned bge-m3 + GBDT Anomaly + Cloud GPT-6 Luna / Gemini)
  - Self-Hosted Cloud GPU Serving (RunPod RTX 4090, RunPod L4, GCP g2-standard-4 L4,
    AWS g6.xlarge L4, AWS g5.xlarge A10G, RunPod L40S — 1x Non-HA and 2x Production HA)
"""

from __future__ import annotations

import json
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent
HRS_PER_MONTH = 730.0
SECS_PER_MONTH = HRS_PER_MONTH * 3600.0  # 2,628,000 s
IDR_PER_USD = 16000.0

# Per-item variable API costs (derived directly from our live Official 30-Case benchmark):
#   - P1 Cold Gemini:  $0.013774 / 30 = $0.00045913 / item
#   - P1 50% Repeat:   $0.00022957 / item
#   - P2 Prod (50% L1 + 20% Cloud Qdrant L2 + 30% Gemini LLM): $0.00013870 / item
#   - Final-Arch Tuned Hybrid (50% L1 + 20% Local bge-m3 $0 + 30% Gemini LLM): $0.00013774 / item
#   - Final-Arch Tuned Hybrid + GPT-6 Luna (50% L1 + 20% Local bge-m3 $0 + 30% Luna): $0.00003705 / item
API_PROFILES = {
    "base_p1_gemini_cold": {"label": "Base P1 Gemini (100% Cold)", "usd_per_item": 0.00045913},
    "base_p1_gemini_prod50": {"label": "Base P1 Gemini (50% Repeat)", "usd_per_item": 0.00022957},
    "base_p2_gemini_prod": {"label": "Base P2 Gemini + Cloud Embed (50% L1 / 20% L2)", "usd_per_item": 0.00013870},
    "tuned_hybrid_luna_prod": {"label": "Final-Arch Tuned (Local bge-m3 + GBDT + GPT-6 Luna)", "usd_per_item": 0.00003705},
}

CLOUD_GPUS = [
    {"id": "runpod_4090_comm", "name": "RunPod Community RTX 4090 (24 GB)", "usd_hr": 0.44, "vllm_qwen7b_rps": 45, "tier": "Community / Dev-Scale"},
    {"id": "runpod_l4_sec", "name": "RunPod Secure L4 (24 GB)", "usd_hr": 0.69, "vllm_qwen7b_rps": 22, "tier": "Secure Datacenter"},
    {"id": "gcp_g2_l4", "name": "GCP g2-standard-4 (L4 24 GB)", "usd_hr": 0.72, "vllm_qwen7b_rps": 22, "tier": "Hyperscaler Enterprise"},
    {"id": "aws_g6_l4", "name": "AWS g6.xlarge (L4 24 GB)", "usd_hr": 0.805, "vllm_qwen7b_rps": 22, "tier": "Hyperscaler Enterprise"},
    {"id": "aws_g5_a10g", "name": "AWS g5.xlarge (A10G 24 GB)", "usd_hr": 1.006, "vllm_qwen7b_rps": 28, "tier": "Hyperscaler Enterprise"},
    {"id": "runpod_l40s_sec", "name": "RunPod Secure L40S (48 GB, Qwen-14B/32B)", "usd_hr": 1.14, "vllm_qwen7b_rps": 85, "tier": "Enterprise Heavy"},
]


def main() -> None:
    out = {"assumptions": {"hrs_per_month": HRS_PER_MONTH, "idr_per_usd": IDR_PER_USD, "business_peak_multiplier": 5.0}, "gpus": []}
    for g in CLOUD_GPUS:
        mo_1x = round(g["usd_hr"] * HRS_PER_MONTH, 2)
        mo_2x_ha = round(mo_1x * 2.0, 2)
        be = {}
        for k, p in API_PROFILES.items():
            items_1x = int(round(mo_1x / p["usd_per_item"]))
            items_2x = int(round(mo_2x_ha / p["usd_per_item"]))
            # Assuming 50% L1 + 20% L2 bypass, only 30% of incoming traffic hits GPU in prod (or 100% if cold)
            # Breakeven total incoming platform req/s = items / seconds_per_month
            rps_1x = round(items_1x / SECS_PER_MONTH, 3)
            rps_2x = round(items_2x / SECS_PER_MONTH, 3)
            be[k] = {
                "breakeven_items_mo_1x": items_1x,
                "breakeven_sustained_rps_1x": rps_1x,
                "breakeven_peak5x_rps_1x": round(rps_1x * 5.0, 2),
                "breakeven_items_mo_2x_ha": items_2x,
                "breakeven_sustained_rps_2x_ha": rps_2x,
                "breakeven_peak5x_rps_2x_ha": round(rps_2x * 5.0, 2),
            }
        out["gpus"].append({
            **g,
            "monthly_usd_1x": mo_1x,
            "monthly_idr_1x_m": round(mo_1x * IDR_PER_USD / 1e6, 2),
            "monthly_usd_2x_ha": mo_2x_ha,
            "monthly_idr_2x_ha_m": round(mo_2x_ha * IDR_PER_USD / 1e6, 2),
            "breakeven": be,
        })

    # Monthly TCO comparison across traffic tiers
    tiers = [
        ("Startup (10k items/mo · 0.004 rps)", 10_000),
        ("Growth (100k items/mo · 0.04 rps)", 100_000),
        ("Regional Bali/JKT (1M items/mo · 0.38 rps)", 1_000_000),
        ("National SE-Asia (5M items/mo · 1.90 rps)", 5_000_000),
        ("Enterprise Mega (20M items/mo · 7.61 rps)", 20_000_000),
    ]
    tco_table = []
    for label, vol in tiers:
        tco_table.append({
            "tier": label,
            "items_per_month": vol,
            "sustained_rps": round(vol / SECS_PER_MONTH, 3),
            "peak_5x_rps": round((vol / SECS_PER_MONTH) * 5.0, 2),
            "base_p1_gemini_usd": round(vol * API_PROFILES["base_p1_gemini_prod50"]["usd_per_item"], 2),
            "base_p2_gemini_usd": round(vol * API_PROFILES["base_p2_gemini_prod"]["usd_per_item"], 2),
            "tuned_hybrid_luna_usd": round(vol * API_PROFILES["tuned_hybrid_luna_prod"]["usd_per_item"], 2),
            "gpu_runpod_4090_1x_usd": 321.20,
            "gpu_aws_g6_l4_2x_ha_usd": 1175.30,
        })
    out["monthly_tco_tiers"] = tco_table

    p_out = OUT_DIR / "exp4_gpu_breakeven.json"
    p_out.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("Saved:", p_out)
    for row in tco_table:
        print(
            f"  {row['tier']:44s} | P1 Gem: ${row['base_p1_gemini_usd']:8.2f} | P2 Gem: ${row['base_p2_gemini_usd']:7.2f} | "
            f"Tuned Luna: ${row['tuned_hybrid_luna_usd']:6.2f} | 1x4090: ${row['gpu_runpod_4090_1x_usd']:6.2f} | 2xAWS L4 HA: ${row['gpu_aws_g6_l4_2x_ha_usd']:7.2f}"
        )


if __name__ == "__main__":
    main()
