package rules

import (
	"fmt"
	"math"
	"sort"
	"strings"

	"buyamia-lfl-option-c-go/internal/domain"
)

func fmtIDR(val float64) string {
	neg := math.Round(val) < 0
	abs := int64(math.Round(math.Abs(val)))
	s := fmt.Sprintf("%d", abs)
	n := len(s)
	if n > 3 {
		var b strings.Builder
		rem := n % 3
		if rem > 0 {
			b.WriteString(s[:rem])
			if n > rem {
				b.WriteByte('.')
			}
		}
		for i := rem; i < n; i += 3 {
			if i > rem {
				b.WriteByte('.')
			}
			b.WriteString(s[i : i+3])
		}
		s = b.String()
	}
	if neg {
		return "-Rp " + s
	}
	return "Rp " + s
}

func hasFlag(flags []string, target string) bool {
	for _, f := range flags {
		if f == target {
			return true
		}
	}
	return false
}

func floatPtr(v float64) *float64 { return &v }
func intPtr(v int) *int           { return &v }

// ApplyRankingAndConclusion runs Stage 5: 0-Token, <0.1ms deterministic ranking & executive conclusion.
func ApplyRankingAndConclusion(
	clientItem domain.ClientItemInput,
	offers []domain.SupplierOfferInput,
	results []domain.OfferCheckResult,
) domain.ComparisonConclusion {
	type compRef struct {
		idx   int
		price float64
		offer int
	}
	var comp []compRef
	clarificationCount := 0
	rejectedCount := 0

	for i := range results {
		r := &results[i]
		if r.Match == domain.VerdictYes && r.ConvertedPriceIDR != nil {
			comp = append(comp, compRef{idx: i, price: *r.ConvertedPriceIDR, offer: r.OfferIndex})
		} else if r.Match == domain.VerdictUnsure {
			clarificationCount++
		} else if r.Match == domain.VerdictNo {
			rejectedCount++
		}
	}

	sort.Slice(comp, func(i, j int) bool {
		if comp[i].price != comp[j].price {
			return comp[i].price < comp[j].price
		}
		return comp[i].offer < comp[j].offer
	})

	rankMap := make(map[int]int, len(comp))
	for i, c := range comp {
		rankMap[c.offer] = i + 1
	}

	supplierLabel := func(r *domain.OfferCheckResult) string {
		if r.SupplierName != nil && strings.TrimSpace(*r.SupplierName) != "" {
			return strings.TrimSpace(*r.SupplierName)
		}
		if r.OfferIndex >= 0 && r.OfferIndex < len(offers) && offers[r.OfferIndex].SupplierName != nil {
			sn := strings.TrimSpace(*offers[r.OfferIndex].SupplierName)
			if sn != "" {
				return sn
			}
		}
		return fmt.Sprintf("Supplier #%d", r.OfferIndex+1)
	}

	var winner *domain.OfferCheckResult
	var runnerUp *domain.OfferCheckResult
	if len(comp) > 0 {
		winner = &results[comp[0].idx]
	}
	if len(comp) > 1 {
		runnerUp = &results[comp[1].idx]
	}

	unitStr := strings.TrimSpace(clientItem.Unit)
	if unitStr == "" {
		unitStr = "unit"
	}

	for i := range results {
		r := &results[i]
		lbl := supplierLabel(r)
		r.SupplierName = &lbl

		if rk, ok := rankMap[r.OfferIndex]; ok && r.ConvertedPriceIDR != nil {
			r.Rank = intPtr(rk)
			priceStr := fmt.Sprintf("%s/%s", fmtIDR(*r.ConvertedPriceIDR), unitStr)
			diff := 0.0
			if r.DiffIDR != nil {
				diff = *r.DiffIDR
			}
			pct := 0.0
			if r.DiffPct != nil {
				pct = *r.DiffPct
			}

			var vsBase string
			if clientItem.CurrentPrice == nil {
				vsBase = "no baseline price provided to compare"
			} else if diff < 0 {
				vsBase = fmt.Sprintf("saves %s (%.2f%%) vs current %s", fmtIDR(math.Abs(diff)), pct, fmtIDR(*clientItem.CurrentPrice))
			} else if diff > 0 {
				vsBase = fmt.Sprintf("+%s (+%.2f%%) above current %s", fmtIDR(diff), pct, fmtIDR(*clientItem.CurrentPrice))
			} else {
				vsBase = fmt.Sprintf("matches current baseline (%s)", fmtIDR(*clientItem.CurrentPrice))
			}

			if rk == 1 {
				parts := []string{fmt.Sprintf("Ranked #1 (Lowest Comparable) at %s — %s.", priceStr, vsBase)}
				if diff < 0 && clientItem.PriceBasis != "total_line" && clientItem.Quantity > 1 {
					monthly := math.Abs(diff) * clientItem.Quantity
					parts = append(parts, fmt.Sprintf("Est. savings %s across %g × %s.", fmtIDR(monthly), clientItem.Quantity, unitStr))
				}
				if runnerUp != nil && runnerUp.ConvertedPriceIDR != nil {
					gap := *runnerUp.ConvertedPriceIDR - *r.ConvertedPriceIDR
					if gap > 0 {
						parts = append(parts, fmt.Sprintf("%s/%s cheaper than #2 (%s).", fmtIDR(gap), unitStr, supplierLabel(runnerUp)))
					} else {
						parts = append(parts, fmt.Sprintf("Tied on unit price with #2 (%s).", supplierLabel(runnerUp)))
					}
				} else if len(comp) == 1 {
					parts = append(parts, "Only verified comparable quote in this check.")
				}
				if hasFlag(r.Flags, "price_looks_like_error") {
					parts = append(parts, "Caution: flagged as possible price error — verify quote before PO.")
				} else if hasFlag(r.Flags, "different_size") {
					parts = append(parts, fmt.Sprintf("Note: normalized from different pack size (%s).", r.PackDescription))
				}
				r.RankReason = strings.Join(parts, " ")
			} else {
				parts := []string{fmt.Sprintf("Ranked #%d Comparable at %s — %s.", rk, priceStr, vsBase)}
				if winner != nil && winner.ConvertedPriceIDR != nil {
					gap := *r.ConvertedPriceIDR - *winner.ConvertedPriceIDR
					gapPct := 0.0
					if *winner.ConvertedPriceIDR > 0 {
						gapPct = (gap / *winner.ConvertedPriceIDR) * 100.0
					}
					if gap > 0 {
						parts = append(parts, fmt.Sprintf("%s/%s (+%.2f%%) more expensive than #1 (%s).", fmtIDR(gap), unitStr, gapPct, supplierLabel(winner)))
					} else {
						parts = append(parts, fmt.Sprintf("Same normalized price as #1 (%s).", supplierLabel(winner)))
					}
				}
				r.RankReason = strings.Join(parts, " ")
			}
		} else if r.Match == domain.VerdictUnsure {
			r.RankReason = "Unranked (Needs Clarification): excluded from ranking until staff confirms the open question (zero silent guessing)."
		} else if r.Match == domain.VerdictNo {
			r.RankReason = "Unranked (Not Comparable): excluded from price ranking because this quote is not a like-for-like product match."
		} else {
			r.RankReason = "Unranked (Unconvertible Unit): product matches, but pack unit cannot be converted deterministically without guessing."
		}
	}

	caveats := make([]string, 0)
	if winner != nil && winner.ConvertedPriceIDR != nil {
		wName := supplierLabel(winner)
		diff := 0.0
		if winner.DiffIDR != nil {
			diff = *winner.DiffIDR
		}
		pct := 0.0
		if winner.DiffPct != nil {
			pct = *winner.DiffPct
		}
		savingsPerUnit := math.Round(-diff*100.0) / 100.0
		estMonthly := savingsPerUnit
		if clientItem.PriceBasis != "total_line" {
			estMonthly = math.Round(savingsPerUnit*clientItem.Quantity*100.0) / 100.0
		}

		if hasFlag(winner.Flags, "price_looks_like_error") {
			caveats = append(caveats, fmt.Sprintf("%s's quote triggered a price anomaly check — double-check unit/pack before issuing PO.", wName))
		}
		if hasFlag(winner.Flags, "different_size") {
			caveats = append(caveats, fmt.Sprintf("Pack size differs (%s vs %s) — confirm storage capacity and MOQ.", winner.PackDescription, unitStr))
		}
		if clarificationCount > 0 {
			caveats = append(caveats, fmt.Sprintf("%d other quote(s) still need clarification before final supplier award.", clarificationCount))
		}

		var status, headline string
		var summaryParts []string
		if clientItem.CurrentPrice == nil {
			status = "NO_SAVINGS_BASELINE_BEST"
			headline = fmt.Sprintf("%s is #1 Lowest Comparable at %s/%s (no baseline price)", wName, fmtIDR(*winner.ConvertedPriceIDR), unitStr)
			summaryParts = append(summaryParts, fmt.Sprintf("%s (%s) ranks #1 among %d comparable quote(s) at %s/%s. No client baseline price was supplied to compute savings.",
				wName, winner.ProductName, len(comp), fmtIDR(*winner.ConvertedPriceIDR), unitStr))
		} else if diff < 0 {
			status = "SAVINGS_FOUND"
			headline = fmt.Sprintf("%s is #1 Lowest Comparable — saves %s (%.2f%%) per %s", wName, fmtIDR(math.Abs(diff)), pct, unitStr)
			suffix := "."
			if clientItem.PriceBasis != "total_line" && clientItem.Quantity > 1 {
				suffix = fmt.Sprintf(" (est. %s across %g × %s).", fmtIDR(estMonthly), clientItem.Quantity, unitStr)
			}
			summaryParts = append(summaryParts, fmt.Sprintf("%s (%s) ranks #1 at %s/%s, saving %s (%.2f%%) vs your current %s/%s%s",
				wName, winner.ProductName, fmtIDR(*winner.ConvertedPriceIDR), unitStr, fmtIDR(math.Abs(diff)), pct, fmtIDR(*clientItem.CurrentPrice), unitStr, suffix))
		} else if diff == 0 {
			status = "NO_SAVINGS_BASELINE_BEST"
			headline = fmt.Sprintf("%s matches your current baseline (%s/%s)", wName, fmtIDR(*winner.ConvertedPriceIDR), unitStr)
			summaryParts = append(summaryParts, fmt.Sprintf("%s (%s) ranks #1 among %d comparable quote(s), matching your current %s/%s with no unit savings.",
				wName, winner.ProductName, len(comp), fmtIDR(*clientItem.CurrentPrice), unitStr))
		} else {
			status = "NO_SAVINGS_BASELINE_BEST"
			headline = fmt.Sprintf("Current baseline is still cheaper — lowest comparable is +%s (+%.2f%%)", fmtIDR(diff), pct)
			summaryParts = append(summaryParts, fmt.Sprintf("%s (%s) is the lowest comparable quote at %s/%s, which is +%s (+%.2f%%) above your current %s/%s. Keep current supplier or negotiate.",
				wName, winner.ProductName, fmtIDR(*winner.ConvertedPriceIDR), unitStr, fmtIDR(diff), pct, fmtIDR(*clientItem.CurrentPrice), unitStr))
		}

		if runnerUp != nil && runnerUp.ConvertedPriceIDR != nil {
			gap := *runnerUp.ConvertedPriceIDR - *winner.ConvertedPriceIDR
			if gap > 0 {
				summaryParts = append(summaryParts, fmt.Sprintf("Beats #2 (%s) by %s/%s.", supplierLabel(runnerUp), fmtIDR(gap), unitStr))
			}
		}
		if clarificationCount > 0 || rejectedCount > 0 {
			summaryParts = append(summaryParts, fmt.Sprintf("Breakdown: %d comparable, %d needs clarification, %d not a match.", len(comp), clarificationCount, rejectedCount))
		}

		wProd := winner.ProductName
		return domain.ComparisonConclusion{
			RecommendedOfferIndex:      intPtr(winner.OfferIndex),
			RecommendedSupplierName:    &wName,
			RecommendedProductName:     &wProd,
			RecommendedUnitPriceIDR:    floatPtr(*winner.ConvertedPriceIDR),
			SavingsPerUnitIDR:          floatPtr(savingsPerUnit),
			SavingsPct:                 floatPtr(pct),
			EstimatedMonthlySavingsIDR: floatPtr(estMonthly),
			ComparableCount:            len(comp),
			ClarificationCount:         clarificationCount,
			RejectedCount:              rejectedCount,
			Status:                     status,
			Headline:                   headline,
			Summary:                    strings.Join(summaryParts, " "),
			Caveats:                    caveats,
		}
	}

	if clarificationCount > 0 {
		caveats = append(caveats, fmt.Sprintf("Resolve %d open clarification ticket(s) to unlock normalized price comparison.", clarificationCount))
		return domain.ComparisonConclusion{
			ComparableCount:    0,
			ClarificationCount: clarificationCount,
			RejectedCount:      rejectedCount,
			Status:             "PENDING_CLARIFICATION",
			Headline:           "No comparable winner yet — clarification required",
			Summary: fmt.Sprintf("0 of %d quote(s) can be ranked yet: %d require human clarification and %d were rejected as non-comparable. Zero silent guessing applied.",
				len(results), clarificationCount, rejectedCount),
			Caveats: caveats,
		}
	}

	return domain.ComparisonConclusion{
		ComparableCount:    0,
		ClarificationCount: 0,
		RejectedCount:      rejectedCount,
		Status:             "NO_COMPARABLE_MATCH",
		Headline:           "No comparable supplier quotes found",
		Summary: fmt.Sprintf("None of the %d submitted quote(s) matched '%s' like-for-like. Keep your current supplier or request new quotes.",
			len(results), clientItem.Name),
		Caveats: caveats,
	}
}
