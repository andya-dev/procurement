package rules

import (
	"fmt"
	"math"
	"sort"

	"buyamia-lfl-option-c-go/internal/domain"
)

type PolicyDecision struct {
	Verdict               domain.MatchVerdict
	Reason                string
	ConvertedPriceIDR     *float64
	DiffIDR               *float64
	DiffPct               *float64
	Flags                 []string
	ClarificationQuestion *string
	PolicyOverrides       []string
}

func SynthesizePolicyDecision(
	clientItem domain.ClientItemInput,
	offer domain.SupplierOfferInput,
	clientAST, supplierAST domain.UnitAST,
	conv domain.ConversionResult,
	sem domain.SemanticVerdict,
) PolicyDecision {
	flagSet := map[string]bool{}
	overrides := []string{}

	if sem.DifferentBrand {
		flagSet["different_brand"] = true
	}
	if sem.DifferentSizeSpec || conv.Status == "CONVERTIBLE_DIFF_SIZE" {
		flagSet["different_size"] = true
	}
	if conv.Status == "UNIT_MISMATCH" || conv.Status == "CONTAINER_UNKNOWN" {
		flagSet["unit_mismatch"] = true
	}
	if conv.PriceAnomaly {
		flagSet["price_looks_like_error"] = true
	}

	sortedFlags := func() []string {
		out := make([]string, 0, len(flagSet))
		for k := range flagSet {
			out = append(out, k)
		}
		sort.Strings(out)
		return out
	}

	// Rule 1: Semantic 'no'
	if sem.Match == domain.VerdictNo {
		return PolicyDecision{
			Verdict:         domain.VerdictNo,
			Reason:          sem.Reason,
			Flags:           sortedFlags(),
			PolicyOverrides: overrides,
		}
	}

	// Rule 2: HARD OVERRIDE — Unconvertible unit / unknown container -> MUST be unsure + nil price + 1 question
	if conv.Status == "UNIT_MISMATCH" || conv.Status == "CONTAINER_UNKNOWN" {
		if sem.Match == domain.VerdictYes {
			overrides = append(overrides, "hard_override_yes_to_unsure_due_to_unconvertible_unit")
		}
		reason := fmt.Sprintf("Cannot compare prices safely: '%s' cannot be converted to '%s' without guessing.", offer.PackDescription, clientItem.Unit)
		if conv.UnitMismatchMsg != nil {
			reason = *conv.UnitMismatchMsg
		}
		var q string
		if conv.Status == "CONTAINER_UNKNOWN" {
			cw := offer.PackDescription
			if supplierAST.ContainerWord != nil && *supplierAST.ContainerWord != "" {
				cw = *supplierAST.ContainerWord
			}
			if cw == "" {
				cw = "pack"
			}
			baseU := clientItem.Unit
			if clientAST.BaseUnit != nil && *clientAST.BaseUnit != "" {
				baseU = *clientAST.BaseUnit
			}
			q = fmt.Sprintf("What is the exact content (in %s) for 1 %s of '%s'?", baseU, cw, offer.ProductName)
		} else if clientAST.Dimension == domain.DimCount && supplierAST.Dimension == domain.DimMass {
			q = fmt.Sprintf("What weight (in kg) does the client's %s of '%s' come to?", clientItem.Unit, clientItem.Name)
		} else {
			q = fmt.Sprintf("What is the equivalent weight or volume in '%s' for '%s' (%s)?", clientItem.Unit, offer.ProductName, offer.PackDescription)
		}
		return PolicyDecision{
			Verdict:               domain.VerdictUnsure,
			Reason:                reason,
			Flags:                 sortedFlags(),
			ClarificationQuestion: domain.SanitizeSingleQuestion(&q),
			PolicyOverrides:       overrides,
		}
	}

	// Rule 3: Price anomaly / typo / client pack-basis ambiguity
	if conv.PriceAnomaly {
		reason := "Converted price shows extreme deviation and looks like a pricing error."
		if conv.AnomalyHint != nil {
			reason = *conv.AnomalyHint
		}
		var cPriceInt int64
		if clientItem.CurrentPrice != nil {
			cPriceInt = int64(math.Round(*clientItem.CurrentPrice))
		}
		sPriceInt := int64(math.Round(offer.Price))

		// 3A: Clear 10x missing-zero typo on exact same product & unit -> keep verdict 'yes' + confirmation question
		if conv.AnomalyKind == "supplier_10x_missing_zero" && sem.Match == domain.VerdictYes {
			q := fmt.Sprintf("Supplier to confirm: is '%s' Rp %d or Rp %d per %s?", offer.ProductName, sPriceInt, sPriceInt*10, clientItem.Unit)
			return PolicyDecision{
				Verdict:               domain.VerdictYes,
				Reason:                reason,
				ConvertedPriceIDR:     conv.ConvertedPriceIDR,
				DiffIDR:               conv.DiffIDR,
				DiffPct:               conv.DiffPct,
				Flags:                 sortedFlags(),
				ClarificationQuestion: domain.SanitizeSingleQuestion(&q),
				PolicyOverrides:       overrides,
			}
		}

		if sem.Match == domain.VerdictYes {
			overrides = append(overrides, "hard_override_yes_to_unsure_due_to_price_anomaly")
		}
		packLbl := offer.PackDescription
		if packLbl == "" {
			packLbl = clientItem.Unit
		}
		var q string
		if conv.AnomalyKind == "client_pack_basis_mismatch" {
			q = fmt.Sprintf("How many units/pieces of '%s' does the client's Rp %d baseline cover?", clientItem.Name, cPriceInt)
		} else if conv.AnomalyKind == "bulk_vs_retail_pack_check" {
			q = fmt.Sprintf("Is the client's current price (Rp %d) for the %s bulk pack, or for smaller bottles/packs?", cPriceInt, offer.PackDescription)
		} else {
			q = fmt.Sprintf("The quoted price for '%s' (Rp %d for %s) looks anomalous compared to your current price (Rp %d) — is this a typo or for a different pack size?",
				offer.ProductName, sPriceInt, packLbl, cPriceInt)
		}
		return PolicyDecision{
			Verdict:               domain.VerdictUnsure,
			Reason:                reason,
			ConvertedPriceIDR:     conv.ConvertedPriceIDR,
			DiffIDR:               conv.DiffIDR,
			DiffPct:               conv.DiffPct,
			Flags:                 sortedFlags(),
			ClarificationQuestion: domain.SanitizeSingleQuestion(&q),
			PolicyOverrides:       overrides,
		}
	}

	// Rule 4: Semantic 'unsure'
	if sem.Match == domain.VerdictUnsure {
		q := sem.ClarificationQuestion
		if q == nil || *q == "" {
			overrides = append(overrides, "synthesized_missing_clarification_question")
			var synth string
			if flagSet["different_brand"] {
				synth = fmt.Sprintf("Is substituting the brand with '%s' acceptable for '%s'?", offer.ProductName, clientItem.Name)
			} else {
				synth = fmt.Sprintf("Does '%s' (%s) match the required specification for '%s'?", offer.ProductName, offer.PackDescription, clientItem.Name)
			}
			q = &synth
		}
		return PolicyDecision{
			Verdict:               domain.VerdictUnsure,
			Reason:                sem.Reason,
			ConvertedPriceIDR:     conv.ConvertedPriceIDR,
			DiffIDR:               conv.DiffIDR,
			DiffPct:               conv.DiffPct,
			Flags:                 sortedFlags(),
			ClarificationQuestion: domain.SanitizeSingleQuestion(q),
			PolicyOverrides:       overrides,
		}
	}

	// Rule 5: Clean 'yes'
	return PolicyDecision{
		Verdict:           domain.VerdictYes,
		Reason:            sem.Reason,
		ConvertedPriceIDR: conv.ConvertedPriceIDR,
		DiffIDR:           conv.DiffIDR,
		DiffPct:           conv.DiffPct,
		Flags:             sortedFlags(),
		PolicyOverrides:   overrides,
	}
}
