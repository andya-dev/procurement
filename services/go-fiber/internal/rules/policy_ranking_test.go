package rules

import (
	"strings"
	"testing"

	"buyamia-lfl-option-c-go/internal/domain"
)

func TestPolicyHardOverridesZeroSilentGuessAndEnglishQuestions(t *testing.T) {
	client := domain.ClientItemInput{
		Name:         "Susu UHT Full Cream Greenfields",
		Unit:         "1 L",
		Quantity:     24,
		CurrentPrice: domain.FloatPtr(22000),
	}
	clientAST := ParseSupplierUnit(client.Name, client.Unit)

	// 1. Unknown container ("1 dus") MUST override 'yes' -> 'unsure' + nil price + English question
	offerDus := domain.SupplierOfferInput{
		SupplierName:    domain.StrPtr("UD Ubud Beverage"),
		ProductName:     "Greenfields UHT Full Cream",
		PackDescription: "1 dus",
		Price:           235000,
	}
	supAST := ParseSupplierUnit(offerDus.ProductName, offerDus.PackDescription)
	conv := ComputePriceConversion(client, offerDus, clientAST, supAST)
	semYes := domain.SemanticVerdict{Match: domain.VerdictYes, Reason: "Same product", Confidence: 0.99}
	dec := SynthesizePolicyDecision(client, offerDus, clientAST, supAST, conv, semYes)

	if dec.Verdict != domain.VerdictUnsure {
		t.Fatalf("expected unsure on unknown container, got %s", dec.Verdict)
	}
	if dec.ConvertedPriceIDR != nil {
		t.Fatalf("expected nil price on unknown container, got %v", *dec.ConvertedPriceIDR)
	}
	if dec.ClarificationQuestion == nil || !strings.HasPrefix(*dec.ClarificationQuestion, "What is the exact content") {
		t.Fatalf("expected clean English clarification question, got %v", dec.ClarificationQuestion)
	}

	// 2. Price anomaly (12x typo: Rp 456,000 for 1 L vs Rp 38,000) -> 'unsure' + English anomaly question
	oatClient := domain.ClientItemInput{Name: "Oatside Barista Blend", Unit: "1 L", Quantity: 36, CurrentPrice: domain.FloatPtr(38000)}
	oatAST := ParseSupplierUnit(oatClient.Name, oatClient.Unit)
	typoOffer := domain.SupplierOfferInput{ProductName: "Oatside Barista Blend", PackDescription: "1 L", Price: 456000}
	typoAST := ParseSupplierUnit(typoOffer.ProductName, typoOffer.PackDescription)
	typoConv := ComputePriceConversion(oatClient, typoOffer, oatAST, typoAST)
	typoDec := SynthesizePolicyDecision(oatClient, typoOffer, oatAST, typoAST, typoConv, semYes)
	if typoDec.Verdict != domain.VerdictUnsure {
		t.Fatalf("expected unsure on 12x price typo, got %s", typoDec.Verdict)
	}
	if typoDec.ClarificationQuestion == nil || !strings.Contains(*typoDec.ClarificationQuestion, "anomalous") {
		t.Fatalf("expected English anomaly question, got %v", typoDec.ClarificationQuestion)
	}

	// 3. Brand mismatch deterministic fast path -> English question
	brandOffer := domain.SupplierOfferInput{ProductName: "Ultra Milk UHT Full Cream", PackDescription: "1 L", Price: 20000}
	brandAST := ParseSupplierUnit(brandOffer.ProductName, brandOffer.PackDescription)
	fp := EvaluateFastPath(client, brandOffer, clientAST, brandAST)
	if fp == nil || fp.Match != domain.VerdictUnsure || !fp.DifferentBrand {
		t.Fatalf("expected deterministic brand guard unsure, got %+v", fp)
	}
	if fp.ClarificationQuestion == nil || !strings.Contains(*fp.ClarificationQuestion, "Is substituting brand") {
		t.Fatalf("expected English brand question, got %v", fp.ClarificationQuestion)
	}
}

func TestRankingAndConclusionSelectsLowestComparable(t *testing.T) {
	client := domain.ClientItemInput{Name: "Greenfields UHT Milk", Unit: "1 L", Quantity: 24, CurrentPrice: domain.FloatPtr(22000)}
	p1, p2 := 20000.0, 21000.0
	d1, d2 := -2000.0, -1000.0
	pct1, pct2 := -9.09, -4.55

	offers := []domain.SupplierOfferInput{
		{SupplierName: domain.StrPtr("Supplier B"), ProductName: "Greenfields UHT", PackDescription: "1 L", Price: 21000},
		{SupplierName: domain.StrPtr("Supplier A"), ProductName: "Greenfields UHT", PackDescription: "1 L", Price: 20000},
		{SupplierName: domain.StrPtr("Supplier C"), ProductName: "Condensed Milk", PackDescription: "370g", Price: 12500},
	}
	results := []domain.OfferCheckResult{
		{OfferIndex: 0, SupplierName: domain.StrPtr("Supplier B"), ProductName: "Greenfields UHT", Match: domain.VerdictYes, ConvertedPriceIDR: &p2, DiffIDR: &d2, DiffPct: &pct2},
		{OfferIndex: 1, SupplierName: domain.StrPtr("Supplier A"), ProductName: "Greenfields UHT", Match: domain.VerdictYes, ConvertedPriceIDR: &p1, DiffIDR: &d1, DiffPct: &pct1},
		{OfferIndex: 2, SupplierName: domain.StrPtr("Supplier C"), ProductName: "Condensed Milk", Match: domain.VerdictNo},
	}
	conclusion := ApplyRankingAndConclusion(client, offers, results)
	if results[1].Rank == nil || *results[1].Rank != 1 {
		t.Fatalf("expected Supplier A ranked #1, got %v", results[1].Rank)
	}
	if conclusion.Status != "SAVINGS_FOUND" {
		t.Fatalf("expected SAVINGS_FOUND conclusion, got %+v", conclusion)
	}
}
