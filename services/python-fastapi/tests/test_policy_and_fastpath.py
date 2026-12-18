from app.domain.models import ClientItemInput, SemanticVerdict, SupplierOfferInput
from app.rules.fast_path import evaluate_fast_path
from app.rules.policy import synthesize_policy_decision
from app.rules.price_math import compute_price_conversion
from app.rules.unit_parser import parse_client_unit, parse_supplier_unit


def test_hard_contradictions_zero_token_no():
    pairs = [
        ("Kecap Manis Bango", "600 ml", "Kecap Asin Bango", "600 ml botol"),
        ("Susu UHT Full Cream", "1 L", "Frisian Flag SKM Putih", "kaleng 370gr"),
        ("Dada Ayam Fillet Boneless", "1 kg", "Ayam Broiler Karkas Utuh", "1 kg"),
        ("Biji Kopi Kintamani Arabica", "1 kg", "Kopi Bali Robusta Dark Roast", "1 kg bag"),
        ("Paper Cup Hot 12oz Double Wall", "1 pcs", "Paper Cup Hot 8oz Double Wall", "pack 50 pcs"),
        ("Handuk Mandi Hotel Putih 600gsm", "1 pcs", "Handuk Mandi Katun 300gsm", "1 pcs"),
        ("Extra Virgin Olive Oil", "1 L", "Borges Olive Pomace Oil", "1 L botol"),
    ]
    for cn, cu, sn, sp in pairs:
        c = ClientItemInput(name=cn, unit=cu, quantity=1, current_price=50000)
        o = SupplierOfferInput(product_name=sn, pack_description=sp, price=45000)
        v = evaluate_fast_path(c, o, parse_client_unit(cn, cu), parse_supplier_unit(sn, sp))
        assert v is not None and v.match == "no", f"Expected fast-path 'no' for {cn} vs {sn}, got {v}"


def test_policy_hard_override_prevents_silent_guess():
    c = ClientItemInput(name="Susu UHT Greenfields", unit="1 L", quantity=24, current_price=21000)
    o = SupplierOfferInput(product_name="Greenfields UHT Full Cream", pack_description="1 dus", price=240000)
    c_ast = parse_client_unit(c.name, c.unit)
    s_ast = parse_supplier_unit(o.product_name, o.pack_description)
    conv = compute_price_conversion(c, o, c_ast, s_ast)

    # Even if an LLM says "yes", Policy Synthesizer MUST override to "unsure" + null price + 1 question!
    llm_yes = SemanticVerdict(match="yes", reason="Same milk brand", source="llm_live")
    match, _reason, conv_p, diff_idr, diff_pct, flags, question, overrides = synthesize_policy_decision(
        c, o, c_ast, s_ast, conv, llm_yes
    )
    assert match == "unsure"
    assert conv_p is None and diff_idr is None and diff_pct is None
    assert "unit_mismatch" in flags
    assert question is not None and question.count("?") == 1
    assert "hard_override_yes_to_unsure_due_to_unconvertible_unit" in overrides
