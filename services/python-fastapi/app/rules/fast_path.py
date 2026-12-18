from __future__ import annotations

import hashlib
import re
from app.domain.models import ClientItemInput, SemanticVerdict, SupplierOfferInput, UnitAST

# Indonesian <-> English hospitality procurement synonym normalization
_SYNONYMS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bmigor\b", re.I), "minyak goreng"),
    (re.compile(r"\bcooking\s*oil\b", re.I), "minyak goreng"),
    (re.compile(r"\blkk\b", re.I), "lee kum kee"),
    (re.compile(r"\bevoo\b", re.I), "extra virgin olive oil"),
    (re.compile(r"\bminyak\s+zaitun\b", re.I), "olive oil"),
    (re.compile(r"\bskm\b", re.I), "susu kental manis"),
    (re.compile(r"\bkkm\b", re.I), "susu kental manis"),
    (re.compile(r"\bkrimer\s+kental\s+manis\b", re.I), "susu kental manis"),
    (re.compile(r"\bsweetened\s+condensed\s+milk\b", re.I), "susu kental manis"),
    (re.compile(r"\boyster\s+sauce\b", re.I), "saus tiram"),
    (re.compile(r"\bsweet\s+soy\s+sauce\b", re.I), "kecap manis"),
    (re.compile(r"\bmentega\s+tawar\b", re.I), "unsalted butter"),
    (re.compile(r"\bmentega\b", re.I), "butter"),
    (re.compile(r"\bkeju\b", re.I), "cheese"),
    (re.compile(r"\bmozzarella\b", re.I), "mozzarella"),
    (re.compile(r"\bgula\s+pasir\b", re.I), "white sugar"),
    (re.compile(r"\btisu\s+wajah\b", re.I), "facial tissue"),
    (re.compile(r"\bsabun\s+cuci\s+piring\b", re.I), "dishwashing liquid"),
    (re.compile(r"\bdada\s+ayam\b", re.I), "chicken breast"),
    (re.compile(r"\bpaha\s+ayam\b", re.I), "chicken thigh"),
    (re.compile(r"\bbiji\s+kopi\b", re.I), "coffee bean"),
    (re.compile(r"\bsusu\s+segar\b", re.I), "fresh milk"),
    (re.compile(r"\bsusu\s+oat\b", re.I), "oat milk"),
    (re.compile(r"\bsantan\s+kelapa\b", re.I), "santan"),
    (re.compile(r"\bsirup\b", re.I), "syrup"),
    (re.compile(r"\bsendok\s+makan\b", re.I), "dinner spoon"),
    (re.compile(r"\bgarpu\s+makan\b", re.I), "dinner fork"),
    (re.compile(r"\bhanduk\s+mandi\b", re.I), "bath towel"),
    (re.compile(r"\bcabe\b", re.I), "cabai"),
    (re.compile(r"\btomat\s+merah\b", re.I), "red tomato"),
    (re.compile(r"\bjeruk\s+nipis\b", re.I), "lime"),
]

# Known Indonesian hospitality brands (for deterministic brand extraction & mismatch detection)
KNOWN_BRANDS: list[str] = [
    "oatside", "oatly", "greenfields", "diamond", "frisian flag", "carnation", "ultra",
    "anchor", "elle & vire", "bertolli", "borges", "bimoli", "tropical", "sunco", "sania",
    "bango", "abc", "indofood", "lee kum kee", "saori", "maestro", "kewpie", "kraft",
    "kara", "aqua", "equil", "cleo", "coca cola", "coca-cola", "schweppes", "monin",
    "davinci", "dilmah", "gulaku", "rose brand", "bogasari", "cakra kembar",
    "lamb weston", "mccain", "paseo", "sunlight", "super pell", "rinso", "lifebuoy",
    "paperone", "sinar dunia", "barilla", "la fonte",
]

# Mutually exclusive culinary/product contradictions -> Guaranteed 0-token "no"!
_HARD_CONTRADICTIONS: list[tuple[re.Pattern[str], re.Pattern[str], str]] = [
    (
        re.compile(r"\bkecap\s+manis\b", re.I),
        re.compile(r"\bkecap\s+asin\b", re.I),
        "Incompatible soy sauce variant: Kecap Manis (sweet) vs Kecap Asin (salty).",
    ),
    (
        re.compile(r"\b(uht|fresh\s*milk|full\s*cream)\b", re.I),
        re.compile(r"\b(susu\s+kental\s+manis|skm|condensed\s+milk)\b", re.I),
        "Different dairy product class: UHT/Fresh Milk vs Sweetened Condensed Milk (SKM).",
    ),
    (
        re.compile(r"\b(chicken\s+breast|dada|fillet)\b", re.I),
        re.compile(r"\b(karkas|carcass|whole\s+chicken|utuh)\b", re.I),
        "Different poultry cut/yield: Boneless Fillet vs Whole Carcass (Karkas).",
    ),
    (
        re.compile(r"\b(chicken\s+breast|dada)\b", re.I),
        re.compile(r"\b(chicken\s+thigh|paha)\b", re.I),
        "Different poultry cut: Chicken Breast (Dada) vs Chicken Thigh (Paha).",
    ),
    (
        re.compile(r"\barabica\b", re.I),
        re.compile(r"\brobusta\b", re.I),
        "Different coffee species: Arabica vs Robusta.",
    ),
    (
        re.compile(r"\bextra\s+virgin\b", re.I),
        re.compile(r"\bpomace\b", re.I),
        "Different olive oil grade: Extra Virgin Olive Oil vs Pomace Olive Oil.",
    ),
    (
        re.compile(r"\btenderloin\b", re.I),
        re.compile(r"\bstriploin\b|\bsirloin\b|\bribeye\b", re.I),
        "Different beef primal cut: Tenderloin vs Striploin/Sirloin/Ribeye.",
    ),
    (
        re.compile(r"\bsparkling\b", re.I),
        re.compile(r"\b(still|natural\s+still)\b", re.I),
        "Different water type: Sparkling vs Still water.",
    ),
    (
        re.compile(r"\b(regular|original)\b", re.I),
        re.compile(r"\b(zero\s*sugar|zero|diet|sugar\s*free)\b", re.I),
        "Different beverage formulation: Regular vs Zero Sugar/Diet.",
    ),
]

# Single-serve / guest-facing packaged beverages where individual vessel size or format (can vs PET) defines the SKU
_SINGLE_SERVE_BEV_RE = re.compile(
    r"\b(beer|bir|bintang|heineken|pilsener|lager|ale|stout|pocari|isotonic|"
    r"coca\s*cola|coke|sprite|fanta|pepsi|soda\s*water|tonic\s*water|ginger\s*ale|"
    r"polaris|schweppes|red\s*bull|energy\s*drink|sparkling\s*water|soft\s*drink)\b",
    re.I,
)
_INDIV_VOL_RE = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(ml|l|liter)\b", re.I)
_CAN_FORMAT_RE = re.compile(r"\b(can|cans|kaleng|klg)\b", re.I)
_BOTTLE_PET_FORMAT_RE = re.compile(r"\b(pet|bottle|bottles|botol|btl)\b", re.I)

# Processing form words where one side states it and the other doesn't -> ambiguous (unsure)
_GROUND_FORM_RE = re.compile(r"\b(bubuk|bubuk\s+halus|ground|fine\s+ground|powder)\b", re.I)
_WHOLE_BEAN_RE = re.compile(r"\b(whole\s*bean|biji\s+utuh|roasted\s+bean)\b", re.I)


def normalize_product_text(text: str) -> str:
    s = text.lower().strip()
    s = s.replace("coca-cola", "coca cola")
    for pattern, repl in _SYNONYMS:
        s = pattern.sub(repl, s)
    # Remove measurement tokens so name comparison compares product identity
    s = re.sub(r"\b\d+(?:[.,]\d+)?\s*(?:kg|gr|g|mg|ml|l|lt|ltr|liter|pcs|ons|oz|gsm)\b", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return " ".join(s.split())


def extract_brand(text: str) -> str | None:
    norm = normalize_product_text(text)
    for brand in sorted(KNOWN_BRANDS, key=len, reverse=True):
        b_norm = brand.replace("-", " ")
        if re.search(rf"\b{re.escape(b_norm)}\b", norm):
            return b_norm
    return None


def compute_pair_hash(
    client_item: ClientItemInput,
    offer: SupplierOfferInput,
    client_ast: UnitAST,
    supplier_ast: UnitAST,
) -> str:
    c_norm = normalize_product_text(client_item.name)
    s_norm = normalize_product_text(offer.product_name)
    c_specs = ",".join(f"{k}={v}" for k, v in sorted(client_ast.non_convertible_specs.items()))
    s_specs = ",".join(f"{k}={v}" for k, v in sorted(supplier_ast.non_convertible_specs.items()))
    sig = f"{c_norm}|{c_specs}||{s_norm}|{s_specs}"
    return hashlib.sha256(sig.encode("utf-8")).hexdigest()[:32]


def evaluate_fast_path(
    client_item: ClientItemInput,
    offer: SupplierOfferInput,
    client_ast: UnitAST,
    supplier_ast: UnitAST,
) -> SemanticVerdict | None:
    """
    0-Token Deterministic Fast Path:
      1. Non-convertible spec mismatches (cup oz, towel/paper gsm, ply) -> instant 'no'
      2. Hard culinary/product contradictions (Manis vs Asin, UHT vs SKM, Arabica vs Robusta, etc.) -> instant 'no'
      3. Branded client item vs explicitly different known brand -> instant 'unsure' + different_brand + 1 question
      4. High-confidence exact normalized name match (same brand & no processing form conflict) -> instant 'yes'
    Returns None when nuanced semantic judgment is required from the LLM.
    """
    c_norm = normalize_product_text(client_item.name)
    s_norm = normalize_product_text(offer.product_name)

    # 1. Non-convertible physical specification mismatch (e.g. 12oz vs 8oz cup, 600gsm vs 300gsm towel, 80gsm vs 70gsm paper)
    for spec_key in ("cup_oz", "gsm", "ply"):
        c_val = client_ast.non_convertible_specs.get(spec_key)
        s_val = supplier_ast.non_convertible_specs.get(spec_key)
        if c_val and s_val and c_val != s_val:
            return SemanticVerdict(
                match="no",
                reason=f"Incompatible physical specification ({spec_key}): client requires {c_val}, supplier offers {s_val}.",
                different_size_spec=(spec_key == "cup_oz"),
                source="deterministic_spec_guard",
                confidence=1.0,
            )

    # 1B. Single-serve packaged beverage portion size / format mismatch (e.g. Beer 330ml vs 620ml, Pocari can 330ml vs PET 500ml)
    c_full_txt = f"{client_item.name} {client_item.unit}"
    s_full_txt = f"{offer.product_name} {offer.pack_description}"
    if _SINGLE_SERVE_BEV_RE.search(c_full_txt) or _SINGLE_SERVE_BEV_RE.search(s_full_txt):
        cm = _INDIV_VOL_RE.search(client_item.name) or _INDIV_VOL_RE.search(client_item.unit)
        sm = _INDIV_VOL_RE.search(offer.product_name)
        if cm and sm:
            c_v = float(cm.group(1).replace(",", ".")) * (1000.0 if cm.group(2).lower().startswith("l") else 1.0)
            s_v = float(sm.group(1).replace(",", ".")) * (1000.0 if sm.group(2).lower().startswith("l") else 1.0)
            if abs(c_v - s_v) > 1.0:
                return SemanticVerdict(
                    match="no",
                    reason=(
                        f"Different single-serve beverage portion size ({int(c_v)} ml vs {int(s_v)} ml) — "
                        f"guest-facing bottles/cans of different serving sizes are not interchangeable."
                    ),
                    different_size_spec=True,
                    source="deterministic_portion_size_guard",
                    confidence=0.99,
                )
        c_is_can = bool(_CAN_FORMAT_RE.search(c_full_txt))
        s_is_pet_or_btl = bool(_BOTTLE_PET_FORMAT_RE.search(offer.product_name))
        c_is_pet_or_btl = bool(_BOTTLE_PET_FORMAT_RE.search(c_full_txt))
        s_is_can = bool(_CAN_FORMAT_RE.search(offer.product_name))
        if (c_is_can and s_is_pet_or_btl) or (c_is_pet_or_btl and s_is_can):
            return SemanticVerdict(
                match="no",
                reason="Different single-serve beverage container format (can vs bottle/PET) — not interchangeable for guest service.",
                different_size_spec=True,
                source="deterministic_portion_format_guard",
                confidence=0.98,
            )

    # 2. Hard product/variant contradictions
    for pat_a, pat_b, reason in _HARD_CONTRADICTIONS:
        if (pat_a.search(c_norm) and pat_b.search(s_norm)) or (pat_b.search(c_norm) and pat_a.search(s_norm)):
            return SemanticVerdict(
                match="no",
                reason=reason,
                source="deterministic_contradiction_guard",
                confidence=1.0,
            )

    # 3. Processing form conflict (e.g. coffee: client doesn't state ground vs whole, supplier explicitly says "Bubuk Halus")
    c_ground = bool(_GROUND_FORM_RE.search(client_item.name))
    s_ground = bool(_GROUND_FORM_RE.search(offer.product_name))
    c_whole = bool(_WHOLE_BEAN_RE.search(client_item.name))
    s_whole = bool(_WHOLE_BEAN_RE.search(offer.product_name))
    if (c_whole and s_ground) or (c_ground and s_whole):
        return SemanticVerdict(
            match="no",
            reason="Incompatible coffee form: whole beans vs ground powder.",
            source="deterministic_form_guard",
            confidence=0.98,
        )
    if s_ground and not c_ground and ("kopi" in c_norm or "coffee" in c_norm):
        return SemanticVerdict(
            match="unsure",
            reason="Supplier specifies fine ground coffee ('Bubuk Halus'), whereas client did not specify whole bean vs ground.",
            clarification_question=f"Should '{client_item.name}' be fine ground coffee (matching '{offer.product_name}') or whole beans?",
            source="deterministic_form_ambiguity",
            confidence=0.95,
        )

    # 4. Brand mismatch check (Client explicitly named Brand A, Supplier explicitly named Brand B)
    c_brand = extract_brand(client_item.name)
    s_brand = extract_brand(offer.product_name)
    if c_brand and s_brand and c_brand != s_brand:
        # Make sure core product isn't completely different (let LLM confirm if core tokens share nothing)
        c_tokens = set(c_norm.split()) - set(c_brand.split())
        s_tokens = set(s_norm.split()) - set(s_brand.split())
        overlap = c_tokens & s_tokens
        if overlap:
            return SemanticVerdict(
                match="unsure",
                reason=f"Same product category, but client specified brand '{c_brand.title()}' while supplier quoted '{s_brand.title()}'.",
                different_brand=True,
                clarification_question=f"Is substituting brand {c_brand.title()} with {s_brand.title()} acceptable for '{client_item.name}'?",
                source="deterministic_brand_guard",
                confidence=0.95,
            )

    # 4B. Returnable 19 L mineral water gallon brand-deposit guard:
    # When client requests generic mineral water gallon without brand, branded gallon exchange (Aqua/Cleo/Vit) requires confirmation.
    if (
        not c_brand
        and s_brand in {"aqua", "cleo", "equil", "vit", "le minerale", "pristine", "amidis"}
        and re.search(r"\b(galon|gallon)\b", f"{client_item.name} {client_item.unit} {offer.product_name} {offer.pack_description}", re.I)
        and re.search(r"\b(mineral\s*water|air\s*mineral|drinking\s*water)\b", client_item.name, re.I)
    ):
        return SemanticVerdict(
            match="unsure",
            reason=f"Client did not specify a brand for 19 L mineral water gallon, while supplier quoted '{s_brand.title()}' (returnable gallon deposits and pricing vary by brand).",
            different_brand=True,
            clarification_question=f"Does the client buy {s_brand.title()}, or another brand?",
            source="deterministic_water_gallon_brand_guard",
            confidence=0.95,
        )

    # 5. Exact / near-exact normalized token identity (0-token fast path!)
    c_tokens_all = set(c_norm.split())
    s_tokens_all = set(s_norm.split())
    if c_tokens_all and s_tokens_all:
        if c_norm == s_norm:
            return SemanticVerdict(
                match="yes",
                reason="Exact normalized product identity match (0-token deterministic fast path).",
                source="deterministic_exact_match",
                confidence=1.0,
            )
        # Subset match when brand is identical (or client is generic & supplier adds brand/packaging words)
        filler = {"lokal", "segar", "fresh", "asli", "spesial", "special", "original", "regular", "premium", "super", "refill", "professional", "oat", "milk", "sauce", "can", "botol", "pack", "bag"}
        c_core = c_tokens_all - filler
        s_core = s_tokens_all - filler
        if c_core and s_core and (c_core == s_core or (c_brand is None and c_core.issubset(s_core) and len(c_core) >= 2)):
            if c_brand is None or s_brand is None or c_brand == s_brand:
                return SemanticVerdict(
                    match="yes",
                    reason="Equivalent product confirmed via normalized bilingual synonym match (0-token fast path).",
                    source="deterministic_synonym_match",
                    confidence=0.96,
                )

    return None
