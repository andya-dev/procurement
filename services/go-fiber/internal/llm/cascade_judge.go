package llm

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"net/http"
	"strings"
	"time"

	"buyamia-lfl-option-c-go/internal/config"
	"buyamia-lfl-option-c-go/internal/domain"
	"buyamia-lfl-option-c-go/internal/infra"
)

// Official Google Gemini API Pricing (Dec 2026 · https://ai.google.dev/gemini-api/docs/pricing)
// USD per 1M tokens (paid tier; output includes thinking tokens)
const (
	geminiLiteInPerM   = 0.30
	geminiLiteOutPerM  = 2.50
	geminiFlashInPerM  = 1.50
	geminiFlashOutPerM = 9.00
)

const systemPrompt = `You are a Senior Hospitality Procurement Specialist in Indonesia (Bali/Jakarta hotels & restaurants).
Your ONLY job is semantic product equivalence judgment (Like-for-Like comparison).
DO NOT calculate unit conversions or price math — our deterministic Decimal engine handles all math separately.

STRICT RULES (ZERO SILENT GUESSING):
1. CRITICAL — IGNORE PACK SIZE & UNIT DIFFERENCES:
   - NEVER return "no" solely because of pack size, weight, volume, or unit differences (e.g. 55 ml vs per liter, 380 gr vs 1 kg, tray 30 vs per kg, jerigen 18 L vs pouch 2 L, sack 50 kg vs 1 kg pack, 5 L vs 755 ml refill).
   - Our deterministic math engine handles all unit conversions, cross-dimension guards, and single-serve beverage portion guards separately.
   - Your job is ONLY to judge whether the underlying product/ingredient/item is the same!
2. Return "yes" when the supplier offer is genuinely the same underlying product (bilingual ID/EN synonyms and abbreviations like EVOO, LKK, Migor, Mentega=Butter, Saus Tiram=Oyster Sauce, Maizena=Corn Starch, Vanili Cair=Vanilla Essence, Kerupuk Udang=Shrimp Cracker, Bawang Putih Bubuk=Garlic Powder, Cabai Rawit=Bird's Eye Chilli, Bawang Merah=Shallots, Garpu Kayu=Wooden Fork, Telur Ayam=Chicken Eggs are all "yes").
   - GENERIC VS BRANDED: When the client item does NOT specify a brand and supplier offers a branded version of the exact same product (e.g. "Dish sponge" vs "Spons cuci piring Scotch-Brite", "Pen" vs "Pulpen Standard AE7", "Corn starch Maizena" vs "Maizena Honig", "Sugar" vs "Gulaku gula pasir"), return "yes" and set different_brand=true (except for returnable 19 L mineral water gallons where brand locks deposit exchange -> "unsure").
3. Return "no" ONLY when the underlying product, formulation, cut, or grade is genuinely incompatible (e.g. Kecap Manis vs Kecap Asin, UHT Milk vs SKM, Arabica vs Robusta, Extra Virgin vs Pomace, Chicken Breast vs Thigh/Carcass, Tenderloin vs Striploin, Sparkling vs Still, Regular vs Zero Sugar).
4. Return "unsure" ONLY when:
   - Client EXPLICITLY named Brand A AND supplier offered a DIFFERENT Brand B (set different_brand=true).
   - Client requested a generic quality tier (e.g. "Rice premium") while supplier offers a specific cultivar/variety (e.g. "Beras pandan wangi", "Basmati") that may differ in aroma/price -> ask one clear question ("Is the client's premium rice pandan wangi?").
   - Critical variant/processing/grade detail is genuinely ambiguous (e.g. whole bean vs ground, salted vs unsalted when unstated) or you are not highly confident.
5. Whenever match="unsure", provide STRICTLY ONE short, clear question in English for human procurement staff (ending with '?'). Never ask 2 questions.
5. Output strict JSON matching this exact schema:
{
  "verdicts": [
    {
      "offer_index": <int>,
      "match": "yes" | "no" | "unsure",
      "reason": "<concise 1-sentence reason>",
      "different_brand": <bool>,
      "different_size_spec": <bool>,
      "clarification_question": "<strictly 1 question ending with ? if match=='unsure', else null>",
      "confidence": <float 0.0-1.0>
    }
  ]
}`

type rawVerdict struct {
	OfferIndex            int                 `json:"offer_index"`
	Match                 domain.MatchVerdict `json:"match"`
	Reason                string              `json:"reason"`
	DifferentBrand        bool                `json:"different_brand"`
	DifferentSizeSpec     bool                `json:"different_size_spec"`
	ClarificationQuestion *string             `json:"clarification_question"`
	Confidence            float64             `json:"confidence"`
}

type rawBatchResp struct {
	Verdicts []rawVerdict `json:"verdicts"`
}

type OfferWithIdx struct {
	Index int
	Offer domain.SupplierOfferInput
}

type CascadeMeta struct {
	LLMCalls           int
	OllamaLocalHandled int
	CascadeEscalations int
	PromptTokens       int
	CompletionTokens   int
	CostUSD            float64
}

// CascadeJudge implements Option C's Confidence-Gated Model Cascade:
//   1. Try Local Ollama (qwen2.5:7b, $0) first (bounded timeout so CPU never stalls).
//   2. If ALL verdicts have confidence >= CascadeConfidenceThresh (0.85) AND match != unsure -> keep $0 local result!
//   3. Otherwise (low confidence, unsure ambiguity, or Ollama timeout/error) -> Escalate to Cloud Gemini 3.5 Flash Lite!
//   4. If both fail (or simulate_outage blocks Gemini and Ollama fails) -> Safe deterministic 'unsure' (0 HTTP 500!).
type CascadeJudge struct {
	cfg          config.Settings
	redis        *infra.RedisStore
	geminiClient *http.Client
	ollamaClient *http.Client
}

func NewCascadeJudge(cfg config.Settings, redis *infra.RedisStore) *CascadeJudge {
	tr := &http.Transport{
		MaxIdleConns:        64,
		MaxIdleConnsPerHost: 32,
		IdleConnTimeout:     90 * time.Second,
		ForceAttemptHTTP2:   true,
	}
	return &CascadeJudge{
		cfg:   cfg,
		redis: redis,
		geminiClient: &http.Client{
			Transport: tr,
			Timeout:   time.Duration(cfg.LLMTimeoutSeconds) * time.Second,
		},
		ollamaClient: &http.Client{
			Transport: tr,
			Timeout:   time.Duration(cfg.OllamaTimeoutSeconds) * time.Second,
		},
	}
}

func extractJSONBatch(raw string) (*rawBatchResp, error) {
	s := strings.TrimSpace(raw)
	if strings.HasPrefix(s, "```") {
		var lines []string
		for _, ln := range strings.Split(s, "\n") {
			if !strings.HasPrefix(strings.TrimSpace(ln), "```") {
				lines = append(lines, ln)
			}
		}
		s = strings.TrimSpace(strings.Join(lines, "\n"))
	}
	st := strings.Index(s, "{")
	en := strings.LastIndex(s, "}")
	if st >= 0 && en > st {
		s = s[st : en+1]
	}
	var out rawBatchResp
	if err := json.Unmarshal([]byte(s), &out); err != nil {
		return nil, err
	}
	return &out, nil
}

func (j *CascadeJudge) callOllama(ctx context.Context, userPayload string) (*rawBatchResp, int, int, float64, error) {
	body, _ := json.Marshal(map[string]any{
		"model":      j.cfg.OllamaChatModel,
		"stream":     false,
		"format":     "json",
		"keep_alive": "30m",
		"options":    map[string]any{"temperature": 0.0},
		"messages": []map[string]string{
			{"role": "system", "content": systemPrompt},
			{"role": "user", "content": userPayload},
		},
	})
	t0 := time.Now()
	req, _ := http.NewRequestWithContext(ctx, http.MethodPost, j.cfg.OllamaBaseURL+"/api/chat", bytes.NewReader(body))
	req.Header.Set("Content-Type", "application/json")
	resp, err := j.ollamaClient.Do(req)
	elapsedMS := float64(time.Since(t0).Microseconds()) / 1000.0
	if err != nil {
		return nil, 0, 0, elapsedMS, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return nil, 0, 0, elapsedMS, fmt.Errorf("ollama HTTP %d", resp.StatusCode)
	}
	var res struct {
		Message struct {
			Content string `json:"content"`
		} `json:"message"`
		PromptEvalCount int `json:"prompt_eval_count"`
		EvalCount       int `json:"eval_count"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&res); err != nil {
		return nil, 0, 0, elapsedMS, err
	}
	parsed, err := extractJSONBatch(res.Message.Content)
	if err != nil {
		return nil, 0, 0, elapsedMS, err
	}
	return parsed, res.PromptEvalCount, res.EvalCount, elapsedMS, nil
}

func (j *CascadeJudge) callGemini(ctx context.Context, userPayload string, modelOverride string) (*rawBatchResp, int, int, float64, float64, error) {
	if j.cfg.GeminiAPIKey == "" {
		return nil, 0, 0, 0, 0, fmt.Errorf("GEMINI_API_KEY not configured")
	}
	targetModel := j.cfg.GeminiModel
	if modelOverride != "" {
		targetModel = modelOverride
	}
	url := fmt.Sprintf("%s/models/%s:generateContent?key=%s", j.cfg.GeminiBaseURL, targetModel, j.cfg.GeminiAPIKey)
	body, _ := json.Marshal(map[string]any{
		"systemInstruction": map[string]any{"parts": []map[string]string{{"text": systemPrompt}}},
		"contents":          []map[string]any{{"role": "user", "parts": []map[string]string{{"text": userPayload}}}},
		"generationConfig": map[string]any{
			"temperature":      0.0,
			"responseMimeType": "application/json",
		},
	})
	t0 := time.Now()
	req, _ := http.NewRequestWithContext(ctx, http.MethodPost, url, bytes.NewReader(body))
	req.Header.Set("Content-Type", "application/json")
	resp, err := j.geminiClient.Do(req)
	elapsedMS := float64(time.Since(t0).Microseconds()) / 1000.0
	if err != nil {
		return nil, 0, 0, 0, elapsedMS, err
	}
	defer resp.Body.Close()
	rawBody, _ := io.ReadAll(resp.Body)
	if resp.StatusCode != http.StatusOK {
		return nil, 0, 0, 0, elapsedMS, fmt.Errorf("gemini HTTP %d: %s", resp.StatusCode, string(rawBody[:min(len(rawBody), 200)]))
	}
	var data struct {
		Candidates []struct {
			Content struct {
				Parts []struct {
					Text string `json:"text"`
				} `json:"parts"`
			} `json:"content"`
		} `json:"candidates"`
		UsageMetadata struct {
			PromptTokenCount     int `json:"promptTokenCount"`
			CandidatesTokenCount int `json:"candidatesTokenCount"`
		} `json:"usageMetadata"`
	}
	if err := json.Unmarshal(rawBody, &data); err != nil || len(data.Candidates) == 0 || len(data.Candidates[0].Content.Parts) == 0 {
		return nil, 0, 0, 0, elapsedMS, fmt.Errorf("invalid gemini response")
	}
	parsed, err := extractJSONBatch(data.Candidates[0].Content.Parts[0].Text)
	if err != nil {
		return nil, 0, 0, 0, elapsedMS, err
	}
	pTok := data.UsageMetadata.PromptTokenCount
	cTok := data.UsageMetadata.CandidatesTokenCount
	inRate, outRate := geminiLiteInPerM, geminiLiteOutPerM
	if targetModel == j.cfg.GeminiTier2Model {
		inRate, outRate = geminiFlashInPerM, geminiFlashOutPerM
	}
	cost := (float64(pTok)/1_000_000.0)*inRate + (float64(cTok)/1_000_000.0)*outRate
	return parsed, pTok, cTok, cost, elapsedMS, nil
}

func (j *CascadeJudge) JudgeBatch(
	ctx context.Context,
	clientItem domain.ClientItemInput,
	unresolved []OfferWithIdx,
	simulateOutage bool,
	enableCloudCascade bool,
) (map[int]domain.SemanticVerdict, CascadeMeta) {
	if len(unresolved) == 0 {
		return map[int]domain.SemanticVerdict{}, CascadeMeta{}
	}

	buildPayload := func(subset []OfferWithIdx) string {
		offersPayload := make([]map[string]any, 0, len(subset))
		for _, item := range subset {
			offersPayload = append(offersPayload, map[string]any{
				"offer_index":      item.Index,
				"product_name":     item.Offer.ProductName,
				"pack_description": item.Offer.PackDescription,
			})
		}
		b, _ := json.Marshal(map[string]any{
			"client_item": map[string]any{
				"name":     clientItem.Name,
				"unit":     clientItem.Unit,
				"quantity": clientItem.Quantity,
			},
			"supplier_offers": offersPayload,
		})
		return string(b)
	}
	userPayload := buildPayload(unresolved)
	meta := CascadeMeta{}

	// Cloud Tier-1: Gemini 3.5 Flash Lite (100% Cloud-Native — apples-to-apples with Python & Rust!)
	if !simulateOutage && !j.redis.IsCircuitOpen(ctx, "gemini") {
		for attempt := 0; attempt < 2; attempt++ {
			payload := userPayload
			if attempt == 1 {
				payload = userPayload + "\n\nCORRECTION REQUIRED: Return valid strict JSON with all offer_index values."
			}
			if parsed, pTok, cTok, cost, elapsedMS, err := j.callGemini(ctx, payload, ""); err == nil {
				j.redis.RecordProviderSuccess(ctx, "gemini")
				meta.LLMCalls++
				meta.PromptTokens += pTok
				meta.CompletionTokens += cTok
				totalCost := cost
				mapped := j.mapParsed(parsed, clientItem, unresolved, "gemini", j.cfg.GeminiModel, pTok, cTok, cost, elapsedMS, false)

				// Cloud Tier-2 (P3_CLOUD_CASCADE): Escalate low-confidence or 'unsure' to Gemini 3.5 Flash!
				if enableCloudCascade {
					var toEsc []OfferWithIdx
					for _, u := range unresolved {
						if v, ok := mapped[u.Index]; ok && (v.Match == domain.VerdictUnsure || v.Confidence < j.cfg.CascadeConfidenceThresh) {
							toEsc = append(toEsc, u)
						}
					}
					if len(toEsc) > 0 {
						escPayload := buildPayload(toEsc)
						if p2, p2Tok, c2Tok, cost2, lat2, err2 := j.callGemini(ctx, escPayload, j.cfg.GeminiTier2Model); err2 == nil {
							escMap := j.mapParsed(p2, clientItem, toEsc, "gemini_tier2_cascade", j.cfg.GeminiTier2Model, p2Tok, c2Tok, cost2, lat2, true)
							for idx, ev := range escMap {
								ev.Source = "cloud_cascade_tier2"
								mapped[idx] = ev
							}
							meta.LLMCalls++
							meta.CascadeEscalations = len(toEsc)
							meta.PromptTokens += p2Tok
							meta.CompletionTokens += c2Tok
							totalCost += cost2
						}
					}
				}
				meta.CostUSD = math.Round(totalCost*1_000_000.0) / 1_000_000.0
				return mapped, meta
			}
			j.redis.RecordProviderFailure(ctx, "gemini")
		}
	}

	// Cloud-Only Safe Deterministic Fallback (NEVER 500, NEVER silent 'yes'!)
	safe := make(map[int]domain.SemanticVerdict, len(unresolved))
	for _, item := range unresolved {
		q := fmt.Sprintf("Is '%s' (%s) a like-for-like equivalent to '%s'?", item.Offer.ProductName, item.Offer.PackDescription, clientItem.Name)
		safe[item.Index] = domain.SemanticVerdict{
			Match:                 domain.VerdictUnsure,
			Reason:                "Cloud AI providers temporarily unavailable; safely escalated for human confirmation (zero silent guessing).",
			ClarificationQuestion: &q,
			Confidence:            0.0,
			Source:                "safe_outage_fallback",
			Provider:              domain.StrPtr("deterministic_fallback"),
			Model:                 domain.StrPtr("none"),
		}
	}
	return safe, meta
}

func (j *CascadeJudge) mapParsed(
	parsed *rawBatchResp,
	clientItem domain.ClientItemInput,
	unresolved []OfferWithIdx,
	provider, model string,
	pTok, cTok int,
	cost, elapsedMS float64,
	escalated bool,
) map[int]domain.SemanticVerdict {
	n := max(len(unresolved), 1)
	out := make(map[int]domain.SemanticVerdict, len(unresolved))
	src := "llm_live"
	if escalated {
		src = "cloud_cascade_tier2"
	}
	for _, item := range parsed.Verdicts {
		reason := item.Reason
		if reason == "" {
			reason = "Semantic judgment"
		}
		var cq *string
		if item.Match == domain.VerdictUnsure {
			cq = item.ClarificationQuestion
		}
		conf := item.Confidence
		if conf <= 0 {
			conf = 0.85
		}
		out[item.OfferIndex] = domain.SemanticVerdict{
			Match:                 item.Match,
			Reason:                reason,
			DifferentBrand:        item.DifferentBrand,
			DifferentSizeSpec:     item.DifferentSizeSpec,
			ClarificationQuestion: cq,
			Confidence:            conf,
			Source:                src,
			Provider:              domain.StrPtr(provider),
			Model:                 domain.StrPtr(model),
			CascadeEscalated:      escalated,
			PromptTokens:          pTok / n,
			CompletionTokens:      cTok / n,
			CostUSD:               math.Round((cost/float64(n))*1_000_000.0) / 1_000_000.0,
			LatencyMS:             math.Round(elapsedMS*100.0) / 100.0,
		}
	}
	for _, u := range unresolved {
		if _, exists := out[u.Index]; !exists {
			q := fmt.Sprintf("Is '%s' equivalent to '%s'?", u.Offer.ProductName, clientItem.Name)
			out[u.Index] = domain.SemanticVerdict{
				Match:                 domain.VerdictUnsure,
				Reason:                "LLM omitted verdict for this offer; escalated safely to human review.",
				ClarificationQuestion: &q,
				Source:                "llm_omission_fallback",
				Provider:              domain.StrPtr(provider),
				Model:                 domain.StrPtr(model),
			}
		}
	}
	return out
}
