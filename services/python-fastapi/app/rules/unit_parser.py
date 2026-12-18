from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from app.domain.models import UnitAST

# Water context words where Indonesian "1 galon" = 19 L (Aqua/Cleo/Le Minerale/Vit)
_WATER_CONTEXT_RE = re.compile(
    r"\b(air\s*mineral|mineral\s*water|aqua|cleo|vit|le\s*minerale|pristine|amidis|drinking\s*water)\b",
    re.IGNORECASE,
)

# Tableware / empty vessel items where "350 ml" is container capacity, NOT liquid volume
_TABLEWARE_OR_VESSEL_RE = re.compile(
    r"\b(glass|gelas|cup|mug|bowl|plate|piring|pitcher|jug|tumbler|jar|"
    r"kantong\s+sampah|garbage\s+bag|trash\s+bag|plastic\s+bag)\b",
    re.IGNORECASE,
)

# Non-convertible physical specifications (must NOT be parsed as mass/volume conversions)
_CUP_OZ_RE = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(?:fl\.?\s*)?oz\b", re.IGNORECASE)
_GSM_RE = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*gsm\b", re.IGNORECASE)
_PLY_RE = re.compile(r"\b(\d+)\s*-?\s*ply\b", re.IGNORECASE)

# Units and their exact Decimal multipliers into base units (g, ml, pcs)
MASS_UNITS: dict[str, Decimal] = {
    "mg": Decimal("0.001"),
    "miligram": Decimal("0.001"),
    "g": Decimal("1"),
    "gr": Decimal("1"),
    "grm": Decimal("1"),
    "gram": Decimal("1"),
    "grams": Decimal("1"),
    "ons": Decimal("100"),  # Indonesian metric ons = 100g!
    "kg": Decimal("1000"),
    "kgs": Decimal("1000"),
    "kilo": Decimal("1000"),
    "kilogram": Decimal("1000"),
    "kilograms": Decimal("1000"),
    "kwintal": Decimal("100000"),
    "kuintal": Decimal("100000"),
    "ton": Decimal("1000000"),
    "lb": Decimal("453.59237"),
    "lbs": Decimal("453.59237"),
}

VOLUME_UNITS: dict[str, Decimal] = {
    "ml": Decimal("1"),
    "cc": Decimal("1"),
    "milliliter": Decimal("1"),
    "mililiter": Decimal("1"),
    "cl": Decimal("10"),
    "dl": Decimal("100"),
    "l": Decimal("1000"),
    "lt": Decimal("1000"),
    "ltr": Decimal("1000"),
    "liter": Decimal("1000"),
    "liters": Decimal("1000"),
    "litre": Decimal("1000"),
    "litres": Decimal("1000"),
}

COUNT_UNITS: dict[str, Decimal] = {
    "pcs": Decimal("1"),
    "pc": Decimal("1"),
    "piece": Decimal("1"),
    "pieces": Decimal("1"),
    "buah": Decimal("1"),
    "bh": Decimal("1"),
    "biji": Decimal("1"),
    "butir": Decimal("1"),
    "unit": Decimal("1"),
    "btl": Decimal("1"),
    "botol": Decimal("1"),
    "bottle": Decimal("1"),
    "bottles": Decimal("1"),
    "klg": Decimal("1"),
    "kaleng": Decimal("1"),
    "can": Decimal("1"),
    "cans": Decimal("1"),
    "sct": Decimal("1"),
    "sachet": Decimal("1"),
    "sachets": Decimal("1"),
    "kapsul": Decimal("1"),
    "capsule": Decimal("1"),
    "capsules": Decimal("1"),
    "tab": Decimal("1"),
    "tablet": Decimal("1"),
    "bar": Decimal("1"),
    "stick": Decimal("1"),
    "lbr": Decimal("1"),
    "lembar": Decimal("1"),
    "sheet": Decimal("1"),
    "sheets": Decimal("1"),
    "roll": Decimal("1"),
    "rolls": Decimal("1"),
    "gulung": Decimal("1"),
    "teabag": Decimal("1"),
    "teabags": Decimal("1"),
    "bag": Decimal("1"),
    "bags": Decimal("1"),
    "pasang": Decimal("2"),
    "pair": Decimal("2"),
    "pairs": Decimal("2"),
    "lusin": Decimal("12"),
    "lsn": Decimal("12"),
    "doz": Decimal("12"),
    "dozen": Decimal("12"),
    "kodi": Decimal("20"),
    "gross": Decimal("144"),
    "gros": Decimal("144"),
    "rim": Decimal("500"),
    "ream": Decimal("500"),
}

CONTAINER_WORDS = {
    "dus", "karton", "ctn", "carton", "krat", "crate", "pak", "pack", "pck", "box", "kotak",
    "tray", "ikat", "bal", "karung", "sak", "sack", "jerigen", "jerrycan",
    "jrg", "pail", "ember", "drum", "slop", "papan", "bungkus", "bks",
    "kantong", "pouch", "toples", "galon", "gallon", "tetrapak", "blok", "block",
}

_ALL_MEASURE_UNIT_NAMES = sorted(
    list(MASS_UNITS.keys()) + list(VOLUME_UNITS.keys()), key=len, reverse=True
)
_ALL_COUNT_UNIT_NAMES = sorted(list(COUNT_UNITS.keys()), key=len, reverse=True)
_ALL_UNIT_NAMES = sorted(
    list(MASS_UNITS.keys()) + list(VOLUME_UNITS.keys()) + list(COUNT_UNITS.keys()),
    key=len,
    reverse=True,
)
_CONTAINER_ALT = "|".join(sorted(CONTAINER_WORDS, key=len, reverse=True))
_MEASURE_ALT = "|".join(_ALL_MEASURE_UNIT_NAMES)
_COUNT_ALT = "|".join(_ALL_COUNT_UNIT_NAMES)
_ANY_UNIT_ALT = "|".join(_ALL_UNIT_NAMES)

_NUM = r"\d+(?:[.,]\d+)?"

# Pattern 1: Nested compound "dus isi 24 kaleng @ 330ml" / "isi 12 botol @ 500 ml"
_NESTED_AT_RE = re.compile(
    rf"(?:(?:{_CONTAINER_ALT})\s+)?(?:isi\s+)?(?P<cnt>{_NUM})\s*"
    rf"(?:{_COUNT_ALT}|{_CONTAINER_ALT})?\s*(?:@|x|×|\*)\s*"
    rf"(?P<size>{_NUM})\s*(?P<unit>{_MEASURE_ALT})\b",
    re.IGNORECASE,
)

# Pattern 2: Compact multiplicative "12x1L", "24 x 330 ml", "48x370gr"
_MULT_RE = re.compile(
    rf"\b(?P<cnt>{_NUM})\s*(?:x|×|\*)\s*(?P<size>{_NUM})\s*(?P<unit>{_MEASURE_ALT})\b",
    re.IGNORECASE,
)

# Pattern 3: Anti-double-count parenthetical restatement e.g. "2 lusin (24 pcs)", "rim (500 lembar)"
_PAREN_EQUIV_RE = re.compile(
    rf"\b(?:(?P<q1>{_NUM})\s*)?(?P<u1>{_COUNT_ALT})\s*\(\s*(?P<q2>{_NUM})\s*(?P<u2>{_COUNT_ALT})\s*\)",
    re.IGNORECASE,
)

# Pattern 4: Explicit container + count e.g. "pack 50 pcs", "dus isi 24 botol", "box 100 teabags"
_CONTAINER_COUNT_RE = re.compile(
    rf"\b(?:{_CONTAINER_ALT})\s*(?:isi\s*)?(?P<qty>{_NUM})\s*(?P<unit>{_COUNT_ALT})\b",
    re.IGNORECASE,
)

# Pattern 4B: Explicit container + "isi N" without trailing unit (e.g. "pak isi 100", "dus isi 24", "box isi 50")
_CONTAINER_ISI_COUNT_RE = re.compile(
    rf"\b(?:{_CONTAINER_ALT})\s+isi\s+(?P<qty>{_NUM})\b(?!\s*(?:{_MEASURE_ALT}|{_COUNT_ALT}))",
    re.IGNORECASE,
)

# Pattern 4C: Explicit tray count (e.g. "tray 30" = 30 eggs/units; bare "1 tray" stays CONTAINER_UNKNOWN)
_TRAY_COUNT_RE = re.compile(
    rf"\btray\s+(?P<qty>\d+)\b(?!\s*(?:{_MEASURE_ALT}|{_COUNT_ALT}))",
    re.IGNORECASE,
)

# Pattern 5: Galon explicit
_GALON_RE = re.compile(rf"\b(?P<qty>{_NUM})?\s*(?P<unit>galon|gallon)\b", re.IGNORECASE)

# Pattern 6: Single measurement (MASS or VOLUME) — prefer measure over loose count
_SINGLE_MEASURE_RE = re.compile(
    rf"\b(?P<qty>{_NUM})\s*(?P<unit>{_MEASURE_ALT})\b",
    re.IGNORECASE,
)

# Pattern 7: Single count unit (e.g. "100 pcs", "1 rim", "2 lusin", "250 lembar", "10 roll")
_SINGLE_COUNT_RE = re.compile(
    rf"\b(?P<qty>{_NUM})\s*(?P<unit>{_COUNT_ALT})\b",
    re.IGNORECASE,
)

# Pattern 8: Bare unit without leading number (e.g. "kg", "L", "pcs", "rim")
_BARE_UNIT_RE = re.compile(rf"^\s*(?P<unit>{_ANY_UNIT_ALT})\s*$", re.IGNORECASE)

# Pattern 9: Unknown container (e.g. "1 dus", "1 tray", "1 pak", "karton")
_UNKNOWN_CONTAINER_RE = re.compile(
    rf"\b(?:{_NUM}\s*)?(?P<container>{_CONTAINER_ALT})\b",
    re.IGNORECASE,
)


def _dec_str(val: Decimal) -> str:
    s = format(val.normalize(), "f")
    return s[:-2] if s.endswith(".0") else s


def parse_indonesian_number(raw: str) -> Decimal:
    """
    Parse Indonesian / international numbers safely:
      - "1,5" -> 1.5
      - "2,27" -> 2.27
      - "1.000" -> 1000 (thousands separator if 3 digits after dot)
      - "1.5" -> 1.5
    """
    s = raw.strip()
    if "," in s and "." in s:
        # e.g. 1.250,50 -> 1250.50
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts) == 2 and len(parts[1]) == 3 and len(parts[0]) >= 1 and parts[0] != "0":
            # Ambiguous 1,000 -> 1000
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    elif "." in s:
        parts = s.split(".")
        if len(parts) == 2 and len(parts[1]) == 3 and parts[0] != "0":
            # Indonesian thousands dot like "1.000 ml"
            s = s.replace(".", "")
    try:
        return Decimal(s)
    except InvalidOperation:
        return Decimal("1")


def extract_non_convertible_specs(text: str) -> dict[str, str]:
    specs: dict[str, str] = {}
    if not text:
        return specs
    m_gsm = _GSM_RE.search(text)
    if m_gsm:
        specs["gsm"] = f"{m_gsm.group(1).replace(',', '.')}gsm"
    m_ply = _PLY_RE.search(text)
    if m_ply:
        specs["ply"] = f"{m_ply.group(1)}ply"
    m_oz = _CUP_OZ_RE.search(text)
    if m_oz:
        specs["cup_oz"] = f"{m_oz.group(1).replace(',', '.')}oz"
    return specs


def _dim_for_unit(unit_lower: str) -> tuple[str, str, Decimal] | None:
    if unit_lower in MASS_UNITS:
        return ("MASS", "g", MASS_UNITS[unit_lower])
    if unit_lower in VOLUME_UNITS:
        return ("VOLUME", "ml", VOLUME_UNITS[unit_lower])
    if unit_lower in COUNT_UNITS:
        return ("COUNT", "pcs", COUNT_UNITS[unit_lower])
    return None


def _parse_single_text(
    text: str,
    context_name: str,
    source: str,
    specs: dict[str, str],
) -> UnitAST | None:
    s = (text or "").strip()
    if not s:
        return None

    # Normalize leading "per <unit>" (e.g. "per liter" -> "1 liter", "per ons" -> "1 ons", "per kapsul" -> "1 kapsul")
    cleaned = re.sub(r"^\s*per\s+", "1 ", s, flags=re.IGNORECASE)
    # Strip non-convertible spec tokens (like "600gsm", "12oz", "90x120cm", "80x100") so regex doesn't misread them
    cleaned = re.sub(r"\b\d+\s*[x×]\s*\d+\s*(?:cm|mm|m)?\b(?!\s*(?:g|gr|gram|kg|ml|l|liter)\b)", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b\d+(?:[.,]\d+)?\s*(?:gsm|oz|ply|cm|mm)\b", " ", cleaned, flags=re.IGNORECASE)
    # Strip stainless steel grade like "18/10" or shrimp size "31/40"
    cleaned = re.sub(r"\b\d+\s*/\s*\d+\b", " ", cleaned)

    # 1. Nested compound "dus isi 24 kaleng @ 330ml"
    m = _NESTED_AT_RE.search(cleaned)
    if m:
        cnt = parse_indonesian_number(m.group("cnt"))
        size = parse_indonesian_number(m.group("size"))
        unit_info = _dim_for_unit(m.group("unit").lower())
        if unit_info:
            dim, base_u, mult = unit_info
            per_unit = size * mult
            total = cnt * per_unit
            return UnitAST(
                raw=s,
                dimension=dim,  # type: ignore[arg-type]
                base_qty=_dec_str(total),
                base_unit=base_u,  # type: ignore[arg-type]
                count_qty=_dec_str(cnt),
                per_unit_qty=_dec_str(per_unit),
                extracted_from=source,  # type: ignore[arg-type]
                non_convertible_specs=specs,
                notes=[f"nested_compound: {cnt} x {size}{m.group('unit')} = {total}{base_u}"],
            )

    # 2. Compact multiplicative "12x1L", "24x330ml"
    m = _MULT_RE.search(cleaned)
    if m:
        cnt = parse_indonesian_number(m.group("cnt"))
        size = parse_indonesian_number(m.group("size"))
        unit_info = _dim_for_unit(m.group("unit").lower())
        if unit_info:
            dim, base_u, mult = unit_info
            per_unit = size * mult
            total = cnt * per_unit
            return UnitAST(
                raw=s,
                dimension=dim,  # type: ignore[arg-type]
                base_qty=_dec_str(total),
                base_unit=base_u,  # type: ignore[arg-type]
                count_qty=_dec_str(cnt),
                per_unit_qty=_dec_str(per_unit),
                extracted_from=source,  # type: ignore[arg-type]
                non_convertible_specs=specs,
                notes=[f"compound_pack: {cnt}x{size}{m.group('unit')} = {total}{base_u}"],
            )

    # 3. Anti-double-count parenthetical restatement "2 lusin (24 pcs)", "rim (500 lembar)"
    m = _PAREN_EQUIV_RE.search(cleaned)
    if m:
        q1 = parse_indonesian_number(m.group("q1")) if m.group("q1") else Decimal("1")
        u1 = _dim_for_unit(m.group("u1").lower())
        q2 = parse_indonesian_number(m.group("q2"))
        u2 = _dim_for_unit(m.group("u2").lower())
        if u1 and u2:
            val1 = q1 * u1[2]
            val2 = q2 * u2[2]
            if val1 == val2:
                return UnitAST(
                    raw=s,
                    dimension="COUNT",
                    base_qty=_dec_str(val1),
                    base_unit="pcs",
                    extracted_from=source,  # type: ignore[arg-type]
                    non_convertible_specs=specs,
                    notes=[f"anti_double_count_restatement: {q1} {m.group('u1')} == {q2} {m.group('u2')} = {val1} pcs"],
                )

    # 4. Single physical measurement (MASS or VOLUME) — prioritized over generic container words
    m = _SINGLE_MEASURE_RE.search(cleaned)
    if m:
        qty = parse_indonesian_number(m.group("qty"))
        unit_info = _dim_for_unit(m.group("unit").lower())
        if unit_info:
            dim, base_u, mult = unit_info
            total = qty * mult
            return UnitAST(
                raw=s,
                dimension=dim,  # type: ignore[arg-type]
                base_qty=_dec_str(total),
                base_unit=base_u,  # type: ignore[arg-type]
                extracted_from=source,  # type: ignore[arg-type]
                non_convertible_specs=specs,
                notes=[f"single_measure: {qty}{m.group('unit')} = {total}{base_u}"],
            )

    # 5. Galon contextual check (Water = 19L, Chemical/Oil/Soap = CONTAINER_UNKNOWN!)
    m_gal = _GALON_RE.search(cleaned)
    if m_gal:
        qty = parse_indonesian_number(m_gal.group("qty")) if m_gal.group("qty") else Decimal("1")
        if _WATER_CONTEXT_RE.search(f"{context_name} {s}"):
            total = qty * Decimal("19000")
            return UnitAST(
                raw=s,
                dimension="VOLUME",
                base_qty=_dec_str(total),
                base_unit="ml",
                extracted_from=source,  # type: ignore[arg-type]
                non_convertible_specs=specs,
                notes=[f"water_galon_19L: {qty} galon = {total}ml"],
            )
        return UnitAST(
            raw=s,
            dimension="CONTAINER_UNKNOWN",
            base_qty=None,
            base_unit=None,
            extracted_from=source,  # type: ignore[arg-type]
            container_word="galon",
            non_convertible_specs=specs,
            notes=["ambiguous_non_water_galon: varies between 3.785L / 4L / 5L / 19L"],
        )

    # 6. Container + explicit count ("pack 50 pcs", "box 100 teabags", "dus isi 24 botol")
    m = _CONTAINER_COUNT_RE.search(cleaned)
    if m:
        qty = parse_indonesian_number(m.group("qty"))
        unit_info = _dim_for_unit(m.group("unit").lower())
        if unit_info:
            total = qty * unit_info[2]
            return UnitAST(
                raw=s,
                dimension="COUNT",
                base_qty=_dec_str(total),
                base_unit="pcs",
                extracted_from=source,  # type: ignore[arg-type]
                non_convertible_specs=specs,
                notes=[f"container_count: {qty} {m.group('unit')} = {total} pcs"],
            )

    # 6B. Container + "isi N" without trailing unit ("pak isi 100", "dus isi 24", "box isi 50")
    m = _CONTAINER_ISI_COUNT_RE.search(cleaned)
    if m:
        qty = parse_indonesian_number(m.group("qty"))
        return UnitAST(
            raw=s,
            dimension="COUNT",
            base_qty=_dec_str(qty),
            base_unit="pcs",
            extracted_from=source,  # type: ignore[arg-type]
            non_convertible_specs=specs,
            notes=[f"container_isi_count: {qty} pcs"],
        )

    # 6C. Explicit tray count ("tray 30")
    m = _TRAY_COUNT_RE.search(cleaned)
    if m:
        qty = parse_indonesian_number(m.group("qty"))
        return UnitAST(
            raw=s,
            dimension="COUNT",
            base_qty=_dec_str(qty),
            base_unit="pcs",
            extracted_from=source,  # type: ignore[arg-type]
            non_convertible_specs=specs,
            notes=[f"tray_count: {qty} pcs"],
        )

    # 7. Single count unit ("250 lembar", "1 rim", "10 roll", "1 pcs", "100 pcs")
    m = _SINGLE_COUNT_RE.search(cleaned)
    if m:
        qty = parse_indonesian_number(m.group("qty"))
        unit_info = _dim_for_unit(m.group("unit").lower())
        if unit_info:
            total = qty * unit_info[2]
            return UnitAST(
                raw=s,
                dimension="COUNT",
                base_qty=_dec_str(total),
                base_unit="pcs",
                extracted_from=source,  # type: ignore[arg-type]
                non_convertible_specs=specs,
                notes=[f"single_count: {qty} {m.group('unit')} = {total} pcs"],
            )

    # 8. Bare unit ("kg", "L", "pcs", "rim")
    m = _BARE_UNIT_RE.match(cleaned)
    if m:
        unit_info = _dim_for_unit(m.group("unit").lower())
        if unit_info:
            dim, base_u, mult = unit_info
            return UnitAST(
                raw=s,
                dimension=dim,  # type: ignore[arg-type]
                base_qty=_dec_str(mult),
                base_unit=base_u,  # type: ignore[arg-type]
                extracted_from=source,  # type: ignore[arg-type]
                non_convertible_specs=specs,
                notes=[f"bare_unit: 1 {m.group('unit')} = {mult}{base_u}"],
            )

    # 9. Unknown container without explicit contents ("1 dus", "1 tray", "1 pak", "1 ikat", "1 karton")
    m = _UNKNOWN_CONTAINER_RE.search(cleaned)
    if m:
        cw = m.group("container").lower()
        return UnitAST(
            raw=s,
            dimension="CONTAINER_UNKNOWN",
            base_qty=None,
            base_unit=None,
            extracted_from=source,  # type: ignore[arg-type]
            container_word=cw,
            non_convertible_specs=specs,
            notes=[f"unknown_container: '{cw}' has no explicit inner quantity or size"],
        )

    return None


def parse_client_unit(name: str, unit_str: str) -> UnitAST:
    specs = extract_non_convertible_specs(f"{name} {unit_str}")
    ast = _parse_single_text(unit_str, name, "client_unit", specs)
    name_ast = _parse_single_text(name, name, "product_name", specs)
    is_tableware = bool(_TABLEWARE_OR_VESSEL_RE.search(name))

    if ast is not None:
        # If client_unit is a bare container ("box", "pack") and client_item name carries exact spec
        # (e.g. "Creamer Max (box 50 x 3 gr)"), use the explicit size from name!
        if ast.dimension == "CONTAINER_UNKNOWN" and name_ast and name_ast.dimension != "CONTAINER_UNKNOWN":
            return name_ast
        # If client_unit is a single drink/food vessel ("can", "bottle", "botol", "kaleng", "pouch", "sachet")
        # and item name carries exact volume/mass (e.g. "Soda water Polaris 330 ml", "can"), combine!
        bare_u = unit_str.strip().lower()
        single_drink_vessels = {"can", "kaleng", "bottle", "botol", "btl", "pouch", "sachet"}
        if (
            not is_tableware
            and ast.dimension == "COUNT"
            and bare_u in single_drink_vessels
            and name_ast
            and name_ast.dimension in ("MASS", "VOLUME")
        ):
            per_unit = name_ast.base_qty_decimal
            if per_unit is not None:
                return UnitAST(
                    raw=f"{unit_str} | {name}",
                    dimension=name_ast.dimension,
                    base_qty=_dec_str(per_unit),
                    base_unit=name_ast.base_unit,
                    count_qty="1",
                    per_unit_qty=_dec_str(per_unit),
                    extracted_from="combined",
                    non_convertible_specs=specs,
                    notes=[f"client_vessel_and_name: 1 {bare_u} = {per_unit}{name_ast.base_unit}"],
                )
        return ast
    # Fallback: inspect product name if unit_str was empty/generic
    if name_ast is not None:
        return name_ast
    return UnitAST(
        raw=unit_str,
        dimension="CONTAINER_UNKNOWN",
        base_qty=None,
        base_unit=None,
        extracted_from="client_unit",
        container_word=unit_str.strip().lower() or "unit",
        non_convertible_specs=specs,
        notes=["unrecognized_client_unit"],
    )


def parse_supplier_unit(product_name: str, pack_description: str) -> UnitAST:
    specs = extract_non_convertible_specs(f"{product_name} {pack_description}")

    pack_ast = _parse_single_text(pack_description, product_name, "pack_description", specs)
    name_ast = _parse_single_text(product_name, product_name, "product_name", specs)
    is_tableware = bool(_TABLEWARE_OR_VESSEL_RE.search(product_name))

    # Case A: pack_description has explicit MASS/VOLUME measurement -> use it directly
    if pack_ast and pack_ast.dimension in ("MASS", "VOLUME"):
        return pack_ast

    # Case B: pack_description is COUNT (e.g. "dus isi 12 botol", "box isi 50", "dus isi 24")
    # AND product_name has item size (e.g. "Cuka beras 600 ml", "Max Creamer sachet 3 gr")
    # Do NOT merge volume capacity for tableware/empty vessels (e.g. "Gelas kaca 350 ml", "per pcs")!
    if (
        not is_tableware
        and pack_ast
        and pack_ast.dimension == "COUNT"
        and name_ast
        and name_ast.dimension in ("MASS", "VOLUME")
    ):
        cnt = pack_ast.base_qty_decimal or Decimal("1")
        per_unit = name_ast.base_qty_decimal
        if per_unit is not None:
            total = cnt * per_unit
            return UnitAST(
                raw=f"{pack_description} | {product_name}",
                dimension=name_ast.dimension,
                base_qty=_dec_str(total),
                base_unit=name_ast.base_unit,
                count_qty=_dec_str(cnt),
                per_unit_qty=_dec_str(per_unit),
                extracted_from="combined",
                non_convertible_specs=specs,
                notes=[f"combined_pack_and_name: {cnt} x {per_unit}{name_ast.base_unit} = {total}{name_ast.base_unit}"],
            )

    # Case C: pack_description is purely a container word ("1 dus", "1 tray", "1 pak", "1 karton", "1 galon")
    # ZERO-SILENT-GUESS RULE:
    #   - Outer shipping cartons ("dus", "karton", "krat", "tray", "box", "ikat") NEVER inherit single-item size from product_name
    #     (e.g. "Aqua 600ml" + "1 dus" stays CONTAINER_UNKNOWN because bottle count per dus is unstated!).
    #   - Primary retail/bulk single packs ("1 pak", "1 botol", "1 pouch", "1 sak", "1 karung", "1 galon") inherit explicit
    #     weight/volume stated in product_name (e.g. "Maizena Honig 1 kg" + "1 pak" -> 1 kg; "Gulaku 1 kg" + "1 pak" -> 1 kg).
    primary_pack_words = {
        "botol", "btl", "bottle", "pouch", "kaleng", "can", "tetrapak",
        "blok", "block", "bag", "pak", "pack", "pck", "sak", "sack",
        "karung", "galon", "gallon", "jerigen", "jerrycan", "jrg", "bungkus", "bks",
    }
    if pack_ast and pack_ast.dimension == "CONTAINER_UNKNOWN":
        if (
            not is_tableware
            and pack_ast.container_word in primary_pack_words
            and name_ast
            and name_ast.dimension in ("MASS", "VOLUME")
        ):
            return name_ast
        return pack_ast

    if pack_ast is not None:
        return pack_ast
    if name_ast is not None:
        return name_ast

    return UnitAST(
        raw=pack_description or product_name,
        dimension="CONTAINER_UNKNOWN",
        base_qty=None,
        base_unit=None,
        extracted_from="pack_description",
        container_word=(pack_description or "pack").strip().lower(),
        non_convertible_specs=specs,
        notes=["no_parseable_unit_in_offer"],
    )
