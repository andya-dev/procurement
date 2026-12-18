package rules

import (
	"fmt"
	"strings"

	"buyamia-lfl-option-c-go/internal/domain"
	"github.com/shopspring/decimal"
)

var packMultipliers = []int64{6, 12, 24, 36, 48}

func ComputePriceConversion(
	clientItem domain.ClientItemInput,
	offer domain.SupplierOfferInput,
	clientAST, supplierAST domain.UnitAST,
) domain.ConversionResult {
	// 1. Unknown container guard
	if clientAST.Dimension == domain.DimContainerUnknown || supplierAST.Dimension == domain.DimContainerUnknown {
		cw := supplierAST.Raw
		if supplierAST.ContainerWord != nil && *supplierAST.ContainerWord != "" {
			cw = *supplierAST.ContainerWord
		} else if clientAST.ContainerWord != nil && *clientAST.ContainerWord != "" {
			cw = *clientAST.ContainerWord
		}
		msg := fmt.Sprintf("Cannot convert '%s' to '%s': container '%s' does not specify exact count, weight, or volume.", supplierAST.Raw, clientAST.Raw, cw)
		return domain.ConversionResult{
			Status:          "CONTAINER_UNKNOWN",
			UnitMismatchMsg: &msg,
			AnomalyChecks:   []map[string]any{},
		}
	}

	// 2. Dimensional guard
	if clientAST.Dimension != supplierAST.Dimension {
		msg := fmt.Sprintf("Incompatible dimensions: client unit '%s' (%s) vs supplier pack '%s' (%s). Refusing to guess density or unit count.",
			clientAST.Raw, clientAST.Dimension, supplierAST.Raw, supplierAST.Dimension)
		return domain.ConversionResult{
			Status:          "UNIT_MISMATCH",
			UnitMismatchMsg: &msg,
			AnomalyChecks:   []map[string]any{},
		}
	}

	cQty, ok1 := clientAST.BaseQtyDecimal()
	sQty, ok2 := supplierAST.BaseQtyDecimal()
	if !ok1 || !ok2 || !cQty.IsPositive() || !sQty.IsPositive() {
		msg := "Missing positive base quantity for conversion."
		return domain.ConversionResult{Status: "CONTAINER_UNKNOWN", UnitMismatchMsg: &msg, AnomalyChecks: []map[string]any{}}
	}

	sPrice := decimal.NewFromFloat(offer.Price)
	converted := sPrice.Mul(cQty).Div(sQty).Round(2)
	sameSize := cQty.Equal(sQty)
	status := "CONVERTIBLE_DIFF_SIZE"
	if sameSize {
		status = "EXACT_SAME_SIZE"
	}

	cBaseU, sBaseU := "", ""
	if clientAST.BaseUnit != nil {
		cBaseU = *clientAST.BaseUnit
	}
	if supplierAST.BaseUnit != nil {
		sBaseU = *supplierAST.BaseUnit
	}
	formula := fmt.Sprintf("%s * (%s %s / %s %s) = %s IDR per %s", sPrice.String(), cQty.String(), cBaseU, sQty.String(), sBaseU, converted.StringFixed(2), clientItem.Unit)
	convF, _ := converted.Float64()

	if clientItem.CurrentPrice == nil {
		return domain.ConversionResult{
			Status:            status,
			ConvertedPriceIDR: &convF,
			ConversionFormula: &formula,
			PriceAnomaly:      false,
			AnomalyChecks:     []map[string]any{{"rule": "missing_client_price", "triggered": true}},
		}
	}

	cPriceRaw := decimal.NewFromFloat(*clientItem.CurrentPrice)
	cUnitPrice := cPriceRaw
	if clientItem.PriceBasis == "total_for_quantity" && clientItem.Quantity > 0 {
		cUnitPrice = cPriceRaw.Div(decimal.NewFromFloat(clientItem.Quantity))
	}

	diffIDR := converted.Sub(cUnitPrice).Round(2)
	diffPct := decimal.Zero
	if cUnitPrice.IsPositive() {
		diffPct = diffIDR.Div(cUnitPrice).Mul(decimal.NewFromInt(100)).Round(2)
	}

	// 3. Price Anomaly Guard
	checks := make([]map[string]any, 0, 5)
	anomaly := false
	anomalyKind := ""
	var hint *string

	zeroOrNeg := !sPrice.IsPositive()
	checks = append(checks, map[string]any{"rule": "non_positive_price", "triggered": zeroOrNeg})
	if zeroOrNeg {
		anomaly = true
		anomalyKind = "non_positive_price"
		h := fmt.Sprintf("Supplier price is Rp %s (invalid/zero) vs client price Rp %s.", sPrice.Round(0), cUnitPrice.Round(0))
		hint = &h
	}

	dpF, _ := diffPct.Float64()
	extremeClientPack := !zeroOrNeg && diffPct.LessThanOrEqual(decimal.NewFromInt(-95))
	if extremeClientPack {
		anomaly = true
		anomalyKind = "client_pack_basis_mismatch"
		checks = append(checks, map[string]any{"rule": "client_pack_basis_95pct", "triggered": true, "diff_pct": dpF})
		h := fmt.Sprintf("Client baseline (Rp %s per '%s') looks like a multi-unit box/pack price rather than a single unit (converted offer is Rp %s, %s%%).",
			cUnitPrice.Round(0), clientItem.Unit, converted.Round(0), diffPct.String())
		hint = &h
	}

	extremeLow := !zeroOrNeg && !extremeClientPack && diffPct.LessThanOrEqual(decimal.NewFromInt(-60))
	checks = append(checks, map[string]any{"rule": "extreme_discount_60pct", "triggered": extremeLow, "diff_pct": dpF})
	if extremeLow {
		anomaly = true
		tenX := decimal.Zero
		if cUnitPrice.IsPositive() {
			tenX = converted.Mul(decimal.NewFromInt(10)).Div(cUnitPrice)
		}
		if tenX.GreaterThanOrEqual(decimal.RequireFromString("0.85")) && tenX.LessThanOrEqual(decimal.RequireFromString("1.15")) && sameSize {
			anomalyKind = "supplier_10x_missing_zero"
			h := fmt.Sprintf("Price is %s%% lower (Rp %s vs Rp %s) — likely a 10x missing-zero typo.", diffPct.String(), converted.Round(0), cUnitPrice.Round(0))
			hint = &h
		} else if tenX.GreaterThanOrEqual(decimal.RequireFromString("0.75")) && tenX.LessThanOrEqual(decimal.RequireFromString("1.25")) {
			anomalyKind = "possible_10x_typo"
			h := fmt.Sprintf("Price is %s%% lower (Rp %s vs Rp %s) — likely a 10x missing-zero typo.", diffPct.String(), converted.Round(0), cUnitPrice.Round(0))
			hint = &h
		} else {
			anomalyKind = "extreme_low_price"
			h := fmt.Sprintf("Price is unusually low (%s%% below client price Rp %s) — possible pricing error.", diffPct.String(), cUnitPrice.Round(0))
			hint = &h
		}
	}

	// Steep bulk-vs-base-unit discount (-42% to -60%)
	packLower := strings.ToLower(offer.PackDescription)
	isBulkOffer := false
	for _, bw := range []string{"jerigen", "jerrycan", "karton", "carton", "karung", "sak", "sack", "drum", "pail"} {
		if strings.Contains(packLower, bw) {
			isBulkOffer = true
			break
		}
	}
	cuLower := strings.ToLower(strings.TrimSpace(clientItem.Unit))
	isBaseClientUnit := cuLower == "l" || cuLower == "liter" || cuLower == "litre" || cuLower == "kg" || cuLower == "kilogram"
	if !zeroOrNeg && !anomaly && isBulkOffer && isBaseClientUnit && diffPct.LessThanOrEqual(decimal.NewFromInt(-42)) {
		anomaly = true
		anomalyKind = "bulk_vs_retail_pack_check"
		checks = append(checks, map[string]any{"rule": "steep_bulk_gap_42pct", "triggered": true, "diff_pct": dpF})
		h := fmt.Sprintf("Converted bulk price (Rp %s/%s) is %s%% below client price (Rp %s) — check whether client's current price is for bulk %s or smaller bottles.",
			converted.Round(0), clientItem.Unit, diffPct.Abs().Round(0), cUnitPrice.Round(0), offer.PackDescription)
		hint = &h
	}

	extremeHigh := !zeroOrNeg && diffPct.GreaterThanOrEqual(decimal.NewFromInt(300))
	checks = append(checks, map[string]any{"rule": "extreme_markup_300pct", "triggered": extremeHigh, "diff_pct": dpF})
	if extremeHigh {
		anomaly = true
		rDec := decimal.Zero
		if cUnitPrice.IsPositive() {
			rDec = converted.Div(cUnitPrice)
		}
		var matchedPack int64
		for _, m := range packMultipliers {
			lo := decimal.NewFromInt(m).Mul(decimal.RequireFromString("0.92"))
			hi := decimal.NewFromInt(m).Mul(decimal.RequireFromString("1.08"))
			if rDec.GreaterThanOrEqual(lo) && rDec.LessThanOrEqual(hi) {
				matchedPack = m
				break
			}
		}
		rFloat, _ := rDec.Float64()
		if matchedPack > 0 {
			anomalyKind = "pack_vs_unit_confusion"
			checks = append(checks, map[string]any{"rule": "pack_vs_unit_confusion", "triggered": true, "multiplier": matchedPack})
			packLabel := offer.PackDescription
			if packLabel == "" {
				packLabel = clientItem.Unit
			}
			h := fmt.Sprintf("Price is %.1fx higher (+%s%%) — supplier likely quoted a %d-unit carton price for a single '%s'.", rFloat, diffPct.String(), matchedPack, packLabel)
			hint = &h
		} else if rDec.GreaterThanOrEqual(decimal.NewFromInt(8)) && rDec.LessThanOrEqual(decimal.RequireFromString("12.5")) {
			anomalyKind = "ten_x_extra_zero_typo"
			checks = append(checks, map[string]any{"rule": "ten_x_extra_zero_typo", "triggered": true})
			h := fmt.Sprintf("Price is ~10x higher (+%s%%, Rp %s vs Rp %s) — likely an extra-zero typo.", diffPct.String(), converted.Round(0), cUnitPrice.Round(0))
			hint = &h
		} else {
			anomalyKind = "extreme_high_price"
			h := fmt.Sprintf("Converted price Rp %s is +%s%% above client price Rp %s — likely a pricing error.", converted.Round(0), diffPct.String(), cUnitPrice.Round(0))
			hint = &h
		}
	}

	diffF, _ := diffIDR.Float64()
	return domain.ConversionResult{
		Status:            status,
		ConvertedPriceIDR: &convF,
		DiffIDR:           &diffF,
		DiffPct:           &dpF,
		ConversionFormula: &formula,
		PriceAnomaly:      anomaly,
		AnomalyKind:       anomalyKind,
		AnomalyHint:       hint,
		AnomalyChecks:     checks,
	}
}
