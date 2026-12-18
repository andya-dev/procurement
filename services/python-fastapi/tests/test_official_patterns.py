from __future__ import annotations

from app.domain.models import ClientItemInput, SemanticVerdict, SupplierOfferInput
from app.rules.fast_path import evaluate_fast_path
from app.rules.policy import synthesize_policy_decision
from app.rules.price_math import compute_price_conversion
from app.rules.unit_parser import parse_client_unit, parse_supplier_unit


def test_per_unit_and_container_isi_without_trailing_unit() -> None:
    # Case 1 pattern: "per liter" vs "bottle 55 ml"
    c1 = ClientItemInput(name="Vanilla essence Red Bell 55ml", unit="bottle 55 ml", current_price=8910)
    o1 = SupplierOfferInput(product_name="Vanili cair Red Bell", pack_description="per liter", price=127273)
    res1 = compute_price_conversion(c1, o1, parse_client_unit(c1.name, c1.unit), parse_supplier_unit(o1.product_name, o1.pack_description))
    assert round(res1.converted_price_idr or 0) == 7000

    # Case 11 pattern: "pak isi 100" vs "pcs"
    c11 = ClientItemInput(name="Wooden fork", unit="pcs", current_price=340)
    o11 = SupplierOfferInput(product_name="Garpu kayu", pack_description="pak isi 100", price=34000)
    res11 = compute_price_conversion(c11, o11, parse_client_unit(c11.name, c11.unit), parse_supplier_unit(o11.product_name, o11.pack_description))
    assert round(res11.converted_price_idr or 0) == 340

    # Case 26 pattern: "per ons" (100g Indonesian ons) vs "kg"
    c26 = ClientItemInput(name="Shallots", unit="kg", current_price=38000)
    o26 = SupplierOfferInput(product_name="Bawang merah", pack_description="per ons", price=4200)
    res26 = compute_price_conversion(c26, o26, parse_client_unit(c26.name, c26.unit), parse_supplier_unit(o26.product_name, o26.pack_description))
    assert round(res26.converted_price_idr or 0) == 42000


def test_missing_client_price_and_tableware_capacity_guard() -> None:
    # Case 18 pattern: missing client baseline price + box 50 x 3 gr
    c18 = ClientItemInput(name="Creamer Max (box 50 x 3 gr)", unit="box", current_price=None)
    o18 = SupplierOfferInput(product_name="Max Creamer sachet 3 gr", pack_description="box isi 50", price=36850)
    res18 = compute_price_conversion(c18, o18, parse_client_unit(c18.name, c18.unit), parse_supplier_unit(o18.product_name, o18.pack_description))
    assert round(res18.converted_price_idr or 0) == 36850
    assert res18.diff_idr is None
    assert res18.diff_pct is None

    # Case 28 pattern: Drinking glass 350 ml (dozen vs per pcs) must stay COUNT, not VOLUME
    c28 = ClientItemInput(name="Drinking glass 350 ml", unit="dozen", current_price=180000)
    o28 = SupplierOfferInput(product_name="Gelas kaca 350 ml", pack_description="per pcs", price=14000)
    res28 = compute_price_conversion(c28, o28, parse_client_unit(c28.name, c28.unit), parse_supplier_unit(o28.product_name, o28.pack_description))
    assert round(res28.converted_price_idr or 0) == 168000


def test_single_serve_beverage_portion_and_water_gallon_guards() -> None:
    # Case 9 & 10 pattern: single-serve beverage portion size/format mismatch -> 0-token "no"
    c9 = ClientItemInput(name="Beer Bintang Pilsener bottle 330 ml", unit="bottle 330 ml", current_price=19792)
    o9 = SupplierOfferInput(product_name="Bintang Pilsener botol 620 ml", pack_description="krat isi 12 botol", price=515000)
    v9 = evaluate_fast_path(c9, o9, parse_client_unit(c9.name, c9.unit), parse_supplier_unit(o9.product_name, o9.pack_description))
    assert v9 is not None and v9.match == "no"

    c10 = ClientItemInput(name="Pocari Sweat can 330 ml", unit="can", current_price=5833)
    o10 = SupplierOfferInput(product_name="Pocari Sweat PET 500 ml", pack_description="dus isi 24", price=168000)
    v10 = evaluate_fast_path(c10, o10, parse_client_unit(c10.name, c10.unit), parse_supplier_unit(o10.product_name, o10.pack_description))
    assert v10 is not None and v10.match == "no"

    # Case 23 pattern: returnable 19 L mineral water gallon brand confirmation -> "unsure"
    c23 = ClientItemInput(name="Mineral water gallon 19 L", unit="gallon 19 L", current_price=22000)
    o23 = SupplierOfferInput(product_name="Aqua galon 19 L", pack_description="1 galon", price=24000)
    v23 = evaluate_fast_path(c23, o23, parse_client_unit(c23.name, c23.unit), parse_supplier_unit(o23.product_name, o23.pack_description))
    assert v23 is not None and v23.match == "unsure" and v23.different_brand is True


def test_price_anomaly_taxonomy_and_zero_silent_guess_eggs() -> None:
    # Case 27 pattern: exact 10x missing-zero typo -> same_product="yes" + flag + confirmation question
    c27 = ClientItemInput(name="Bird's eye chilli", unit="kg", current_price=65000)
    o27 = SupplierOfferInput(product_name="Cabai rawit", pack_description="per kg", price=6500)
    ca, sa = parse_client_unit(c27.name, c27.unit), parse_supplier_unit(o27.product_name, o27.pack_description)
    conv27 = compute_price_conversion(c27, o27, ca, sa)
    m27, _, cp27, _, _, flags27, q27, _ = synthesize_policy_decision(
        c27, o27, ca, sa, conv27, SemanticVerdict(match="yes", reason="Same chili")
    )
    assert m27 == "yes" and round(cp27 or 0) == 6500
    assert "price_looks_like_error" in flags27 and q27 is not None and q27.endswith("?")

    # Case 19 pattern: -99% client pack-basis mismatch -> unsure + question about client baseline coverage
    c19 = ClientItemInput(name="Coffee capsule Excelso", unit="pcs", current_price=693750)
    o19 = SupplierOfferInput(product_name="Kapsul kopi Excelso", pack_description="per kapsul", price=6500)
    ca19, sa19 = parse_client_unit(c19.name, c19.unit), parse_supplier_unit(o19.product_name, o19.pack_description)
    conv19 = compute_price_conversion(c19, o19, ca19, sa19)
    m19, _, cp19, _, _, flags19, q19, _ = synthesize_policy_decision(
        c19, o19, ca19, sa19, conv19, SemanticVerdict(match="yes", reason="Same capsule")
    )
    assert m19 == "unsure" and round(cp19 or 0) == 6500
    assert "price_looks_like_error" in flags19 and q19 is not None

    # Case 21 pattern: tray 30 vs per kg -> unconvertible (null price, unsure, weight question)
    c21 = ClientItemInput(name="Chicken eggs", unit="tray 30", current_price=58000)
    o21 = SupplierOfferInput(product_name="Telur ayam negeri", pack_description="per kg", price=28000)
    ca21, sa21 = parse_client_unit(c21.name, c21.unit), parse_supplier_unit(o21.product_name, o21.pack_description)
    conv21 = compute_price_conversion(c21, o21, ca21, sa21)
    m21, _, cp21, _, _, flags21, q21, _ = synthesize_policy_decision(
        c21, o21, ca21, sa21, conv21, SemanticVerdict(match="yes", reason="Same eggs")
    )
    assert m21 == "unsure" and cp21 is None and "unit_mismatch" in flags21 and "weight" in (q21 or "").lower()
