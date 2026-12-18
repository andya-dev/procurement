from decimal import Decimal
from app.rules.unit_parser import parse_client_unit, parse_supplier_unit


def test_single_units_and_indonesian_decimal_comma():
    u1 = parse_supplier_unit("Bertolli EVOO", "botol 55ml")
    assert u1.dimension == "VOLUME" and u1.base_qty_decimal == Decimal("55")

    u2 = parse_supplier_unit("Aqua Air Mineral", "botol 1,5 L")
    assert u2.dimension == "VOLUME" and u2.base_qty_decimal == Decimal("1500")

    u3 = parse_supplier_unit("Anchor Unsalted Butter", "blok 250gr")
    assert u3.dimension == "MASS" and u3.base_qty_decimal == Decimal("250")

    u4 = parse_supplier_unit("Bawang Putih", "5 ons")
    assert u4.dimension == "MASS" and u4.base_qty_decimal == Decimal("500")


def test_compound_and_nested_packs():
    u1 = parse_supplier_unit("Greenfields UHT Full Cream", "12x1L karton")
    assert u1.dimension == "VOLUME" and u1.base_qty_decimal == Decimal("12000")
    assert u1.count_qty == "12"

    u2 = parse_supplier_unit("Coca Cola Original", "dus isi 24 kaleng @ 330ml")
    assert u2.dimension == "VOLUME" and u2.base_qty_decimal == Decimal("7920")
    assert u2.count_qty == "24" and u2.per_unit_qty == "330"

    u3 = parse_supplier_unit("Carnation SKM", "48x370gr karton")
    assert u3.dimension == "MASS" and u3.base_qty_decimal == Decimal("17760")


def test_anti_double_count_lusin_and_rim():
    u1 = parse_supplier_unit("Sendok Makan Stainless 18/10", "2 lusin (24 pcs)")
    assert u1.dimension == "COUNT" and u1.base_qty_decimal == Decimal("24")

    u2 = parse_client_unit("Kertas HVS A4 80gsm", "1 rim")
    assert u2.dimension == "COUNT" and u2.base_qty_decimal == Decimal("500")
    assert u2.non_convertible_specs.get("gsm") == "80gsm"


def test_zero_silent_guess_ambiguous_containers_and_galon():
    for prod, pack in [
        ("Greenfields UHT Full Cream", "1 dus"),
        ("Telur Ayam Negeri", "1 tray"),
        ("Paseo Facial Tissue", "1 pak"),
        ("Daun Kemangi Segar", "1 ikat"),
        ("Lee Kum Kee Panda", "1 karton"),
        ("Sunlight Professional Lime", "1 galon"),
    ]:
        u = parse_supplier_unit(prod, pack)
        assert u.dimension == "CONTAINER_UNKNOWN", f"Expected CONTAINER_UNKNOWN for {prod} / {pack}, got {u}"
        assert u.base_qty is None

    # Water galon IS standardized 19L in Indonesia
    water = parse_supplier_unit("Aqua Air Mineral", "1 galon")
    assert water.dimension == "VOLUME" and water.base_qty_decimal == Decimal("19000")


def test_non_convertible_physical_specs():
    c = parse_client_unit("Paper Cup Hot 12oz Double Wall", "1 pcs")
    s = parse_supplier_unit("Paper Cup Hot 8oz Double Wall", "pack 50 pcs")
    assert c.non_convertible_specs["cup_oz"] == "12oz"
    assert s.non_convertible_specs["cup_oz"] == "8oz"
    assert s.dimension == "COUNT" and s.base_qty_decimal == Decimal("50")
