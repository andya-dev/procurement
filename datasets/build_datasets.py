"""
Generate deterministic, Decimal-verified datasets for BUYAMIA Like-for-Like Price Check:
  1. datasets/synthetic_30_cases.json   — 30 labeled hard cases (33 offers) covering all edge cases
  2. datasets/benchmark_100_items.json  — 100 realistic Bali hospitality items (~180 offers) for A/B/C benchmark
"""

from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any


def q2(val: Decimal) -> float:
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def calc_expected(
    client_price: int | float,
    supplier_price: int | float,
    client_base_qty: Decimal | None,
    supplier_base_qty: Decimal | None,
    match: str,
) -> dict[str, Any]:
    """Compute exact Decimal conversion & diff (null when no or unconvertible)."""
    if match == "no" or client_base_qty is None or supplier_base_qty is None:
        return {
            "expected_converted_price_idr": None,
            "expected_diff_idr": None,
            "expected_diff_pct": None,
        }
    c_price = Decimal(str(client_price))
    s_price = Decimal(str(supplier_price))
    converted = (s_price * client_base_qty / supplier_base_qty).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    diff_idr = (converted - c_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    diff_pct = ((diff_idr / c_price) * Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return {
        "expected_converted_price_idr": float(converted),
        "expected_diff_idr": float(diff_idr),
        "expected_diff_pct": float(diff_pct),
    }


def make_offer(
    product_name: str,
    pack_description: str,
    price: int,
    expected_match: str,
    expected_flags: list[str],
    must_have_question: bool,
    client_price: int,
    client_base_qty: Decimal | None,
    supplier_base_qty: Decimal | None,
    notes: str,
) -> dict[str, Any]:
    math_exp = calc_expected(
        client_price=client_price,
        supplier_price=price,
        client_base_qty=client_base_qty,
        supplier_base_qty=supplier_base_qty,
        match=expected_match,
    )
    return {
        "offer": {
            "product_name": product_name,
            "pack_description": pack_description,
            "price": price,
        },
        "ground_truth": {
            "expected_match": expected_match,
            **math_exp,
            "expected_flags": sorted(expected_flags),
            "must_have_question": must_have_question,
            "notes": notes,
        },
    }


def build_synthetic_30_cases() -> dict[str, Any]:
    cases: list[dict[str, Any]] = []

    def add_case(
        case_id: str,
        category: str,
        difficulty: str,
        client_name: str,
        client_unit: str,
        client_qty: int,
        client_price: int,
        offers: list[dict[str, Any]],
    ) -> None:
        cases.append(
            {
                "case_id": case_id,
                "category": category,
                "difficulty": difficulty,
                "client_item": {
                    "name": client_name,
                    "unit": client_unit,
                    "quantity": client_qty,
                    "current_price": client_price,
                },
                "offers": [o["offer"] for o in offers],
                "ground_truth": [o["ground_truth"] for o in offers],
            }
        )

    # --- GROUP 1: Exact Match & Clean Size/Pack Conversions (yes) ---
    add_case(
        "CASE-01",
        "extreme_unit_conversion",
        "hard",
        "Olive oil extra virgin",
        "1 L",
        5,
        185000,
        [
            make_offer(
                "Bertolli Extra Virgin Olive Oil",
                "botol 55ml",
                16500,
                "yes",
                ["different_size"],
                False,
                185000,
                Decimal("1000"),
                Decimal("55"),
                "PDF example: generic client item + extreme 55ml -> 1L conversion (+62.16%)",
            )
        ],
    )

    add_case(
        "CASE-02",
        "compound_pack_conversion",
        "medium",
        "Susu UHT Full Cream",
        "1 L",
        24,
        19500,
        [
            make_offer(
                "Greenfields UHT Full Cream",
                "12x1L karton",
                222000,
                "yes",
                ["different_size"],
                False,
                19500,
                Decimal("1000"),
                Decimal("12000"),
                "PDF compound pack 12x1L carton -> per 1L = Rp 18,500 (-5.13%)",
            )
        ],
    )

    add_case(
        "CASE-03",
        "indonesian_decimal_comma",
        "medium",
        "Air Mineral Aqua",
        "1 L",
        50,
        4500,
        [
            make_offer(
                "Aqua Air Mineral",
                "botol 1,5 L",
                6300,
                "yes",
                ["different_size"],
                False,
                4500,
                Decimal("1000"),
                Decimal("1500"),
                "Indonesian decimal comma '1,5 L' -> 1500ml",
            )
        ],
    )

    add_case(
        "CASE-04",
        "bilingual_weight_conversion",
        "medium",
        "Mentega Anchor Unsalted",
        "1 kg",
        10,
        165000,
        [
            make_offer(
                "Anchor Unsalted Butter",
                "blok 250gr",
                44000,
                "yes",
                ["different_size"],
                False,
                165000,
                Decimal("1000"),
                Decimal("250"),
                "Bilingual Mentega=Butter + Indonesian 'gr' unit conversion",
            )
        ],
    )

    add_case(
        "CASE-05",
        "nested_compound_pack",
        "hard",
        "Coca-Cola Regular",
        "330 ml",
        120,
        5500,
        [
            make_offer(
                "Coca Cola Original",
                "dus isi 24 kaleng @ 330ml",
                124800,
                "yes",
                ["different_size"],
                False,
                5500,
                Decimal("330"),
                Decimal("7920"),
                "Indonesian nested carton 'dus isi 24 kaleng @ 330ml'",
            )
        ],
    )

    add_case(
        "CASE-06",
        "indonesian_ons_unit",
        "hard",
        "Bawang Putih Kating",
        "1 kg",
        15,
        42000,
        [
            make_offer(
                "Bawang Putih Kating Lokal",
                "5 ons",
                20000,
                "yes",
                ["different_size"],
                False,
                42000,
                Decimal("1000"),
                Decimal("500"),
                "Indonesian metric 'ons' = 100g (NOT US oz 28.35g!)",
            )
        ],
    )

    add_case(
        "CASE-07",
        "anti_double_count_lusin",
        "hard",
        "Sendok Makan Stainless 18/10",
        "1 pcs",
        100,
        9500,
        [
            make_offer(
                "Sendok Makan Stainless Steel 18/10",
                "2 lusin (24 pcs)",
                216000,
                "yes",
                ["different_size"],
                False,
                9500,
                Decimal("1"),
                Decimal("24"),
                "Parenthetical restatement '2 lusin (24 pcs)' must NOT multiply 2*12*24!",
            )
        ],
    )

    add_case(
        "CASE-08",
        "indonesian_slang_migor",
        "medium",
        "Minyak Goreng Kelapa Sawit",
        "1 L",
        40,
        18000,
        [
            make_offer(
                "Migor Bimoli Spesial",
                "jerigen 5L",
                87500,
                "yes",
                ["different_size"],
                False,
                18000,
                Decimal("1000"),
                Decimal("5000"),
                "Indonesian procurement slang 'Migor' = Minyak Goreng + generic client item",
            )
        ],
    )

    add_case(
        "CASE-09",
        "valid_b2b_discount_no_false_positive",
        "easy",
        "Oatside Barista Blend",
        "1 L",
        60,
        39000,
        [
            make_offer(
                "Oatside Barista Blend Oat Milk",
                "1L tetrapak",
                34320,
                "yes",
                [],
                False,
                39000,
                Decimal("1000"),
                Decimal("1000"),
                "Exact match, same size, legitimate -12% B2B discount must NOT flag price error",
            )
        ],
    )

    # --- GROUP 2: Clear Non-Matches (no) ---
    add_case(
        "CASE-10",
        "variant_mismatch_kecap",
        "medium",
        "Kecap Manis Bango",
        "600 ml",
        12,
        28000,
        [
            make_offer(
                "Kecap Asin Bango",
                "600 ml botol",
                25000,
                "no",
                [],
                False,
                28000,
                None,
                None,
                "Sweet soy sauce vs salty soy sauce — same brand, incompatible culinary variant",
            )
        ],
    )

    add_case(
        "CASE-11",
        "product_class_mismatch_skm",
        "medium",
        "Susu UHT Full Cream",
        "1 L",
        30,
        19500,
        [
            make_offer(
                "Frisian Flag SKM Putih",
                "kaleng 370gr",
                13500,
                "no",
                ["unit_mismatch"],
                False,
                19500,
                None,
                None,
                "UHT milk vs Sweetened Condensed Milk (SKM) — completely different product",
            )
        ],
    )

    add_case(
        "CASE-12",
        "meat_cut_mismatch",
        "hard",
        "Dada Ayam Fillet Boneless",
        "1 kg",
        25,
        58000,
        [
            make_offer(
                "Ayam Broiler Karkas Utuh",
                "1 kg",
                36000,
                "no",
                [],
                False,
                58000,
                None,
                None,
                "Boneless chicken breast fillet vs whole carcass — different yield & product",
            )
        ],
    )

    add_case(
        "CASE-13",
        "coffee_species_mismatch",
        "medium",
        "Biji Kopi Kintamani Arabica",
        "1 kg",
        20,
        195000,
        [
            make_offer(
                "Kopi Bali Robusta Dark Roast",
                "1 kg bag",
                110000,
                "no",
                [],
                False,
                195000,
                None,
                None,
                "Arabica vs Robusta — fundamentally different coffee grade",
            )
        ],
    )

    add_case(
        "CASE-14",
        "non_convertible_cup_spec",
        "hard",
        "Paper Cup Hot 12oz Double Wall",
        "1 pcs",
        1000,
        850,
        [
            make_offer(
                "Paper Cup Hot 8oz Double Wall",
                "pack 50 pcs",
                32500,
                "no",
                ["different_size"],
                False,
                850,
                None,
                None,
                "12oz cup vs 8oz cup — non-convertible physical capacity spec",
            )
        ],
    )

    add_case(
        "CASE-15",
        "oil_grade_mismatch",
        "hard",
        "Extra Virgin Olive Oil",
        "1 L",
        10,
        190000,
        [
            make_offer(
                "Borges Olive Pomace Oil",
                "1 L botol",
                115000,
                "no",
                [],
                False,
                190000,
                None,
                None,
                "Extra Virgin vs Pomace olive oil — distinct hospitality culinary grade",
            )
        ],
    )

    add_case(
        "CASE-16",
        "linen_gsm_mismatch",
        "hard",
        "Handuk Mandi Hotel Putih 600gsm",
        "1 pcs",
        50,
        135000,
        [
            make_offer(
                "Handuk Mandi Katun 300gsm",
                "1 pcs",
                65000,
                "no",
                [],
                False,
                135000,
                None,
                None,
                "600gsm luxury hotel towel vs 300gsm light towel — non-equivalent spec",
            )
        ],
    )

    # --- GROUP 3: Ambiguous Container / Cross-Dimension (unsure + null converted price + 1 question) ---
    add_case(
        "CASE-17",
        "ambiguous_container_dus",
        "hard",
        "Susu UHT Full Cream Greenfields",
        "1 L",
        24,
        21000,
        [
            make_offer(
                "Greenfields UHT Full Cream",
                "1 dus",
                240000,
                "unsure",
                ["unit_mismatch"],
                True,
                21000,
                None,
                None,
                "ZERO-SILENT-GUESS: '1 dus' has unknown unit count — NEVER assume 12!",
            )
        ],
    )

    add_case(
        "CASE-18",
        "cross_dimension_mass_vs_volume",
        "hard",
        "Minyak Goreng Tropical",
        "1 L",
        20,
        18500,
        [
            make_offer(
                "Minyak Goreng Tropical",
                "jerigen 18 kg",
                315000,
                "unsure",
                ["unit_mismatch"],
                True,
                18500,
                None,
                None,
                "ZERO-SILENT-GUESS: 1 L (VOLUME) vs 18 kg (MASS) — never guess oil density silently!",
            )
        ],
    )

    add_case(
        "CASE-19",
        "ambiguous_container_tray",
        "hard",
        "Telur Ayam Negeri",
        "1 kg",
        30,
        29000,
        [
            make_offer(
                "Telur Ayam Negeri Segar",
                "1 tray",
                54000,
                "unsure",
                ["unit_mismatch"],
                True,
                29000,
                None,
                None,
                "ZERO-SILENT-GUESS: '1 tray' weight/count varies (10/15/30 pcs, ~1.8-2kg)",
            )
        ],
    )

    add_case(
        "CASE-20",
        "ambiguous_container_pak_sheets",
        "hard",
        "Tisu Wajah Paseo",
        "250 lembar",
        40,
        14500,
        [
            make_offer(
                "Paseo Facial Tissue",
                "1 pak",
                12000,
                "unsure",
                ["unit_mismatch"],
                True,
                14500,
                None,
                None,
                "ZERO-SILENT-GUESS: '1 pak' does not state sheet count (could be 180/200/250 sheets)",
            )
        ],
    )

    add_case(
        "CASE-21",
        "ambiguous_non_water_galon",
        "hard",
        "Sabun Cuci Piring Sunlight",
        "1 L",
        15,
        24000,
        [
            make_offer(
                "Sunlight Professional Lime",
                "1 galon",
                92000,
                "unsure",
                ["unit_mismatch"],
                True,
                24000,
                None,
                None,
                "ZERO-SILENT-GUESS: chemical '1 galon' in ID hospitality varies (3.785L / 4L / 5L)",
            )
        ],
    )

    add_case(
        "CASE-22",
        "ambiguous_container_ikat",
        "hard",
        "Daun Kemangi Segar",
        "1 kg",
        5,
        35000,
        [
            make_offer(
                "Kemangi Fresh Lokal",
                "1 ikat",
                3500,
                "unsure",
                ["unit_mismatch"],
                True,
                35000,
                None,
                None,
                "ZERO-SILENT-GUESS: '1 ikat' bunch weight is unstated",
            )
        ],
    )

    # --- GROUP 4: Price Anomalies & Typo Traps (unsure + price_looks_like_error) ---
    add_case(
        "CASE-23",
        "price_typo_missing_zero",
        "hard",
        "Keju Mozzarella Anchor",
        "1 kg",
        10,
        185000,
        [
            make_offer(
                "Anchor Mozzarella Shredded",
                "pack 1 kg",
                18500,
                "unsure",
                ["price_looks_like_error"],
                True,
                185000,
                Decimal("1000"),
                Decimal("1000"),
                "10x missing-zero typo (-90%): must flag price_looks_like_error and ask human",
            )
        ],
    )

    add_case(
        "CASE-24",
        "price_typo_extra_zero",
        "hard",
        "Susu UHT Full Cream Diamond",
        "1 L",
        24,
        20500,
        [
            make_offer(
                "Diamond UHT Full Cream",
                "1L carton",
                210000,
                "unsure",
                ["price_looks_like_error"],
                True,
                20500,
                Decimal("1000"),
                Decimal("1000"),
                "10x extra-zero typo (+924%): must flag price_looks_like_error and ask human",
            )
        ],
    )

    add_case(
        "CASE-25",
        "price_pack_vs_unit_confusion_12x",
        "hard",
        "Oatside Barista Blend",
        "1 L",
        36,
        38000,
        [
            make_offer(
                "Oatside Barista Blend",
                "1 L",
                456000,
                "unsure",
                ["price_looks_like_error"],
                True,
                38000,
                Decimal("1000"),
                Decimal("1000"),
                "Exact 12x ratio (+1100%): supplier likely quoted 12-pack carton price on 1L unit",
            )
        ],
    )

    add_case(
        "CASE-26",
        "price_zero_invalid",
        "medium",
        "Gula Pasir Gulaku Premium",
        "1 kg",
        50,
        17500,
        [
            make_offer(
                "Gulaku Gula Pasir Putih",
                "1 kg",
                0,
                "unsure",
                ["price_looks_like_error"],
                True,
                17500,
                Decimal("1000"),
                Decimal("1000"),
                "Rp 0 price is invalid — flag price_looks_like_error and request valid quote",
            )
        ],
    )

    # --- GROUP 5: Brand Substitution, Processing Ambiguity & Multi-Offer RFQ ---
    add_case(
        "CASE-27",
        "different_brand_substitution",
        "medium",
        "Oatside Barista Blend",
        "1 L",
        30,
        38000,
        [
            make_offer(
                "Oatly Barista Edition",
                "1L tetrapak",
                44000,
                "unsure",
                ["different_brand"],
                True,
                38000,
                Decimal("1000"),
                Decimal("1000"),
                "Client specified brand Oatside; supplier quoted Oatly -> unsure + different_brand + 1 question",
            )
        ],
    )

    add_case(
        "CASE-28",
        "different_brand_and_size",
        "hard",
        "Kecap Manis Bango",
        "600 ml",
        12,
        27000,
        [
            make_offer(
                "Kecap Manis ABC",
                "pouch 520ml",
                21840,
                "unsure",
                ["different_brand", "different_size"],
                True,
                27000,
                Decimal("600"),
                Decimal("520"),
                "Both different_brand (Bango vs ABC) and different_size (600ml vs 520ml)",
            )
        ],
    )

    add_case(
        "CASE-29",
        "processing_form_ambiguity",
        "hard",
        "Kopi Arabica Kintamani",
        "1 kg",
        10,
        195000,
        [
            make_offer(
                "Kopi Arabica Kintamani Bubuk Halus",
                "pack 500gr",
                95000,
                "unsure",
                ["different_size"],
                True,
                195000,
                Decimal("1000"),
                Decimal("500"),
                "Client didn't specify whole bean vs fine ground ('Bubuk Halus') -> ask 1 question",
            )
        ],
    )

    add_case(
        "CASE-30",
        "multi_offer_mixed_rfq",
        "hard",
        "Saus Tiram Lee Kum Kee Panda",
        "510 g",
        12,
        42000,
        [
            make_offer(
                "LKK Panda Oyster Sauce",
                "botol 510gr",
                39500,
                "yes",
                [],
                False,
                42000,
                Decimal("510"),
                Decimal("510"),
                "Abbreviation LKK = Lee Kum Kee + bilingual Oyster Sauce = Saus Tiram",
            ),
            make_offer(
                "Lee Kum Kee Panda Saus Tiram",
                "jerigen 2,27 kg",
                165000,
                "yes",
                ["different_size"],
                False,
                42000,
                Decimal("510"),
                Decimal("2270"),
                "Bulk foodservice 2.27kg jug converted to 510g (-11.74%)",
            ),
            make_offer(
                "Saori Saus Tiram",
                "botol 500gr",
                34000,
                "unsure",
                ["different_brand", "different_size"],
                True,
                42000,
                Decimal("510"),
                Decimal("500"),
                "Different brand (Saori vs LKK Panda) + different size (500g vs 510g)",
            ),
            make_offer(
                "Lee Kum Kee Panda Saus Tiram",
                "1 karton",
                450000,
                "unsure",
                ["unit_mismatch"],
                True,
                42000,
                None,
                None,
                "Ambiguous '1 karton' without inner count -> must NOT guess",
            ),
        ],
    )

    assert len(cases) == 30, f"Expected 30 cases, got {len(cases)}"
    return {
        "dataset_name": "buyamia_synthetic_30_hard_cases",
        "version": "1.0.0",
        "total_cases": len(cases),
        "total_offers": sum(len(c["offers"]) for c in cases),
        "cases": cases,
    }


def build_benchmark_100_items() -> dict[str, Any]:
    """
    Build 100 realistic Bali hospitality procurement items (~180 offers) for A/B/C head-to-head benchmark:
      - 55 unique multi-category items (F&B, Coffee/Dairy, Kitchen Pantry, Housekeeping, Stationery, Bar)
      - 20 exact branch repeats (tests Redis L1 Exact Cache hit rate)
      - 15 paraphrased / bilingual repeats (tests Option C Qdrant L2 Semantic Cache vs A/B)
      - 10 hard ambiguity/typo/mismatch stress items embedded in the 100-item stream
    """
    unique_55 = [
        ("Kopi Arabica Kintamani Whole Bean", "1 kg", 20, 195000, [
            ("Kintamani Arabica Specialty Beans", "bag 1kg", 188000),
            ("Biji Kopi Arabica Kintamani", "pack 500gr", 98000),
        ]),
        ("Oatside Barista Blend", "1 L", 48, 38500, [
            ("Oatside Barista Oat Milk", "6x1L carton", 222000),
            ("Oatly Barista Edition", "1L tetrapak", 45000),
        ]),
        ("Greenfields Fresh Milk Full Cream", "1 L", 36, 26500, [
            ("Greenfields Fresh Milk", "12x1L karton", 306000),
        ]),
        ("Anchor Unsalted Butter", "1 kg", 15, 168000, [
            ("Mentega Anchor Unsalted", "blok 250gr", 43500),
            ("Elle & Vire Unsalted Butter", "200gr", 46000),
        ]),
        ("Bertolli Extra Virgin Olive Oil", "1 L", 10, 195000, [
            ("Bertolli EVOO", "botol 500ml", 102000),
            ("Bertolli Extra Virgin Olive Oil", "jerigen 3L", 555000),
        ]),
        ("Minyak Goreng Bimoli Spesial", "1 L", 60, 18500, [
            ("Migor Bimoli Spesial", "pouch 2L", 35800),
            ("Bimoli Minyak Goreng", "jerigen 5L", 89500),
        ]),
        ("Gula Pasir Gulaku Premium", "1 kg", 50, 17500, [
            ("Gulaku Gula Pasir Putih", "1 kg pack", 17000),
            ("Gula Pasir Rose Brand", "1 kg", 16500),
        ]),
        ("Tepung Terigu Cakra Kembar", "1 kg", 40, 14500, [
            ("Bogasari Cakra Kembar", "karung 25 kg", 345000),
        ]),
        ("Beras Pandan Wangi Premium", "1 kg", 100, 17000, [
            ("Beras Pandan Wangi Super", "karung 25kg", 412500),
            ("Beras Rojolele", "karung 25kg", 387500),
        ]),
        ("Kecap Manis Bango", "600 ml", 24, 27500, [
            ("Bango Kecap Manis Refill", "pouch 520ml", 23000),
            ("Kecap Manis ABC", "botol 600ml", 24000),
        ]),
        ("Saus Tiram Lee Kum Kee Panda", "510 g", 18, 42000, [
            ("LKK Panda Oyster Sauce", "botol 510gr", 40500),
            ("Lee Kum Kee Panda Saus Tiram", "jerigen 2,27 kg", 168000),
        ]),
        ("Saus Sambal ABC Extra Pedas", "335 ml", 30, 15500, [
            ("ABC Sambal Extra Pedas", "botol 335ml", 14800),
            ("Sambal Indofood Extra Pedas", "botol 335ml", 13900),
        ]),
        ("Mayonaise Maestro", "1 kg", 20, 34000, [
            ("Maestro Mayonnaise Original", "pouch 1kg", 32500),
            ("Kewpie Mayonnaise", "botol 1kg", 62000),
        ]),
        ("Keju Mozzarella Anchor", "1 kg", 12, 185000, [
            ("Anchor Mozzarella Block", "1kg", 179000),
            ("Greenfields Mozzarella", "200gr", 41000),
        ]),
        ("Keju Cheddar Kraft", "2 kg", 10, 215000, [
            ("Kraft Cheddar Block", "2kg", 208000),
        ]),
        ("Susu Kental Manis Carnation", "370 g", 48, 13800, [
            ("Carnation Krimer Kental Manis", "kaleng 370gr", 13200),
            ("Carnation SKM", "48x370gr karton", 614400),
        ]),
        ("Santan Kara UHT", "200 ml", 60, 9500, [
            ("Kara Santan Kelapa", "1L tetrapak", 42000),
            ("Kara Santan", "36x200ml dus", 324000),
        ]),
        ("Air Mineral Aqua", "600 ml", 240, 3200, [
            ("Aqua Botol 600ml", "dus isi 24 botol @ 600ml", 69600),
        ]),
        ("Air Mineral Equil Sparkling", "380 ml", 120, 19500, [
            ("Equil Sparkling Water", "24x380ml karton", 444000),
            ("Equil Natural Still Water", "380ml botol", 18500),
        ]),
        ("Coca-Cola Regular", "330 ml", 120, 5500, [
            ("Coca Cola Original Can", "24x330ml dus", 124800),
            ("Coca-Cola Zero Sugar", "330ml can", 5400),
        ]),
        ("Schweppes Tonic Water", "330 ml", 96, 6800, [
            ("Schweppes Tonic Water Can", "24x330ml karton", 156000),
        ]),
        ("Sirup Monin Vanilla", "700 ml", 12, 175000, [
            ("Monin Vanilla Syrup", "botol 700ml", 168000),
            ("DaVinci Gourmet Vanilla Syrup", "botol 750ml", 145000),
        ]),
        ("Sirup Monin Caramel", "700 ml", 12, 175000, [
            ("Monin Caramel Syrup", "botol 700ml", 169000),
        ]),
        ("Teh Celup Dilmah English Breakfast", "100 pcs", 10, 145000, [
            ("Dilmah English Breakfast Tea Bags", "box 100 teabags", 139000),
        ]),
        ("Matcha Powder Ceremonial Grade", "1 kg", 4, 485000, [
            ("Uji Matcha Ceremonial", "pouch 500gr", 235000),
        ]),
        ("Dada Ayam Fillet Boneless", "1 kg", 30, 58000, [
            ("Chicken Breast Fillet Skinless", "1 kg", 56000),
            ("Paha Ayam Fillet Boneless", "1 kg", 54000),
        ]),
        ("Daging Sapi Tenderloin Aus", "1 kg", 15, 295000, [
            ("Australian Beef Tenderloin", "1kg", 288000),
            ("Australian Beef Striploin", "1kg", 245000),
        ]),
        ("Fillet Salmon Norwegia Fresh", "1 kg", 10, 265000, [
            ("Norwegian Fresh Salmon Fillet", "1 kg", 258000),
        ]),
        ("Udang Vaname Kupas Size 31/40", "1 kg", 12, 148000, [
            ("Peeled Vannamei Shrimp 31/40", "pack 500gr", 72000),
        ]),
        ("Kentang Beku Shoestring Lamb Weston", "1 kg", 25, 48000, [
            ("Lamb Weston Shoestring Fries", "pack 2kg", 92000),
            ("McCain Shoestring Fries", "2kg", 86000),
        ]),
        ("Bawang Merah Brebes", "1 kg", 20, 44000, [
            ("Bawang Merah Super", "5 ons", 21500),
        ]),
        ("Bawang Putih Kating", "1 kg", 20, 42000, [
            ("Bawang Putih Kating Lokal", "1 kg", 40500),
        ]),
        ("Cabai Merah Besar Segar", "1 kg", 10, 52000, [
            ("Cabe Merah Besar Fresh", "500 gr", 25500),
        ]),
        ("Tomat Merah Segar", "1 kg", 25, 16000, [
            ("Fresh Red Tomato", "1 kg", 15000),
        ]),
        ("Jeruk Nipis Segar", "1 kg", 15, 22000, [
            ("Fresh Lime Lokal", "1 kg", 20500),
        ]),
        ("Tisu Wajah Paseo 250 Sheets", "250 lembar", 60, 14500, [
            ("Paseo Smart Facial Tissue", "pack 250 sheets", 13800),
        ]),
        ("Tisu Toilet Paseo 10 Roll", "10 roll", 30, 48000, [
            ("Paseo Toilet Roll", "10 roll pack", 46000),
        ]),
        ("Sabun Cuci Piring Sunlight Lime", "1 L", 20, 24000, [
            ("Sunlight Jeruk Nipis Refill", "pouch 755ml", 17500),
            ("Sunlight Professional Lime", "jerigen 5L", 112000),
        ]),
        ("Pembersih Lantai Super Pell", "1 L", 20, 18500, [
            ("Super Pell Apple", "pouch 770ml", 13800),
        ]),
        ("Detergen Cair Rinso Matic", "1 L", 25, 36000, [
            ("Rinso Matic Liquid Professional", "jerigen 5L", 172000),
        ]),
        ("Hand Soap Lifebuoy Refill", "1 L", 15, 34000, [
            ("Lifebuoy Sabun Cuci Tangan", "pouch 400ml", 13200),
        ]),
        ("Kertas HVS A4 80gsm PaperOne", "1 rim", 10, 58000, [
            ("PaperOne A4 80gsm", "500 lembar", 56500),
            ("Sinar Dunia A4 70gsm", "500 lembar", 47000),
        ]),
        ("Paper Cup Hot 12oz Double Wall", "1 pcs", 1000, 850, [
            ("Paper Cup 12oz Double Wall", "pack 50 pcs", 40000),
        ]),
        ("Sedotan Kertas Putih 6mm", "1 pcs", 2000, 110, [
            ("Paper Straw White 6mm", "pack 500 pcs", 50000),
        ]),
        ("Plastik Sampah Hitam 90x120cm", "1 pcs", 500, 2400, [
            ("Trash Bag Black 90x120cm", "pack 20 pcs", 45000),
        ]),
        ("Aluminium Foil Heavy Duty 45cm", "1 roll", 12, 78000, [
            ("Heavy Duty Aluminium Foil 45cm", "1 roll", 74000),
        ]),
        ("Cling Wrap Food Grade 30cm", "1 roll", 15, 62000, [
            ("Plastic Wrap 30cm Food Grade", "1 roll", 59000),
        ]),
        ("Sarung Tangan Nitrile Food Grade M", "100 pcs", 10, 68000, [
            ("Nitrile Gloves Powder Free Size M", "box 100 pcs", 64000),
        ]),
        ("Handuk Mandi Hotel Putih 600gsm", "1 pcs", 40, 135000, [
            ("Bath Towel Egyptian Cotton 600gsm White", "1 pcs", 129000),
        ]),
        ("Sendok Makan Stainless 18/10", "1 pcs", 120, 9500, [
            ("Dinner Spoon Stainless Steel 18/10", "2 lusin (24 pcs)", 216000),
        ]),
        ("Garpu Makan Stainless 18/10", "1 pcs", 120, 9500, [
            ("Dinner Fork Stainless 18/10", "1 lusin (12 pcs)", 108000),
        ]),
        ("Beras Jepang Sushi Koshihikari", "1 kg", 20, 48000, [
            ("Japanese Sushi Rice Koshihikari", "karung 5 kg", 232000),
        ]),
        ("Pasta Spaghetti Barilla No. 5", "500 g", 30, 32000, [
            ("Barilla Spaghetti No 5", "pack 500gr", 30500),
            ("La Fonte Spaghetti", "pack 450gr", 18500),
        ]),
        ("Cuka Balsamic Modena", "500 ml", 8, 92000, [
            ("Balsamic Vinegar of Modena", "botol 500ml", 88000),
        ]),
        ("Garam Laut Bali Kusamba", "1 kg", 15, 38000, [
            ("Bali Sea Salt Kusamba Natural", "pouch 500gr", 18500),
        ]),
    ]

    # 20 Exact Repeats (Branch B / Branch C orders same SKUs -> Redis L1 Cache HIT test!)
    exact_repeats_20 = unique_55[:20]

    # 15 Paraphrased / Bilingual Repeats (tests Option C Qdrant L2 Semantic Cache vs A/B!)
    paraphrases_15 = [
        ("Kintamani Arabica Coffee Whole Beans", "1 kg", 15, 195000, [
            ("Kintamani Arabica Specialty Beans", "1 kg bag", 188000),
        ]),
        ("Susu Oat Oatside Barista", "1 L", 24, 38500, [
            ("Oatside Barista Oat Milk", "6x1L karton", 222000),
        ]),
        ("Susu Segar Greenfields Full Cream", "1 L", 30, 26500, [
            ("Greenfields Fresh Milk", "12x1L carton", 306000),
        ]),
        ("Mentega Tawar Anchor", "1 kg", 12, 168000, [
            ("Anchor Unsalted Butter", "blok 250g", 43500),
        ]),
        ("Minyak Zaitun Bertolli Extra Virgin", "1 L", 8, 195000, [
            ("Bertolli EVOO", "500ml bottle", 102000),
        ]),
        ("Migor Bimoli Special", "1 L", 50, 18500, [
            ("Minyak Goreng Bimoli Spesial", "2L pouch", 35800),
        ]),
        ("Gulaku Premium White Sugar", "1 kg", 40, 17500, [
            ("Gulaku Gula Pasir Putih", "1kg pack", 17000),
        ]),
        ("Tepung Cakra Kembar Bogasari", "1 kg", 30, 14500, [
            ("Bogasari Cakra Kembar", "25kg sack", 345000),
        ]),
        ("Bango Sweet Soy Sauce", "600 ml", 20, 27500, [
            ("Bango Kecap Manis Refill", "520ml pouch", 23000),
        ]),
        ("Lee Kum Kee Panda Oyster Sauce", "510 g", 15, 42000, [
            ("LKK Panda Oyster Sauce", "510g bottle", 40500),
        ]),
        ("Keju Anchor Mozzarella", "1 kg", 10, 185000, [
            ("Anchor Mozzarella Block", "1 kg", 179000),
        ]),
        ("Santan Kelapa Kara UHT", "200 ml", 48, 9500, [
            ("Kara Santan Kelapa", "1L box", 42000),
        ]),
        ("Monin Vanilla Flavor Syrup", "700 ml", 10, 175000, [
            ("Monin Vanilla Syrup", "700ml bottle", 168000),
        ]),
        ("Boneless Chicken Breast Fillet", "1 kg", 25, 58000, [
            ("Chicken Breast Fillet Skinless", "1kg", 56000),
        ]),
        ("Sunlight Lime Dishwashing Liquid", "1 L", 18, 24000, [
            ("Sunlight Professional Lime", "5L jerrycan", 112000),
        ]),
    ]

    # 10 Embedded Hard Ambiguity / Typo / Mismatch Items (tests zero-silent-guess at scale)
    stress_10 = [
        ("Susu UHT Full Cream Greenfields", "1 L", 24, 21000, [
            ("Greenfields UHT Full Cream", "1 dus", 240000),
        ]),
        ("Minyak Goreng Tropical", "1 L", 20, 18500, [
            ("Minyak Goreng Tropical", "jerigen 18 kg", 315000),
        ]),
        ("Telur Ayam Negeri", "1 kg", 30, 29000, [
            ("Telur Ayam Negeri Segar", "1 tray", 54000),
        ]),
        ("Sabun Cuci Piring Sunlight", "1 L", 15, 24000, [
            ("Sunlight Professional Lime", "1 galon", 92000),
        ]),
        ("Keju Mozzarella Anchor", "1 kg", 10, 185000, [
            ("Anchor Mozzarella Shredded", "pack 1 kg", 18500),
        ]),
        ("Oatside Barista Blend", "1 L", 36, 38000, [
            ("Oatside Barista Blend", "1 L", 456000),
        ]),
        ("Susu UHT Full Cream Diamond", "1 L", 24, 20500, [
            ("Diamond UHT Full Cream", "1L carton", 210000),
        ]),
        ("Daun Kemangi Segar", "1 kg", 5, 35000, [
            ("Kemangi Fresh Lokal", "1 ikat", 3500),
        ]),
        ("Paper Cup Hot 12oz Double Wall", "1 pcs", 500, 850, [
            ("Paper Cup Hot 8oz Double Wall", "pack 50 pcs", 32500),
        ]),
        ("Kecap Manis Bango", "600 ml", 12, 28000, [
            ("Kecap Asin Bango", "600 ml botol", 25000),
        ]),
    ]

    all_raw = (
        [("unique", row) for row in unique_55]
        + [("exact_repeat", row) for row in exact_repeats_20]
        + [("paraphrase_repeat", row) for row in paraphrases_15]
        + [("hard_stress", row) for row in stress_10]
    )
    assert len(all_raw) == 100, f"Expected 100 items, got {len(all_raw)}"

    items: list[dict[str, Any]] = []
    for idx, (bucket, (name, unit, qty, price, raw_offers)) in enumerate(all_raw, start=1):
        items.append(
            {
                "item_id": f"BENCH-{idx:03d}",
                "bucket": bucket,
                "client_item": {
                    "name": name,
                    "unit": unit,
                    "quantity": qty,
                    "current_price": price,
                },
                "offers": [
                    {
                        "product_name": p_name,
                        "pack_description": pack,
                        "price": p_price,
                    }
                    for (p_name, pack, p_price) in raw_offers
                ],
            }
        )

    return {
        "dataset_name": "buyamia_benchmark_100_items",
        "version": "1.0.0",
        "total_items": len(items),
        "total_offers": sum(len(i["offers"]) for i in items),
        "buckets": {
            "unique": 55,
            "exact_repeat": 20,
            "paraphrase_repeat": 15,
            "hard_stress": 10,
        },
        "items": items,
    }


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    syn30 = build_synthetic_30_cases()
    bench100 = build_benchmark_100_items()

    syn_path = out_dir / "synthetic_30_cases.json"
    bench_path = out_dir / "benchmark_100_items.json"

    syn_path.write_text(json.dumps(syn30, indent=2, ensure_ascii=False), encoding="utf-8")
    bench_path.write_text(json.dumps(bench100, indent=2, ensure_ascii=False), encoding="utf-8")

    # Quick statistical sanity summary
    verdicts: dict[str, int] = {"yes": 0, "no": 0, "unsure": 0}
    zero_guess_null_checks = 0
    for c in syn30["cases"]:
        for gt in c["ground_truth"]:
            verdicts[gt["expected_match"]] += 1
            if "unit_mismatch" in gt["expected_flags"]:
                assert gt["expected_converted_price_idr"] is None, f"Unit mismatch must have null converted price in {c['case_id']}"
                zero_guess_null_checks += 1
            if gt["expected_match"] == "unsure":
                assert gt["must_have_question"] is True, f"Unsure must require 1 question in {c['case_id']}"
            else:
                assert gt["must_have_question"] is False, f"Non-unsure must not require question in {c['case_id']}"

    print(f"[OK] Wrote {syn_path} -> {syn30['total_cases']} cases, {syn30['total_offers']} offers | verdicts={verdicts} | null_unit_guards={zero_guess_null_checks}")
    print(f"[OK] Wrote {bench_path} -> {bench100['total_items']} items, {bench100['total_offers']} offers | buckets={bench100['buckets']}")


if __name__ == "__main__":
    main()
