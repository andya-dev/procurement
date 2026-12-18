from __future__ import annotations

from app.domain.models import (
    ClientItemInput,
    ConversionResult,
    FlagType,
    MatchVerdict,
    SemanticVerdict,
    SupplierOfferInput,
    UnitAST,
)


def synthesize_policy_decision(
    client_item: ClientItemInput,
    offer: SupplierOfferInput,
    client_ast: UnitAST,
    supplier_ast: UnitAST,
    conversion: ConversionResult,
    semantic: SemanticVerdict,
) -> tuple[MatchVerdict, str, float | None, float | None, float | None, list[FlagType], str | None, list[str]]:
    """
    Stage 4 — Formal Truth Table (Zero-Silent-Guess Policy Synthesizer).
    Deterministic code ALWAYS has final veto over any LLM output!
    Returns:
      (final_match, final_reason, converted_price, diff_idr, diff_pct, flags, clarification_question, policy_overrides)
    """
    flags: set[FlagType] = set()
    overrides: list[str] = []

    if semantic.different_brand:
        flags.add("different_brand")
    if semantic.different_size_spec or conversion.status == "CONVERTIBLE_DIFF_SIZE":
        flags.add("different_size")
    if conversion.status in ("UNIT_MISMATCH", "CONTAINER_UNKNOWN"):
        flags.add("unit_mismatch")
    if conversion.price_anomaly:
        flags.add("price_looks_like_error")

    # ------------------------------------------------------------------
    # Rule 1: Semantic verdict is definitively 'no' -> never output converted price or question
    # ------------------------------------------------------------------
    if semantic.match == "no":
        return (
            "no",
            semantic.reason,
            None,
            None,
            None,
            sorted(flags),  # type: ignore[return-value]
            None,
            overrides,
        )

    # ------------------------------------------------------------------
    # Rule 2: HARD OVERRIDE — Unconvertible unit or unknown container -> MUST be 'unsure' + null price!
    # ------------------------------------------------------------------
    if conversion.status in ("UNIT_MISMATCH", "CONTAINER_UNKNOWN"):
        if semantic.match == "yes":
            overrides.append("hard_override_yes_to_unsure_due_to_unconvertible_unit")
        reason = conversion.unit_mismatch_reason or (
            f"Cannot compare prices safely: '{offer.pack_description}' cannot be converted to '{client_item.unit}' without guessing."
        )
        if conversion.status == "CONTAINER_UNKNOWN":
            cw = supplier_ast.container_word or offer.pack_description or "pack"
            question = (
                f"What is the exact content (in {client_ast.base_unit or client_item.unit}) "
                f"for 1 {cw} of '{offer.product_name}'?"
            )
        elif client_ast.dimension == "COUNT" and supplier_ast.dimension == "MASS":
            question = (
                f"What weight (in kg) does the client's {client_item.unit} of '{client_item.name}' come to?"
            )
        else:
            question = (
                f"What is the equivalent weight or volume in '{client_item.unit}' "
                f"for '{offer.product_name}' ({offer.pack_description})?"
            )
        return (
            "unsure",
            reason,
            None,
            None,
            None,
            sorted(flags),  # type: ignore[return-value]
            question,
            overrides,
        )

    # ------------------------------------------------------------------
    # Rule 3: Price anomaly / typo / client pack-basis ambiguity
    # ------------------------------------------------------------------
    if conversion.price_anomaly:
        c_price_int = int(client_item.current_price or 0)
        s_price_int = int(offer.price)
        reason = conversion.anomaly_hint or "Converted price shows extreme deviation and looks like a pricing error."

        # 3A: Clear 10x supplier missing-zero typo on exact same product & unit (e.g. Rp 6,500 vs Rp 65,000 per kg)
        # Keep product identity verdict ('yes'), flag price_looks_like_error, and emit 1 confirmation question!
        if conversion.anomaly_kind == "supplier_10x_missing_zero" and semantic.match == "yes":
            ten_x = s_price_int * 10
            question = (
                f"Supplier to confirm: is '{offer.product_name}' Rp {s_price_int:,} or Rp {ten_x:,} per {client_item.unit}?"
            )
            return (
                "yes",
                reason,
                conversion.converted_price_idr,
                conversion.diff_idr,
                conversion.diff_pct,
                sorted(flags),  # type: ignore[return-value]
                question,
                overrides,
            )

        if semantic.match == "yes":
            overrides.append("hard_override_yes_to_unsure_due_to_price_anomaly")

        if conversion.anomaly_kind == "client_pack_basis_mismatch":
            question = (
                f"How many units/pieces of '{client_item.name}' does the client's Rp {c_price_int:,} baseline cover?"
            )
        elif conversion.anomaly_kind == "bulk_vs_retail_pack_check":
            question = (
                f"Is the client's current price (Rp {c_price_int:,}) for the {offer.pack_description} bulk pack, or for smaller bottles/packs?"
            )
        else:
            question = (
                f"The quoted price for '{offer.product_name}' (Rp {s_price_int:,} for {offer.pack_description or client_item.unit}) "
                f"looks anomalous compared to your current price (Rp {c_price_int:,}) — "
                f"is this a typo or for a different pack size?"
            )
        return (
            "unsure",
            reason,
            conversion.converted_price_idr,
            conversion.diff_idr,
            conversion.diff_pct,
            sorted(flags),  # type: ignore[return-value]
            question,
            overrides,
        )

    # ------------------------------------------------------------------
    # Rule 4: Semantic verdict is 'unsure' (e.g. different brand / processing ambiguity)
    # ------------------------------------------------------------------
    if semantic.match == "unsure":
        question = semantic.clarification_question
        if not question:
            overrides.append("synthesized_missing_clarification_question")
            if "different_brand" in flags:
                question = f"Is substituting the brand with '{offer.product_name}' acceptable for '{client_item.name}'?"
            else:
                question = f"Does '{offer.product_name}' ({offer.pack_description}) match the required specification for '{client_item.name}'?"
        return (
            "unsure",
            semantic.reason,
            conversion.converted_price_idr,
            conversion.diff_idr,
            conversion.diff_pct,
            sorted(flags),  # type: ignore[return-value]
            question,
            overrides,
        )

    # ------------------------------------------------------------------
    # Rule 5: Clean 'yes' match with exact Decimal conversion!
    # ------------------------------------------------------------------
    return (
        "yes",
        semantic.reason,
        conversion.converted_price_idr,
        conversion.diff_idr,
        conversion.diff_pct,
        sorted(flags),  # type: ignore[return-value]
        None,
        overrides,
    )
