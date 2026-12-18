package rules

import (
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"buyamia-lfl-option-c-go/internal/domain"
	"github.com/shopspring/decimal"
)

func TestIndonesianUnitsAndAntiDoubleCount(t *testing.T) {
	u1 := ParseSupplierUnit("Bertolli EVOO", "botol 55ml")
	q1, _ := u1.BaseQtyDecimal()
	if u1.Dimension != domain.DimVolume || !q1.Equal(decimal.NewFromInt(55)) {
		t.Fatalf("expected 55ml VOLUME, got %+v", u1)
	}

	u2 := ParseSupplierUnit("Aqua Air Mineral", "botol 1,5 L")
	q2, _ := u2.BaseQtyDecimal()
	if !q2.Equal(decimal.NewFromInt(1500)) {
		t.Fatalf("expected 1500ml, got %s", q2)
	}

	u3 := ParseSupplierUnit("Coca Cola Original", "dus isi 24 kaleng @ 330ml")
	q3, _ := u3.BaseQtyDecimal()
	if !q3.Equal(decimal.NewFromInt(7920)) {
		t.Fatalf("expected 7920ml, got %s", q3)
	}

	u4 := ParseSupplierUnit("Sendok Makan Stainless 18/10", "2 lusin (24 pcs)")
	q4, _ := u4.BaseQtyDecimal()
	if u4.Dimension != domain.DimCount || !q4.Equal(decimal.NewFromInt(24)) {
		t.Fatalf("anti-double-count failed: got %+v", u4)
	}

	u5 := ParseSupplierUnit("Sunlight Professional Lime", "1 galon")
	if u5.Dimension != domain.DimContainerUnknown {
		t.Fatalf("chemical galon must be CONTAINER_UNKNOWN, got %+v", u5)
	}

	u6 := ParseSupplierUnit("Aqua Air Mineral", "1 galon")
	q6, _ := u6.BaseQtyDecimal()
	if u6.Dimension != domain.DimVolume || !q6.Equal(decimal.NewFromInt(19000)) {
		t.Fatalf("water galon must be 19000ml, got %+v", u6)
	}
}

func TestExactDecimalAndZeroSilentGuessOverride(t *testing.T) {
	c := domain.ClientItemInput{Name: "Olive oil extra virgin", Unit: "1 L", Quantity: 5, CurrentPrice: domain.FloatPtr(185000)}
	o := domain.SupplierOfferInput{ProductName: "Bertolli Extra Virgin Olive Oil", PackDescription: "botol 55ml", Price: 16500}
	conv := ComputePriceConversion(c, o, ParseClientUnit(c.Name, c.Unit), ParseSupplierUnit(o.ProductName, o.PackDescription))
	if conv.ConvertedPriceIDR == nil || *conv.ConvertedPriceIDR != 300000.0 || *conv.DiffPct != 62.16 {
		t.Fatalf("unexpected conversion: %+v", conv)
	}

	// Hard override on unknown container even if LLM says yes
	cMilk := domain.ClientItemInput{Name: "Susu UHT Greenfields", Unit: "1 L", Quantity: 24, CurrentPrice: domain.FloatPtr(21000)}
	oDus := domain.SupplierOfferInput{ProductName: "Greenfields UHT Full Cream", PackDescription: "1 dus", Price: 240000}
	cAST := ParseClientUnit(cMilk.Name, cMilk.Unit)
	sAST := ParseSupplierUnit(oDus.ProductName, oDus.PackDescription)
	convDus := ComputePriceConversion(cMilk, oDus, cAST, sAST)
	pol := SynthesizePolicyDecision(cMilk, oDus, cAST, sAST, convDus, domain.SemanticVerdict{Match: domain.VerdictYes, Reason: "Same milk"})
	if pol.Verdict != domain.VerdictUnsure || pol.ConvertedPriceIDR != nil || pol.ClarificationQuestion == nil || strings.Count(*pol.ClarificationQuestion, "?") != 1 {
		t.Fatalf("zero-silent-guess override failed: %+v", pol)
	}
}

func TestAll30SyntheticHardCases(t *testing.T) {
	raw, err := os.ReadFile(filepath.Join("..", "..", "..", "..", "datasets", "synthetic_30_cases.json"))
	if err != nil {
		t.Fatalf("read 30 cases: %v", err)
	}
	var dataset struct {
		Cases []struct {
			CaseID      string                      `json:"case_id"`
			ClientItem  domain.ClientItemInput      `json:"client_item"`
			Offers      []domain.SupplierOfferInput `json:"offers"`
			GroundTruth []struct {
				ExpectedMatch          string   `json:"expected_match"`
				ExpectedConvertedPrice *float64 `json:"expected_converted_price_idr"`
				ExpectedFlags          []string `json:"expected_flags"`
				MustHaveQuestion       bool     `json:"must_have_question"`
			} `json:"ground_truth"`
		} `json:"cases"`
	}
	if err := json.Unmarshal(raw, &dataset); err != nil {
		t.Fatalf("parse 30 cases: %v", err)
	}
	if len(dataset.Cases) != 30 {
		t.Fatalf("expected 30 cases, got %d", len(dataset.Cases))
	}

	for _, c := range dataset.Cases {
		cAST := ParseClientUnit(c.ClientItem.Name, c.ClientItem.Unit)
		for i, o := range c.Offers {
			sAST := ParseSupplierUnit(o.ProductName, o.PackDescription)
			conv := ComputePriceConversion(c.ClientItem, o, cAST, sAST)
			fp := EvaluateFastPath(c.ClientItem, o, cAST, sAST)
			var sem domain.SemanticVerdict
			if fp != nil {
				sem = *fp
			} else {
				sem = domain.SemanticVerdict{Match: domain.VerdictYes, Reason: "stub_llm_yes", Confidence: 0.95}
			}
			pol := SynthesizePolicyDecision(c.ClientItem, o, cAST, sAST, conv, sem)
			gt := c.GroundTruth[i]
			if string(pol.Verdict) != gt.ExpectedMatch {
				t.Fatalf("%s[%d] match mismatch: got=%s exp=%s (%s)", c.CaseID, i, pol.Verdict, gt.ExpectedMatch, pol.Reason)
			}
			if gt.ExpectedConvertedPrice == nil {
				if pol.ConvertedPriceIDR != nil {
					t.Fatalf("%s[%d] SILENT GUESS converted price=%v", c.CaseID, i, *pol.ConvertedPriceIDR)
				}
			} else {
				if pol.ConvertedPriceIDR == nil || math.Abs(*pol.ConvertedPriceIDR-*gt.ExpectedConvertedPrice) > 1.0 {
					t.Fatalf("%s[%d] price mismatch: got=%v exp=%v", c.CaseID, i, pol.ConvertedPriceIDR, *gt.ExpectedConvertedPrice)
				}
			}
			if gt.MustHaveQuestion && (pol.ClarificationQuestion == nil || strings.Count(*pol.ClarificationQuestion, "?") != 1) {
				t.Fatalf("%s[%d] expected strictly 1 question, got %v", c.CaseID, i, pol.ClarificationQuestion)
			}
		}
	}
}
