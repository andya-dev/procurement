package rules

import (
	"fmt"
	"regexp"
	"strings"

	"buyamia-lfl-option-c-go/internal/domain"
	"github.com/shopspring/decimal"
)

const (
	containersAlt = `jerrycan|tetrapak|bungkus|kantong|jerigen|toples|karung|karton|gallon|carton|kotak|galon|pouch|ember|papan|block|crate|pack|tray|ikat|drum|slop|pail|blok|krat|dus|ctn|pak|pck|box|bal|sak|jrg|bks|sack`
	measuresAlt   = `milliliter|kilograms|mililiter|kilogram|miligram|kwintal|kuintal|litres|liters|grams|liter|litre|gram|kilo|kgs|grm|ons|lbs|ton|ltr|kg|gr|mg|ml|cc|cl|dl|lt|lb|g|l`
	countsAlt     = `capsules|capsule|teabags|bottles|sachets|pieces|teabag|sheets|lembar|kaleng|sachet|gulung|pasang|bottle|kapsul|tablet|botol|piece|butir|rolls|pairs|lusin|dozen|gross|stick|buah|biji|unit|roll|pair|kodi|gros|ream|bags|cans|pcs|btl|klg|sct|lbr|lsn|doz|rim|bag|can|tab|bar|pc|bh`
	numPat        = `\d+(?:[.,]\d+)?`
)

var (
	reWaterCtx    = regexp.MustCompile(`(?i)\b(air\s*mineral|mineral\s*water|aqua|cleo|vit|le\s*minerale|pristine|amidis|drinking\s*water)\b`)
	reTableware   = regexp.MustCompile(`(?i)\b(glass|gelas|cup|mug|bowl|plate|piring|pitcher|jug|tumbler|jar|kantong\s+sampah|garbage\s+bag|trash\s+bag|plastic\s+bag)\b`)
	reLeadingPer  = regexp.MustCompile(`(?i)^\s*per\s+`)
	reCupOz       = regexp.MustCompile(`(?i)\b(\d+(?:[.,]\d+)?)\s*(?:fl\.?\s*)?oz\b`)
	reGSM         = regexp.MustCompile(`(?i)\b(\d+(?:[.,]\d+)?)\s*gsm\b`)
	rePly         = regexp.MustCompile(`(?i)\b(\d+)\s*-?\s*ply\b`)
	reStripDims   = regexp.MustCompile(`(?i)\b\d+\s*[x×]\s*\d+\s*(?:cm|mm|m)\b`)
	reStripDims2  = regexp.MustCompile(`(?i)\b\d{2,}\s*[x×]\s*\d{2,}\b`)
	reStripSpecs  = regexp.MustCompile(`(?i)\b\d+(?:[.,]\d+)?\s*(?:gsm|oz|ply|cm|mm)\b`)
	reStripSlash  = regexp.MustCompile(`\b\d+\s*/\s*\d+\b`)
	reNestedAt    = regexp.MustCompile(fmt.Sprintf(`(?i)(?:(?:%s)\s+)?(?:isi\s+)?(%s)\s*(?:%s|%s)?\s*(?:@|x|×|\*)\s*(%s)\s*(%s)\b`, containersAlt, numPat, countsAlt, containersAlt, numPat, measuresAlt))
	reMult        = regexp.MustCompile(fmt.Sprintf(`(?i)\b(%s)\s*(?:x|×|\*)\s*(%s)\s*(%s)\b`, numPat, numPat, measuresAlt))
	reParenEquiv  = regexp.MustCompile(fmt.Sprintf(`(?i)\b(?:(%s)\s*)?(%s)\s*\(\s*(%s)\s*(%s)\s*\)`, numPat, countsAlt, numPat, countsAlt))
	reSingleMeas  = regexp.MustCompile(fmt.Sprintf(`(?i)\b(%s)\s*(%s)\b`, numPat, measuresAlt))
	reGalon       = regexp.MustCompile(fmt.Sprintf(`(?i)\b(%s)?\s*(galon|gallon)\b`, numPat))
	reContCount   = regexp.MustCompile(fmt.Sprintf(`(?i)\b(?:%s)\s*(?:isi\s*)?(%s)\s*(%s)\b`, containersAlt, numPat, countsAlt))
	reContIsiCnt  = regexp.MustCompile(fmt.Sprintf(`(?i)\b(?:%s)\s+isi\s+(%s)\b`, containersAlt, numPat))
	reTrayCount   = regexp.MustCompile(`(?i)\btray\s+(\d+)\b`)
	reSingleCount = regexp.MustCompile(fmt.Sprintf(`(?i)\b(%s)\s*(%s)\b`, numPat, countsAlt))
	reBareUnit    = regexp.MustCompile(fmt.Sprintf(`(?i)^\s*(%s|%s)\s*$`, measuresAlt, countsAlt))
	reUnknownCont = regexp.MustCompile(fmt.Sprintf(`(?i)\b(?:%s\s*)?(%s)\b`, numPat, containersAlt))
)

type uInfo struct {
	dim   domain.Dimension
	baseU string
	mult  decimal.Decimal
}

func lookupUnit(u string) (uInfo, bool) {
	switch strings.ToLower(u) {
	case "mg", "miligram":
		return uInfo{domain.DimMass, "g", decimal.RequireFromString("0.001")}, true
	case "g", "gr", "grm", "gram", "grams":
		return uInfo{domain.DimMass, "g", decimal.NewFromInt(1)}, true
	case "ons":
		return uInfo{domain.DimMass, "g", decimal.NewFromInt(100)}, true
	case "kg", "kgs", "kilo", "kilogram", "kilograms":
		return uInfo{domain.DimMass, "g", decimal.NewFromInt(1000)}, true
	case "kwintal", "kuintal":
		return uInfo{domain.DimMass, "g", decimal.NewFromInt(100000)}, true
	case "ton":
		return uInfo{domain.DimMass, "g", decimal.NewFromInt(1000000)}, true
	case "lb", "lbs":
		return uInfo{domain.DimMass, "g", decimal.RequireFromString("453.59237")}, true

	case "ml", "cc", "milliliter", "mililiter":
		return uInfo{domain.DimVolume, "ml", decimal.NewFromInt(1)}, true
	case "cl":
		return uInfo{domain.DimVolume, "ml", decimal.NewFromInt(10)}, true
	case "dl":
		return uInfo{domain.DimVolume, "ml", decimal.NewFromInt(100)}, true
	case "l", "lt", "ltr", "liter", "liters", "litre", "litres":
		return uInfo{domain.DimVolume, "ml", decimal.NewFromInt(1000)}, true

	case "pcs", "pc", "piece", "pieces", "buah", "bh", "biji", "butir", "unit",
		"btl", "botol", "bottle", "bottles", "klg", "kaleng", "can", "cans",
		"sct", "sachet", "sachets", "kapsul", "capsule", "capsules", "tab", "tablet", "bar", "stick",
		"lbr", "lembar", "sheet", "sheets",
		"roll", "rolls", "gulung", "teabag", "teabags", "bag", "bags":
		return uInfo{domain.DimCount, "pcs", decimal.NewFromInt(1)}, true
	case "pasang", "pair", "pairs":
		return uInfo{domain.DimCount, "pcs", decimal.NewFromInt(2)}, true
	case "lusin", "lsn", "doz", "dozen":
		return uInfo{domain.DimCount, "pcs", decimal.NewFromInt(12)}, true
	case "kodi":
		return uInfo{domain.DimCount, "pcs", decimal.NewFromInt(20)}, true
	case "gross", "gros":
		return uInfo{domain.DimCount, "pcs", decimal.NewFromInt(144)}, true
	case "rim", "ream":
		return uInfo{domain.DimCount, "pcs", decimal.NewFromInt(500)}, true
	}
	return uInfo{}, false
}

func decStr(d decimal.Decimal) string {
	s := d.String()
	if strings.Contains(s, ".") {
		s = strings.TrimRight(s, "0")
		s = strings.TrimRight(s, ".")
	}
	return s
}

func ParseIndonesianNumber(raw string) decimal.Decimal {
	s := strings.TrimSpace(raw)
	if strings.Contains(s, ",") && strings.Contains(s, ".") {
		if strings.LastIndex(s, ",") > strings.LastIndex(s, ".") {
			s = strings.ReplaceAll(strings.ReplaceAll(s, ".", ""), ",", ".")
		} else {
			s = strings.ReplaceAll(s, ",", "")
		}
	} else if strings.Contains(s, ",") {
		parts := strings.Split(s, ",")
		if len(parts) == 2 && len(parts[1]) == 3 && parts[0] != "" && parts[0] != "0" {
			s = strings.ReplaceAll(s, ",", "")
		} else {
			s = strings.ReplaceAll(s, ",", ".")
		}
	} else if strings.Contains(s, ".") {
		parts := strings.Split(s, ".")
		if len(parts) == 2 && len(parts[1]) == 3 && parts[0] != "0" {
			s = strings.ReplaceAll(s, ".", "")
		}
	}
	d, err := decimal.NewFromString(s)
	if err != nil {
		return decimal.NewFromInt(1)
	}
	return d
}

func ExtractNonConvertibleSpecs(text string) map[string]string {
	specs := make(map[string]string)
	if m := reGSM.FindStringSubmatch(text); len(m) == 2 {
		specs["gsm"] = strings.ReplaceAll(m[1], ",", ".") + "gsm"
	}
	if m := rePly.FindStringSubmatch(text); len(m) == 2 {
		specs["ply"] = m[1] + "ply"
	}
	if m := reCupOz.FindStringSubmatch(text); len(m) == 2 {
		specs["cup_oz"] = strings.ReplaceAll(m[1], ",", ".") + "oz"
	}
	return specs
}

func cloneSpecs(src map[string]string) map[string]string {
	out := make(map[string]string, len(src))
	for k, v := range src {
		out[k] = v
	}
	return out
}

func parseSingleText(text, ctxName, source string, specs map[string]string) *domain.UnitAST {
	s := strings.TrimSpace(text)
	if s == "" {
		return nil
	}
	cleaned := reLeadingPer.ReplaceAllString(s, "1 ")
	cleaned = reStripDims.ReplaceAllString(cleaned, " ")
	cleaned = reStripDims2.ReplaceAllString(cleaned, " ")
	cleaned = reStripSpecs.ReplaceAllString(cleaned, " ")
	cleaned = reStripSlash.ReplaceAllString(cleaned, " ")

	// 1. Nested compound "dus isi 24 kaleng @ 330ml"
	if m := reNestedAt.FindStringSubmatch(cleaned); len(m) == 4 {
		cnt := ParseIndonesianNumber(m[1])
		size := ParseIndonesianNumber(m[2])
		if ui, ok := lookupUnit(m[3]); ok {
			perUnit := size.Mul(ui.mult)
			total := cnt.Mul(perUnit)
			return &domain.UnitAST{
				Raw:                 s,
				Dimension:           ui.dim,
				BaseQty:             domain.StrPtr(decStr(total)),
				BaseUnit:            domain.StrPtr(ui.baseU),
				CountQty:            domain.StrPtr(decStr(cnt)),
				PerUnitQty:          domain.StrPtr(decStr(perUnit)),
				ExtractedFrom:       source,
				NonConvertibleSpecs: cloneSpecs(specs),
				Notes:               []string{fmt.Sprintf("nested_compound: %sx%s%s", decStr(cnt), decStr(size), m[3])},
			}
		}
	}

	// 2. Compact multiplicative "12x1L"
	if m := reMult.FindStringSubmatch(cleaned); len(m) == 4 {
		cnt := ParseIndonesianNumber(m[1])
		size := ParseIndonesianNumber(m[2])
		if ui, ok := lookupUnit(m[3]); ok {
			perUnit := size.Mul(ui.mult)
			total := cnt.Mul(perUnit)
			return &domain.UnitAST{
				Raw:                 s,
				Dimension:           ui.dim,
				BaseQty:             domain.StrPtr(decStr(total)),
				BaseUnit:            domain.StrPtr(ui.baseU),
				CountQty:            domain.StrPtr(decStr(cnt)),
				PerUnitQty:          domain.StrPtr(decStr(perUnit)),
				ExtractedFrom:       source,
				NonConvertibleSpecs: cloneSpecs(specs),
				Notes:               []string{fmt.Sprintf("compound_pack: %sx%s%s", decStr(cnt), decStr(size), m[3])},
			}
		}
	}

	// 3. Anti-double-count "2 lusin (24 pcs)", "rim (500 lembar)"
	if m := reParenEquiv.FindStringSubmatch(cleaned); len(m) == 5 {
		q1 := decimal.NewFromInt(1)
		if strings.TrimSpace(m[1]) != "" {
			q1 = ParseIndonesianNumber(m[1])
		}
		q2 := ParseIndonesianNumber(m[3])
		u1, ok1 := lookupUnit(m[2])
		u2, ok2 := lookupUnit(m[4])
		if ok1 && ok2 {
			v1 := q1.Mul(u1.mult)
			v2 := q2.Mul(u2.mult)
			if v1.Equal(v2) {
				return &domain.UnitAST{
					Raw:                 s,
					Dimension:           domain.DimCount,
					BaseQty:             domain.StrPtr(decStr(v1)),
					BaseUnit:            domain.StrPtr("pcs"),
					ExtractedFrom:       source,
					NonConvertibleSpecs: cloneSpecs(specs),
					Notes:               []string{fmt.Sprintf("anti_double_count: %s pcs", decStr(v1))},
				}
			}
		}
	}

	// 4. Single measure
	if m := reSingleMeas.FindStringSubmatch(cleaned); len(m) == 3 {
		qty := ParseIndonesianNumber(m[1])
		if ui, ok := lookupUnit(m[2]); ok {
			total := qty.Mul(ui.mult)
			return &domain.UnitAST{
				Raw:                 s,
				Dimension:           ui.dim,
				BaseQty:             domain.StrPtr(decStr(total)),
				BaseUnit:            domain.StrPtr(ui.baseU),
				ExtractedFrom:       source,
				NonConvertibleSpecs: cloneSpecs(specs),
				Notes:               []string{fmt.Sprintf("single_measure: %s%s", decStr(total), ui.baseU)},
			}
		}
	}

	// 5. Galon contextual
	if m := reGalon.FindStringSubmatch(cleaned); len(m) == 3 {
		qty := decimal.NewFromInt(1)
		if strings.TrimSpace(m[1]) != "" {
			qty = ParseIndonesianNumber(m[1])
		}
		if reWaterCtx.MatchString(ctxName + " " + s) {
			total := qty.Mul(decimal.NewFromInt(19000))
			return &domain.UnitAST{
				Raw:                 s,
				Dimension:           domain.DimVolume,
				BaseQty:             domain.StrPtr(decStr(total)),
				BaseUnit:            domain.StrPtr("ml"),
				ExtractedFrom:       source,
				NonConvertibleSpecs: cloneSpecs(specs),
				Notes:               []string{"water_galon_19L"},
			}
		}
		return &domain.UnitAST{
			Raw:                 s,
			Dimension:           domain.DimContainerUnknown,
			ExtractedFrom:       source,
			ContainerWord:       domain.StrPtr("galon"),
			NonConvertibleSpecs: cloneSpecs(specs),
			Notes:               []string{"ambiguous_non_water_galon"},
		}
	}

	// 6. Container + explicit count
	if m := reContCount.FindStringSubmatch(cleaned); len(m) == 3 {
		qty := ParseIndonesianNumber(m[1])
		if ui, ok := lookupUnit(m[2]); ok {
			total := qty.Mul(ui.mult)
			return &domain.UnitAST{
				Raw:                 s,
				Dimension:           domain.DimCount,
				BaseQty:             domain.StrPtr(decStr(total)),
				BaseUnit:            domain.StrPtr("pcs"),
				ExtractedFrom:       source,
				NonConvertibleSpecs: cloneSpecs(specs),
				Notes:               []string{"container_count"},
			}
		}
	}

	// 6B. Container + "isi N" without trailing unit ("pak isi 100", "dus isi 24", "box isi 50")
	if m := reContIsiCnt.FindStringSubmatch(cleaned); len(m) == 2 {
		qty := ParseIndonesianNumber(m[1])
		return &domain.UnitAST{
			Raw:                 s,
			Dimension:           domain.DimCount,
			BaseQty:             domain.StrPtr(decStr(qty)),
			BaseUnit:            domain.StrPtr("pcs"),
			ExtractedFrom:       source,
			NonConvertibleSpecs: cloneSpecs(specs),
			Notes:               []string{"container_isi_count"},
		}
	}

	// 6C. Explicit tray count ("tray 30")
	if m := reTrayCount.FindStringSubmatch(cleaned); len(m) == 2 {
		qty := ParseIndonesianNumber(m[1])
		return &domain.UnitAST{
			Raw:                 s,
			Dimension:           domain.DimCount,
			BaseQty:             domain.StrPtr(decStr(qty)),
			BaseUnit:            domain.StrPtr("pcs"),
			ExtractedFrom:       source,
			NonConvertibleSpecs: cloneSpecs(specs),
			Notes:               []string{"tray_count"},
		}
	}

	// 7. Single count unit
	if m := reSingleCount.FindStringSubmatch(cleaned); len(m) == 3 {
		qty := ParseIndonesianNumber(m[1])
		if ui, ok := lookupUnit(m[2]); ok {
			total := qty.Mul(ui.mult)
			return &domain.UnitAST{
				Raw:                 s,
				Dimension:           domain.DimCount,
				BaseQty:             domain.StrPtr(decStr(total)),
				BaseUnit:            domain.StrPtr("pcs"),
				ExtractedFrom:       source,
				NonConvertibleSpecs: cloneSpecs(specs),
				Notes:               []string{"single_count"},
			}
		}
	}

	// 8. Bare unit
	if m := reBareUnit.FindStringSubmatch(cleaned); len(m) == 2 {
		if ui, ok := lookupUnit(m[1]); ok {
			return &domain.UnitAST{
				Raw:                 s,
				Dimension:           ui.dim,
				BaseQty:             domain.StrPtr(decStr(ui.mult)),
				BaseUnit:            domain.StrPtr(ui.baseU),
				ExtractedFrom:       source,
				NonConvertibleSpecs: cloneSpecs(specs),
				Notes:               []string{"bare_unit"},
			}
		}
	}

	// 9. Unknown container
	if m := reUnknownCont.FindStringSubmatch(cleaned); len(m) == 2 {
		cw := strings.ToLower(m[1])
		return &domain.UnitAST{
			Raw:                 s,
			Dimension:           domain.DimContainerUnknown,
			ExtractedFrom:       source,
			ContainerWord:       domain.StrPtr(cw),
			NonConvertibleSpecs: cloneSpecs(specs),
			Notes:               []string{"unknown_container: " + cw},
		}
	}
	return nil
}

func ParseClientUnit(name, unitStr string) domain.UnitAST {
	specs := ExtractNonConvertibleSpecs(name + " " + unitStr)
	ast := parseSingleText(unitStr, name, "client_unit", specs)
	nameAST := parseSingleText(name, name, "product_name", specs)
	isTableware := reTableware.MatchString(name)

	if ast != nil {
		if ast.Dimension == domain.DimContainerUnknown && nameAST != nil && nameAST.Dimension != domain.DimContainerUnknown {
			return *nameAST
		}
		bareU := strings.ToLower(strings.TrimSpace(unitStr))
		singleDrinkVessels := map[string]bool{
			"can": true, "kaleng": true, "bottle": true, "botol": true, "btl": true, "pouch": true, "sachet": true,
		}
		if !isTableware && ast.Dimension == domain.DimCount && singleDrinkVessels[bareU] && nameAST != nil && (nameAST.Dimension == domain.DimMass || nameAST.Dimension == domain.DimVolume) {
			if perU, ok := nameAST.BaseQtyDecimal(); ok {
				return domain.UnitAST{
					Raw:                 unitStr + " | " + name,
					Dimension:           nameAST.Dimension,
					BaseQty:             domain.StrPtr(decStr(perU)),
					BaseUnit:            nameAST.BaseUnit,
					CountQty:            domain.StrPtr("1"),
					PerUnitQty:          domain.StrPtr(decStr(perU)),
					ExtractedFrom:       "combined",
					NonConvertibleSpecs: specs,
					Notes:               []string{"client_vessel_and_name"},
				}
			}
		}
		return *ast
	}
	if nameAST != nil {
		return *nameAST
	}
	cw := strings.ToLower(strings.TrimSpace(unitStr))
	return domain.UnitAST{
		Raw:                 unitStr,
		Dimension:           domain.DimContainerUnknown,
		ExtractedFrom:       "client_unit",
		ContainerWord:       &cw,
		NonConvertibleSpecs: specs,
		Notes:               []string{"unrecognized_client_unit"},
	}
}

func ParseSupplierUnit(productName, packDesc string) domain.UnitAST {
	specs := ExtractNonConvertibleSpecs(productName + " " + packDesc)
	packAST := parseSingleText(packDesc, productName, "pack_description", specs)
	nameAST := parseSingleText(productName, productName, "product_name", specs)
	isTableware := reTableware.MatchString(productName)

	if packAST != nil && (packAST.Dimension == domain.DimMass || packAST.Dimension == domain.DimVolume) {
		return *packAST
	}

	if !isTableware && packAST != nil && nameAST != nil && packAST.Dimension == domain.DimCount && (nameAST.Dimension == domain.DimMass || nameAST.Dimension == domain.DimVolume) {
		cnt, ok1 := packAST.BaseQtyDecimal()
		perU, ok2 := nameAST.BaseQtyDecimal()
		if ok1 && ok2 {
			total := cnt.Mul(perU)
			return domain.UnitAST{
				Raw:                 packDesc + " | " + productName,
				Dimension:           nameAST.Dimension,
				BaseQty:             domain.StrPtr(decStr(total)),
				BaseUnit:            nameAST.BaseUnit,
				CountQty:            domain.StrPtr(decStr(cnt)),
				PerUnitQty:          domain.StrPtr(decStr(perU)),
				ExtractedFrom:       "combined",
				NonConvertibleSpecs: specs,
				Notes:               []string{"combined_pack_and_name"},
			}
		}
	}

	if packAST != nil && packAST.Dimension == domain.DimContainerUnknown {
		primaryPacks := map[string]bool{
			"botol": true, "btl": true, "bottle": true, "pouch": true,
			"kaleng": true, "can": true, "tetrapak": true, "blok": true, "block": true, "bag": true,
			"pak": true, "pack": true, "pck": true, "sak": true, "sack": true,
			"karung": true, "galon": true, "gallon": true, "jerigen": true, "jerrycan": true,
			"jrg": true, "bungkus": true, "bks": true,
		}
		if !isTableware && packAST.ContainerWord != nil && primaryPacks[*packAST.ContainerWord] && nameAST != nil && (nameAST.Dimension == domain.DimMass || nameAST.Dimension == domain.DimVolume) {
			return *nameAST
		}
		return *packAST
	}

	if packAST != nil {
		return *packAST
	}
	if nameAST != nil {
		return *nameAST
	}
	raw := packDesc
	if raw == "" {
		raw = productName
	}
	cw := strings.ToLower(strings.TrimSpace(packDesc))
	return domain.UnitAST{
		Raw:                 raw,
		Dimension:           domain.DimContainerUnknown,
		ExtractedFrom:       "pack_description",
		ContainerWord:       &cw,
		NonConvertibleSpecs: specs,
		Notes:               []string{"no_parseable_unit_in_offer"},
	}
}
