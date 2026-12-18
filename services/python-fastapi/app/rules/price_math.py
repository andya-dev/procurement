from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from app.domain.models import ClientItemInput, ConversionResult, SupplierOfferInput, UnitAST

_PACK_MULTIPLIERS = (6, 12, 24, 36, 48)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def compute_price_conversion(
    client_item: ClientItemInput,
    offer: SupplierOfferInput,
    client_ast: UnitAST,
    supplier_ast: UnitAST,
) -> ConversionResult:
    """
    100% deterministic Decimal conversion & anomaly detection.
    NEVER guesses across incompatible dimensions or unknown containers.
    """
    # 1. Dimensional & Unknown Container Guard (Zero Silent Guessing!)
    if client_ast.dimension == "CONTAINER_UNKNOWN" or supplier_ast.dimension == "CONTAINER_UNKNOWN":
        unknown_side = supplier_ast if supplier_ast.dimension == "CONTAINER_UNKNOWN" else client_ast
        cw = unknown_side.container_word or unknown_side.raw
        return ConversionResult(
            status="CONTAINER_UNKNOWN",
            converted_price_idr=None,
            diff_idr=None,
            diff_pct=None,
            unit_mismatch_reason=(
                f"Cannot convert '{supplier_ast.raw}' to '{client_ast.raw}': "
                f"container '{cw}' does not specify exact count, weight, or volume."
            ),
        )

    if client_ast.dimension != supplier_ast.dimension:
        # Check dual-dimension rescue: e.g. client asks COUNT ("1 pcs") and supplier has count_qty (e.g. "24 x 330ml")
        # Only rescue if client doesn't specify a conflicting size; otherwise strictly UNIT_MISMATCH!
        return ConversionResult(
            status="UNIT_MISMATCH",
            converted_price_idr=None,
            diff_idr=None,
            diff_pct=None,
            unit_mismatch_reason=(
                f"Incompatible dimensions: client unit '{client_ast.raw}' ({client_ast.dimension}) "
                f"vs supplier pack '{supplier_ast.raw}' ({supplier_ast.dimension}). "
                f"Refusing to guess density or unit count."
            ),
        )

    c_qty = client_ast.base_qty_decimal
    s_qty = supplier_ast.base_qty_decimal
    if c_qty is None or s_qty is None or c_qty <= 0 or s_qty <= 0:
        return ConversionResult(
            status="CONTAINER_UNKNOWN",
            unit_mismatch_reason="Missing positive base quantity for conversion.",
        )

    # 2. Compute client unit baseline price (Decimal; supports missing/null client price!)
    s_price = Decimal(str(offer.price))
    converted = _q2(s_price * c_qty / s_qty)
    same_size = c_qty == s_qty
    status = "EXACT_SAME_SIZE" if same_size else "CONVERTIBLE_DIFF_SIZE"
    formula = (
        f"{s_price} * ({c_qty} {client_ast.base_unit} / {s_qty} {supplier_ast.base_unit}) "
        f"= {converted} IDR per {client_item.unit}"
    )

    if client_item.current_price is None:
        return ConversionResult(
            status=status,  # type: ignore[arg-type]
            converted_price_idr=float(converted),
            diff_idr=None,
            diff_pct=None,
            conversion_formula=formula,
            ratio_to_client=None,
            price_anomaly=False,
            anomaly_kind=None,
            anomaly_hint=None,
            anomaly_checks=[{"rule": "missing_client_price", "triggered": True}],
        )

    c_price_raw = Decimal(str(client_item.current_price))
    if client_item.price_basis == "total_for_quantity" and client_item.quantity > 0:
        c_unit_price = c_price_raw / Decimal(str(client_item.quantity))
    else:
        c_unit_price = c_price_raw

    diff_idr = _q2(converted - c_unit_price)
    diff_pct = (
        _q2((diff_idr / c_unit_price) * Decimal("100"))
        if c_unit_price > 0
        else Decimal("0.00")
    )
    ratio = float(_q2(converted / c_unit_price)) if c_unit_price > 0 else None

    # 3. Price Anomaly & Typo Guard (distinguishes supplier 10x typo vs client pack-basis ambiguity)
    anomaly_checks: list[dict] = []
    anomaly_triggered = False
    anomaly_kind: str | None = None
    anomaly_hint: str | None = None

    # Rule A: Zero or negative price
    zero_or_neg = s_price <= 0
    anomaly_checks.append({"rule": "non_positive_price", "triggered": zero_or_neg})
    if zero_or_neg:
        anomaly_triggered = True
        anomaly_kind = "non_positive_price"
        anomaly_hint = (
            f"Supplier price is Rp {int(s_price):,} (invalid/zero) vs client price Rp {int(c_unit_price):,}."
        )

    # Rule B: Extreme discount <= -95% -> almost always client unit/pack basis mismatch (e.g. box/rim priced as "pcs")
    extreme_client_pack = (not zero_or_neg) and (diff_pct <= Decimal("-95.00"))
    if extreme_client_pack:
        anomaly_triggered = True
        anomaly_kind = "client_pack_basis_mismatch"
        anomaly_checks.append({"rule": "client_pack_basis_95pct", "triggered": True, "diff_pct": float(diff_pct)})
        anomaly_hint = (
            f"Client baseline (Rp {int(c_unit_price):,} per '{client_item.unit}') looks like a multi-unit box/pack price "
            f"rather than a single unit (converted offer is Rp {int(converted):,}, {diff_pct}%)."
        )

    # Rule C: Extreme discount -60% to -95% (check exact 10x missing-zero typo vs pack mismatch)
    extreme_low = (not zero_or_neg) and (not extreme_client_pack) and (diff_pct <= Decimal("-60.00"))
    anomaly_checks.append({"rule": "extreme_discount_60pct", "triggered": extreme_low, "diff_pct": float(diff_pct)})
    if extreme_low:
        anomaly_triggered = True
        ten_x_ratio = (converted * Decimal("10")) / c_unit_price if c_unit_price > 0 else Decimal("0")
        if Decimal("0.85") <= ten_x_ratio <= Decimal("1.15") and same_size:
            anomaly_kind = "supplier_10x_missing_zero"
            anomaly_hint = (
                f"Price is {diff_pct}% lower (Rp {int(converted):,} vs Rp {int(c_unit_price):,}) — "
                f"likely a 10x missing-zero typo."
            )
        elif Decimal("0.75") <= ten_x_ratio <= Decimal("1.25"):
            anomaly_kind = "possible_10x_typo"
            anomaly_hint = (
                f"Price is {diff_pct}% lower (Rp {int(converted):,} vs Rp {int(c_unit_price):,}) — "
                f"likely a 10x missing-zero typo."
            )
        else:
            anomaly_kind = "extreme_low_price"
            anomaly_hint = (
                f"Price is unusually low ({diff_pct}% below client price Rp {int(c_unit_price):,}) — "
                f"possible pricing error or per-piece price on a bulk pack."
            )

    # Rule D: Suspiciously steep bulk-vs-base-unit discount (-42% to -60% when supplier offers bulk jerrycan/sack/carton vs base liter/kg)
    bulk_pack_words = ("jerigen", "jerrycan", "karton", "carton", "karung", "sak", "sack", "drum", "pail")
    is_bulk_offer = any(w in (offer.pack_description or "").lower() for w in bulk_pack_words)
    is_base_client_unit = client_item.unit.strip().lower() in ("l", "liter", "litre", "kg", "kilogram")
    steep_bulk_gap = (
        (not zero_or_neg)
        and (not anomaly_triggered)
        and is_bulk_offer
        and is_base_client_unit
        and (diff_pct <= Decimal("-42.00"))
    )
    if steep_bulk_gap:
        anomaly_triggered = True
        anomaly_kind = "bulk_vs_retail_pack_check"
        anomaly_checks.append({"rule": "steep_bulk_gap_42pct", "triggered": True, "diff_pct": float(diff_pct)})
        anomaly_hint = (
            f"Converted bulk price (Rp {int(converted):,}/{client_item.unit}) is {abs(diff_pct):.0f}% below client price "
            f"(Rp {int(c_unit_price):,}) — check whether client's current price is for bulk {offer.pack_description} or smaller bottles."
        )

    # Rule E: Extreme markup >= +300% (check 12x/24x carton confusion vs 10x extra-zero typo)
    extreme_high = (not zero_or_neg) and (diff_pct >= Decimal("300.00"))
    anomaly_checks.append({"rule": "extreme_markup_300pct", "triggered": extreme_high, "diff_pct": float(diff_pct)})
    if extreme_high:
        anomaly_triggered = True
        r_dec = converted / c_unit_price if c_unit_price > 0 else Decimal("0")
        matched_pack = None
        for m in _PACK_MULTIPLIERS:
            if Decimal(str(m * 0.92)) <= r_dec <= Decimal(str(m * 1.08)):
                matched_pack = m
                break
        if matched_pack is not None:
            anomaly_kind = "pack_vs_unit_confusion"
            anomaly_checks.append({"rule": "pack_vs_unit_confusion", "triggered": True, "multiplier": matched_pack})
            anomaly_hint = (
                f"Price is {r_dec:.1f}x higher (+{diff_pct}%) — supplier likely quoted a "
                f"{matched_pack}-unit carton price for a single '{offer.pack_description or client_item.unit}'."
            )
        elif Decimal("8.0") <= r_dec <= Decimal("12.5"):
            anomaly_kind = "ten_x_extra_zero_typo"
            anomaly_checks.append({"rule": "ten_x_extra_zero_typo", "triggered": True, "ratio": float(_q2(r_dec))})
            anomaly_hint = (
                f"Price is ~10x higher (+{diff_pct}%, Rp {int(converted):,} vs Rp {int(c_unit_price):,}) — "
                f"likely an extra-zero typo."
            )
        else:
            anomaly_kind = "extreme_high_price"
            anomaly_hint = (
                f"Converted price Rp {int(converted):,} is +{diff_pct}% above client price Rp {int(c_unit_price):,} — "
                f"likely a pricing or pack-basis error."
            )

    return ConversionResult(
        status=status,  # type: ignore[arg-type]
        converted_price_idr=float(converted),
        diff_idr=float(diff_idr),
        diff_pct=float(diff_pct),
        conversion_formula=formula,
        ratio_to_client=ratio,
        price_anomaly=anomaly_triggered,
        anomaly_kind=anomaly_kind,
        anomaly_hint=anomaly_hint,
        anomaly_checks=anomaly_checks,
    )
