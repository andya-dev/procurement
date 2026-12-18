use regex::Regex;
use sha2::{Digest, Sha256};
use std::collections::HashSet;
use std::sync::OnceLock;

use crate::models::{ClientItemInput, MatchVerdict, SemanticVerdict, SupplierOfferInput, UnitAST};

struct FastPathRules {
    synonyms: Vec<(Regex, &'static str)>,
    measure_strip: Regex,
    non_alnum: Regex,
    contradictions: Vec<(Regex, Regex, &'static str)>,
    ground_re: Regex,
    whole_re: Regex,
    single_serve: Regex,
    indiv_vol: Regex,
    can_fmt: Regex,
    bottle_pet_fmt: Regex,
    galon_word: Regex,
    min_water: Regex,
    brands: Vec<(&'static str, Regex)>,
}

fn rules() -> &'static FastPathRules {
    static R: OnceLock<FastPathRules> = OnceLock::new();
    R.get_or_init(|| {
        let syn_raw = [
            (r"(?i)\bmigor\b", "minyak goreng"),
            (r"(?i)\bcooking\s*oil\b", "minyak goreng"),
            (r"(?i)\blkk\b", "lee kum kee"),
            (r"(?i)\bevoo\b", "extra virgin olive oil"),
            (r"(?i)\bminyak\s+zaitun\b", "olive oil"),
            (r"(?i)\bskm\b", "susu kental manis"),
            (r"(?i)\bkkm\b", "susu kental manis"),
            (r"(?i)\bkrimer\s+kental\s+manis\b", "susu kental manis"),
            (r"(?i)\bsweetened\s+condensed\s+milk\b", "susu kental manis"),
            (r"(?i)\boyster\s+sauce\b", "saus tiram"),
            (r"(?i)\bsweet\s+soy\s+sauce\b", "kecap manis"),
            (r"(?i)\bmentega\s+tawar\b", "unsalted butter"),
            (r"(?i)\bmentega\b", "butter"),
            (r"(?i)\bkeju\b", "cheese"),
            (r"(?i)\bgula\s+pasir\b", "white sugar"),
            (r"(?i)\btisu\s+wajah\b", "facial tissue"),
            (r"(?i)\bsabun\s+cuci\s+piring\b", "dishwashing liquid"),
            (r"(?i)\bdada\s+ayam\b", "chicken breast"),
            (r"(?i)\bpaha\s+ayam\b", "chicken thigh"),
            (r"(?i)\bbiji\s+kopi\b", "coffee bean"),
            (r"(?i)\bsusu\s+segar\b", "fresh milk"),
            (r"(?i)\bsusu\s+oat\b", "oat milk"),
            (r"(?i)\bsantan\s+kelapa\b", "santan"),
            (r"(?i)\bsirup\b", "syrup"),
            (r"(?i)\bsendok\s+makan\b", "dinner spoon"),
            (r"(?i)\bgarpu\s+makan\b", "dinner fork"),
            (r"(?i)\bhanduk\s+mandi\b", "bath towel"),
            (r"(?i)\bcabe\b", "cabai"),
            (r"(?i)\btomat\s+merah\b", "red tomato"),
            (r"(?i)\bjeruk\s+nipis\b", "lime"),
        ];

        let contra_raw = [
            (r"(?i)\bkecap\s+manis\b", r"(?i)\bkecap\s+asin\b", "Incompatible soy sauce variant: Kecap Manis (sweet) vs Kecap Asin (salty)."),
            (r"(?i)\b(uht|fresh\s*milk|full\s*cream)\b", r"(?i)\b(susu\s+kental\s+manis|skm|condensed\s+milk)\b", "Different dairy product class: UHT/Fresh Milk vs Sweetened Condensed Milk (SKM)."),
            (r"(?i)\b(chicken\s+breast|dada|fillet)\b", r"(?i)\b(karkas|carcass|whole\s+chicken|utuh)\b", "Different poultry cut/yield: Boneless Fillet vs Whole Carcass (Karkas)."),
            (r"(?i)\b(chicken\s+breast|dada)\b", r"(?i)\b(chicken\s+thigh|paha)\b", "Different poultry cut: Chicken Breast (Dada) vs Chicken Thigh (Paha)."),
            (r"(?i)\barabica\b", r"(?i)\brobusta\b", "Different coffee species: Arabica vs Robusta."),
            (r"(?i)\bextra\s+virgin\b", r"(?i)\bpomace\b", "Different olive oil grade: Extra Virgin Olive Oil vs Pomace Olive Oil."),
            (r"(?i)\btenderloin\b", r"(?i)\b(striploin|sirloin|ribeye)\b", "Different beef primal cut: Tenderloin vs Striploin/Sirloin/Ribeye."),
            (r"(?i)\bsparkling\b", r"(?i)\b(still|natural\s+still)\b", "Different water type: Sparkling vs Still water."),
            (r"(?i)\b(regular|original)\b", r"(?i)\b(zero\s*sugar|zero|diet|sugar\s*free)\b", "Different beverage formulation: Regular vs Zero Sugar/Diet."),
        ];

        let brand_names = [
            "frisian flag", "elle & vire", "lee kum kee", "cakra kembar", "lamb weston",
            "sinar dunia", "greenfields", "rose brand", "super pell", "coca cola", "carnation",
            "schweppes", "bertolli", "tropical", "indofood", "paperone", "sunlight", "lifebuoy",
            "la fonte", "oatside", "diamond", "maestro", "davinci", "bogasari", "barilla",
            "anchor", "borges", "bimoli", "kewpie", "dilmah", "gulaku", "mccain", "oatly",
            "ultra", "sunco", "sania", "bango", "saori", "kraft", "equil", "monin", "paseo",
            "rinso", "kara", "aqua", "cleo", "abc",
        ];

        FastPathRules {
            synonyms: syn_raw.into_iter().map(|(p, r)| (Regex::new(p).unwrap(), r)).collect(),
            measure_strip: Regex::new(r"(?i)\b\d+(?:[.,]\d+)?\s*(?:kg|gr|g|mg|ml|l|lt|ltr|liter|pcs|ons|oz|gsm)\b").unwrap(),
            non_alnum: Regex::new(r"[^a-z0-9\s]").unwrap(),
            contradictions: contra_raw.into_iter().map(|(a, b, r)| (Regex::new(a).unwrap(), Regex::new(b).unwrap(), r)).collect(),
            ground_re: Regex::new(r"(?i)\b(bubuk|bubuk\s+halus|ground|fine\s+ground|powder)\b").unwrap(),
            whole_re: Regex::new(r"(?i)\b(whole\s*bean|biji\s+utuh|roasted\s+bean)\b").unwrap(),
            single_serve: Regex::new(r"(?i)\b(beer|bir|bintang|heineken|pilsener|lager|ale|stout|pocari|isotonic|coca\s*cola|coke|sprite|fanta|pepsi|soda\s*water|tonic\s*water|ginger\s*ale|polaris|schweppes|red\s*bull|energy\s*drink|sparkling\s*water|soft\s*drink)\b").unwrap(),
            indiv_vol: Regex::new(r"(?i)\b(\d+(?:[.,]\d+)?)\s*(ml|l|liter)\b").unwrap(),
            can_fmt: Regex::new(r"(?i)\b(can|cans|kaleng|klg)\b").unwrap(),
            bottle_pet_fmt: Regex::new(r"(?i)\b(pet|bottle|bottles|botol|btl)\b").unwrap(),
            galon_word: Regex::new(r"(?i)\b(galon|gallon)\b").unwrap(),
            min_water: Regex::new(r"(?i)\b(mineral\s*water|air\s*mineral|drinking\s*water)\b").unwrap(),
            brands: brand_names
                .into_iter()
                .map(|b| (b, Regex::new(&format!(r"(?i)\b{}\b", regex::escape(b))).unwrap()))
                .collect(),
        }
    })
}

pub fn normalize_product_text(text: &str) -> String {
    let r = rules();
    let mut s = text.to_lowercase().replace("coca-cola", "coca cola");
    for (pat, repl) in &r.synonyms {
        s = pat.replace_all(&s, *repl).into_owned();
    }
    s = r.measure_strip.replace_all(&s, " ").into_owned();
    s = r.non_alnum.replace_all(&s, " ").into_owned();
    s.split_whitespace().collect::<Vec<_>>().join(" ")
}

pub fn extract_brand(text: &str) -> Option<&'static str> {
    let norm = normalize_product_text(text);
    for (brand, re) in &rules().brands {
        if re.is_match(&norm) {
            return Some(*brand);
        }
    }
    None
}

pub fn compute_pair_hash(
    client_item: &ClientItemInput,
    offer: &SupplierOfferInput,
    client_ast: &UnitAST,
    supplier_ast: &UnitAST,
) -> String {
    let c_norm = normalize_product_text(&client_item.name);
    let s_norm = normalize_product_text(&offer.product_name);
    let c_specs: String = client_ast
        .non_convertible_specs
        .iter()
        .map(|(k, v)| format!("{k}={v}"))
        .collect::<Vec<_>>()
        .join(",");
    let s_specs: String = supplier_ast
        .non_convertible_specs
        .iter()
        .map(|(k, v)| format!("{k}={v}"))
        .collect::<Vec<_>>()
        .join(",");
    let sig = format!("{c_norm}|{c_specs}||{s_norm}|{s_specs}");
    let digest = Sha256::digest(sig.as_bytes());
    hex::encode(digest)[..32].to_string()
}

fn title_case(s: &str) -> String {
    s.split_whitespace()
        .map(|w| {
            let mut ch = w.chars();
            match ch.next() {
                None => String::new(),
                Some(f) => f.to_uppercase().collect::<String>() + ch.as_str(),
            }
        })
        .collect::<Vec<_>>()
        .join(" ")
}

fn make_verdict(verdict: MatchVerdict, reason: String, source: &str, conf: f64) -> SemanticVerdict {
    SemanticVerdict {
        verdict,
        reason,
        different_brand: false,
        different_size_spec: false,
        clarification_question: None,
        confidence: conf,
        source: source.to_string(),
        provider: None,
        model: None,
        cache_hit: false,
        prompt_tokens: 0,
        completion_tokens: 0,
        cost_usd: 0.0,
        latency_ms: 0.0,
    }
}

pub fn evaluate_fast_path(
    client_item: &ClientItemInput,
    offer: &SupplierOfferInput,
    client_ast: &UnitAST,
    supplier_ast: &UnitAST,
) -> Option<SemanticVerdict> {
    let r = rules();
    let c_norm = normalize_product_text(&client_item.name);
    let s_norm = normalize_product_text(&offer.product_name);

    // 1. Non-convertible physical specs
    for spec_key in ["cup_oz", "gsm", "ply"] {
        if let (Some(cv), Some(sv)) = (
            client_ast.non_convertible_specs.get(spec_key),
            supplier_ast.non_convertible_specs.get(spec_key),
        ) {
            if cv != sv {
                let mut v = make_verdict(
                    MatchVerdict::No,
                    format!("Incompatible physical specification ({spec_key}): client requires {cv}, supplier offers {sv}."),
                    "deterministic_spec_guard",
                    1.0,
                );
                v.different_size_spec = spec_key == "cup_oz";
                return Some(v);
            }
        }
    }

    // 1B. Single-serve packaged beverage portion size / format mismatch
    let c_full = format!("{} {}", client_item.name, client_item.unit);
    let s_full = format!("{} {}", offer.product_name, offer.pack_description);
    if r.single_serve.is_match(&c_full) || r.single_serve.is_match(&s_full) {
        let cm = r.indiv_vol.captures(&client_item.name).or_else(|| r.indiv_vol.captures(&client_item.unit));
        let sm = r.indiv_vol.captures(&offer.product_name);
        if let (Some(cc), Some(sc)) = (cm, sm) {
            let mut cv = cc[1].replace(',', ".").parse::<f64>().unwrap_or(0.0);
            if cc[2].to_lowercase().starts_with('l') {
                cv *= 1000.0;
            }
            let mut sv = sc[1].replace(',', ".").parse::<f64>().unwrap_or(0.0);
            if sc[2].to_lowercase().starts_with('l') {
                sv *= 1000.0;
            }
            if (cv - sv).abs() > 1.0 {
                let mut v = make_verdict(
                    MatchVerdict::No,
                    format!(
                        "Different single-serve beverage portion size ({} ml vs {} ml) — guest-facing bottles/cans of different serving sizes are not interchangeable.",
                        cv.round() as i64,
                        sv.round() as i64
                    ),
                    "deterministic_portion_size_guard",
                    0.99,
                );
                v.different_size_spec = true;
                return Some(v);
            }
        }
        let c_is_can = r.can_fmt.is_match(&c_full);
        let s_is_pet = r.bottle_pet_fmt.is_match(&offer.product_name);
        let c_is_pet = r.bottle_pet_fmt.is_match(&c_full);
        let s_is_can = r.can_fmt.is_match(&offer.product_name);
        if (c_is_can && s_is_pet) || (c_is_pet && s_is_can) {
            let mut v = make_verdict(
                MatchVerdict::No,
                "Different single-serve beverage container format (can vs bottle/PET) — not interchangeable for guest service.".to_string(),
                "deterministic_portion_format_guard",
                0.98,
            );
            v.different_size_spec = true;
            return Some(v);
        }
    }

    // 2. Hard contradictions
    for (pa, pb, reason) in &r.contradictions {
        if (pa.is_match(&c_norm) && pb.is_match(&s_norm)) || (pb.is_match(&c_norm) && pa.is_match(&s_norm)) {
            return Some(make_verdict(
                MatchVerdict::No,
                reason.to_string(),
                "deterministic_contradiction_guard",
                1.0,
            ));
        }
    }

    // 3. Coffee processing form ambiguity
    let c_ground = r.ground_re.is_match(&client_item.name);
    let s_ground = r.ground_re.is_match(&offer.product_name);
    let c_whole = r.whole_re.is_match(&client_item.name);
    let s_whole = r.whole_re.is_match(&offer.product_name);
    if (c_whole && s_ground) || (c_ground && s_whole) {
        return Some(make_verdict(
            MatchVerdict::No,
            "Incompatible coffee form: whole beans vs ground powder.".to_string(),
            "deterministic_form_guard",
            0.98,
        ));
    }
    if s_ground && !c_ground && (c_norm.contains("kopi") || c_norm.contains("coffee")) {
        let mut v = make_verdict(
            MatchVerdict::Unsure,
            "Supplier specifies fine ground coffee ('Bubuk Halus'), whereas client did not specify whole bean vs ground.".to_string(),
            "deterministic_form_ambiguity",
            0.95,
        );
        v.clarification_question = Some(format!(
            "Should '{}' be fine ground coffee (matching '{}') or whole beans?",
            client_item.name, offer.product_name
        ));
        return Some(v);
    }

    // 4. Brand mismatch check
    let c_brand = extract_brand(&client_item.name);
    let s_brand = extract_brand(&offer.product_name);
    if let (Some(cb), Some(sb)) = (c_brand, s_brand) {
        if cb != sb {
            let cb_toks: HashSet<&str> = cb.split_whitespace().collect();
            let sb_toks: HashSet<&str> = sb.split_whitespace().collect();
            let c_toks: HashSet<&str> = c_norm.split_whitespace().filter(|t| !cb_toks.contains(t)).collect();
            let s_toks: HashSet<&str> = s_norm.split_whitespace().filter(|t| !sb_toks.contains(t)).collect();
            if c_toks.intersection(&s_toks).next().is_some() {
                let mut v = make_verdict(
                    MatchVerdict::Unsure,
                    format!(
                        "Same product category, but client specified brand '{}' while supplier quoted '{}'.",
                        title_case(cb),
                        title_case(sb)
                    ),
                    "deterministic_brand_guard",
                    0.95,
                );
                v.different_brand = true;
                v.clarification_question = Some(format!(
                    "Is substituting brand {} with {} acceptable for '{}'?",
                    title_case(cb),
                    title_case(sb),
                    client_item.name
                ));
                return Some(v);
            }
        }
    }

    // 4B. Returnable 19 L mineral water gallon brand-deposit guard
    let water_brands = ["aqua", "cleo", "equil", "vit", "le minerale", "pristine", "amidis"];
    if c_brand.is_none() {
        if let Some(sb) = s_brand {
            let combined_full = format!("{c_full} {s_full}");
            if water_brands.contains(&sb)
                && r.galon_word.is_match(&combined_full)
                && r.min_water.is_match(&client_item.name)
            {
                let mut v = make_verdict(
                    MatchVerdict::Unsure,
                    format!(
                        "Client did not specify a brand for 19 L mineral water gallon, while supplier quoted '{}' (returnable gallon deposits and pricing vary by brand).",
                        title_case(sb)
                    ),
                    "deterministic_water_gallon_brand_guard",
                    0.95,
                );
                v.different_brand = true;
                v.clarification_question = Some(format!(
                    "Does the client buy {}, or another brand?",
                    title_case(sb)
                ));
                return Some(v);
            }
        }
    }

    // 5. Exact / near-exact normalized identity (0-token fast path)
    if !c_norm.is_empty() && c_norm == s_norm {
        return Some(make_verdict(
            MatchVerdict::Yes,
            "Exact normalized product identity match (0-token deterministic fast path).".to_string(),
            "deterministic_exact_match",
            1.0,
        ));
    }

    let filler: HashSet<&str> = [
        "lokal", "segar", "fresh", "asli", "spesial", "special", "original", "regular",
        "premium", "super", "refill", "professional", "oat", "milk", "sauce", "can",
        "botol", "pack", "bag",
    ]
    .into_iter()
    .collect();
    let c_core: HashSet<&str> = c_norm.split_whitespace().filter(|t| !filler.contains(t)).collect();
    let s_core: HashSet<&str> = s_norm.split_whitespace().filter(|t| !filler.contains(t)).collect();
    if !c_core.is_empty()
        && !s_core.is_empty()
        && (c_core == s_core || (c_brand.is_none() && c_core.is_subset(&s_core) && c_core.len() >= 2))
        && (c_brand.is_none() || s_brand.is_none() || c_brand == s_brand)
    {
        return Some(make_verdict(
            MatchVerdict::Yes,
            "Equivalent product confirmed via normalized bilingual synonym match (0-token fast path).".to_string(),
            "deterministic_synonym_match",
            0.96,
        ));
    }

    None
}
