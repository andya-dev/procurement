package rules

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"math"
	"regexp"
	"sort"
	"strconv"
	"strings"

	"buyamia-lfl-option-c-go/internal/domain"
)

type synPair struct {
	re   *regexp.Regexp
	repl string
}

type contraPair struct {
	a      *regexp.Regexp
	b      *regexp.Regexp
	reason string
}

type brandEntry struct {
	name string
	re   *regexp.Regexp
}

var (
	synonyms = []synPair{
		{regexp.MustCompile(`(?i)\bmigor\b`), "minyak goreng"},
		{regexp.MustCompile(`(?i)\bcooking\s*oil\b`), "minyak goreng"},
		{regexp.MustCompile(`(?i)\blkk\b`), "lee kum kee"},
		{regexp.MustCompile(`(?i)\bevoo\b`), "extra virgin olive oil"},
		{regexp.MustCompile(`(?i)\bminyak\s+zaitun\b`), "olive oil"},
		{regexp.MustCompile(`(?i)\bskm\b`), "susu kental manis"},
		{regexp.MustCompile(`(?i)\bkkm\b`), "susu kental manis"},
		{regexp.MustCompile(`(?i)\bkrimer\s+kental\s+manis\b`), "susu kental manis"},
		{regexp.MustCompile(`(?i)\bsweetened\s+condensed\s+milk\b`), "susu kental manis"},
		{regexp.MustCompile(`(?i)\boyster\s+sauce\b`), "saus tiram"},
		{regexp.MustCompile(`(?i)\bsweet\s+soy\s+sauce\b`), "kecap manis"},
		{regexp.MustCompile(`(?i)\bmentega\s+tawar\b`), "unsalted butter"},
		{regexp.MustCompile(`(?i)\bmentega\b`), "butter"},
		{regexp.MustCompile(`(?i)\bkeju\b`), "cheese"},
		{regexp.MustCompile(`(?i)\bgula\s+pasir\b`), "white sugar"},
		{regexp.MustCompile(`(?i)\btisu\s+wajah\b`), "facial tissue"},
		{regexp.MustCompile(`(?i)\bsabun\s+cuci\s+piring\b`), "dishwashing liquid"},
		{regexp.MustCompile(`(?i)\bdada\s+ayam\b`), "chicken breast"},
		{regexp.MustCompile(`(?i)\bpaha\s+ayam\b`), "chicken thigh"},
		{regexp.MustCompile(`(?i)\bbiji\s+kopi\b`), "coffee bean"},
		{regexp.MustCompile(`(?i)\bsusu\s+segar\b`), "fresh milk"},
		{regexp.MustCompile(`(?i)\bsusu\s+oat\b`), "oat milk"},
		{regexp.MustCompile(`(?i)\bsantan\s+kelapa\b`), "santan"},
		{regexp.MustCompile(`(?i)\bsirup\b`), "syrup"},
		{regexp.MustCompile(`(?i)\bsendok\s+makan\b`), "dinner spoon"},
		{regexp.MustCompile(`(?i)\bgarpu\s+makan\b`), "dinner fork"},
		{regexp.MustCompile(`(?i)\bhanduk\s+mandi\b`), "bath towel"},
		{regexp.MustCompile(`(?i)\bcabe\b`), "cabai"},
		{regexp.MustCompile(`(?i)\btomat\s+merah\b`), "red tomato"},
		{regexp.MustCompile(`(?i)\bjeruk\s+nipis\b`), "lime"},
	}

	reMeasureStrip = regexp.MustCompile(`(?i)\b\d+(?:[.,]\d+)?\s*(?:kg|gr|g|mg|ml|l|lt|ltr|liter|pcs|ons|oz|gsm)\b`)
	reNonAlnum     = regexp.MustCompile(`[^a-z0-9\s]`)
	reGround       = regexp.MustCompile(`(?i)\b(bubuk|bubuk\s+halus|ground|fine\s+ground|powder)\b`)
	reWhole        = regexp.MustCompile(`(?i)\b(whole\s*bean|biji\s+utuh|roasted\s+bean)\b`)
	reSingleServe  = regexp.MustCompile(`(?i)\b(beer|bir|bintang|heineken|pilsener|lager|ale|stout|pocari|isotonic|coca\s*cola|coke|sprite|fanta|pepsi|soda\s*water|tonic\s*water|ginger\s*ale|polaris|schweppes|red\s*bull|energy\s*drink|sparkling\s*water|soft\s*drink)\b`)
	reIndivVol     = regexp.MustCompile(`(?i)\b(\d+(?:[.,]\d+)?)\s*(ml|l|liter)\b`)
	reCanFmt       = regexp.MustCompile(`(?i)\b(can|cans|kaleng|klg)\b`)
	reBottlePetFmt = regexp.MustCompile(`(?i)\b(pet|bottle|bottles|botol|btl)\b`)
	reGalonWord    = regexp.MustCompile(`(?i)\b(galon|gallon)\b`)
	reMinWater     = regexp.MustCompile(`(?i)\b(mineral\s*water|air\s*mineral|drinking\s*water)\b`)

	contradictions = []contraPair{
		{regexp.MustCompile(`(?i)\bkecap\s+manis\b`), regexp.MustCompile(`(?i)\bkecap\s+asin\b`), "Incompatible soy sauce variant: Kecap Manis (sweet) vs Kecap Asin (salty)."},
		{regexp.MustCompile(`(?i)\b(uht|fresh\s*milk|full\s*cream)\b`), regexp.MustCompile(`(?i)\b(susu\s+kental\s+manis|skm|condensed\s+milk)\b`), "Different dairy product class: UHT/Fresh Milk vs Sweetened Condensed Milk (SKM)."},
		{regexp.MustCompile(`(?i)\b(chicken\s+breast|dada|fillet)\b`), regexp.MustCompile(`(?i)\b(karkas|carcass|whole\s+chicken|utuh)\b`), "Different poultry cut/yield: Boneless Fillet vs Whole Carcass (Karkas)."},
		{regexp.MustCompile(`(?i)\b(chicken\s+breast|dada)\b`), regexp.MustCompile(`(?i)\b(chicken\s+thigh|paha)\b`), "Different poultry cut: Chicken Breast (Dada) vs Chicken Thigh (Paha)."},
		{regexp.MustCompile(`(?i)\barabica\b`), regexp.MustCompile(`(?i)\brobusta\b`), "Different coffee species: Arabica vs Robusta."},
		{regexp.MustCompile(`(?i)\bextra\s+virgin\b`), regexp.MustCompile(`(?i)\bpomace\b`), "Different olive oil grade: Extra Virgin Olive Oil vs Pomace Olive Oil."},
		{regexp.MustCompile(`(?i)\btenderloin\b`), regexp.MustCompile(`(?i)\b(striploin|sirloin|ribeye)\b`), "Different beef primal cut: Tenderloin vs Striploin/Sirloin/Ribeye."},
		{regexp.MustCompile(`(?i)\bsparkling\b`), regexp.MustCompile(`(?i)\b(still|natural\s+still)\b`), "Different water type: Sparkling vs Still water."},
		{regexp.MustCompile(`(?i)\b(regular|original)\b`), regexp.MustCompile(`(?i)\b(zero\s*sugar|zero|diet|sugar\s*free)\b`), "Different beverage formulation: Regular vs Zero Sugar/Diet."},
	}

	knownBrands = buildBrands([]string{
		"frisian flag", "elle & vire", "lee kum kee", "cakra kembar", "lamb weston",
		"sinar dunia", "greenfields", "rose brand", "super pell", "coca cola", "carnation",
		"schweppes", "bertolli", "tropical", "indofood", "paperone", "sunlight", "lifebuoy",
		"la fonte", "oatside", "diamond", "maestro", "davinci", "bogasari", "barilla",
		"anchor", "borges", "bimoli", "kewpie", "dilmah", "gulaku", "mccain", "oatly",
		"ultra", "sunco", "sania", "bango", "saori", "kraft", "equil", "monin", "paseo",
		"rinso", "kara", "aqua", "cleo", "abc",
	})

	fillerTokens = map[string]bool{
		"lokal": true, "segar": true, "fresh": true, "asli": true, "spesial": true,
		"special": true, "original": true, "regular": true, "premium": true, "super": true,
		"refill": true, "professional": true, "oat": true, "milk": true, "sauce": true,
		"can": true, "botol": true, "pack": true, "bag": true,
	}
)

func buildBrands(names []string) []brandEntry {
	out := make([]brandEntry, 0, len(names))
	for _, n := range names {
		out = append(out, brandEntry{
			name: n,
			re:   regexp.MustCompile(`(?i)\b` + regexp.QuoteMeta(n) + `\b`),
		})
	}
	return out
}

func NormalizeProductText(text string) string {
	s := strings.ReplaceAll(strings.ToLower(strings.TrimSpace(text)), "coca-cola", "coca cola")
	for _, sp := range synonyms {
		s = sp.re.ReplaceAllString(s, sp.repl)
	}
	s = reMeasureStrip.ReplaceAllString(s, " ")
	s = reNonAlnum.ReplaceAllString(s, " ")
	return strings.Join(strings.Fields(s), " ")
}

func ExtractBrand(text string) string {
	norm := NormalizeProductText(text)
	for _, b := range knownBrands {
		if b.re.MatchString(norm) {
			return b.name
		}
	}
	return ""
}

func ComputePairHash(clientItem domain.ClientItemInput, offer domain.SupplierOfferInput, cAST, sAST domain.UnitAST) string {
	cNorm := NormalizeProductText(clientItem.Name)
	sNorm := NormalizeProductText(offer.ProductName)
	sig := fmt.Sprintf("%s|%s||%s|%s", cNorm, formatSpecs(cAST.NonConvertibleSpecs), sNorm, formatSpecs(sAST.NonConvertibleSpecs))
	sum := sha256.Sum256([]byte(sig))
	return hex.EncodeToString(sum[:])[:32]
}

func SemanticPairText(clientItem domain.ClientItemInput, offer domain.SupplierOfferInput) string {
	return fmt.Sprintf("client: %s || supplier: %s", NormalizeProductText(clientItem.Name), NormalizeProductText(offer.ProductName))
}

func formatSpecs(m map[string]string) string {
	if len(m) == 0 {
		return ""
	}
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	parts := make([]string, 0, len(keys))
	for _, k := range keys {
		parts = append(parts, k+"="+m[k])
	}
	return strings.Join(parts, ",")
}

func titleCase(s string) string {
	words := strings.Fields(s)
	for i, w := range words {
		if len(w) > 0 {
			words[i] = strings.ToUpper(w[:1]) + w[1:]
		}
	}
	return strings.Join(words, " ")
}

func EvaluateFastPath(
	clientItem domain.ClientItemInput,
	offer domain.SupplierOfferInput,
	cAST, sAST domain.UnitAST,
) *domain.SemanticVerdict {
	cNorm := NormalizeProductText(clientItem.Name)
	sNorm := NormalizeProductText(offer.ProductName)

	// 1. Non-convertible specs
	for _, key := range []string{"cup_oz", "gsm", "ply"} {
		cv, ok1 := cAST.NonConvertibleSpecs[key]
		sv, ok2 := sAST.NonConvertibleSpecs[key]
		if ok1 && ok2 && cv != sv {
			return &domain.SemanticVerdict{
				Match:             domain.VerdictNo,
				Reason:            fmt.Sprintf("Incompatible physical specification (%s): client requires %s, supplier offers %s.", key, cv, sv),
				DifferentSizeSpec: key == "cup_oz",
				Source:            "deterministic_spec_guard",
				Confidence:        1.0,
			}
		}
	}

	// 1B. Single-serve packaged beverage portion size / format mismatch
	cFull := clientItem.Name + " " + clientItem.Unit
	sFull := offer.ProductName + " " + offer.PackDescription
	if reSingleServe.MatchString(cFull) || reSingleServe.MatchString(sFull) {
		cm := reIndivVol.FindStringSubmatch(clientItem.Name)
		if len(cm) != 3 {
			cm = reIndivVol.FindStringSubmatch(clientItem.Unit)
		}
		sm := reIndivVol.FindStringSubmatch(offer.ProductName)
		if len(cm) == 3 && len(sm) == 3 {
			cv, _ := strconv.ParseFloat(strings.ReplaceAll(cm[1], ",", "."), 64)
			if strings.HasPrefix(strings.ToLower(cm[2]), "l") {
				cv *= 1000.0
			}
			sv, _ := strconv.ParseFloat(strings.ReplaceAll(sm[1], ",", "."), 64)
			if strings.HasPrefix(strings.ToLower(sm[2]), "l") {
				sv *= 1000.0
			}
			if math.Abs(cv-sv) > 1.0 {
				return &domain.SemanticVerdict{
					Match:             domain.VerdictNo,
					Reason:            fmt.Sprintf("Different single-serve beverage portion size (%d ml vs %d ml) — guest-facing bottles/cans of different serving sizes are not interchangeable.", int(math.Round(cv)), int(math.Round(sv))),
					DifferentSizeSpec: true,
					Source:            "deterministic_portion_size_guard",
					Confidence:        0.99,
				}
			}
		}
		cIsCan := reCanFmt.MatchString(cFull)
		sIsPetBtl := reBottlePetFmt.MatchString(offer.ProductName)
		cIsPetBtl := reBottlePetFmt.MatchString(cFull)
		sIsCan := reCanFmt.MatchString(offer.ProductName)
		if (cIsCan && sIsPetBtl) || (cIsPetBtl && sIsCan) {
			return &domain.SemanticVerdict{
				Match:             domain.VerdictNo,
				Reason:            "Different single-serve beverage container format (can vs bottle/PET) — not interchangeable for guest service.",
				DifferentSizeSpec: true,
				Source:            "deterministic_portion_format_guard",
				Confidence:        0.98,
			}
		}
	}

	// 2. Hard contradictions
	for _, cp := range contradictions {
		if (cp.a.MatchString(cNorm) && cp.b.MatchString(sNorm)) || (cp.b.MatchString(cNorm) && cp.a.MatchString(sNorm)) {
			return &domain.SemanticVerdict{
				Match:      domain.VerdictNo,
				Reason:     cp.reason,
				Source:     "deterministic_contradiction_guard",
				Confidence: 1.0,
			}
		}
	}

	// 3. Coffee processing form ambiguity
	cGround := reGround.MatchString(clientItem.Name)
	sGround := reGround.MatchString(offer.ProductName)
	cWhole := reWhole.MatchString(clientItem.Name)
	sWhole := reWhole.MatchString(offer.ProductName)
	if (cWhole && sGround) || (cGround && sWhole) {
		return &domain.SemanticVerdict{
			Match:      domain.VerdictNo,
			Reason:     "Incompatible coffee form: whole beans vs ground powder.",
			Source:     "deterministic_form_guard",
			Confidence: 0.98,
		}
	}
	if sGround && !cGround && (strings.Contains(cNorm, "kopi") || strings.Contains(cNorm, "coffee")) {
		q := fmt.Sprintf("Should '%s' be fine ground coffee (matching '%s') or whole beans?", clientItem.Name, offer.ProductName)
		return &domain.SemanticVerdict{
			Match:                 domain.VerdictUnsure,
			Reason:                "Supplier specifies fine ground coffee ('Bubuk Halus'), whereas client did not specify whole bean vs ground.",
			ClarificationQuestion: &q,
			Source:                "deterministic_form_ambiguity",
			Confidence:            0.95,
		}
	}

	// 4. Brand mismatch check
	cBrand := ExtractBrand(clientItem.Name)
	sBrand := ExtractBrand(offer.ProductName)
	if cBrand != "" && sBrand != "" && cBrand != sBrand {
		cToks := tokenSetMinus(cNorm, cBrand)
		sToks := tokenSetMinus(sNorm, sBrand)
		if hasOverlap(cToks, sToks) {
			q := fmt.Sprintf("Is substituting brand %s with %s acceptable for '%s'?", titleCase(cBrand), titleCase(sBrand), clientItem.Name)
			return &domain.SemanticVerdict{
				Match:                 domain.VerdictUnsure,
				Reason:                fmt.Sprintf("Same product category, but client specified brand '%s' while supplier quoted '%s'.", titleCase(cBrand), titleCase(sBrand)),
				DifferentBrand:        true,
				ClarificationQuestion: &q,
				Source:                "deterministic_brand_guard",
				Confidence:            0.95,
			}
		}
	}

	// 4B. Returnable 19 L mineral water gallon brand-deposit guard
	waterBrands := map[string]bool{"aqua": true, "cleo": true, "equil": true, "vit": true, "le minerale": true, "pristine": true, "amidis": true}
	if cBrand == "" && waterBrands[sBrand] && reGalonWord.MatchString(cFull+" "+sFull) && reMinWater.MatchString(clientItem.Name) {
		q := fmt.Sprintf("Does the client buy %s, or another brand?", titleCase(sBrand))
		return &domain.SemanticVerdict{
			Match:                 domain.VerdictUnsure,
			Reason:                fmt.Sprintf("Client did not specify a brand for 19 L mineral water gallon, while supplier quoted '%s' (returnable gallon deposits and pricing vary by brand).", titleCase(sBrand)),
			DifferentBrand:        true,
			ClarificationQuestion: &q,
			Source:                "deterministic_water_gallon_brand_guard",
			Confidence:            0.95,
		}
	}

	// 5. Exact / synonym normalized match
	if cNorm != "" && cNorm == sNorm {
		return &domain.SemanticVerdict{
			Match:      domain.VerdictYes,
			Reason:     "Exact normalized product identity match (0-token deterministic fast path).",
			Source:     "deterministic_exact_match",
			Confidence: 1.0,
		}
	}

	cCore := coreTokens(cNorm)
	sCore := coreTokens(sNorm)
	if len(cCore) > 0 && len(sCore) > 0 && (cBrand == "" || sBrand == "" || cBrand == sBrand) {
		if mapsEqual(cCore, sCore) || (cBrand == "" && isSubset(cCore, sCore) && len(cCore) >= 2) {
			return &domain.SemanticVerdict{
				Match:      domain.VerdictYes,
				Reason:     "Equivalent product confirmed via normalized bilingual synonym match (0-token fast path).",
				Source:     "deterministic_synonym_match",
				Confidence: 0.96,
			}
		}
	}

	return nil
}

func tokenSetMinus(norm, brand string) map[string]bool {
	bSet := map[string]bool{}
	for _, t := range strings.Fields(brand) {
		bSet[t] = true
	}
	out := map[string]bool{}
	for _, t := range strings.Fields(norm) {
		if !bSet[t] {
			out[t] = true
		}
	}
	return out
}

func coreTokens(norm string) map[string]bool {
	out := map[string]bool{}
	for _, t := range strings.Fields(norm) {
		if !fillerTokens[t] {
			out[t] = true
		}
	}
	return out
}

func hasOverlap(a, b map[string]bool) bool {
	for k := range a {
		if b[k] {
			return true
		}
	}
	return false
}

func mapsEqual(a, b map[string]bool) bool {
	if len(a) != len(b) {
		return false
	}
	for k := range a {
		if !b[k] {
			return false
		}
	}
	return true
}

func isSubset(sub, sup map[string]bool) bool {
	for k := range sub {
		if !sup[k] {
			return false
		}
	}
	return true
}
