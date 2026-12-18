use std::collections::BTreeSet;

use crate::models::{
    sanitize_single_question, ClientItemInput, ConversionOutcome, Dimension, MatchVerdict,
    SemanticVerdict, SupplierOfferInput, UnitAST,
};

pub struct PolicyDecision {
    pub verdict: MatchVerdict,
    pub reason: String,
    pub converted_price_idr: Option<f64>,
    pub diff_idr: Option<f64>,
    pub diff_pct: Option<f64>,
    pub flags: Vec<String>,
    pub clarification_question: Option<String>,
    pub policy_overrides: Vec<String>,
}

/// Compile-time exhaustive Zero-Silent-Guess Policy Synthesizer.
/// Rust's enum matching guarantees it is IMPOSSIBLE to emit a converted price on Unconvertible!
pub fn synthesize_policy_decision(
    client_item: &ClientItemInput,
    offer: &SupplierOfferInput,
    client_ast: &UnitAST,
    supplier_ast: &UnitAST,
    conversion: &ConversionOutcome,
    semantic: &SemanticVerdict,
) -> PolicyDecision {
    let mut flags = BTreeSet::<String>::new();
    let mut overrides = Vec::<String>::new();

    if semantic.different_brand {
        flags.insert("different_brand".to_string());
    }
    if semantic.different_size_spec {
        flags.insert("different_size".to_string());
    }

    match conversion {
        ConversionOutcome::Unconvertible {
            is_container_unknown,
            reason,
            container_word,
        } => {
            flags.insert("unit_mismatch".to_string());

            // Rule 1: Semantic 'no' stays 'no' (null price, no question)
            if semantic.verdict == MatchVerdict::No {
                return PolicyDecision {
                    verdict: MatchVerdict::No,
                    reason: semantic.reason.clone(),
                    converted_price_idr: None,
                    diff_idr: None,
                    diff_pct: None,
                    flags: flags.into_iter().collect(),
                    clarification_question: None,
                    policy_overrides: overrides,
                };
            }

            // Rule 2: HARD OVERRIDE -> MUST be Unsure + None + strictly 1 question!
            if semantic.verdict == MatchVerdict::Yes {
                overrides.push("hard_override_yes_to_unsure_due_to_unconvertible_unit".to_string());
            }
            let question = if *is_container_unknown {
                let cw = container_word
                    .as_deref()
                    .or(supplier_ast.container_word.as_deref())
                    .unwrap_or("pack");
                format!(
                    "What is the exact content (in {}) for 1 {} of '{}'?",
                    client_ast.base_unit.as_deref().unwrap_or(&client_item.unit),
                    cw,
                    offer.product_name
                )
            } else if client_ast.dimension == Dimension::Count
                && supplier_ast.dimension == Dimension::Mass
            {
                format!(
                    "What weight (in kg) does the client's {} of '{}' come to?",
                    client_item.unit, client_item.name
                )
            } else {
                format!(
                    "What is the equivalent weight or volume in '{}' for '{}' ({})?",
                    client_item.unit, offer.product_name, offer.pack_description
                )
            };

            PolicyDecision {
                verdict: MatchVerdict::Unsure,
                reason: reason.clone(),
                converted_price_idr: None,
                diff_idr: None,
                diff_pct: None,
                flags: flags.into_iter().collect(),
                clarification_question: sanitize_single_question(Some(question)),
                policy_overrides: overrides,
            }
        }
        ConversionOutcome::Convertible {
            same_size,
            converted_price_idr,
            diff_idr,
            diff_pct,
            price_anomaly,
            anomaly_kind,
            anomaly_hint,
            ..
        } => {
            if !same_size {
                flags.insert("different_size".to_string());
            }
            if *price_anomaly {
                flags.insert("price_looks_like_error".to_string());
            }

            // Rule 1: Semantic 'no'
            if semantic.verdict == MatchVerdict::No {
                return PolicyDecision {
                    verdict: MatchVerdict::No,
                    reason: semantic.reason.clone(),
                    converted_price_idr: None,
                    diff_idr: None,
                    diff_pct: None,
                    flags: flags.into_iter().collect(),
                    clarification_question: None,
                    policy_overrides: overrides,
                };
            }

            // Rule 3: Price anomaly / typo / client pack-basis ambiguity
            if *price_anomaly {
                let c_price_int = client_item.current_price.unwrap_or(0.0).round() as i64;
                let s_price_int = offer.price.round() as i64;

                // 3A: Clear 10x missing-zero typo on exact same product & unit -> keep 'yes' + confirmation question
                if anomaly_kind.as_deref() == Some("supplier_10x_missing_zero")
                    && semantic.verdict == MatchVerdict::Yes
                {
                    let q = format!(
                        "Supplier to confirm: is '{}' Rp {} or Rp {} per {}?",
                        offer.product_name,
                        s_price_int,
                        s_price_int * 10,
                        client_item.unit
                    );
                    return PolicyDecision {
                        verdict: MatchVerdict::Yes,
                        reason: anomaly_hint
                            .clone()
                            .unwrap_or_else(|| "Likely a 10x missing-zero typo.".to_string()),
                        converted_price_idr: Some(*converted_price_idr),
                        diff_idr: *diff_idr,
                        diff_pct: *diff_pct,
                        flags: flags.into_iter().collect(),
                        clarification_question: sanitize_single_question(Some(q)),
                        policy_overrides: overrides,
                    };
                }

                if semantic.verdict == MatchVerdict::Yes {
                    overrides.push("hard_override_yes_to_unsure_due_to_price_anomaly".to_string());
                }
                let q = match anomaly_kind.as_deref() {
                    Some("client_pack_basis_mismatch") => format!(
                        "How many units/pieces of '{}' does the client's Rp {} baseline cover?",
                        client_item.name, c_price_int
                    ),
                    Some("bulk_vs_retail_pack_check") => format!(
                        "Is the client's current price (Rp {}) for the {} bulk pack, or for smaller bottles/packs?",
                        c_price_int, offer.pack_description
                    ),
                    _ => format!(
                        "The quoted price for '{}' (Rp {} for {}) looks anomalous compared to your current price (Rp {}) — is this a typo or for a different pack size?",
                        offer.product_name,
                        s_price_int,
                        if offer.pack_description.is_empty() { &client_item.unit } else { &offer.pack_description },
                        c_price_int
                    ),
                };
                return PolicyDecision {
                    verdict: MatchVerdict::Unsure,
                    reason: anomaly_hint
                        .clone()
                        .unwrap_or_else(|| "Converted price shows extreme deviation and looks like a pricing error.".to_string()),
                    converted_price_idr: Some(*converted_price_idr),
                    diff_idr: *diff_idr,
                    diff_pct: *diff_pct,
                    flags: flags.into_iter().collect(),
                    clarification_question: sanitize_single_question(Some(q)),
                    policy_overrides: overrides,
                };
            }

            // Rule 4: Semantic 'unsure'
            if semantic.verdict == MatchVerdict::Unsure {
                let q = match &semantic.clarification_question {
                    Some(existing) if !existing.trim().is_empty() => existing.clone(),
                    _ => {
                        overrides.push("synthesized_missing_clarification_question".to_string());
                        if flags.contains("different_brand") {
                            format!(
                                "Is substituting the brand with '{}' acceptable for '{}'?",
                                offer.product_name, client_item.name
                            )
                        } else {
                            format!(
                                "Does '{}' ({}) match the required specification for '{}'?",
                                offer.product_name, offer.pack_description, client_item.name
                            )
                        }
                    }
                };
                return PolicyDecision {
                    verdict: MatchVerdict::Unsure,
                    reason: semantic.reason.clone(),
                    converted_price_idr: Some(*converted_price_idr),
                    diff_idr: *diff_idr,
                    diff_pct: *diff_pct,
                    flags: flags.into_iter().collect(),
                    clarification_question: sanitize_single_question(Some(q)),
                    policy_overrides: overrides,
                };
            }

            // Rule 5: Clean 'yes'
            PolicyDecision {
                verdict: MatchVerdict::Yes,
                reason: semantic.reason.clone(),
                converted_price_idr: Some(*converted_price_idr),
                diff_idr: *diff_idr,
                diff_pct: *diff_pct,
                flags: flags.into_iter().collect(),
                clarification_question: None,
                policy_overrides: overrides,
            }
        }
    }
}
