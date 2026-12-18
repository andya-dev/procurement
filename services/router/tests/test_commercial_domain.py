"""Unit tests for pure commercial landed-cost domain logic (PPN 11%, delivery, MOQ, TTL)."""

from domain.commercial import compute_landed_offer, rank_landed_offers


def test_ppn_exclude_vs_include_changes_winner():
    # Supplier A: Rp 240,000 / 12L = Rp 20,000/L Incl. PPN + free delivery
    a = compute_landed_offer(
        offer_index=0,
        base_unit_price=20000,
        raw_pack_price=240000,
        buyer_quantity=24,
        buyer_baseline_price=22000,
        tax_mode="include",
        shipping_fee_idr=0,
        moq_packs=2,
    )
    # Supplier B: Rp 225,000 / 12L = Rp 18,750/L Excl. PPN (+11% = +2063) + Rp 150,000 delivery (/24 = +6250)
    b = compute_landed_offer(
        offer_index=1,
        base_unit_price=18750,
        raw_pack_price=225000,
        buyer_quantity=24,
        buyer_baseline_price=22000,
        tax_mode="exclude",
        shipping_fee_idr=150000,
        moq_packs=50,
    )
    assert a.landed_unit_price == 20000
    assert a.tax_added_per_unit == 0
    assert a.shipping_per_unit == 0
    assert a.moq_exceeded is False

    assert b.tax_added_per_unit == 2063
    assert b.shipping_per_unit == 6250
    assert b.landed_unit_price == 27063
    assert b.packs_needed == 2
    assert b.moq_exceeded is True

    ranked = rank_landed_offers([b, a])
    assert ranked[0].offer_index == 0
    assert ranked[0].effective_rank == 1
    assert ranked[1].offer_index == 1
    assert ranked[1].effective_rank == 2


def test_expired_and_uncomparable_offers_excluded_from_ranking():
    expired = compute_landed_offer(
        offer_index=0,
        base_unit_price=15000,
        raw_pack_price=180000,
        buyer_quantity=24,
        buyer_baseline_price=22000,
        is_expired=True,
    )
    valid = compute_landed_offer(
        offer_index=1,
        base_unit_price=20000,
        raw_pack_price=240000,
        buyer_quantity=24,
        buyer_baseline_price=22000,
        is_expired=False,
    )
    uncomparable = compute_landed_offer(
        offer_index=2,
        base_unit_price=None,
        raw_pack_price=235000,
        buyer_quantity=24,
        buyer_baseline_price=22000,
    )
    ranked = rank_landed_offers([expired, uncomparable, valid])
    assert ranked[0].offer_index == 1
    assert ranked[0].effective_rank == 1
    assert ranked[1].offer_index == 0
    assert ranked[1].effective_rank is None
    assert ranked[2].offer_index == 2
    assert ranked[2].effective_rank is None
    assert uncomparable.landed_unit_price is None
