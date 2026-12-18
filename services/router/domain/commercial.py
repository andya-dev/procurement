"""
Pure Commercial Landed-Cost Domain Logic (Zero I/O, Exact Decimal Math).

Normalizes comparable supplier quotes to Effective Landed Net Unit Price:
  landed_unit_price = base_unit_price + ppn_11_adjustment + (shipping_fee / buyer_qty)
and computes MOQ pack compliance and effective ranking (excluding expired quotes).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

PPN_RATE = Decimal("0.11")
TaxMode = Literal["include", "exclude"]


def _round_idr(val: Decimal) -> int:
    return int(val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class LandedEvaluation:
    offer_index: int
    base_unit_price: int | None
    tax_mode: TaxMode
    tax_added_per_unit: int
    shipping_per_unit: int
    landed_unit_price: int | None
    diff_idr: int | None
    diff_pct: float | None
    packs_needed: int | None
    moq_packs: int
    moq_exceeded: bool
    is_expired: bool
    effective_rank: int | None = None


def compute_landed_offer(
    *,
    offer_index: int,
    base_unit_price: float | None,
    raw_pack_price: float,
    buyer_quantity: int,
    buyer_baseline_price: float,
    tax_mode: TaxMode = "include",
    shipping_fee_idr: float = 0.0,
    moq_packs: int = 1,
    is_expired: bool = False,
) -> LandedEvaluation:
    """Compute exact Decimal landed unit price, tax delta, shipping share, and MOQ check."""
    qty = max(1, int(buyer_quantity))
    moq = max(1, int(moq_packs))
    mode: TaxMode = "exclude" if tax_mode == "exclude" else "include"

    if base_unit_price is None or base_unit_price <= 0:
        return LandedEvaluation(
            offer_index=offer_index,
            base_unit_price=None,
            tax_mode=mode,
            tax_added_per_unit=0,
            shipping_per_unit=0,
            landed_unit_price=None,
            diff_idr=None,
            diff_pct=None,
            packs_needed=None,
            moq_packs=moq,
            moq_exceeded=False,
            is_expired=is_expired,
        )

    base_dec = Decimal(str(base_unit_price)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    tax_dec = _round_idr(base_dec * PPN_RATE) if mode == "exclude" else 0
    ship_dec = _round_idr(Decimal(str(max(0.0, shipping_fee_idr))) / Decimal(qty))
    landed = int(base_dec) + tax_dec + ship_dec

    baseline_int = _round_idr(Decimal(str(max(0.0, buyer_baseline_price))))
    diff_idr = landed - baseline_int
    diff_pct = round((diff_idr / baseline_int) * 100.0, 2) if baseline_int > 0 else 0.0

    units_per_pack = (raw_pack_price / float(base_dec)) if raw_pack_price > 0 else 1.0
    units_per_pack = max(0.01, units_per_pack)
    packs_needed = max(1, math.ceil(qty / units_per_pack))
    moq_exceeded = moq > packs_needed

    return LandedEvaluation(
        offer_index=offer_index,
        base_unit_price=int(base_dec),
        tax_mode=mode,
        tax_added_per_unit=tax_dec,
        shipping_per_unit=ship_dec,
        landed_unit_price=landed,
        diff_idr=diff_idr,
        diff_pct=diff_pct,
        packs_needed=packs_needed,
        moq_packs=moq,
        moq_exceeded=moq_exceeded,
        is_expired=is_expired,
    )


def rank_landed_offers(items: list[LandedEvaluation]) -> list[LandedEvaluation]:
    """Rank comparable, non-expired offers strictly by Effective Landed Net Unit Price."""
    eligible = [
        x for x in items if x.landed_unit_price is not None and not x.is_expired
    ]
    eligible.sort(key=lambda x: (x.landed_unit_price or 0, x.offer_index))
    rank_by_idx = {item.offer_index: rank for rank, item in enumerate(eligible, start=1)}

    ranked: list[LandedEvaluation] = []
    for item in items:
        r = rank_by_idx.get(item.offer_index)
        ranked.append(
            LandedEvaluation(
                offer_index=item.offer_index,
                base_unit_price=item.base_unit_price,
                tax_mode=item.tax_mode,
                tax_added_per_unit=item.tax_added_per_unit,
                shipping_per_unit=item.shipping_per_unit,
                landed_unit_price=item.landed_unit_price,
                diff_idr=item.diff_idr,
                diff_pct=item.diff_pct,
                packs_needed=item.packs_needed,
                moq_packs=item.moq_packs,
                moq_exceeded=item.moq_exceeded,
                is_expired=item.is_expired,
                effective_rank=r,
            )
        )
    ranked.sort(
        key=lambda x: (
            x.effective_rank if x.effective_rank is not None else (800 if x.is_expired else 999),
            x.offer_index,
        )
    )
    return ranked
