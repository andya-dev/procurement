use regex::Regex;
use rust_decimal::Decimal;
use std::collections::BTreeMap;
use std::str::FromStr;
use std::sync::OnceLock;

use crate::models::{Dimension, UnitAST};

struct UnitRegexes {
    water_ctx: Regex,
    tableware: Regex,
    leading_per: Regex,
    cup_oz: Regex,
    gsm: Regex,
    ply: Regex,
    strip_dims: Regex,
    strip_dims2: Regex,
    strip_specs: Regex,
    strip_slash: Regex,
    nested_at: Regex,
    mult: Regex,
    paren_equiv: Regex,
    single_measure: Regex,
    galon: Regex,
    container_count: Regex,
    container_isi_count: Regex,
    tray_count: Regex,
    single_count: Regex,
    bare_unit: Regex,
    unknown_container: Regex,
}

fn regexes() -> &'static UnitRegexes {
    static RE: OnceLock<UnitRegexes> = OnceLock::new();
    RE.get_or_init(|| {
        let containers = "jerrycan|tetrapak|bungkus|kantong|jerigen|toples|karung|karton|gallon|carton|kotak|galon|pouch|ember|papan|block|crate|pack|tray|ikat|drum|slop|pail|blok|krat|dus|ctn|pak|pck|box|bal|sak|jrg|bks|sack";
        let measures = "milliliter|kilograms|mililiter|kilogram|miligram|kwintal|kuintal|litres|liters|grams|liter|litre|gram|kilo|kgs|grm|ons|lbs|ton|ltr|kg|gr|mg|ml|cc|cl|dl|lt|lb|g|l";
        let counts = "capsules|capsule|teabags|bottles|sachets|pieces|teabag|sheets|lembar|kaleng|sachet|gulung|pasang|bottle|kapsul|tablet|botol|piece|butir|rolls|pairs|lusin|dozen|gross|stick|buah|biji|unit|roll|pair|kodi|gros|ream|bags|cans|pcs|btl|klg|sct|lbr|lsn|doz|rim|bag|can|tab|bar|pc|bh";
        let any_unit = format!("{measures}|{counts}");
        let num = r"\d+(?:[.,]\d+)?";

        UnitRegexes {
            water_ctx: Regex::new(r"(?i)\b(air\s*mineral|mineral\s*water|aqua|cleo|vit|le\s*minerale|pristine|amidis|drinking\s*water)\b").unwrap(),
            tableware: Regex::new(r"(?i)\b(glass|gelas|cup|mug|bowl|plate|piring|pitcher|jug|tumbler|jar|kantong\s+sampah|garbage\s+bag|trash\s+bag|plastic\s+bag)\b").unwrap(),
            leading_per: Regex::new(r"(?i)^\s*per\s+").unwrap(),
            cup_oz: Regex::new(r"(?i)\b(\d+(?:[.,]\d+)?)\s*(?:fl\.?\s*)?oz\b").unwrap(),
            gsm: Regex::new(r"(?i)\b(\d+(?:[.,]\d+)?)\s*gsm\b").unwrap(),
            ply: Regex::new(r"(?i)\b(\d+)\s*-?\s*ply\b").unwrap(),
            strip_dims: Regex::new(r"(?i)\b\d+\s*[x×]\s*\d+\s*(?:cm|mm|m)\b").unwrap(),
            strip_dims2: Regex::new(r"(?i)\b\d{2,}\s*[x×]\s*\d{2,}\b").unwrap(),
            strip_specs: Regex::new(r"(?i)\b\d+(?:[.,]\d+)?\s*(?:gsm|oz|ply|cm|mm)\b").unwrap(),
            strip_slash: Regex::new(r"\b\d+\s*/\s*\d+\b").unwrap(),
            nested_at: Regex::new(&format!(
                r"(?i)(?:(?:{containers})\s+)?(?:isi\s+)?(?P<cnt>{num})\s*(?:{counts}|{containers})?\s*(?:@|x|×|\*)\s*(?P<size>{num})\s*(?P<unit>{measures})\b"
            )).unwrap(),
            mult: Regex::new(&format!(
                r"(?i)\b(?P<cnt>{num})\s*(?:x|×|\*)\s*(?P<size>{num})\s*(?P<unit>{measures})\b"
            )).unwrap(),
            paren_equiv: Regex::new(&format!(
                r"(?i)\b(?:(?P<q1>{num})\s*)?(?P<u1>{counts})\s*\(\s*(?P<q2>{num})\s*(?P<u2>{counts})\s*\)"
            )).unwrap(),
            single_measure: Regex::new(&format!(
                r"(?i)\b(?P<qty>{num})\s*(?P<unit>{measures})\b"
            )).unwrap(),
            galon: Regex::new(&format!(r"(?i)\b(?P<qty>{num})?\s*(?P<unit>galon|gallon)\b")).unwrap(),
            container_count: Regex::new(&format!(
                r"(?i)\b(?:{containers})\s*(?:isi\s*)?(?P<qty>{num})\s*(?P<unit>{counts})\b"
            )).unwrap(),
            container_isi_count: Regex::new(&format!(
                r"(?i)\b(?:{containers})\s+isi\s+(?P<qty>{num})\b"
            )).unwrap(),
            tray_count: Regex::new(r"(?i)\btray\s+(?P<qty>\d+)\b").unwrap(),
            single_count: Regex::new(&format!(
                r"(?i)\b(?P<qty>{num})\s*(?P<unit>{counts})\b"
            )).unwrap(),
            bare_unit: Regex::new(&format!(r"(?i)^\s*(?P<unit>{any_unit})\s*$")).unwrap(),
            unknown_container: Regex::new(&format!(
                r"(?i)\b(?:{num}\s*)?(?P<container>{containers})\b"
            )).unwrap(),
        }
    })
}

fn dec_str(d: Decimal) -> String {
    let n = d.normalize();
    let s = n.to_string();
    if let Some(stripped) = s.strip_suffix(".0") {
        stripped.to_string()
    } else {
        s
    }
}

pub fn parse_indonesian_number(raw: &str) -> Decimal {
    let mut s = raw.trim().to_string();
    if s.contains(',') && s.contains('.') {
        let last_c = s.rfind(',').unwrap_or(0);
        let last_d = s.rfind('.').unwrap_or(0);
        if last_c > last_d {
            s = s.replace('.', "").replace(',', ".");
        } else {
            s = s.replace(',', "");
        }
    } else if s.contains(',') {
        let parts: Vec<&str> = s.split(',').collect();
        if parts.len() == 2 && parts[1].len() == 3 && !parts[0].is_empty() && parts[0] != "0" {
            s = s.replace(',', "");
        } else {
            s = s.replace(',', ".");
        }
    } else if s.contains('.') {
        let parts: Vec<&str> = s.split('.').collect();
        if parts.len() == 2 && parts[1].len() == 3 && parts[0] != "0" {
            s = s.replace('.', "");
        }
    }
    Decimal::from_str(&s).unwrap_or(Decimal::ONE)
}

fn unit_info(u: &str) -> Option<(Dimension, &'static str, Decimal)> {
    match u.to_lowercase().as_str() {
        "mg" | "miligram" => Some((Dimension::Mass, "g", Decimal::from_str("0.001").unwrap())),
        "g" | "gr" | "grm" | "gram" | "grams" => Some((Dimension::Mass, "g", Decimal::ONE)),
        "ons" => Some((Dimension::Mass, "g", Decimal::from(100))),
        "kg" | "kgs" | "kilo" | "kilogram" | "kilograms" => Some((Dimension::Mass, "g", Decimal::from(1000))),
        "kwintal" | "kuintal" => Some((Dimension::Mass, "g", Decimal::from(100_000))),
        "ton" => Some((Dimension::Mass, "g", Decimal::from(1_000_000))),
        "lb" | "lbs" => Some((Dimension::Mass, "g", Decimal::from_str("453.59237").unwrap())),

        "ml" | "cc" | "milliliter" | "mililiter" => Some((Dimension::Volume, "ml", Decimal::ONE)),
        "cl" => Some((Dimension::Volume, "ml", Decimal::from(10))),
        "dl" => Some((Dimension::Volume, "ml", Decimal::from(100))),
        "l" | "lt" | "ltr" | "liter" | "liters" | "litre" | "litres" => Some((Dimension::Volume, "ml", Decimal::from(1000))),

        "pcs" | "pc" | "piece" | "pieces" | "buah" | "bh" | "biji" | "butir" | "unit"
        | "btl" | "botol" | "bottle" | "bottles" | "klg" | "kaleng" | "can" | "cans"
        | "sct" | "sachet" | "sachets" | "kapsul" | "capsule" | "capsules" | "tab" | "tablet" | "bar" | "stick"
        | "lbr" | "lembar" | "sheet" | "sheets"
        | "roll" | "rolls" | "gulung" | "teabag" | "teabags" | "bag" | "bags" => {
            Some((Dimension::Count, "pcs", Decimal::ONE))
        }
        "pasang" | "pair" | "pairs" => Some((Dimension::Count, "pcs", Decimal::from(2))),
        "lusin" | "lsn" | "doz" | "dozen" => Some((Dimension::Count, "pcs", Decimal::from(12))),
        "kodi" => Some((Dimension::Count, "pcs", Decimal::from(20))),
        "gross" | "gros" => Some((Dimension::Count, "pcs", Decimal::from(144))),
        "rim" | "ream" => Some((Dimension::Count, "pcs", Decimal::from(500))),
        _ => None,
    }
}

pub fn extract_non_convertible_specs(text: &str) -> BTreeMap<String, String> {
    let re = regexes();
    let mut map = BTreeMap::new();
    if let Some(c) = re.gsm.captures(text) {
        map.insert("gsm".to_string(), format!("{}gsm", c[1].replace(',', ".")));
    }
    if let Some(c) = re.ply.captures(text) {
        map.insert("ply".to_string(), format!("{}ply", &c[1]));
    }
    if let Some(c) = re.cup_oz.captures(text) {
        map.insert("cup_oz".to_string(), format!("{}oz", c[1].replace(',', ".")));
    }
    map
}

fn parse_single_text(
    text: &str,
    context_name: &str,
    source: &str,
    specs: &BTreeMap<String, String>,
) -> Option<UnitAST> {
    let s = text.trim();
    if s.is_empty() {
        return None;
    }
    let re = regexes();
    let c0 = re.leading_per.replace(s, "1 ");
    let c1 = re.strip_dims.replace_all(&c0, " ");
    let c1b = re.strip_dims2.replace_all(&c1, " ");
    let c2 = re.strip_specs.replace_all(&c1b, " ");
    let cleaned = re.strip_slash.replace_all(&c2, " ");

    // 1. Nested compound "dus isi 24 kaleng @ 330ml"
    if let Some(cap) = re.nested_at.captures(&cleaned) {
        let cnt = parse_indonesian_number(&cap["cnt"]);
        let size = parse_indonesian_number(&cap["size"]);
        if let Some((dim, base_u, mult)) = unit_info(&cap["unit"]) {
            let per_unit = size * mult;
            let total = cnt * per_unit;
            return Some(UnitAST {
                raw: s.to_string(),
                dimension: dim,
                base_qty: Some(dec_str(total)),
                base_unit: Some(base_u.to_string()),
                count_qty: Some(dec_str(cnt)),
                per_unit_qty: Some(dec_str(per_unit)),
                extracted_from: source.to_string(),
                container_word: None,
                non_convertible_specs: specs.clone(),
                notes: vec![format!("nested_compound: {cnt} x {size}{} = {total}{base_u}", &cap["unit"])],
            });
        }
    }

    // 2. Multiplicative "12x1L", "24x330ml"
    if let Some(cap) = re.mult.captures(&cleaned) {
        let cnt = parse_indonesian_number(&cap["cnt"]);
        let size = parse_indonesian_number(&cap["size"]);
        if let Some((dim, base_u, mult)) = unit_info(&cap["unit"]) {
            let per_unit = size * mult;
            let total = cnt * per_unit;
            return Some(UnitAST {
                raw: s.to_string(),
                dimension: dim,
                base_qty: Some(dec_str(total)),
                base_unit: Some(base_u.to_string()),
                count_qty: Some(dec_str(cnt)),
                per_unit_qty: Some(dec_str(per_unit)),
                extracted_from: source.to_string(),
                container_word: None,
                non_convertible_specs: specs.clone(),
                notes: vec![format!("compound_pack: {cnt}x{size}{} = {total}{base_u}", &cap["unit"])],
            });
        }
    }

    // 3. Anti-double-count "2 lusin (24 pcs)", "rim (500 lembar)"
    if let Some(cap) = re.paren_equiv.captures(&cleaned) {
        let q1 = cap
            .name("q1")
            .map(|m| parse_indonesian_number(m.as_str()))
            .unwrap_or(Decimal::ONE);
        let q2 = parse_indonesian_number(&cap["q2"]);
        if let (Some((_, _, m1)), Some((_, _, m2))) = (unit_info(&cap["u1"]), unit_info(&cap["u2"])) {
            let v1 = q1 * m1;
            let v2 = q2 * m2;
            if v1 == v2 {
                return Some(UnitAST {
                    raw: s.to_string(),
                    dimension: Dimension::Count,
                    base_qty: Some(dec_str(v1)),
                    base_unit: Some("pcs".to_string()),
                    count_qty: None,
                    per_unit_qty: None,
                    extracted_from: source.to_string(),
                    container_word: None,
                    non_convertible_specs: specs.clone(),
                    notes: vec![format!("anti_double_count_restatement: {v1} pcs")],
                });
            }
        }
    }

    // 4. Single physical measurement (MASS / VOLUME)
    if let Some(cap) = re.single_measure.captures(&cleaned) {
        let qty = parse_indonesian_number(&cap["qty"]);
        if let Some((dim, base_u, mult)) = unit_info(&cap["unit"]) {
            let total = qty * mult;
            return Some(UnitAST {
                raw: s.to_string(),
                dimension: dim,
                base_qty: Some(dec_str(total)),
                base_unit: Some(base_u.to_string()),
                count_qty: None,
                per_unit_qty: None,
                extracted_from: source.to_string(),
                container_word: None,
                non_convertible_specs: specs.clone(),
                notes: vec![format!("single_measure: {qty}{} = {total}{base_u}", &cap["unit"])],
            });
        }
    }

    // 5. Galon contextual (Water = 19L, Chemical/Non-water = CONTAINER_UNKNOWN)
    if let Some(cap) = re.galon.captures(&cleaned) {
        let qty = cap.name("qty").map(|m| parse_indonesian_number(m.as_str())).unwrap_or(Decimal::ONE);
        let ctx = format!("{context_name} {s}");
        if re.water_ctx.is_match(&ctx) {
            let total = qty * Decimal::from(19_000);
            return Some(UnitAST {
                raw: s.to_string(),
                dimension: Dimension::Volume,
                base_qty: Some(dec_str(total)),
                base_unit: Some("ml".to_string()),
                count_qty: None,
                per_unit_qty: None,
                extracted_from: source.to_string(),
                container_word: None,
                non_convertible_specs: specs.clone(),
                notes: vec![format!("water_galon_19L: {total}ml")],
            });
        }
        return Some(UnitAST {
            raw: s.to_string(),
            dimension: Dimension::ContainerUnknown,
            base_qty: None,
            base_unit: None,
            count_qty: None,
            per_unit_qty: None,
            extracted_from: source.to_string(),
            container_word: Some("galon".to_string()),
            non_convertible_specs: specs.clone(),
            notes: vec!["ambiguous_non_water_galon".to_string()],
        });
    }

    // 6. Container + explicit count
    if let Some(cap) = re.container_count.captures(&cleaned) {
        let qty = parse_indonesian_number(&cap["qty"]);
        if let Some((_, _, mult)) = unit_info(&cap["unit"]) {
            let total = qty * mult;
            return Some(UnitAST {
                raw: s.to_string(),
                dimension: Dimension::Count,
                base_qty: Some(dec_str(total)),
                base_unit: Some("pcs".to_string()),
                count_qty: None,
                per_unit_qty: None,
                extracted_from: source.to_string(),
                container_word: None,
                non_convertible_specs: specs.clone(),
                notes: vec![format!("container_count: {total} pcs")],
            });
        }
    }

    // 6B. Container + "isi N" without trailing unit ("pak isi 100", "dus isi 24", "box isi 50")
    if let Some(cap) = re.container_isi_count.captures(&cleaned) {
        let qty = parse_indonesian_number(&cap["qty"]);
        return Some(UnitAST {
            raw: s.to_string(),
            dimension: Dimension::Count,
            base_qty: Some(dec_str(qty)),
            base_unit: Some("pcs".to_string()),
            count_qty: None,
            per_unit_qty: None,
            extracted_from: source.to_string(),
            container_word: None,
            non_convertible_specs: specs.clone(),
            notes: vec![format!("container_isi_count: {qty} pcs")],
        });
    }

    // 6C. Explicit tray count ("tray 30")
    if let Some(cap) = re.tray_count.captures(&cleaned) {
        let qty = parse_indonesian_number(&cap["qty"]);
        return Some(UnitAST {
            raw: s.to_string(),
            dimension: Dimension::Count,
            base_qty: Some(dec_str(qty)),
            base_unit: Some("pcs".to_string()),
            count_qty: None,
            per_unit_qty: None,
            extracted_from: source.to_string(),
            container_word: None,
            non_convertible_specs: specs.clone(),
            notes: vec![format!("tray_count: {qty} pcs")],
        });
    }

    // 7. Single count unit
    if let Some(cap) = re.single_count.captures(&cleaned) {
        let qty = parse_indonesian_number(&cap["qty"]);
        if let Some((_, _, mult)) = unit_info(&cap["unit"]) {
            let total = qty * mult;
            return Some(UnitAST {
                raw: s.to_string(),
                dimension: Dimension::Count,
                base_qty: Some(dec_str(total)),
                base_unit: Some("pcs".to_string()),
                count_qty: None,
                per_unit_qty: None,
                extracted_from: source.to_string(),
                container_word: None,
                non_convertible_specs: specs.clone(),
                notes: vec![format!("single_count: {total} pcs")],
            });
        }
    }

    // 8. Bare unit
    if let Some(cap) = re.bare_unit.captures(&cleaned) {
        if let Some((dim, base_u, mult)) = unit_info(&cap["unit"]) {
            return Some(UnitAST {
                raw: s.to_string(),
                dimension: dim,
                base_qty: Some(dec_str(mult)),
                base_unit: Some(base_u.to_string()),
                count_qty: None,
                per_unit_qty: None,
                extracted_from: source.to_string(),
                container_word: None,
                non_convertible_specs: specs.clone(),
                notes: vec![format!("bare_unit: 1 {} = {mult}{base_u}", &cap["unit"])],
            });
        }
    }

    // 9. Unknown container
    if let Some(cap) = re.unknown_container.captures(&cleaned) {
        let cw = cap["container"].to_lowercase();
        return Some(UnitAST {
            raw: s.to_string(),
            dimension: Dimension::ContainerUnknown,
            base_qty: None,
            base_unit: None,
            count_qty: None,
            per_unit_qty: None,
            extracted_from: source.to_string(),
            container_word: Some(cw.clone()),
            non_convertible_specs: specs.clone(),
            notes: vec![format!("unknown_container: '{cw}'")],
        });
    }

    None
}

pub fn parse_client_unit(name: &str, unit_str: &str) -> UnitAST {
    let re = regexes();
    let specs = extract_non_convertible_specs(&format!("{name} {unit_str}"));
    let ast = parse_single_text(unit_str, name, "client_unit", &specs);
    let name_ast = parse_single_text(name, name, "product_name", &specs);
    let is_tableware = re.tableware.is_match(name);

    if let Some(ref a) = ast {
        if a.dimension == Dimension::ContainerUnknown {
            if let Some(ref n) = name_ast {
                if n.dimension != Dimension::ContainerUnknown {
                    return n.clone();
                }
            }
        }
        let bare_u = unit_str.trim().to_lowercase();
        let single_drink_vessels = ["can", "kaleng", "bottle", "botol", "btl", "pouch", "sachet"];
        if !is_tableware
            && a.dimension == Dimension::Count
            && single_drink_vessels.contains(&bare_u.as_str())
        {
            if let Some(ref n) = name_ast {
                if matches!(n.dimension, Dimension::Mass | Dimension::Volume) {
                    if let Some(per_u) = n.base_qty_decimal() {
                        return UnitAST {
                            raw: format!("{unit_str} | {name}"),
                            dimension: n.dimension,
                            base_qty: Some(dec_str(per_u)),
                            base_unit: n.base_unit.clone(),
                            count_qty: Some("1".to_string()),
                            per_unit_qty: Some(dec_str(per_u)),
                            extracted_from: "combined".to_string(),
                            container_word: None,
                            non_convertible_specs: specs,
                            notes: vec!["client_vessel_and_name".to_string()],
                        };
                    }
                }
            }
        }
        return a.clone();
    }
    if let Some(n) = name_ast {
        return n;
    }
    UnitAST {
        raw: unit_str.to_string(),
        dimension: Dimension::ContainerUnknown,
        base_qty: None,
        base_unit: None,
        count_qty: None,
        per_unit_qty: None,
        extracted_from: "client_unit".to_string(),
        container_word: Some(unit_str.trim().to_lowercase()),
        non_convertible_specs: specs,
        notes: vec!["unrecognized_client_unit".to_string()],
    }
}

pub fn parse_supplier_unit(product_name: &str, pack_description: &str) -> UnitAST {
    let re = regexes();
    let specs = extract_non_convertible_specs(&format!("{product_name} {pack_description}"));
    let pack_ast = parse_single_text(pack_description, product_name, "pack_description", &specs);
    let name_ast = parse_single_text(product_name, product_name, "product_name", &specs);
    let is_tableware = re.tableware.is_match(product_name);

    if let Some(ref p) = pack_ast {
        if matches!(p.dimension, Dimension::Mass | Dimension::Volume) {
            return p.clone();
        }
    }

    if !is_tableware {
        if let (Some(ref p), Some(ref n)) = (&pack_ast, &name_ast) {
            if p.dimension == Dimension::Count && matches!(n.dimension, Dimension::Mass | Dimension::Volume) {
                if let (Some(cnt), Some(per_u)) = (p.base_qty_decimal(), n.base_qty_decimal()) {
                    let total = cnt * per_u;
                    return UnitAST {
                        raw: format!("{pack_description} | {product_name}"),
                        dimension: n.dimension,
                        base_qty: Some(dec_str(total)),
                        base_unit: n.base_unit.clone(),
                        count_qty: Some(dec_str(cnt)),
                        per_unit_qty: Some(dec_str(per_u)),
                        extracted_from: "combined".to_string(),
                        container_word: None,
                        non_convertible_specs: specs,
                        notes: vec!["combined_pack_and_name".to_string()],
                    };
                }
            }
        }
    }

    if let Some(ref p) = pack_ast {
        if p.dimension == Dimension::ContainerUnknown {
            let primary_packs = [
                "botol", "btl", "bottle", "pouch", "kaleng", "can", "tetrapak", "blok", "block", "bag",
                "pak", "pack", "pck", "sak", "sack", "karung", "galon", "gallon", "jerigen",
                "jerrycan", "jrg", "bungkus", "bks",
            ];
            if !is_tableware {
                if let Some(ref cw) = p.container_word {
                    if primary_packs.contains(&cw.as_str()) {
                        if let Some(ref n) = name_ast {
                            if matches!(n.dimension, Dimension::Mass | Dimension::Volume) {
                                return n.clone();
                            }
                        }
                    }
                }
            }
            return p.clone();
        }
        return p.clone();
    }

    if let Some(n) = name_ast {
        return n;
    }

    UnitAST {
        raw: if pack_description.is_empty() { product_name.to_string() } else { pack_description.to_string() },
        dimension: Dimension::ContainerUnknown,
        base_qty: None,
        base_unit: None,
        count_qty: None,
        per_unit_qty: None,
        extracted_from: "pack_description".to_string(),
        container_word: Some(pack_description.trim().to_lowercase()),
        non_convertible_specs: specs,
        notes: vec!["no_parseable_unit_in_offer".to_string()],
    }
}
