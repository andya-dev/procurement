from __future__ import annotations

from app.domain.models import (
    ClientItemInput,
    ComparisonConclusion,
    OfferCheckResult,
    SupplierOfferInput,
)


def _fmt_idr(val: float) -> str:
    rounded = int(round(abs(val)))
    formatted = f"{rounded:,}".replace(",", ".")
    return f"{'-' if round(val) < 0 else ''}Rp {formatted}"


def apply_ranking_and_conclusion(
    client_item: ClientItemInput,
    offers: list[SupplierOfferInput],
    results: list[OfferCheckResult],
) -> ComparisonConclusion:
    """
    Stage 5: 0-Token, <0.1ms Deterministic Ranking & Executive Conclusion.
    Ranks comparable offers ascending by normalized converted_price_idr,
    explains why each offer holds its position, and builds a top-level conclusion
    without touching LLM tokens or breaking L1/L2 pair-level caching.
    """
    comparable = [
        r for r in results if r.match == "yes" and r.converted_price_idr is not None
    ]
    comparable.sort(key=lambda r: (r.converted_price_idr or float("inf"), r.offer_index))

    clarification_count = sum(1 for r in results if r.match == "unsure")
    rejected_count = sum(1 for r in results if r.match == "no")
    comparable_count = len(comparable)

    rank_map: dict[int, int] = {r.offer_index: i + 1 for i, r in enumerate(comparable)}
    winner = comparable[0] if comparable else None
    runner_up = comparable[1] if len(comparable) > 1 else None

    def supplier_label(r: OfferCheckResult) -> str:
        if r.supplier_name and r.supplier_name.strip():
            return r.supplier_name.strip()
        if 0 <= r.offer_index < len(offers):
            sn = offers[r.offer_index].supplier_name
            if sn and sn.strip():
                return sn.strip()
        return f"Supplier #{r.offer_index + 1}"

    # Assign per-offer supplier_name, rank, and deterministic rank_reason
    for r in results:
        r.supplier_name = supplier_label(r)
        rk = rank_map.get(r.offer_index)
        r.rank = rk

        if rk is not None and r.converted_price_idr is not None:
            unit_str = client_item.unit or "unit"
            price_str = f"{_fmt_idr(r.converted_price_idr)}/{unit_str}"
            diff = r.diff_idr if r.diff_idr is not None else 0.0
            pct = r.diff_pct if r.diff_pct is not None else 0.0

            if client_item.current_price is None:
                vs_base = "no baseline price provided to compare"
            elif diff < 0:
                vs_base = f"saves {_fmt_idr(abs(diff))} ({pct:.2f}%) vs current {_fmt_idr(client_item.current_price)}"
            elif diff > 0:
                vs_base = f"+{_fmt_idr(diff)} (+{pct:.2f}%) above current {_fmt_idr(client_item.current_price)}"
            else:
                vs_base = f"matches current baseline ({_fmt_idr(client_item.current_price)})"

            if rk == 1:
                parts = [f"Ranked #1 (Lowest Comparable) at {price_str} — {vs_base}."]
                if diff < 0 and client_item.price_basis != "total_line" and client_item.quantity > 1:
                    monthly = abs(diff) * client_item.quantity
                    parts.append(
                        f"Est. savings {_fmt_idr(monthly)} across {client_item.quantity:g} × {unit_str}."
                    )
                if runner_up is not None and runner_up.converted_price_idr is not None:
                    gap = runner_up.converted_price_idr - r.converted_price_idr
                    if gap > 0:
                        parts.append(
                            f"{_fmt_idr(gap)}/{unit_str} cheaper than #2 ({supplier_label(runner_up)})."
                        )
                    else:
                        parts.append(f"Tied on unit price with #2 ({supplier_label(runner_up)}).")
                elif comparable_count == 1:
                    parts.append("Only verified comparable quote in this check.")
                if "price_looks_like_error" in r.flags:
                    parts.append("Caution: flagged as possible price error — verify quote before PO.")
                elif "different_size" in r.flags:
                    parts.append(f"Note: normalized from different pack size ({r.pack_description}).")
                r.rank_reason = " ".join(parts)
            else:
                parts = [f"Ranked #{rk} Comparable at {price_str} — {vs_base}."]
                if winner is not None and winner.converted_price_idr is not None:
                    gap = r.converted_price_idr - winner.converted_price_idr
                    gap_pct = (
                        (gap / winner.converted_price_idr) * 100.0
                        if winner.converted_price_idr > 0
                        else 0.0
                    )
                    if gap > 0:
                        parts.append(
                            f"{_fmt_idr(gap)}/{unit_str} (+{gap_pct:.2f}%) more expensive than #1 ({supplier_label(winner)})."
                        )
                    else:
                        parts.append(f"Same normalized price as #1 ({supplier_label(winner)}).")
                r.rank_reason = " ".join(parts)
        elif r.match == "unsure":
            r.rank_reason = (
                "Unranked (Needs Clarification): excluded from ranking until staff confirms "
                "the open question (zero silent guessing)."
            )
        elif r.match == "no":
            r.rank_reason = (
                "Unranked (Not Comparable): excluded from price ranking because this quote is not "
                "a like-for-like product match."
            )
        else:
            r.rank_reason = (
                "Unranked (Unconvertible Unit): product matches, but pack unit cannot be converted "
                "deterministically without guessing."
            )

    # Build top-level executive conclusion
    caveats: list[str] = []
    if winner is not None and winner.converted_price_idr is not None:
        w_name = supplier_label(winner)
        unit_str = client_item.unit or "unit"
        diff = winner.diff_idr if winner.diff_idr is not None else 0.0
        pct = winner.diff_pct if winner.diff_pct is not None else 0.0
        savings_per_unit = round(-diff, 2)
        est_monthly = (
            round(savings_per_unit * client_item.quantity, 2)
            if client_item.price_basis != "total_line"
            else savings_per_unit
        )

        if "price_looks_like_error" in winner.flags:
            caveats.append(
                f"{w_name}'s quote triggered a price anomaly check — double-check unit/pack before issuing PO."
            )
        if "different_size" in winner.flags:
            caveats.append(
                f"Pack size differs ({winner.pack_description} vs {unit_str}) — confirm storage capacity and MOQ."
            )
        if clarification_count > 0:
            caveats.append(
                f"{clarification_count} other quote(s) still need clarification before final supplier award."
            )

        if client_item.current_price is None:
            status = "NO_SAVINGS_BASELINE_BEST"
            headline = f"{w_name} is #1 Lowest Comparable at {_fmt_idr(winner.converted_price_idr)}/{unit_str} (no baseline price)"
            summary_parts = [
                f"{w_name} ({winner.product_name}) ranks #1 among {comparable_count} comparable quote(s) at "
                f"{_fmt_idr(winner.converted_price_idr)}/{unit_str}. No client baseline price was supplied to compute savings."
            ]
        elif diff < 0:
            status = "SAVINGS_FOUND"
            headline = f"{w_name} is #1 Lowest Comparable — saves {_fmt_idr(abs(diff))} ({pct:.2f}%) per {unit_str}"
            summary_parts = [
                f"{w_name} ({winner.product_name}) ranks #1 at {_fmt_idr(winner.converted_price_idr)}/{unit_str}, "
                f"saving {_fmt_idr(abs(diff))} ({pct:.2f}%) vs your current {_fmt_idr(client_item.current_price)}/{unit_str}"
                + (
                    f" (est. {_fmt_idr(est_monthly)} across {client_item.quantity:g} × {unit_str})."
                    if client_item.price_basis != "total_line" and client_item.quantity > 1
                    else "."
                )
            ]
        elif diff == 0:
            status = "NO_SAVINGS_BASELINE_BEST"
            headline = f"{w_name} matches your current baseline ({_fmt_idr(winner.converted_price_idr)}/{unit_str})"
            summary_parts = [
                f"{w_name} ({winner.product_name}) ranks #1 among {comparable_count} comparable quote(s), "
                f"matching your current {_fmt_idr(client_item.current_price)}/{unit_str} with no unit savings."
            ]
        else:
            status = "NO_SAVINGS_BASELINE_BEST"
            headline = f"Current baseline is still cheaper — lowest comparable is +{_fmt_idr(diff)} (+{pct:.2f}%)"
            summary_parts = [
                f"{w_name} ({winner.product_name}) is the lowest comparable quote at "
                f"{_fmt_idr(winner.converted_price_idr)}/{unit_str}, which is +{_fmt_idr(diff)} (+{pct:.2f}%) "
                f"above your current {_fmt_idr(client_item.current_price)}/{unit_str}. Keep current supplier or negotiate."
            ]

        if runner_up is not None and runner_up.converted_price_idr is not None:
            gap = runner_up.converted_price_idr - winner.converted_price_idr
            if gap > 0:
                summary_parts.append(
                    f"Beats #2 ({supplier_label(runner_up)}) by {_fmt_idr(gap)}/{unit_str}."
                )
        if clarification_count > 0 or rejected_count > 0:
            summary_parts.append(
                f"Breakdown: {comparable_count} comparable, {clarification_count} needs clarification, {rejected_count} not a match."
            )

        return ComparisonConclusion(
            recommended_offer_index=winner.offer_index,
            recommended_supplier_name=w_name,
            recommended_product_name=winner.product_name,
            recommended_unit_price_idr=winner.converted_price_idr,
            savings_per_unit_idr=savings_per_unit,
            savings_pct=pct,
            estimated_monthly_savings_idr=est_monthly,
            comparable_count=comparable_count,
            clarification_count=clarification_count,
            rejected_count=rejected_count,
            status=status,
            headline=headline,
            summary=" ".join(summary_parts),
            caveats=caveats,
        )

    if clarification_count > 0:
        caveats.append(
            f"Resolve {clarification_count} open clarification ticket(s) to unlock normalized price comparison."
        )
        return ComparisonConclusion(
            recommended_offer_index=None,
            recommended_supplier_name=None,
            recommended_product_name=None,
            recommended_unit_price_idr=None,
            savings_per_unit_idr=None,
            savings_pct=None,
            estimated_monthly_savings_idr=None,
            comparable_count=0,
            clarification_count=clarification_count,
            rejected_count=rejected_count,
            status="PENDING_CLARIFICATION",
            headline="No comparable winner yet — clarification required",
            summary=(
                f"0 of {len(results)} quote(s) can be ranked yet: {clarification_count} require human "
                f"clarification and {rejected_count} were rejected as non-comparable. Zero silent guessing applied."
            ),
            caveats=caveats,
        )

    return ComparisonConclusion(
        recommended_offer_index=None,
        recommended_supplier_name=None,
        recommended_product_name=None,
        recommended_unit_price_idr=None,
        savings_per_unit_idr=None,
        savings_pct=None,
        estimated_monthly_savings_idr=None,
        comparable_count=0,
        clarification_count=0,
        rejected_count=rejected_count,
        status="NO_COMPARABLE_MATCH",
        headline="No comparable supplier quotes found",
        summary=(
            f"None of the {len(results)} submitted quote(s) matched '{client_item.name}' like-for-like. "
            "Keep your current supplier or request new quotes."
        ),
        caveats=[],
    )
