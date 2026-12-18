"""
Curated 100-Item Bali Hospitality Procurement Seed Dataset for BUYAMIA.

Composition:
  - Cases #01-#30 (RFQ-CASE-01 .. RFQ-CASE-30):
      Exact 30 real cases from BUYAMIA_Assessment_Sample_Cases.xlsx (100% untouched).
  - Items #31-#65 (RFQ-ITEM-31 .. RFQ-ITEM-65):
      35 familiar Bali hospitality items inspired by the 30 official categories, with real-world
      variations: different brands, multi-supplier tenders (2-3 competing quotes), PPN 11%
      include/exclude splits, delivery fees, pack-size traps ("1 dus", "krat", "jerigen", "lusin"),
      hard-negative mismatches, and missing-zero typos.
  - Items #66-#100 (RFQ-ITEM-66 .. RFQ-ITEM-100):
      35 brand-new Bali hotel & restaurant procurement items (Dairy & Barista, Fresh Protein &
      Seafood, Fresh Produce & Herbs, Gourmet Dry Pantry, Guest Room & OS&E Amenities).

Multi-Tenant Split:
  - COMP-BALI-HORIZON (Sinta Dewi · Buyer + Supplier): 65 Buying RFQs + 15 Verified Supply SKUs
  - COMP-ULUWATU (Rina Pratiwi · Buyer Only):          35 Buying RFQs
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def _future_iso(days: int = 4) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def _past_iso(days: int = 2, hours: int = 0) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days, hours=hours)).isoformat()


def _mk_quote(
    qid: str,
    sup_cid: str,
    sup_name: str,
    uid: str,
    product_name: str,
    pack_description: str,
    price: float,
    img_url: str,
    *,
    source: str = "whatsapp",
    tax_mode: str = "include",
    shipping_fee_idr: float = 0.0,
    moq_packs: int = 1,
    lead_time_days: int = 1,
    valid_days: int = 7,
    catalog_id: str | None = None,
    created_at: str = "2026-12-17T08:15:00+07:00",
) -> dict[str, Any]:
    q: dict[str, Any] = {
        "quote_id": qid,
        "supplier_company_id": sup_cid,
        "supplier_name": sup_name,
        "submitted_by_user_id": uid,
        "source": source,
        "product_name": product_name,
        "pack_description": pack_description,
        "price": float(price),
        "tax_mode": tax_mode,
        "shipping_fee_idr": float(shipping_fee_idr),
        "moq_packs": int(moq_packs),
        "lead_time_days": int(lead_time_days),
        "valid_until": _future_iso(days=valid_days),
        "revision_count": 1,
        "revisions": [],
        "image_url": img_url,
        "created_at": created_at,
    }
    if catalog_id:
        q["catalog_id"] = catalog_id
    return q


# =============================================================================
# PART 1 — EXACT 30 OFFICIAL BUYAMIA ASSESSMENT CASES (RFQ-CASE-01 .. 30)
# =============================================================================
_OFFICIAL_30: list[tuple[Any, ...]] = [
    # Bali Horizon Hospitality Group (Sinta Dewi · #01-#20)
    (1, "Vanilla essence Red Bell 55ml", "bottle 55 ml", 8910, 12, "Baking & Flavouring", "Canggu Pastry Kitchen", "/uploads/case_01_vanilla.jpg",
     "Vanili cair Red Bell", "per liter", 127273, "PT Bali Baking Supply", "EXT-BALI-BAKING"),
    (2, "Shrimp cracker Finna 380 gr", "pack 380 gr", 33322, 20, "Dry Goods & Snacks", "Canggu Beach Club · Kitchen", "/uploads/case_02_cracker.jpg",
     "Kerupuk udang Finna", "1 kg", 72895, "CV Denpasar Foodservice", "EXT-DPS-FOOD"),
    (3, "Garlic powder Jays 80 gr", "bottle 80 gr", 28215, 10, "Herbs & Spices", "Nusa Dua Hotel · Main Kitchen", "/uploads/case_03_garlic.jpg",
     "Bawang putih bubuk Jays", "per gram", 331, "UD Ubud Spice Direct", "EXT-UBUD-SPICE"),
    (4, "Pen (ballpoint, black)", "pcs", 3250, 50, "Office & Stationery", "Front Desk & Admin", "/uploads/case_04_pen.jpg",
     "Pulpen Standard AE7 hitam", "1 pcs", 325, "CV Bali Office Mart", "EXT-BALI-OFFICE"),
    (5, "Sweet soy sauce ABC", "liter", 51512, 12, "Sauces & Condiments", "Seminyak Beachfront Kitchen", "/uploads/seed_kecap.jpg",
     "Kecap manis ABC jerigen", "jerigen 6 L", 161000, "PT Kuta Bumbu Grosir", "EXT-KUTA-BUMBU"),
    (6, "Tomato sauce ABC galon 5.7 kg", "kg", 20790, 20, "Sauces & Condiments", "Nusa Dua Hotel · Main Kitchen", "/uploads/case_06_tomato.jpg",
     "Saus tomat ABC galon", "galon 5.7 kg", 112000, "PT Kuta Bumbu Grosir", "EXT-KUTA-BUMBU"),
    (7, "Toilet paper Livi Evo Premium", "roll", 2725, 300, "Paper & Tissue", "Housekeeping Central Store", "/uploads/case_07_toilet_paper.jpg",
     "Tisu toilet Livi Evo Premium", "karton isi 150 roll", 408000, "PT Dewata Hygiene Supply", "EXT-DEWATA-HYG"),
    (8, "Rice vinegar Narcissus 600 ml", "bottle 600 ml", 26730, 12, "Sauces & Condiments", "Canggu Asian Kitchen", "/uploads/case_08_vinegar.jpg",
     "Cuka beras Narcissus 600 ml", "dus isi 12 botol", 294000, "CV Denpasar Foodservice", "EXT-DPS-FOOD"),
    (9, "Beer Bintang Pilsener bottle 330 ml", "bottle 330 ml", 19792, 48, "Bar & Beverages", "Canggu Beach Club · Bar", "/uploads/case_09_beer.jpg",
     "Bintang Pilsener botol 620 ml", "krat isi 12 botol", 515000, "PT Bali Beverage Dist.", "EXT-BALI-BEV"),
    (10, "Pocari Sweat can 330 ml", "can", 5833, 48, "Bar & Beverages", "Poolside Minibar", "/uploads/case_10_pocari.jpg",
     "Pocari Sweat PET 500 ml", "dus isi 24", 168000, "PT Bali Beverage Dist.", "EXT-BALI-BEV"),
    (11, "Wooden fork", "pcs", 340, 500, "Disposables & Takeaway", "Canggu Beach Club · Takeaway", "/uploads/case_11_wooden_fork.jpg",
     "Garpu kayu", "pak isi 100", 34000, "CV Eco Bali Packaging", "EXT-ECO-PACK"),
    (12, "Steel wool dish scrubber", "pcs", 2760, 24, "Kitchen Cleaning", "Stewarding & Dishwash", "/uploads/case_12_steel_wool.jpg",
     "Kawat cuci piring", "lusin", 27084, "PT Dewata Hygiene Supply", "EXT-DEWATA-HYG"),
    (13, "Dish sponge", "pcs", 4800, 30, "Kitchen Cleaning", "Stewarding & Dishwash", "/uploads/case_13_sponge.jpg",
     "Spons cuci piring Scotch-Brite", "pak isi 3", 8493, "PT Dewata Hygiene Supply", "EXT-DEWATA-HYG"),
    (14, "Paper printer A4", "pcs", 14000, 10, "Office & Stationery", "Front Desk & Admin", "/uploads/case_14_paper_a4.jpg",
     "Kertas A4 70gsm Sidu", "rim (500 lembar)", 13800, "CV Bali Office Mart", "EXT-BALI-OFFICE"),
    (15, "Garbage bag Klin Pak 80x100 (8 pcs)", "pack 8 pcs", 28500, 25, "Housekeeping Supplies", "Housekeeping Central Store", "/uploads/case_15_garbage_bag.jpg",
     "Kantong sampah Klin Pak 80x100", "pak isi 8", 37500, "PT Dewata Hygiene Supply", "EXT-DEWATA-HYG"),
    (16, "Soda water Polaris 330 ml", "can", 4331, 48, "Bar & Beverages", "Canggu Beach Club · Bar", "/uploads/case_16_soda.jpg",
     "Polaris soda water 330 ml", "dus isi 24", 105000, "PT Bali Beverage Dist.", "EXT-BALI-BEV"),
    (17, "Corn starch Maizena 1 kg", "pack 1 kg", 25000, 15, "Baking & Flavouring", "Nusa Dua Hotel · Main Kitchen", "/uploads/case_17_cornstarch.jpg",
     "Maizena Honig 1 kg", "1 pak", 22300, "PT Bali Baking Supply", "EXT-BALI-BAKING"),
    (18, "Creamer Max (box 50 x 3 gr)", "box", None, 20, "Coffee & Room Amenities", "Guest Room Amenities", "/uploads/case_18_creamer.jpg",
     "Max Creamer sachet 3 gr", "box isi 50", 36850, "CV Nusantara Barista", "EXT-NUSANTARA"),
    (19, "Coffee capsule Excelso", "pcs", 693750, 100, "Coffee & Room Amenities", "VIP Suites & Lounge", "/uploads/case_19_capsule.jpg",
     "Kapsul kopi Excelso", "per kapsul", 6500, "CV Nusantara Barista", "EXT-NUSANTARA"),
    (20, "Flour Cakra Kembar", "kg", 10019, 50, "Baking & Flavouring", "Canggu Pastry Kitchen", "/uploads/case_20_flour.jpg",
     "Tepung Cakra Kembar", "sak 25 kg", 245000, "PT Bali Baking Supply", "EXT-BALI-BAKING"),

    # Uluwatu Cliff Villas (Rina Pratiwi · #21-#30; #22,#23,#24,#29,#30 supplied by Sinta's catalog)
    (21, "Chicken eggs", "tray 30", 58000, 15, "Fresh Produce & Eggs", "Uluwatu Cliff Villas · Breakfast", "/uploads/case_21_eggs.jpg",
     "Telur ayam negeri", "per kg", 28000, "UD Tabanan Farm Direct", "EXT-TABANAN-FARM"),
    (22, "Cooking oil Bimoli 18 L", "jerigen 18 L", 285000, 4, "Cooking Oil", "Uluwatu Cliff Villas · Main Kitchen", "/uploads/case_22_oil.jpg",
     "Minyak goreng Bimoli pouch 2 L", "pouch 2 L", 38000, None, None),
    (23, "Mineral water gallon 19 L", "gallon 19 L", 22000, 20, "Mineral Water", "Uluwatu Cliff Villas · Pantry", "/uploads/seed_water.jpg",
     "Aqua galon 19 L", "1 galon", 24000, None, None),
    (24, "Sugar 50 kg", "sack 50 kg", 780000, 2, "Sugar & Sweeteners", "Uluwatu Cliff Villas · Pastry", "/uploads/case_24_sugar.jpg",
     "Gulaku gula pasir 1 kg", "1 pak", 16500, None, None),
    (25, "Rice premium 25 kg", "sack 25 kg", 345000, 6, "Rice & Grains", "Uluwatu Cliff Villas · Main Kitchen", "/uploads/case_25_rice.jpg",
     "Beras pandan wangi 5 kg", "karung 5 kg", 78000, "CV Gianyar Rice Mill", "EXT-GIANYAR-RICE"),
    (26, "Shallots", "kg", 38000, 10, "Fresh Produce & Spices", "Uluwatu Cliff Villas · Main Kitchen", "/uploads/case_26_shallots.jpg",
     "Bawang merah", "per ons", 4200, "UD Bedugul Fresh Market", "EXT-BEDUGUL-FRESH"),
    (27, "Bird's eye chilli", "kg", 65000, 8, "Fresh Produce & Spices", "Uluwatu Cliff Villas · Main Kitchen", "/uploads/case_27_chilli.jpg",
     "Cabai rawit", "per kg", 6500, "UD Bedugul Fresh Market", "EXT-BEDUGUL-FRESH"),
    (28, "Drinking glass 350 ml", "dozen", 180000, 5, "Tableware & Glassware", "Uluwatu Cliff Villas · Cliff Bar", "/uploads/case_28_glass.jpg",
     "Gelas kaca 350 ml", "per pcs", 14000, "PT Bali Hotelware", "EXT-BALI-HOTELWARE"),
    (29, "Dish soap Sunlight 5 L", "jerigen 5 L", 68000, 6, "Dishwashing & Cleaning", "Uluwatu Cliff Villas · Stewarding", "/uploads/case_29_dishsoap.jpg",
     "Sunlight refill 755 ml", "pouch 755 ml", 16900, None, None),
    (30, "Honey 650 ml", "bottle 650 ml", 35640, 10, "Honey & Spreads", "Uluwatu Cliff Villas · Breakfast", "/uploads/case_30_honey.jpg",
     "Madu murni 650 ml", "1 botol", 34000, None, None),
]


# =============================================================================
# PART 2 — 35 FAMILIAR ITEMS WITH VARIATIONS (#31-#65)
# Different brands, pack configurations, multi-supplier tenders, PPN/shipping
# comparisons, ambiguous "1 dus" traps, paraphrases, and hard-negative mismatches.
# Format: (num, buyer_is_uluwatu, name, unit, baseline, qty, category, prop_unit, img, offers_list)
# offer tuple: (sup_cid, sup_name, prod, pack, price, tax_mode, ship_idr, moq, lead_d, source)
# =============================================================================
_FAMILIAR_VARIATIONS_35: list[tuple[Any, ...]] = [
    # --- Bali Horizon (#31-#55) ---
    (31, False, "Pandan essence Koepoe Koepoe 60 ml", "bottle 60 ml", 10500, 15, "Baking & Flavouring", "Canggu Pastry Kitchen", "/uploads/case_01_vanilla.jpg", [
        ("EXT-BALI-BAKING", "PT Bali Baking Supply", "Pasta pandan Koepoe Koepoe", "botol 60 ml", 9400, "include", 0, 2, 1, "portal"),
        ("EXT-DPS-FOOD", "CV Denpasar Foodservice", "Essence pandan Koepoe Koepoe", "per liter", 148000, "exclude", 25000, 1, 2, "whatsapp"),
    ]),
    (32, False, "Melinjo cracker Emping 500 gr", "pack 500 gr", 44000, 12, "Dry Goods & Snacks", "Seminyak Lounge Bar", "/uploads/case_02_cracker.jpg", [
        ("EXT-DPS-FOOD", "CV Denpasar Foodservice", "Emping melinjo tipis mentah", "1 kg", 82000, "include", 0, 2, 1, "portal"),
        ("EXT-UBUD-SPICE", "UD Ubud Spice Direct", "Emping melinjo goreng", "bal 2 kg", 172000, "include", 20000, 1, 2, "whatsapp"),
    ]),
    (33, False, "White pepper powder Koepoe 85 gr", "bottle 85 gr", 31500, 12, "Herbs & Spices", "Nusa Dua Hotel · Main Kitchen", "/uploads/case_03_garlic.jpg", [
        ("EXT-UBUD-SPICE", "UD Ubud Spice Direct", "Lada putih bubuk Koepoe Koepoe", "pouch 1 kg", 310000, "include", 0, 1, 1, "portal"),
        ("EXT-KUTA-BUMBU", "PT Kuta Bumbu Grosir", "Merica hitam bubuk Koepoe", "botol 85 gr", 29000, "include", 0, 1, 1, "whatsapp"),
    ]),
    (34, False, "Gel pen Pilot G2 0.5mm black", "pcs", 18500, 40, "Office & Stationery", "Front Desk & Admin", "/uploads/case_04_pen.jpg", [
        ("EXT-BALI-OFFICE", "CV Bali Office Mart", "Pulpen gel Pilot G2 0.5 hitam", "box isi 12 pcs", 204000, "include", 0, 1, 1, "portal"),
        ("EXT-SANUR-ATK", "UD Sanur ATK Grosir", "Pilot G2 0.5mm black", "lusin", 198000, "exclude", 15000, 2, 2, "whatsapp"),
    ]),
    (35, False, "Sweet soy sauce Bango", "liter", 34000, 18, "Sauces & Condiments", "Canggu Beach Club · Kitchen", "/uploads/seed_kecap.jpg", [
        ("EXT-KUTA-BUMBU", "PT Kuta Bumbu Grosir", "Kecap Manis Bango refill", "pouch 1.52 L", 47500, "include", 0, 3, 1, "portal"),
        ("EXT-DPS-FOOD", "CV Denpasar Foodservice", "Kecap Asin Bango", "botol 600 ml", 19500, "include", 0, 1, 1, "whatsapp"),
        ("EXT-JIMBARAN-GRO", "UD Jimbaran Grosir", "Kecap Manis Bango", "1 dus", 285000, "include", 0, 1, 2, "whatsapp"),
    ]),
    (36, False, "Chilli sauce ABC extra pedas", "kg", 24500, 18, "Sauces & Condiments", "Canggu Beach Club · Kitchen", "/uploads/case_06_tomato.jpg", [
        ("EXT-KUTA-BUMBU", "PT Kuta Bumbu Grosir", "Saus sambal ABC extra pedas", "jerigen 5.7 kg", 128000, "include", 0, 1, 1, "portal"),
        ("EXT-DPS-FOOD", "CV Denpasar Foodservice", "Saus sambal ABC", "pouch 1 kg", 23200, "exclude", 30000, 5, 2, "whatsapp"),
    ]),
    (37, False, "Facial tissue Paseo 250 sheets", "pack", 14200, 120, "Paper & Tissue", "Housekeeping Central Store", "/uploads/case_07_toilet_paper.jpg", [
        ("EXT-DEWATA-HYG", "PT Dewata Hygiene Supply", "Tisu wajah Paseo Smart 250s", "karton isi 40 pack", 528000, "include", 0, 2, 1, "portal"),
        ("EXT-BALI-CLEAN", "CV Bali Clean Pro", "Paseo facial tissue 250 ply", "1 dus", 515000, "include", 0, 1, 2, "whatsapp"),
    ]),
    (38, False, "Apple cider vinegar Bragg 473 ml", "bottle 473 ml", 132000, 8, "Sauces & Condiments", "Seminyak Wellness Cafe", "/uploads/case_08_vinegar.jpg", [
        ("EXT-MEDITERANIA", "PT Mediterania Bali", "Cuka apel Bragg organic", "botol 946 ml", 238000, "include", 0, 1, 1, "portal"),
    ]),
    (39, False, "Heineken beer bottle 330 ml", "bottle 330 ml", 24500, 72, "Bar & Beverages", "Canggu Beach Club · Bar", "/uploads/case_09_beer.jpg", [
        ("EXT-BALI-BEV", "PT Bali Beverage Dist.", "Heineken Lager 330 ml", "karton isi 24 botol", 552000, "include", 0, 2, 1, "portal"),
        ("EXT-KUTA-BEV", "CV Kuta Spirits & Bev", "Heineken botol besar 640 ml", "krat isi 12 botol", 590000, "include", 0, 1, 1, "whatsapp"),
    ]),
    (40, False, "Coca-Cola Zero Sugar can 330 ml", "can", 6200, 96, "Bar & Beverages", "Poolside Minibar", "/uploads/case_10_pocari.jpg", [
        ("EXT-BALI-BEV", "PT Bali Beverage Dist.", "Coke Zero kaleng 330 ml", "karton isi 24 kaleng", 139200, "include", 0, 2, 1, "portal"),
        ("EXT-KUTA-BEV", "CV Kuta Spirits & Bev", "Coca-Cola Regular can 330 ml", "dus isi 24", 136800, "include", 0, 2, 1, "whatsapp"),
    ]),
    (41, False, "Wooden spoon disposable 16 cm", "pcs", 360, 600, "Disposables & Takeaway", "Canggu Beach Club · Takeaway", "/uploads/case_11_wooden_fork.jpg", [
        ("EXT-ECO-PACK", "CV Eco Bali Packaging", "Sendok kayu biodegradable 16cm", "pak isi 100 pcs", 32500, "include", 0, 5, 1, "portal"),
        ("EXT-SANUR-PACK", "UD Sanur Packaging", "Sendok makan kayu", "karton isi 1000", 305000, "exclude", 35000, 1, 2, "whatsapp"),
    ]),
    (42, False, "Heavy-duty green scouring pad 3M", "pcs", 5900, 36, "Kitchen Cleaning", "Stewarding & Dishwash", "/uploads/case_12_steel_wool.jpg", [
        ("EXT-DEWATA-HYG", "PT Dewata Hygiene Supply", "Scotch-Brite sabut hijau 3M", "lusin", 64800, "include", 0, 2, 1, "portal"),
    ]),
    (43, False, "Microfiber cleaning cloth 40x40 cm", "pcs", 9500, 50, "Kitchen Cleaning", "Housekeeping Central Store", "/uploads/case_13_sponge.jpg", [
        ("EXT-DEWATA-HYG", "PT Dewata Hygiene Supply", "Kain lap microfiber 40x40", "pak isi 10 pcs", 84000, "include", 0, 2, 1, "portal"),
        ("EXT-BALI-CLEAN", "CV Bali Clean Pro", "Lap microfiber housekeeping", "lusin", 98400, "exclude", 20000, 2, 2, "whatsapp"),
    ]),
    (44, False, "Paper printer A4 80gsm PaperOne", "rim", 58000, 15, "Office & Stationery", "Front Desk & Admin", "/uploads/case_14_paper_a4.jpg", [
        ("EXT-BALI-OFFICE", "CV Bali Office Mart", "Kertas HVS A4 80gsm PaperOne", "box isi 5 rim", 272500, "include", 0, 2, 1, "portal"),
        ("EXT-SANUR-ATK", "UD Sanur ATK Grosir", "Kertas A4 80gsm PaperOne", "1 rim (500 lembar)", 55500, "include", 0, 5, 1, "whatsapp"),
    ]),
    (45, False, "Garbage bag black 90x120 heavy duty", "pack 10 pcs", 36000, 30, "Housekeeping Supplies", "Housekeeping Central Store", "/uploads/case_15_garbage_bag.jpg", [
        ("EXT-DEWATA-HYG", "PT Dewata Hygiene Supply", "Kantong sampah hitam 90x120", "pak isi 10 lembar", 32500, "include", 0, 5, 1, "portal"),
        ("EXT-BALI-CLEAN", "CV Bali Clean Pro", "Plastik sampah jumbo 90x120", "1 bal", 310000, "include", 0, 1, 2, "whatsapp"),
    ]),
    (46, False, "Tonic water Schweppes can 330 ml", "can", 7400, 72, "Bar & Beverages", "Canggu Beach Club · Bar", "/uploads/case_16_soda.jpg", [
        ("EXT-BALI-BEV", "PT Bali Beverage Dist.", "Schweppes Tonic Water 330 ml", "karton isi 24 kaleng", 163200, "include", 0, 2, 1, "portal"),
        ("EXT-KUTA-BEV", "CV Kuta Spirits & Bev", "Schweppes Soda Water 330 ml", "dus isi 24", 152000, "include", 0, 2, 1, "whatsapp"),
    ]),
    (47, False, "Tapioca flour Rose Brand 500 gr", "pack 500 gr", 11500, 20, "Baking & Flavouring", "Nusa Dua Hotel · Main Kitchen", "/uploads/case_17_cornstarch.jpg", [
        ("EXT-BALI-BAKING", "PT Bali Baking Supply", "Tepung tapioka Rose Brand", "karton isi 20 x 500 gr", 206000, "include", 0, 1, 1, "portal"),
    ]),
    (48, False, "Condensed milk Frisian Flag Gold 370 gr", "can 370 gr", 15500, 48, "Coffee & Room Amenities", "Canggu Espresso Bar", "/uploads/seed_skm.jpg", [
        ("EXT-BALI-DAIRY", "PT Bali Dairy Direct", "Susu kental manis Frisian Flag Gold", "karton isi 48 kaleng 370g", 696000, "include", 0, 1, 1, "portal"),
        ("EXT-DPS-FOOD", "CV Denpasar Foodservice", "Kental manis putih Frisian Flag", "kaleng 370 gr", 13200, "include", 0, 12, 1, "whatsapp"),
    ]),
    (49, False, "Nespresso compatible espresso capsules", "pcs", 7800, 200, "Coffee & Room Amenities", "VIP Suites & Lounge", "/uploads/case_19_capsule.jpg", [
        ("EXT-NUSANTARA", "CV Nusantara Barista", "Kapsul kopi espresso arabica", "box isi 10 kapsul", 71000, "include", 0, 5, 1, "portal"),
        ("EXT-KINTAMANI", "Kintamani Roasters & Supply", "Single origin Bali coffee pods", "karton isi 100 pcs", 695000, "exclude", 25000, 1, 2, "whatsapp"),
    ]),
    (50, False, "All-purpose flour Segitiga Biru", "kg", 11800, 50, "Baking & Flavouring", "Canggu Pastry Kitchen", "/uploads/case_20_flour.jpg", [
        ("EXT-BALI-BAKING", "PT Bali Baking Supply", "Tepung terigu Segitiga Biru", "sak 25 kg", 272500, "include", 0, 2, 1, "portal"),
        ("EXT-DPS-FOOD", "CV Denpasar Foodservice", "Segitiga Biru ekonomis", "pack 1 kg", 11400, "include", 0, 10, 1, "whatsapp"),
    ]),
    (51, False, "Organic omega-3 eggs", "tray 30", 78000, 12, "Fresh Produce & Eggs", "Seminyak Wellness Cafe", "/uploads/case_21_eggs.jpg", [
        ("EXT-TABANAN-FARM", "UD Tabanan Farm Direct", "Telur ayam omega-3 organik", "tray isi 30 butir", 72000, "include", 0, 4, 1, "portal"),
        ("EXT-BEDUGUL-FRESH", "UD Bedugul Fresh Market", "Telur omega-3", "per kg", 39000, "include", 0, 5, 1, "whatsapp"),
    ]),
    (52, False, "Palm cooking oil Tropical", "liter", 18500, 54, "Cooking Oil", "Nusa Dua Hotel · Main Kitchen", "/uploads/case_22_oil.jpg", [
        ("EXT-SUMBER-SAWIT", "PT Sumber Sawit Bali", "Minyak goreng Tropical", "jerigen 18 L", 315000, "include", 0, 2, 1, "portal"),
        ("EXT-DPS-FOOD", "CV Denpasar Foodservice", "Minyak goreng Tropical", "jerigen 18 kg", 312000, "include", 0, 2, 2, "whatsapp"),
    ]),
    (53, False, "Aqua mineral water bottle 600 ml", "pcs", 3200, 240, "Bar & Beverages", "Banquet & Conference Hall", "/uploads/seed_water.jpg", [
        ("EXT-BALI-BEV", "PT Bali Beverage Dist.", "Aqua air mineral 600 ml", "karton isi 24 botol", 67200, "include", 0, 5, 1, "portal"),
        ("EXT-JIMBARAN-GRO", "UD Jimbaran Grosir", "Aqua botol 600 ml", "1 dus", 64000, "include", 0, 5, 1, "whatsapp"),
    ]),
    (54, False, "Brown sugar organic coconut", "kg", 36000, 20, "Sugar & Sweeteners", "Canggu Espresso Bar", "/uploads/case_24_sugar.jpg", [
        ("EXT-BALI-BAKING", "PT Bali Baking Supply", "Gula semut kelapa organik", "karung 10 kg", 325000, "include", 0, 1, 1, "portal"),
    ]),
    (55, False, "Japanese sushi rice short grain", "kg", 34000, 25, "Rice & Grains", "Canggu Asian Kitchen", "/uploads/case_25_rice.jpg", [
        ("EXT-GIANYAR-RICE", "CV Gianyar Rice Mill", "Beras Jepang Japonica sushi", "sak 25 kg", 795000, "include", 0, 1, 1, "portal"),
        ("EXT-DPS-FOOD", "CV Denpasar Foodservice", "Beras pandan wangi lokal", "sak 25 kg", 385000, "include", 0, 1, 1, "whatsapp"),
    ]),

    # --- Uluwatu Cliff Villas (#56-#65) ---
    (56, True, "Red cayenne chilli (cabai merah besar)", "kg", 54000, 10, "Fresh Produce & Spices", "Uluwatu Cliff Villas · Main Kitchen", "/uploads/case_27_chilli.jpg", [
        ("EXT-BEDUGUL-FRESH", "UD Bedugul Fresh Market", "Cabai merah besar segar", "per kg", 48500, "include", 0, 2, 1, "portal"),
        ("EXT-TABANAN-FARM", "UD Tabanan Farm Direct", "Cabai merah besar", "per ons", 5200, "include", 0, 5, 1, "whatsapp"),
    ]),
    (57, True, "Peeled shallots ready-to-cook", "kg", 49000, 12, "Fresh Produce & Spices", "Uluwatu Cliff Villas · Main Kitchen", "/uploads/case_26_shallots.jpg", [
        ("EXT-BEDUGUL-FRESH", "UD Bedugul Fresh Market", "Bawang merah kupas bersih", "pack 5 kg", 225000, "include", 0, 1, 1, "portal"),
    ]),
    (58, True, "Wine glass Bordeaux 480 ml crystal", "dozen", 540000, 4, "Tableware & Glassware", "Uluwatu Cliff Villas · Cliff Bar", "/uploads/case_28_glass.jpg", [
        ("EXT-BALI-HOTELWARE", "PT Bali Hotelware", "Gelas wine kristal 480 ml", "box isi 6 pcs", 249000, "include", 0, 2, 2, "portal"),
        ("EXT-SANUR-GLASS", "CV Sanur Glassware", "Gelas wine 480 ml", "per pcs", 42000, "exclude", 40000, 12, 3, "whatsapp"),
    ]),
    (59, True, "Glass cleaner liquid Mr Muscle 4 L", "jerigen 4 L", 72000, 8, "Housekeeping Supplies", "Uluwatu Cliff Villas · Housekeeping", "/uploads/case_29_dishsoap.jpg", [
        ("EXT-DEWATA-HYG", "PT Dewata Hygiene Supply", "Pembersih kaca Mr Muscle", "refill pouch 440 ml", 8200, "include", 0, 10, 1, "portal"),
    ]),
    (60, True, "Wild forest honey Bali raw 1 L", "bottle 1 L", 145000, 6, "Specialty Honey", "Uluwatu Cliff Villas · Breakfast", "/uploads/case_30_honey.jpg", [
        ("EXT-UBUD-HONEY", "UD Ubud Apiary Direct", "Madu hutan liar Bali murni", "botol 500 ml", 67500, "include", 0, 2, 1, "portal"),
    ]),
    (61, True, "Floor cleaner pine scent 5 L", "jerigen 5 L", 58000, 10, "Housekeeping Supplies", "Uluwatu Cliff Villas · Housekeeping", "/uploads/case_29_dishsoap.jpg", [
        ("EXT-DEWATA-HYG", "PT Dewata Hygiene Supply", "Karbol wangi pinus 5 liter", "jerigen 5 L", 52000, "include", 0, 2, 1, "portal"),
        ("EXT-BALI-CLEAN", "CV Bali Clean Pro", "Pembersih lantai pinus", "jerigen 20 L", 196000, "exclude", 35000, 1, 2, "whatsapp"),
    ]),
    (62, True, "Sparkling mineral water Equil 380 ml", "bottle 380 ml", 16500, 60, "Bar & Beverages", "Uluwatu Cliff Villas · Fine Dining", "/uploads/case_16_soda.jpg", [
        ("EXT-BALI-BEV", "PT Bali Beverage Dist.", "Equil Sparkling Glass 380 ml", "karton isi 24 botol", 369600, "include", 0, 2, 1, "portal"),
        ("EXT-KUTA-BEV", "CV Kuta Spirits & Bev", "Equil Natural Still 380 ml", "karton isi 24 botol", 352000, "include", 0, 2, 1, "whatsapp"),
    ]),
    (63, True, "Hand soap liquid antibacterial 5 L", "jerigen 5 L", 88000, 8, "Housekeeping Supplies", "Uluwatu Cliff Villas · Public Restroom", "/uploads/cat_shampoo.jpg", [
        ("EXT-DEWATA-HYG", "PT Dewata Hygiene Supply", "Sabun cuci tangan cair 5 L", "jerigen 5 L", 79000, "include", 0, 2, 1, "portal"),
    ]),
    (64, True, "Caster baking sugar fine 1 kg", "pack 1 kg", 24000, 15, "Baking & Flavouring", "Uluwatu Cliff Villas · Pastry", "/uploads/case_24_sugar.jpg", [
        ("EXT-BALI-BAKING", "PT Bali Baking Supply", "Gula halus caster Claris", "pack 500 gr", 11200, "include", 0, 6, 1, "portal"),
    ]),
    (65, True, "Icing sugar refined powder 500 gr", "pack 500 gr", 14500, 15, "Baking & Flavouring", "Uluwatu Cliff Villas · Pastry", "/uploads/case_17_cornstarch.jpg", [
        ("EXT-BALI-BAKING", "PT Bali Baking Supply", "Gula donat / icing sugar", "pack 1 kg", 26000, "include", 0, 4, 1, "portal"),
    ]),
]


# =============================================================================
# PART 3 — 35 BRAND-NEW BALI HOTEL & RESTAURANT ITEMS (#66-#100)
# Completely new categories not in the 30 official sheet!
# Items #73-#75 (Sinta) and #99-#100 (Rina -> won by Sinta!) are AWARDED for live history.
# Items #76-#85 (Rina) auto-match Sinta's 10 new verified supply catalog SKUs!
# =============================================================================
_BRAND_NEW_35: list[tuple[Any, ...]] = [
    # --- Bali Horizon (#66-#75) ---
    (66, False, "Fresh UHT Full Cream Milk Greenfields", "1 L", 22000, 48, "Dairy & Milk", "Canggu Espresso Bar", "/uploads/seed_milk.jpg", [
        ("EXT-BALI-DAIRY", "PT Bali Dairy Direct", "Greenfields Fresh UHT Full Cream", "karton 12 x 1L", 240000, "include", 0, 2, 1, "portal"),
        ("EXT-UBUD-BEV", "UD Ubud Beverage Supply", "Greenfields UHT Full Cream", "1 dus", 235000, "include", 0, 2, 1, "whatsapp"),
        ("EXT-DPS-FOOD", "CV Denpasar Foodservice", "Frisian Flag Kental Manis Putih", "kaleng 370g", 12500, "include", 0, 12, 1, "whatsapp"),
    ]),
    (67, False, "Whipping cream dairy Elle & Vire 1 L", "1 L", 118000, 16, "Dairy & Milk", "Canggu Pastry Kitchen", "/uploads/seed_milk.jpg", [
        ("EXT-BALI-DAIRY", "PT Bali Dairy Direct", "Elle & Vire Cooking Cream 35%", "karton isi 12 x 1 L", 1332000, "include", 0, 1, 1, "portal"),
        ("EXT-MEDITERANIA", "PT Mediterania Bali", "Anchor Whipping Cream 1 L", "1 L", 109000, "exclude", 30000, 6, 2, "whatsapp"),
    ]),
    (68, False, "Mozzarella cheese block Arla 2.3 kg", "kg", 158000, 12, "Dairy & Cheese", "Seminyak Beachfront Kitchen", "/uploads/cat_cheese.jpg", [
        ("EXT-BALI-DAIRY", "PT Bali Dairy Direct", "Keju Mozzarella blok Arla", "blok 2.3 kg", 345000, "include", 0, 2, 1, "portal"),
        ("EXT-MEDITERANIA", "PT Mediterania Bali", "Keju Cheddar parut Kraft", "pack 2 kg", 238000, "include", 0, 2, 1, "whatsapp"),
    ]),
    (69, False, "Ceremonial matcha green tea powder", "pack 500 gr", 295000, 6, "Barista & Tea", "Canggu Espresso Bar", "/uploads/cat_matcha.jpg", [
        ("EXT-KINTAMANI", "Kintamani Roasters & Supply", "Pure Uji Matcha powder Grade A", "pouch 500 gr", 275000, "include", 0, 2, 1, "portal"),
        ("EXT-NUSANTARA", "CV Nusantara Barista", "Matcha latte premix manis 3-in-1", "pack 1 kg", 165000, "include", 0, 2, 1, "whatsapp"),
    ]),
    (70, False, "Boneless skinless chicken breast fillet", "kg", 58000, 40, "Poultry & Meat", "Nusa Dua Hotel · Main Kitchen", "/uploads/cat_chicken.jpg", [
        ("EXT-BALI-MEAT", "PT Bali Prime Meats", "Dada ayam fillet tanpa kulit", "pack 2 kg", 109000, "include", 0, 5, 1, "portal"),
        ("EXT-TABANAN-FARM", "UD Tabanan Farm Direct", "Paha ayam fillet tanpa tulang", "pack 2 kg", 98000, "include", 0, 5, 1, "whatsapp"),
    ]),
    (71, False, "Australian beef striploin MB2+ chilled", "kg", 265000, 20, "Poultry & Meat", "Seminyak Steakhouse", "/uploads/cat_beef.jpg", [
        ("EXT-BALI-MEAT", "PT Bali Prime Meats", "Daging sapi Aus Striploin MB2+", "vacuum pack 4 kg", 996000, "include", 0, 1, 1, "portal"),
        ("EXT-DENPASAR-MEAT", "CV Denpasar Butcher", "Beef Striploin Australian chilled", "per kg", 242000, "exclude", 50000, 5, 2, "whatsapp"),
    ]),
    (72, False, "Jumbo tiger king prawns headless", "kg", 215000, 15, "Fresh Seafood", "Canggu Beach Club · Grill", "/uploads/cat_prawns.jpg", [
        ("EXT-JIMBARAN-SEA", "PT Jimbaran Seafood Direct", "Udang windu jumbo headless", "box 5 kg", 995000, "include", 0, 1, 1, "portal"),
    ]),
    # Awarded #73, #74, #75 for Bali Horizon Awarded History
    (73, False, "Fresh Hass avocado ripe-ready", "kg", 48000, 25, "Fresh Produce & Fruit", "Canggu Breakfast Kitchen", "/uploads/cat_avocado.jpg", [
        ("EXT-BEDUGUL-FRESH", "UD Bedugul Fresh Market", "Alpukat mentega Hass grade A", "crate 10 kg", 435000, "include", 0, 1, 1, "portal"),
    ]),
    (74, False, "Barilla spaghetti pasta No.5 500 gr", "pack 500 gr", 28500, 30, "Gourmet Pasta & Dry", "Seminyak Italian Bistro", "/uploads/cat_pasta.jpg", [
        ("EXT-MEDITERANIA", "PT Mediterania Bali", "Pasta spaghetti Barilla No.5", "karton isi 20 x 500 gr", 520000, "include", 0, 1, 1, "portal"),
    ]),
    (75, False, "White cotton dinner napkin 50x50 cm", "pcs", 24000, 100, "Table Linen & OS&E", "Nusa Dua Hotel · Banquet", "/uploads/cat_napkin.jpg", [
        ("EXT-BALI-LINEN", "PT Bali Hotel Linen", "Serbet makan katun putih 50x50", "lusin", 258000, "include", 0, 4, 2, "portal"),
    ]),

    # --- Uluwatu Cliff Villas (#76-#100) ---
    # #76-#85 have exact matching categories for Sinta's 10 new supply catalog SKUs (auto-matched!)
    (76, True, "House espresso blend whole bean coffee", "1 kg", 180000, 15, "Specialty Coffee Beans", "Uluwatu Cliff Villas · Espresso Lounge", "/uploads/seed_coffee.jpg", [
        ("EXT-KINTAMANI", "Kintamani Roasters & Supply", "House Espresso Blend Arabica", "bag 1 kg", 172000, "exclude", 45000, 5, 2, "whatsapp"),
    ]),
    (77, True, "Extra virgin olive oil culinary", "1 L", 185000, 10, "Gourmet Olive Oil", "Uluwatu Cliff Villas · F&B", "/uploads/seed_olive.jpg", [
        ("EXT-MEDITERANIA", "PT Mediterania Bali", "Bertolli Extra Virgin Olive Oil", "botol 55 ml", 16500, "include", 0, 1, 2, "whatsapp"),
    ]),
    (78, True, "Oatside Barista Blend Oat Milk", "1 L", 38000, 36, "Plant Milk & Barista", "Uluwatu Cliff Villas · Cafe", "/uploads/seed_oatside.jpg", [
        ("EXT-NUSANTARA", "CV Nusantara Barista", "Oatside Barista Blend 1L", "1 L", 380000, "include", 0, 1, 1, "whatsapp"),
    ]),
    (79, True, "Unsalted butter Anchor pastry block", "kg", 178000, 10, "Culinary Butter", "Uluwatu Cliff Villas · Pastry", "/uploads/cat_butter.jpg", []),
    (80, True, "Fresh Atlantic salmon fillet skin-on", "kg", 295000, 12, "Premium Salmon", "Uluwatu Cliff Villas · Sunset Grill", "/uploads/cat_salmon.jpg", []),
    (81, True, "Luxury cotton bath towel 600gsm white", "pcs", 115000, 60, "Guest Room Towels", "Uluwatu Cliff Villas · Housekeeping", "/uploads/cat_towel.jpg", []),
    (82, True, "Botanical hotel shampoo refill 5 L", "jerigen 5 L", 195000, 8, "Guest Room Amenities", "Uluwatu Cliff Villas · Villa Suites", "/uploads/cat_shampoo.jpg", []),
    (83, True, "Basmati long grain rice premium", "kg", 46000, 20, "Specialty Basmati Rice", "Uluwatu Cliff Villas · Main Kitchen", "/uploads/case_25_rice.jpg", []),
    (84, True, "Commercial kitchen cling wrap 30cm x 300m", "roll", 84000, 12, "Kitchen Foil & Wrap", "Uluwatu Cliff Villas · Main Kitchen", "/uploads/cat_foil.jpg", []),
    (85, True, "Eco kraft takeaway meal box 800 ml", "pcs", 1950, 400, "Eco Takeaway Boxes", "Uluwatu Cliff Villas · Room Service", "/uploads/cat_kraftbox.jpg", []),

    # #86-#98: Additional Uluwatu open RFQs with external distributors
    (86, True, "Fresh cherry tomatoes hydroponic", "kg", 42000, 12, "Fresh Produce & Fruit", "Uluwatu Cliff Villas · Breakfast", "/uploads/cat_tomato.jpg", [
        ("EXT-BEDUGUL-FRESH", "UD Bedugul Fresh Market", "Tomat ceri merah hidroponik", "box 2 kg", 76000, "include", 0, 2, 1, "portal"),
    ]),
    (87, True, "Fresh lemongrass stalks (serai)", "kg", 18000, 15, "Fresh Produce & Herbs", "Uluwatu Cliff Villas · Main Kitchen", "/uploads/cat_herbs.jpg", [
        ("EXT-BEDUGUL-FRESH", "UD Bedugul Fresh Market", "Serai segar ikat dapur", "per kg", 15500, "include", 0, 3, 1, "portal"),
    ]),
    (88, True, "Fresh ginger root (jahe emprit)", "kg", 36000, 10, "Fresh Produce & Herbs", "Uluwatu Cliff Villas · Spa & Tea", "/uploads/cat_herbs.jpg", [
        ("EXT-TABANAN-FARM", "UD Tabanan Farm Direct", "Jahe emprit segar", "per kg", 32000, "include", 0, 2, 1, "portal"),
    ]),
    (89, True, "Fresh green key lime (jeruk nipis)", "kg", 28000, 15, "Fresh Produce & Fruit", "Uluwatu Cliff Villas · Cliff Bar", "/uploads/cat_avocado.jpg", [
        ("EXT-BEDUGUL-FRESH", "UD Bedugul Fresh Market", "Jeruk nipis segar bar", "karung 5 kg", 125000, "include", 0, 1, 1, "portal"),
    ]),
    (90, True, "Oyster sauce Lee Kum Kee Panda", "bottle 770 gr", 48000, 12, "Sauces & Condiments", "Uluwatu Cliff Villas · Asian Kitchen", "/uploads/seed_kecap.jpg", [
        ("EXT-KUTA-BUMBU", "PT Kuta Bumbu Grosir", "Saus tiram Lee Kum Kee Panda", "galon 2.27 kg", 128000, "include", 0, 2, 1, "portal"),
    ]),
    (91, True, "Parmesan cheese Parmigiano Reggiano", "kg", 385000, 5, "Dairy & Cheese", "Uluwatu Cliff Villas · Fine Dining", "/uploads/cat_cheese.jpg", [
        ("EXT-MEDITERANIA", "PT Mediterania Bali", "Keju Parmigiano Reggiano 24m", "wedge 1 kg", 365000, "include", 0, 1, 2, "portal"),
    ]),
    (92, True, "Heavy-duty aluminum foil 45cm x 300m", "roll", 165000, 8, "Kitchen Wrapping", "Uluwatu Cliff Villas · Main Kitchen", "/uploads/cat_foil.jpg", [
        ("EXT-ECO-PACK", "CV Eco Bali Packaging", "Aluminium foil tebal 45cm 300m", "1 roll", 152000, "include", 0, 2, 1, "portal"),
    ]),
    (93, True, "Penne rigate pasta De Cecco 500 gr", "pack 500 gr", 34000, 24, "Gourmet Pasta & Dry", "Uluwatu Cliff Villas · Fine Dining", "/uploads/cat_pasta.jpg", [
        ("EXT-MEDITERANIA", "PT Mediterania Bali", "Pasta Penne Rigate De Cecco", "karton isi 24 x 500 gr", 744000, "include", 0, 1, 1, "portal"),
    ]),
    (94, True, "Fresh garlic bulbs kating", "kg", 46000, 15, "Fresh Produce & Spices", "Uluwatu Cliff Villas · Main Kitchen", "/uploads/case_03_garlic.jpg", [
        ("EXT-BEDUGUL-FRESH", "UD Bedugul Fresh Market", "Bawang putih kating utuh", "karung 5 kg", 210000, "include", 0, 1, 1, "portal"),
    ]),
    (95, True, "Smoked beef streaky bacon 1 kg", "pack 1 kg", 168000, 10, "Poultry & Meat", "Uluwatu Cliff Villas · Breakfast", "/uploads/cat_beef.jpg", [
        ("EXT-BALI-MEAT", "PT Bali Prime Meats", "Beef bacon asap iris tipis", "pack 1 kg", 156000, "include", 0, 2, 1, "portal"),
    ]),
    (96, True, "Fresh barramundi fillet skin-on", "kg", 155000, 14, "Fresh Seafood", "Uluwatu Cliff Villas · Sunset Grill", "/uploads/cat_salmon.jpg", [
        ("EXT-JIMBARAN-SEA", "PT Jimbaran Seafood Direct", "Ikan kakap putih Barramundi fillet", "pack 2 kg", 292000, "include", 0, 2, 1, "portal"),
    ]),
    (97, True, "Laundry liquid detergent industrial 20 L", "jerigen 20 L", 245000, 4, "Housekeeping Supplies", "Uluwatu Cliff Villas · Laundry", "/uploads/cat_shampoo.jpg", [
        ("EXT-DEWATA-HYG", "PT Dewata Hygiene Supply", "Deterjen cair laundry hotel 20 L", "jerigen 20 L", 225000, "include", 0, 1, 1, "portal"),
    ]),
    (98, True, "Cocktails paper napkin black 24x24 cm", "pack 100 pcs", 18500, 40, "Table Linen & OS&E", "Uluwatu Cliff Villas · Cliff Bar", "/uploads/cat_napkin.jpg", [
        ("EXT-ECO-PACK", "CV Eco Bali Packaging", "Tisu napkin bar hitam 2-ply", "karton isi 20 pack (2000 pcs)", 330000, "include", 0, 1, 1, "portal"),
    ]),

    # #99-#100: AWARDED RFQs won by Sinta (Bali Horizon) so Quote History shows real WON tenders!
    (99, True, "House espresso blend whole bean (Nov Order)", "1 kg", 182000, 12, "Specialty Coffee Beans", "Uluwatu Cliff Villas · Breakfast Bar", "/uploads/seed_coffee.jpg", [
        ("COMP-BALI-HORIZON", "Bali Horizon Hospitality Group", "House Espresso Blend Whole Bean", "bag 1 kg", 165000, "include", 0, 5, 1, "portal"),
    ]),
    (100, True, "Extra virgin olive oil (Nov Restock)", "1 L", 188000, 10, "Gourmet Olive Oil", "Uluwatu Cliff Villas · F&B", "/uploads/seed_olive.jpg", [
        ("COMP-BALI-HORIZON", "Bali Horizon Hospitality Group", "Bertolli Extra Virgin Olive Oil", "jerigen 5 L", 865000, "include", 0, 2, 1, "portal"),
    ]),
]


def build_default_catalog_items() -> list[dict[str, Any]]:
    """15 verified supply SKUs sold by Sinta (Bali Horizon): 5 official cases + 10 hospitality products."""
    rows = [
        # 5 SKUs matching official Uluwatu Cases #22, #23, #24, #29, #30
        ("SUP-BH-022", "BH-BIMOLI-2L", "Minyak goreng Bimoli pouch 2 L", "Cooking Oil", "pouch 2 L", 38000, 1, "/uploads/case_22_oil.jpg"),
        ("SUP-BH-023", "BH-AQUA-19L", "Aqua galon 19 L", "Mineral Water", "1 galon", 24000, 1, "/uploads/seed_water.jpg"),
        ("SUP-BH-024", "BH-GULAKU-1KG", "Gulaku gula pasir 1 kg", "Sugar & Sweeteners", "1 pak", 16500, 1, "/uploads/case_24_sugar.jpg"),
        ("SUP-BH-029", "BH-SUNLIGHT-755", "Sunlight refill 755 ml", "Dishwashing & Cleaning", "pouch 755 ml", 16900, 1, "/uploads/case_29_dishsoap.jpg"),
        ("SUP-BH-030", "BH-HONEY-650", "Madu murni 650 ml", "Honey & Spreads", "1 botol", 34000, 1, "/uploads/case_30_honey.jpg"),
        # 10 new hospitality supply SKUs matching Uluwatu RFQs #76-#85
        ("SUP-BH-076", "BH-COF-1KG", "House Espresso Blend Whole Bean", "Specialty Coffee Beans", "bag 1 kg", 165000, 5, "/uploads/seed_coffee.jpg"),
        ("SUP-BH-077", "BH-EVOO-5L", "Bertolli Extra Virgin Olive Oil", "Gourmet Olive Oil", "jerigen 5 L", 865000, 2, "/uploads/seed_olive.jpg"),
        ("SUP-BH-078", "BH-OAT-12L", "Oatside Barista Blend Oat Milk", "Plant Milk & Barista", "karton 12 x 1 L", 432000, 2, "/uploads/seed_oatside.jpg"),
        ("SUP-BH-079", "BH-BUTTER-2K", "Anchor Unsalted Butter Pastry", "Culinary Butter", "block 2 kg", 336000, 2, "/uploads/cat_butter.jpg"),
        ("SUP-BH-080", "BH-SALMON-2K", "Norwegian Atlantic Salmon Fillet", "Premium Salmon", "vacuum pack 2 kg", 558000, 2, "/uploads/cat_salmon.jpg"),
        ("SUP-BH-081", "BH-TOWEL-12", "Plush Cotton Bath Towel 600gsm", "Guest Room Towels", "lusin (12 pcs)", 1260000, 1, "/uploads/cat_towel.jpg"),
        ("SUP-BH-082", "BH-SHAMP-5L", "Bali Lemongrass Hotel Shampoo", "Guest Room Amenities", "jerigen 5 L", 178000, 2, "/uploads/cat_shampoo.jpg"),
        ("SUP-BH-083", "BH-BASM-5K", "Royal India Basmati Rice 5 kg", "Specialty Basmati Rice", "sak 5 kg", 215000, 2, "/uploads/case_25_rice.jpg"),
        ("SUP-BH-084", "BH-WRAP-300", "Catering Cling Wrap 30cm x 300m", "Kitchen Foil & Wrap", "box isi 6 roll", 468000, 1, "/uploads/cat_foil.jpg"),
        ("SUP-BH-085", "BH-KRAFT-200", "Kraft Takeaway Meal Box 800 ml", "Eco Takeaway Boxes", "karton isi 200 pcs", 356000, 1, "/uploads/cat_kraftbox.jpg"),
    ]
    out: list[dict[str, Any]] = []
    for idx, (cid, sku, pname, cat, pack, price, moq, img) in enumerate(rows, start=1):
        out.append(
            {
                "catalog_id": cid,
                "supplier_company_id": "COMP-BALI-HORIZON",
                "supplier_name": "Bali Horizon Hospitality Group",
                "created_by_user_id": "USR-SINTA",
                "sku": sku,
                "product_name": pname,
                "category": cat,
                "pack_description": pack,
                "price": float(price),
                "tax_mode": "include",
                "shipping_fee_idr": 0.0,
                "moq": moq,
                "lead_time_days": 1,
                "stock_status": "IN_STOCK",
                "image_url": img,
                "created_at": f"2026-12-17T07:{idx:02d}:00+07:00",
            }
        )
    return out


def build_default_notifications() -> list[dict[str, Any]]:
    return [
        {
            "notif_id": "NTF-100-01",
            "target_company_id": "COMP-BALI-HORIZON",
            "type": "NEW_RFQ",
            "title": "15 matching Uluwatu buyer requests",
            "message": "Uluwatu Cliff Villas opened 15 RFQs matching your catalog (5 official cases + 10 hospitality supplies).",
            "link": "/selling/RFQ-CASE-22",
            "read": False,
            "created_at": "2026-12-17T08:30:00+07:00",
        },
        {
            "notif_id": "NTF-100-02",
            "target_company_id": "COMP-BALI-HORIZON",
            "type": "RFQ_AWARDED",
            "title": "Won tender: House espresso blend",
            "message": "Uluwatu Cliff Villas awarded RFQ-ITEM-99 (12 × 1 kg) to Bali Horizon Hospitality Group.",
            "link": "/selling",
            "read": False,
            "created_at": "2026-12-16T14:20:00+07:00",
        },
        {
            "notif_id": "NTF-100-03",
            "target_company_id": "COMP-ULUWATU",
            "type": "NEW_QUOTE",
            "title": "Catalog offers matched on 15 RFQs",
            "message": "Bali Horizon Hospitality Group's catalog auto-matched 15 of your open buying requests.",
            "link": "/buying/RFQ-CASE-29",
            "read": False,
            "created_at": "2026-12-17T08:35:00+07:00",
        },
    ]


def build_100_rfqs() -> list[dict[str, Any]]:
    rfqs: list[dict[str, Any]] = []

    # 1) Exact 30 Official Buyamia Cases (#01-#30)
    for (
        case_id,
        client_name,
        client_unit,
        client_price,
        qty,
        category,
        prop_unit,
        img_url,
        sup_prod,
        sup_pack,
        sup_price,
        sup_name,
        sup_cid,
    ) in _OFFICIAL_30:
        is_uluwatu = case_id >= 21
        buyer_cid = "COMP-ULUWATU" if is_uluwatu else "COMP-BALI-HORIZON"
        buyer_name = "Uluwatu Cliff Villas" if is_uluwatu else "Bali Horizon Hospitality Group"
        creator_uid = "USR-RINA" if is_uluwatu else "USR-SINTA"
        location = "Uluwatu, Bali" if is_uluwatu else "Canggu, Bali"

        quotes: list[dict[str, Any]] = []
        if sup_name and sup_cid:
            quotes.append(
                _mk_quote(
                    f"QT-CASE-{case_id:02d}-01",
                    sup_cid,
                    sup_name,
                    creator_uid,
                    sup_prod,
                    sup_pack,
                    sup_price,
                    img_url,
                    source="whatsapp",
                    created_at=f"2026-12-17T08:{case_id:02d}:00+07:00",
                )
            )

        rfqs.append(
            {
                "rfq_id": f"RFQ-CASE-{case_id:02d}",
                "case_id": case_id,
                "buyer_company_id": buyer_cid,
                "buyer_company_name": buyer_name,
                "created_by_user_id": creator_uid,
                "property_unit": prop_unit,
                "delivery_location": location,
                "due_label": "Open · 3 days left",
                "closes_at": _future_iso(days=3),
                "category": category,
                "status": "OPEN",
                "image_url": img_url,
                "created_at": f"2026-12-17T07:{case_id:02d}:00+07:00",
                "client_item": {
                    "name": client_name,
                    "unit": client_unit,
                    "quantity": qty,
                    "current_price": client_price,
                },
                "quotes": quotes,
            }
        )

    # 2) Familiar Variations (#31-#65) + Brand-New Hospitality Items (#66-#100)
    for (
        num,
        is_uluwatu,
        client_name,
        client_unit,
        client_price,
        qty,
        category,
        prop_unit,
        img_url,
        raw_offers,
    ) in [*_FAMILIAR_VARIATIONS_35, *_BRAND_NEW_35]:
        buyer_cid = "COMP-ULUWATU" if is_uluwatu else "COMP-BALI-HORIZON"
        buyer_name = "Uluwatu Cliff Villas" if is_uluwatu else "Bali Horizon Hospitality Group"
        creator_uid = "USR-RINA" if is_uluwatu else "USR-SINTA"
        location = "Uluwatu, Bali" if is_uluwatu else "Canggu, Bali"
        rfq_id = f"RFQ-ITEM-{num:02d}"

        quotes = []
        for oidx, (scid, sname, prod, pack, price, tax_m, ship, moq, lead_d, src) in enumerate(raw_offers, start=1):
            cat_id = None
            if scid == "COMP-BALI-HORIZON" and num == 99:
                cat_id = "SUP-BH-076"
            elif scid == "COMP-BALI-HORIZON" and num == 100:
                cat_id = "SUP-BH-077"
            quotes.append(
                _mk_quote(
                    f"QT-ITEM-{num:02d}-{oidx:02d}",
                    scid,
                    sname,
                    "USR-SINTA" if scid == "COMP-BALI-HORIZON" else creator_uid,
                    prod,
                    pack,
                    price,
                    img_url,
                    source=src,
                    tax_mode=tax_m,
                    shipping_fee_idr=ship,
                    moq_packs=moq,
                    lead_time_days=lead_d,
                    catalog_id=cat_id,
                    created_at=f"2026-12-17T09:{(num % 60):02d}:00+07:00",
                )
            )

        is_awarded = num in (73, 74, 75, 99, 100)
        rfq_obj: dict[str, Any] = {
            "rfq_id": rfq_id,
            "buyer_company_id": buyer_cid,
            "buyer_company_name": buyer_name,
            "created_by_user_id": creator_uid,
            "property_unit": prop_unit,
            "delivery_location": location,
            "due_label": "Awarded" if is_awarded else f"Open · {2 + (num % 4)} days left",
            "closes_at": _past_iso(days=1) if is_awarded else _future_iso(days=2 + (num % 4)),
            "category": category,
            "status": "AWARDED" if is_awarded else "OPEN",
            "image_url": img_url,
            "created_at": _past_iso(days=3) if is_awarded else f"2026-12-17T08:{(num % 60):02d}:00+07:00",
            "client_item": {
                "name": client_name,
                "unit": client_unit,
                "quantity": qty,
                "current_price": client_price,
            },
            "quotes": quotes,
        }
        if is_awarded and quotes:
            win = quotes[0]
            rfq_obj["awarded_supplier_name"] = win["supplier_name"]
            rfq_obj["awarded_quote_id"] = win["quote_id"]
            rfq_obj["awarded_supplier_company_id"] = win["supplier_company_id"]
            rfq_obj["award_reason"] = "Best landed net unit price & H+1 cold-chain reliability"
            rfq_obj["awarded_at"] = _past_iso(days=1, hours=4)

        rfqs.append(rfq_obj)

    return rfqs
