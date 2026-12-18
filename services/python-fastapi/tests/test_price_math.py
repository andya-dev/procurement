from app.domain.models import ClientItemInput, SupplierOfferInput
from app.rules.price_math import compute_price_conversion
from app.rules.unit_parser import parse_client_unit, parse_supplier_unit


def test_pdf_exact_olive_oil_55ml_conversion():
    c = ClientItemInput(name="Olive oil extra virgin", unit="1 L", quantity=5, current_price=185000)
    o = SupplierOfferInput(product_name="Bertolli Extra Virgin Olive Oil", pack_description="botol 55ml", price=16500)
    res = compute_price_conversion(c, o, parse_client_unit(c.name, c.unit), parse_supplier_unit(o.product_name, o.pack_description))
    assert res.status == "CONVERTIBLE_DIFF_SIZE"
    assert res.converted_price_idr == 300000.0
    assert res.diff_idr == 115000.0
    assert res.diff_pct == 62.16
    assert res.price_anomaly is False


def test_cross_dimension_and_unknown_container_refuse_math():
    c = ClientItemInput(name="Minyak Goreng Tropical", unit="1 L", quantity=20, current_price=18500)
    o = SupplierOfferInput(product_name="Minyak Goreng Tropical", pack_description="jerigen 18 kg", price=315000)
    res = compute_price_conversion(c, o, parse_client_unit(c.name, c.unit), parse_supplier_unit(o.product_name, o.pack_description))
    assert res.status == "UNIT_MISMATCH"
    assert res.converted_price_idr is None
    assert res.diff_idr is None

    o2 = SupplierOfferInput(product_name="Minyak Goreng Tropical", pack_description="1 dus", price=210000)
    res2 = compute_price_conversion(c, o2, parse_client_unit(c.name, c.unit), parse_supplier_unit(o2.product_name, o2.pack_description))
    assert res2.status == "CONTAINER_UNKNOWN"
    assert res2.converted_price_idr is None


def test_price_anomaly_guards_and_b2b_discount_anti_fp():
    # 1. Missing zero (-90%)
    c1 = ClientItemInput(name="Keju Mozzarella Anchor", unit="1 kg", quantity=10, current_price=185000)
    o1 = SupplierOfferInput(product_name="Anchor Mozzarella", pack_description="1 kg", price=18500)
    r1 = compute_price_conversion(c1, o1, parse_client_unit(c1.name, c1.unit), parse_supplier_unit(o1.product_name, o1.pack_description))
    assert r1.price_anomaly is True
    assert "10x missing-zero" in (r1.anomaly_hint or "")

    # 2. 12x carton confusion (+1100%)
    c2 = ClientItemInput(name="Oatside Barista Blend", unit="1 L", quantity=36, current_price=38000)
    o2 = SupplierOfferInput(product_name="Oatside Barista Blend", pack_description="1 L", price=456000)
    r2 = compute_price_conversion(c2, o2, parse_client_unit(c2.name, c2.unit), parse_supplier_unit(o2.product_name, o2.pack_description))
    assert r2.price_anomaly is True
    assert "12-unit carton" in (r2.anomaly_hint or "")

    # 3. Valid -12% B2B discount must NOT trigger error
    o3 = SupplierOfferInput(product_name="Oatside Barista Blend", pack_description="1L tetrapak", price=33440)
    r3 = compute_price_conversion(c2, o3, parse_client_unit(c2.name, c2.unit), parse_supplier_unit(o3.product_name, o3.pack_description))
    assert r3.price_anomaly is False
    assert r3.diff_pct == -12.0
