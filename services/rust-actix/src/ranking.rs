use crate::models::{
    ClientItemInput, ComparisonConclusion, MatchVerdict, OfferCheckResult, SupplierOfferInput,
};
use std::collections::HashMap;

fn fmt_idr(val: f64) -> String {
    let neg = val.round() < 0.0;
    let abs = val.abs().round() as i64;
    let raw = abs.to_string();
    let chars: Vec<char> = raw.chars().collect();
    let mut out = String::with_capacity(raw.len() + raw.len() / 3);
    for (i, ch) in chars.iter().enumerate() {
        let pos_from_right = chars.len() - i;
        if i > 0 && pos_from_right % 3 == 0 {
            out.push('.');
        }
        out.push(*ch);
    }
    if neg {
        format!("-Rp {out}")
    } else {
        format!("Rp {out}")
    }
}

fn fmt_qty(q: f64) -> String {
    if (q - q.round()).abs() < 1e-9 {
        format!("{}", q.round() as i64)
    } else {
        format!("{q}")
    }
}

fn has_flag(flags: &[String], target: &str) -> bool {
    flags.iter().any(|f| f == target)
}

fn supplier_label(r: &OfferCheckResult, offers: &[SupplierOfferInput]) -> String {
    if let Some(ref sn) = r.supplier_name {
        let trimmed = sn.trim();
        if !trimmed.is_empty() {
            return trimmed.to_string();
        }
    }
    if let Some(off) = offers.get(r.offer_index) {
        if let Some(ref sn) = off.supplier_name {
            let trimmed = sn.trim();
            if !trimmed.is_empty() {
                return trimmed.to_string();
            }
        }
    }
    format!("Supplier #{}", r.offer_index + 1)
}

/// Stage 5: 0-Token, <0.1ms Deterministic Ranking & Executive Conclusion.
pub fn apply_ranking_and_conclusion(
    client_item: &ClientItemInput,
    offers: &[SupplierOfferInput],
    results: &mut [OfferCheckResult],
) -> ComparisonConclusion {
    let mut comp: Vec<(usize, f64, usize)> = Vec::new();
    let mut clarification_count: usize = 0;
    let mut rejected_count: usize = 0;

    for (i, r) in results.iter().enumerate() {
        if r.verdict == MatchVerdict::Yes {
            if let Some(cp) = r.converted_price_idr {
                comp.push((i, cp, r.offer_index));
            }
        } else if r.verdict == MatchVerdict::Unsure {
            clarification_count += 1;
        } else if r.verdict == MatchVerdict::No {
            rejected_count += 1;
        }
    }

    comp.sort_by(|a, b| {
        a.1.partial_cmp(&b.1)
            .unwrap_or(std::cmp::Ordering::Equal)
            .then_with(|| a.2.cmp(&b.2))
    });

    let mut rank_map: HashMap<usize, usize> = HashMap::with_capacity(comp.len());
    for (pos, (_, _, offer_idx)) in comp.iter().enumerate() {
        rank_map.insert(*offer_idx, pos + 1);
    }

    let winner_snapshot = comp.first().map(|(idx, _, _)| results[*idx].clone());
    let runner_up_snapshot = comp.get(1).map(|(idx, _, _)| results[*idx].clone());
    let comparable_count = comp.len();

    let unit_str = if client_item.unit.trim().is_empty() {
        "unit".to_string()
    } else {
        client_item.unit.trim().to_string()
    };

    for r in results.iter_mut() {
        let lbl = supplier_label(r, offers);
        r.supplier_name = Some(lbl);

        if let (Some(&rk), Some(cp)) = (rank_map.get(&r.offer_index), r.converted_price_idr) {
            r.rank = Some(rk);
            let price_str = format!("{}/{}", fmt_idr(cp), unit_str);
            let diff = r.diff_idr.unwrap_or(0.0);
            let pct = r.diff_pct.unwrap_or(0.0);

            let vs_base = match client_item.current_price {
                None => "no baseline price provided to compare".to_string(),
                Some(cp_base) if diff < 0.0 => format!(
                    "saves {} ({:.2}%) vs current {}",
                    fmt_idr(diff.abs()),
                    pct,
                    fmt_idr(cp_base)
                ),
                Some(cp_base) if diff > 0.0 => format!(
                    "+{} (+{:.2}%) above current {}",
                    fmt_idr(diff),
                    pct,
                    fmt_idr(cp_base)
                ),
                Some(cp_base) => format!("matches current baseline ({})", fmt_idr(cp_base)),
            };

            if rk == 1 {
                let mut parts = vec![format!(
                    "Ranked #1 (Lowest Comparable) at {price_str} — {vs_base}."
                )];
                if diff < 0.0 && client_item.price_basis != "total_line" && client_item.quantity > 1.0 {
                    let monthly = diff.abs() * client_item.quantity;
                    parts.push(format!(
                        "Est. savings {} across {} × {}.",
                        fmt_idr(monthly),
                        fmt_qty(client_item.quantity),
                        unit_str
                    ));
                }
                if let Some(ref ru) = runner_up_snapshot {
                    if let Some(ru_cp) = ru.converted_price_idr {
                        let gap = ru_cp - cp;
                        let ru_lbl = supplier_label(ru, offers);
                        if gap > 0.0 {
                            parts.push(format!(
                                "{}/{} cheaper than #2 ({}).",
                                fmt_idr(gap),
                                unit_str,
                                ru_lbl
                            ));
                        } else {
                            parts.push(format!("Tied on unit price with #2 ({ru_lbl})."));
                        }
                    }
                } else if comparable_count == 1 {
                    parts.push("Only verified comparable quote in this check.".to_string());
                }
                if has_flag(&r.flags, "price_looks_like_error") {
                    parts.push("Caution: flagged as possible price error — verify quote before PO.".to_string());
                } else if has_flag(&r.flags, "different_size") {
                    parts.push(format!(
                        "Note: normalized from different pack size ({}).",
                        r.pack_description
                    ));
                }
                r.rank_reason = parts.join(" ");
            } else {
                let mut parts = vec![format!(
                    "Ranked #{rk} Comparable at {price_str} — {vs_base}."
                )];
                if let Some(ref w) = winner_snapshot {
                    if let Some(w_cp) = w.converted_price_idr {
                        let gap = cp - w_cp;
                        let gap_pct = if w_cp > 0.0 { (gap / w_cp) * 100.0 } else { 0.0 };
                        let w_lbl = supplier_label(w, offers);
                        if gap > 0.0 {
                            parts.push(format!(
                                "{}/{} (+{:.2}%) more expensive than #1 ({}).",
                                fmt_idr(gap),
                                unit_str,
                                gap_pct,
                                w_lbl
                            ));
                        } else {
                            parts.push(format!("Same normalized price as #1 ({w_lbl})."));
                        }
                    }
                }
                r.rank_reason = parts.join(" ");
            }
        } else if r.verdict == MatchVerdict::Unsure {
            r.rank_reason = "Unranked (Needs Clarification): excluded from ranking until staff confirms the open question (zero silent guessing).".to_string();
        } else if r.verdict == MatchVerdict::No {
            r.rank_reason = "Unranked (Not Comparable): excluded from price ranking because this quote is not a like-for-like product match.".to_string();
        } else {
            r.rank_reason = "Unranked (Unconvertible Unit): product matches, but pack unit cannot be converted deterministically without guessing.".to_string();
        }
    }

    let mut caveats: Vec<String> = Vec::new();
    if let Some(ref w) = winner_snapshot {
        if let Some(w_cp) = w.converted_price_idr {
            let w_name = supplier_label(w, offers);
            let diff = w.diff_idr.unwrap_or(0.0);
            let pct = w.diff_pct.unwrap_or(0.0);
            let savings_per_unit = (-diff * 100.0).round() / 100.0;
            let est_monthly = if client_item.price_basis != "total_line" {
                (savings_per_unit * client_item.quantity * 100.0).round() / 100.0
            } else {
                savings_per_unit
            };

            if has_flag(&w.flags, "price_looks_like_error") {
                caveats.push(format!(
                    "{w_name}'s quote triggered a price anomaly check — double-check unit/pack before issuing PO."
                ));
            }
            if has_flag(&w.flags, "different_size") {
                caveats.push(format!(
                    "Pack size differs ({} vs {}) — confirm storage capacity and MOQ.",
                    w.pack_description, unit_str
                ));
            }
            if clarification_count > 0 {
                caveats.push(format!(
                    "{clarification_count} other quote(s) still need clarification before final supplier award."
                ));
            }

            let (status, headline, mut summary_parts) = match client_item.current_price {
                None => (
                    "NO_SAVINGS_BASELINE_BEST".to_string(),
                    format!(
                        "{w_name} is #1 Lowest Comparable at {}/{unit_str} (no baseline price)",
                        fmt_idr(w_cp)
                    ),
                    vec![format!(
                        "{} ({}) ranks #1 among {} comparable quote(s) at {}/{}. No client baseline price was supplied to compute savings.",
                        w_name,
                        w.product_name,
                        comparable_count,
                        fmt_idr(w_cp),
                        unit_str
                    )],
                ),
                Some(cp_base) if diff < 0.0 => {
                    let suffix = if client_item.price_basis != "total_line" && client_item.quantity > 1.0 {
                        format!(
                            " (est. {} across {} × {}).",
                            fmt_idr(est_monthly),
                            fmt_qty(client_item.quantity),
                            unit_str
                        )
                    } else {
                        ".".to_string()
                    };
                    (
                        "SAVINGS_FOUND".to_string(),
                        format!(
                            "{w_name} is #1 Lowest Comparable — saves {} ({:.2}%) per {}",
                            fmt_idr(diff.abs()),
                            pct,
                            unit_str
                        ),
                        vec![format!(
                            "{} ({}) ranks #1 at {}/{}, saving {} ({:.2}%) vs your current {}/{}{}",
                            w_name,
                            w.product_name,
                            fmt_idr(w_cp),
                            unit_str,
                            fmt_idr(diff.abs()),
                            pct,
                            fmt_idr(cp_base),
                            unit_str,
                            suffix
                        )],
                    )
                }
                Some(cp_base) if diff == 0.0 => (
                    "NO_SAVINGS_BASELINE_BEST".to_string(),
                    format!("{w_name} matches your current baseline ({}/{unit_str})", fmt_idr(w_cp)),
                    vec![format!(
                        "{} ({}) ranks #1 among {} comparable quote(s), matching your current {}/{} with no unit savings.",
                        w_name,
                        w.product_name,
                        comparable_count,
                        fmt_idr(cp_base),
                        unit_str
                    )],
                ),
                Some(cp_base) => (
                    "NO_SAVINGS_BASELINE_BEST".to_string(),
                    format!(
                        "Current baseline is still cheaper — lowest comparable is +{} (+{:.2}%)",
                        fmt_idr(diff),
                        pct
                    ),
                    vec![format!(
                        "{} ({}) is the lowest comparable quote at {}/{}, which is +{} (+{:.2}%) above your current {}/{}. Keep current supplier or negotiate.",
                        w_name,
                        w.product_name,
                        fmt_idr(w_cp),
                        unit_str,
                        fmt_idr(diff),
                        pct,
                        fmt_idr(cp_base),
                        unit_str
                    )],
                ),
            };

            if let Some(ref ru) = runner_up_snapshot {
                if let Some(ru_cp) = ru.converted_price_idr {
                    let gap = ru_cp - w_cp;
                    if gap > 0.0 {
                        summary_parts.push(format!(
                            "Beats #2 ({}) by {}/{}.",
                            supplier_label(ru, offers),
                            fmt_idr(gap),
                            unit_str
                        ));
                    }
                }
            }
            if clarification_count > 0 || rejected_count > 0 {
                summary_parts.push(format!(
                    "Breakdown: {comparable_count} comparable, {clarification_count} needs clarification, {rejected_count} not a match."
                ));
            }

            return ComparisonConclusion {
                recommended_offer_index: Some(w.offer_index),
                recommended_supplier_name: Some(w_name),
                recommended_product_name: Some(w.product_name.clone()),
                recommended_unit_price_idr: Some(w_cp),
                savings_per_unit_idr: Some(savings_per_unit),
                savings_pct: Some(pct),
                estimated_monthly_savings_idr: Some(est_monthly),
                comparable_count,
                clarification_count,
                rejected_count,
                status,
                headline,
                summary: summary_parts.join(" "),
                caveats,
            };
        }
    }

    if clarification_count > 0 {
        caveats.push(format!(
            "Resolve {clarification_count} open clarification ticket(s) to unlock normalized price comparison."
        ));
        return ComparisonConclusion {
            recommended_offer_index: None,
            recommended_supplier_name: None,
            recommended_product_name: None,
            recommended_unit_price_idr: None,
            savings_per_unit_idr: None,
            savings_pct: None,
            estimated_monthly_savings_idr: None,
            comparable_count: 0,
            clarification_count,
            rejected_count,
            status: "PENDING_CLARIFICATION".to_string(),
            headline: "No comparable winner yet — clarification required".to_string(),
            summary: format!(
                "0 of {} quote(s) can be ranked yet: {clarification_count} require human clarification and {rejected_count} were rejected as non-comparable. Zero silent guessing applied.",
                results.len()
            ),
            caveats,
        };
    }

    ComparisonConclusion {
        recommended_offer_index: None,
        recommended_supplier_name: None,
        recommended_product_name: None,
        recommended_unit_price_idr: None,
        savings_per_unit_idr: None,
        savings_pct: None,
        estimated_monthly_savings_idr: None,
        comparable_count: 0,
        clarification_count: 0,
        rejected_count,
        status: "NO_COMPARABLE_MATCH".to_string(),
        headline: "No comparable supplier quotes found".to_string(),
        summary: format!(
            "None of the {} submitted quote(s) matched '{}' like-for-like. Keep your current supplier or request new quotes.",
            results.len(),
            client_item.name
        ),
        caveats,
    }
}
