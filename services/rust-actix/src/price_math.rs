use rust_decimal::prelude::{FromPrimitive, ToPrimitive};
use rust_decimal::{Decimal, RoundingStrategy};
use serde_json::json;

use crate::models::{ClientItemInput, ConversionOutcome, Dimension, SupplierOfferInput, UnitAST};

const PACK_MULTIPLIERS: [i64; 5] = [6, 12, 24, 36, 48];

fn q2(d: Decimal) -> Decimal {
    d.round_dp_with_strategy(2, RoundingStrategy::MidpointAwayFromZero)
}

pub fn compute_price_conversion(
    client_item: &ClientItemInput,
    offer: &SupplierOfferInput,
    client_ast: &UnitAST,
    supplier_ast: &UnitAST,
) -> ConversionOutcome {
    // 1. Unknown container guard (Zero Silent Guessing)
    if client_ast.dimension == Dimension::ContainerUnknown || supplier_ast.dimension == Dimension::ContainerUnknown {
        let cw = supplier_ast
            .container_word
            .clone()
            .or_else(|| client_ast.container_word.clone())
            .unwrap_or_else(|| supplier_ast.raw.clone());
        return ConversionOutcome::Unconvertible {
            is_container_unknown: true,
            reason: format!(
                "Cannot convert '{}' to '{}': container '{}' does not specify exact count, weight, or volume.",
                supplier_ast.raw, client_ast.raw, cw
            ),
            container_word: Some(cw),
        };
    }

    // 2. Dimensional guard (e.g. MASS vs VOLUME -> refuse to guess density!)
    if client_ast.dimension != supplier_ast.dimension {
        return ConversionOutcome::Unconvertible {
            is_container_unknown: false,
            reason: format!(
                "Incompatible dimensions: client unit '{}' ({}) vs supplier pack '{}' ({}). Refusing to guess density or unit count.",
                client_ast.raw,
                client_ast.dimension.as_str(),
                supplier_ast.raw,
                supplier_ast.dimension.as_str()
            ),
            container_word: None,
        };
    }

    let (Some(c_qty), Some(s_qty)) = (client_ast.base_qty_decimal(), supplier_ast.base_qty_decimal()) else {
        return ConversionOutcome::Unconvertible {
            is_container_unknown: true,
            reason: "Missing positive base quantity for conversion.".to_string(),
            container_word: supplier_ast.container_word.clone(),
        };
    };

    if c_qty <= Decimal::ZERO || s_qty <= Decimal::ZERO {
        return ConversionOutcome::Unconvertible {
            is_container_unknown: true,
            reason: "Non-positive base quantity.".to_string(),
            container_word: supplier_ast.container_word.clone(),
        };
    }

    let s_price = Decimal::from_f64(offer.price).unwrap_or(Decimal::ZERO);
    let converted = q2(s_price * c_qty / s_qty);
    let same_size = c_qty == s_qty;
    let formula = format!(
        "{s_price} * ({c_qty} {} / {s_qty} {}) = {converted} IDR per {}",
        client_ast.base_unit.as_deref().unwrap_or(""),
        supplier_ast.base_unit.as_deref().unwrap_or(""),
        client_item.unit
    );

    let Some(c_price_f64) = client_item.current_price else {
        return ConversionOutcome::Convertible {
            same_size,
            converted_price_idr: converted.to_f64().unwrap_or(0.0),
            diff_idr: None,
            diff_pct: None,
            conversion_formula: formula,
            price_anomaly: false,
            anomaly_kind: None,
            anomaly_hint: None,
            anomaly_checks: vec![json!({"rule": "missing_client_price", "triggered": true})],
        };
    };

    let c_price_raw = Decimal::from_f64(c_price_f64).unwrap_or(Decimal::ZERO);
    let c_unit_price = if client_item.price_basis == "total_for_quantity" && client_item.quantity > 0.0 {
        c_price_raw / Decimal::from_f64(client_item.quantity).unwrap_or(Decimal::ONE)
    } else {
        c_price_raw
    };

    let diff_idr = q2(converted - c_unit_price);
    let diff_pct = if c_unit_price > Decimal::ZERO {
        q2((diff_idr / c_unit_price) * Decimal::from(100))
    } else {
        Decimal::ZERO
    };

    // 3. Price Anomaly & Typo Guards
    let mut anomaly_checks = Vec::new();
    let mut price_anomaly = false;
    let mut anomaly_kind: Option<String> = None;
    let mut anomaly_hint: Option<String> = None;

    let zero_or_neg = s_price <= Decimal::ZERO;
    anomaly_checks.push(json!({"rule": "non_positive_price", "triggered": zero_or_neg}));
    if zero_or_neg {
        price_anomaly = true;
        anomaly_kind = Some("non_positive_price".to_string());
        anomaly_hint = Some(format!(
            "Supplier price is Rp {} (invalid/zero) vs client price Rp {}.",
            s_price.round(),
            c_unit_price.round()
        ));
    }

    let extreme_client_pack = !zero_or_neg && diff_pct <= Decimal::from(-95);
    if extreme_client_pack {
        price_anomaly = true;
        anomaly_kind = Some("client_pack_basis_mismatch".to_string());
        anomaly_checks.push(json!({"rule": "client_pack_basis_95pct", "triggered": true, "diff_pct": diff_pct.to_f64().unwrap_or(0.0)}));
        anomaly_hint = Some(format!(
            "Client baseline (Rp {} per '{}') looks like a multi-unit box/pack price rather than a single unit (converted offer is Rp {}, {diff_pct}%).",
            c_unit_price.round(),
            client_item.unit,
            converted.round()
        ));
    }

    let extreme_low = !zero_or_neg && !extreme_client_pack && diff_pct <= Decimal::from(-60);
    anomaly_checks.push(json!({"rule": "extreme_discount_60pct", "triggered": extreme_low, "diff_pct": diff_pct.to_f64().unwrap_or(0.0)}));
    if extreme_low {
        price_anomaly = true;
        let ten_x = if c_unit_price > Decimal::ZERO {
            (converted * Decimal::from(10)) / c_unit_price
        } else {
            Decimal::ZERO
        };
        if ten_x >= Decimal::new(85, 2) && ten_x <= Decimal::new(115, 2) && same_size {
            anomaly_kind = Some("supplier_10x_missing_zero".to_string());
            anomaly_hint = Some(format!(
                "Price is {diff_pct}% lower (Rp {} vs Rp {}) — likely a 10x missing-zero typo.",
                converted.round(),
                c_unit_price.round()
            ));
        } else if ten_x >= Decimal::new(75, 2) && ten_x <= Decimal::new(125, 2) {
            anomaly_kind = Some("possible_10x_typo".to_string());
            anomaly_hint = Some(format!(
                "Price is {diff_pct}% lower (Rp {} vs Rp {}) — likely a 10x missing-zero typo.",
                converted.round(),
                c_unit_price.round()
            ));
        } else {
            anomaly_kind = Some("extreme_low_price".to_string());
            anomaly_hint = Some(format!(
                "Price is unusually low ({diff_pct}% below client price Rp {}) — possible pricing error.",
                c_unit_price.round()
            ));
        }
    }

    let pack_lower = offer.pack_description.to_lowercase();
    let bulk_words = ["jerigen", "jerrycan", "karton", "carton", "karung", "sak", "sack", "drum", "pail"];
    let is_bulk_offer = bulk_words.iter().any(|bw| pack_lower.contains(bw));
    let cu_lower = client_item.unit.trim().to_lowercase();
    let is_base_client_unit = matches!(cu_lower.as_str(), "l" | "liter" | "litre" | "kg" | "kilogram");
    if !zero_or_neg && !price_anomaly && is_bulk_offer && is_base_client_unit && diff_pct <= Decimal::from(-42) {
        price_anomaly = true;
        anomaly_kind = Some("bulk_vs_retail_pack_check".to_string());
        anomaly_checks.push(json!({"rule": "steep_bulk_gap_42pct", "triggered": true, "diff_pct": diff_pct.to_f64().unwrap_or(0.0)}));
        anomaly_hint = Some(format!(
            "Converted bulk price (Rp {}/{}) is {}% below client price (Rp {}) — check whether client's current price is for bulk {} or smaller bottles.",
            converted.round(),
            client_item.unit,
            diff_pct.abs().round(),
            c_unit_price.round(),
            offer.pack_description
        ));
    }

    let extreme_high = !zero_or_neg && diff_pct >= Decimal::from(300);
    anomaly_checks.push(json!({"rule": "extreme_markup_300pct", "triggered": extreme_high, "diff_pct": diff_pct.to_f64().unwrap_or(0.0)}));
    if extreme_high {
        price_anomaly = true;
        let r_dec = if c_unit_price > Decimal::ZERO {
            converted / c_unit_price
        } else {
            Decimal::ZERO
        };
        let mut matched_pack = None;
        for m in PACK_MULTIPLIERS {
            let lo = Decimal::from(m) * Decimal::new(92, 2);
            let hi = Decimal::from(m) * Decimal::new(108, 2);
            if r_dec >= lo && r_dec <= hi {
                matched_pack = Some(m);
                break;
            }
        }
        if let Some(m) = matched_pack {
            anomaly_kind = Some("pack_vs_unit_confusion".to_string());
            anomaly_checks.push(json!({"rule": "pack_vs_unit_confusion", "triggered": true, "multiplier": m}));
            anomaly_hint = Some(format!(
                "Price is {:.1}x higher (+{diff_pct}%) — supplier likely quoted a {m}-unit carton price for a single '{}'.",
                r_dec.to_f64().unwrap_or(0.0),
                if offer.pack_description.is_empty() { &client_item.unit } else { &offer.pack_description }
            ));
        } else if r_dec >= Decimal::from(8) && r_dec <= Decimal::new(125, 1) {
            anomaly_kind = Some("ten_x_extra_zero_typo".to_string());
            anomaly_checks.push(json!({"rule": "ten_x_extra_zero_typo", "triggered": true}));
            anomaly_hint = Some(format!(
                "Price is ~10x higher (+{diff_pct}%, Rp {} vs Rp {}) — likely an extra-zero typo.",
                converted.round(),
                c_unit_price.round()
            ));
        } else {
            anomaly_kind = Some("extreme_high_price".to_string());
            anomaly_hint = Some(format!(
                "Converted price Rp {} is +{diff_pct}% above client price Rp {} — likely a pricing error.",
                converted.round(),
                c_unit_price.round()
            ));
        }
    }

    ConversionOutcome::Convertible {
        same_size,
        converted_price_idr: converted.to_f64().unwrap_or(0.0),
        diff_idr: Some(diff_idr.to_f64().unwrap_or(0.0)),
        diff_pct: Some(diff_pct.to_f64().unwrap_or(0.0)),
        conversion_formula: formula,
        price_anomaly,
        anomaly_kind,
        anomaly_hint,
        anomaly_checks,
    }
}
