package service

import (
	"context"
	"encoding/json"
	"fmt"
	"math"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"buyamia-lfl-option-c-go/internal/config"
	"buyamia-lfl-option-c-go/internal/domain"
	"buyamia-lfl-option-c-go/internal/infra"
	"buyamia-lfl-option-c-go/internal/llm"
	"buyamia-lfl-option-c-go/internal/rules"
	"github.com/google/uuid"
	"golang.org/x/sync/singleflight"
)

type Telemetry struct {
	RequestsTotal     atomic.Uint64
	OffersTotal       atomic.Uint64
	LLMCallsTotal     atomic.Uint64
	CacheHitsTotal    atomic.Uint64
	QdrantL2HitsTotal atomic.Uint64
	UnsureTotal       atomic.Uint64
	CostMicroUSDTotal atomic.Uint64
	LatencyUSSum      atomic.Uint64
}

func (t *Telemetry) Record(resp domain.PriceCheckResponse) {
	t.RequestsTotal.Add(1)
	t.OffersTotal.Add(uint64(len(resp.Results)))
	t.LLMCallsTotal.Add(uint64(max(resp.Metrics.LLMCalls, 0)))
	t.CacheHitsTotal.Add(uint64(max(resp.Metrics.CacheHits, 0)))
	t.QdrantL2HitsTotal.Add(uint64(max(resp.Metrics.QdrantL2Hits, 0)))
	var u uint64
	for _, r := range resp.Results {
		if r.Match == domain.VerdictUnsure {
			u++
		}
	}
	t.UnsureTotal.Add(u)
	t.CostMicroUSDTotal.Add(uint64(math.Round(max(resp.Metrics.EstimatedCostUSD, 0.0) * 1_000_000.0)))
	t.LatencyUSSum.Add(uint64(math.Round(max(resp.Metrics.TotalLatencyMS, 0.0) * 1000.0)))
}

type LikeForLikeService struct {
	Cfg       config.Settings
	Redis     *infra.RedisStore
	Qdrant    *infra.QdrantSemanticCache
	Audit     *infra.PostgresAuditRepo
	Judge     *llm.CascadeJudge
	Telemetry *Telemetry
	sfGroup   singleflight.Group
}

func NewLikeForLikeService(
	cfg config.Settings,
	redis *infra.RedisStore,
	qdrant *infra.QdrantSemanticCache,
	audit *infra.PostgresAuditRepo,
) *LikeForLikeService {
	return &LikeForLikeService{
		Cfg:       cfg,
		Redis:     redis,
		Qdrant:    qdrant,
		Audit:     audit,
		Judge:     llm.NewCascadeJudge(cfg, redis),
		Telemetry: &Telemetry{},
	}
}

func shortID(prefix string) string {
	return prefix + "_" + strings.ReplaceAll(uuid.NewString(), "-", "")[:12]
}

type unresolvedOffer struct {
	idx      int
	offer    domain.SupplierOfferInput
	pairHash string
	pairText string
	vec      []float64
}

func profileFlags(profile string) (useFastPath, useRedisL1, useQdrantL2, useCloudCascade bool) {
	switch strings.ToUpper(profile) {
	case "P0_NAIVE_CLOUD":
		return false, false, false, false
	case "P2_HYBRID_L1_L2":
		return true, true, true, false
	case "P3_CLOUD_CASCADE":
		return true, true, true, true
	default:
		return true, true, false, false
	}
}

func (s *LikeForLikeService) CheckSingle(
	ctx context.Context,
	req domain.PriceCheckRequest,
	traceID string,
	idempotencyKey *string,
	archProfileOverride string,
) domain.PriceCheckResponse {
	t0 := time.Now()
	if traceID == "" {
		traceID = shortID("trc_c")
	}
	profile := strings.ToUpper(archProfileOverride)
	if profile == "" {
		profile = strings.ToUpper(req.ArchProfile)
	}
	if profile == "" {
		profile = "P1_HYBRID_L1"
	}
	useFastPath, useRedisL1, useQdrantL2, useCloudCascade := profileFlags(profile)

	// 0. Idempotency Replay
	if idempotencyKey != nil && *idempotencyKey != "" {
		if raw, ok := s.Redis.GetIdempotency(ctx, *idempotencyKey); ok {
			var replayed domain.PriceCheckResponse
			if json.Unmarshal(raw, &replayed) == nil {
				replayed.Metrics.IdempotencyReplayed = true
				replayed.Metrics.LLMCalls = 0
				replayed.Metrics.PromptTokens = 0
				replayed.Metrics.CompletionTokens = 0
				replayed.Metrics.EstimatedCostUSD = 0
				replayed.Metrics.TotalLatencyMS = math.Round(float64(time.Since(t0).Microseconds())/10.0) / 100.0
				return replayed
			}
		}
	}

	runID := shortID("run_c")
	clientAST := rules.ParseClientUnit(req.ClientItem.Name, req.ClientItem.Unit)

	supplierASTs := make([]domain.UnitAST, len(req.Offers))
	pairHashes := make([]string, len(req.Offers))
	verdicts := make(map[int]domain.SemanticVerdict, len(req.Offers))
	var unresolved []unresolvedOffer
	cacheHits := 0
	qdrantL2Hits := 0
	embedCostTotal := 0.0

	// Stage 1 + Dynamic Funnel (3A PG HITL -> 3B Fast Path -> 3C Redis L1 -> 3D Qdrant L2 Cloud)
	for idx, offer := range req.Offers {
		sAST := rules.ParseSupplierUnit(offer.ProductName, offer.PackDescription)
		ph := rules.ComputePairHash(req.ClientItem, offer, clientAST, sAST)

		// 3A: Human-approved canonical equivalence (PostgreSQL, $0)
		if equiv, ok := s.Audit.GetCanonicalEquivalence(ctx, ph); ok {
			if ov, ok2 := equiv["resolved_pack_override"].(map[string]any); ok2 && ov != nil {
				if dimS, okD := ov["dimension"].(string); okD {
					if qtyS, okQ := ov["base_qty"].(string); okQ {
						var baseU *string
						if bu, okB := ov["base_unit"].(string); okB {
							baseU = &bu
						}
						sAST = domain.UnitAST{
							Raw:                 offer.PackDescription + " [human_override]",
							Dimension:           domain.Dimension(dimS),
							BaseQty:             &qtyS,
							BaseUnit:            baseU,
							ExtractedFrom:       "pack_description",
							NonConvertibleSpecs: map[string]string{},
							Notes:               []string{"applied_human_pack_override"},
						}
					}
				}
			}
			approved := domain.VerdictNo
			if equiv["approved_match"] == "yes" {
				approved = domain.VerdictYes
			}
			verdicts[idx] = domain.SemanticVerdict{
				Match:      approved,
				Reason:     fmt.Sprintf("Verified human equivalence (%v): %v", equiv["approved_by"], equiv["approved_reason"]),
				Source:     "human_canonical_equivalence",
				CacheHit:   true,
				Confidence: 1.0,
			}
			cacheHits++
			supplierASTs[idx] = sAST
			pairHashes[idx] = ph
			continue
		}

		supplierASTs[idx] = sAST
		pairHashes[idx] = ph

		// 3B: 0-Token Deterministic Fast Path & Hard Contradictions
		if useFastPath {
			if fp := rules.EvaluateFastPath(req.ClientItem, offer, clientAST, sAST); fp != nil {
				verdicts[idx] = *fp
				continue
			}
		}

		// 3C: Redis L1 Exact Pair Cache
		if useRedisL1 {
			if cv, ok := s.Redis.GetPairVerdict(ctx, ph); ok {
				verdicts[idx] = *cv
				cacheHits++
				continue
			}
		}

		// 3D: Qdrant L2 Cloud Semantic Vector Cache (Named Multi-Vectors + is_tenant payload index)
		pairText := rules.SemanticPairText(req.ClientItem, offer)
		tenantID := ""
		if req.ClientOrgID != nil {
			tenantID = *req.ClientOrgID
		}
		var vec []float64
		if useQdrantL2 {
			qv, vEmb, eCost, ok := s.Qdrant.Lookup(ctx, pairText, tenantID)
			embedCostTotal += eCost
			vec = vEmb
			if ok {
				verdicts[idx] = *qv
				cacheHits++
				qdrantL2Hits++
				if useRedisL1 {
					s.Redis.SetPairVerdict(ctx, ph, *qv)
				}
				continue
			}
		}

		unresolved = append(unresolved, unresolvedOffer{
			idx:      idx,
			offer:    offer,
			pairHash: ph,
			pairText: pairText,
			vec:      vec,
		})
	}

	// Stage 3E: Singleflight + 100% Cloud Gemini (Tier-1 -> optional Tier-2 Cascade)
	llmCalls := 0
	ollamaLocal := 0
	cascadeEscalations := 0
	promptTokens := 0
	completionTokens := 0
	costUSD := embedCostTotal

	if len(unresolved) > 0 {
		if !useRedisL1 {
			// P0_NAIVE_CLOUD: bypass singleflight & cache completely!
			batchIn := make([]llm.OfferWithIdx, 0, len(unresolved))
			for _, u := range unresolved {
				batchIn = append(batchIn, llm.OfferWithIdx{Index: u.idx, Offer: u.offer})
			}
			judged, meta := s.Judge.JudgeBatch(ctx, req.ClientItem, batchIn, req.SimulateLLMOutage, useCloudCascade)
			llmCalls += meta.LLMCalls
			cascadeEscalations += meta.CascadeEscalations
			promptTokens += meta.PromptTokens
			completionTokens += meta.CompletionTokens
			costUSD += meta.CostUSD
			for _, u := range unresolved {
				verdicts[u.idx] = judged[u.idx]
			}
		} else {
			var keyParts []string
			for _, u := range unresolved {
				keyParts = append(keyParts, u.pairHash)
			}
			sfKey := profile + ":" + strings.Join(keyParts, "+")

			type sfResult struct {
				verdicts map[int]domain.SemanticVerdict
				meta     llm.CascadeMeta
			}

			isLeader := false
			val, _, _ := s.sfGroup.Do(sfKey, func() (any, error) {
				isLeader = true
				locks := map[string]string{}
				var toCall []unresolvedOffer
				var waitPeer []unresolvedOffer
				for _, u := range unresolved {
					if _, already := locks[u.pairHash]; already {
						waitPeer = append(waitPeer, u)
						continue
					}
					if tok, ok := s.Redis.AcquireSingleflight(ctx, u.pairHash); ok {
						locks[u.pairHash] = tok
						toCall = append(toCall, u)
					} else {
						waitPeer = append(waitPeer, u)
					}
				}

				outVerdicts := map[int]domain.SemanticVerdict{}
				var totalMeta llm.CascadeMeta

				if len(toCall) > 0 {
					batchIn := make([]llm.OfferWithIdx, 0, len(toCall))
					for _, u := range toCall {
						batchIn = append(batchIn, llm.OfferWithIdx{Index: u.idx, Offer: u.offer})
					}
					judged, meta := s.Judge.JudgeBatch(ctx, req.ClientItem, batchIn, req.SimulateLLMOutage, useCloudCascade)
					totalMeta = meta
					for _, u := range toCall {
						v := judged[u.idx]
						outVerdicts[u.idx] = v
						if v.Source == "llm_live" || v.Source == "cloud_cascade_tier2" {
							s.Redis.SetPairVerdict(ctx, u.pairHash, v)
							if useQdrantL2 {
								tID := ""
								if req.ClientOrgID != nil {
									tID = *req.ClientOrgID
								}
								go s.Qdrant.Store(context.Background(), u.pairHash, u.pairText, u.vec, v, tID)
							}
						}
					}
				}

				for ph, tok := range locks {
					s.Redis.ReleaseSingleflight(ctx, ph, tok)
				}

				for _, u := range waitPeer {
					var found *domain.SemanticVerdict
					for attempt := 0; attempt < 150; attempt++ {
						if cv, ok := s.Redis.GetPairVerdict(ctx, u.pairHash); ok {
							cv.Source = "singleflight_coalesced_cache"
							found = cv
							break
						}
						time.Sleep(40 * time.Millisecond)
					}
					if found != nil {
						outVerdicts[u.idx] = *found
					} else {
						judged, meta := s.Judge.JudgeBatch(ctx, req.ClientItem, []llm.OfferWithIdx{{Index: u.idx, Offer: u.offer}}, req.SimulateLLMOutage, useCloudCascade)
						totalMeta.LLMCalls += meta.LLMCalls
						totalMeta.CascadeEscalations += meta.CascadeEscalations
						totalMeta.PromptTokens += meta.PromptTokens
						totalMeta.CompletionTokens += meta.CompletionTokens
						totalMeta.CostUSD += meta.CostUSD
						outVerdicts[u.idx] = judged[u.idx]
					}
				}

				return sfResult{verdicts: outVerdicts, meta: totalMeta}, nil
			})

			res := val.(sfResult)
			for idx, v := range res.verdicts {
				if !isLeader {
					v.CacheHit = true
					v.Source = "singleflight_coalesced_cache"
					v.CostUSD = 0
					v.PromptTokens = 0
					v.CompletionTokens = 0
					cacheHits++
				}
				verdicts[idx] = v
			}
			if isLeader {
				llmCalls += res.meta.LLMCalls
				ollamaLocal += res.meta.OllamaLocalHandled
				cascadeEscalations += res.meta.CascadeEscalations
				promptTokens += res.meta.PromptTokens
				completionTokens += res.meta.CompletionTokens
				costUSD += res.meta.CostUSD
			}
		}
	}

	// Stage 2 & Stage 4: Exact shopspring/decimal Math + Zero-Silent-Guess Policy Synthesizer
	results := make([]domain.OfferCheckResult, 0, len(req.Offers))
	for idx, offer := range req.Offers {
		sAST := supplierASTs[idx]
		conv := rules.ComputePriceConversion(req.ClientItem, offer, clientAST, sAST)
		sem := verdicts[idx]
		pol := rules.SynthesizePolicyDecision(req.ClientItem, offer, clientAST, sAST, conv, sem)

		decID := shortID("dec_c")
		var tktID *string
		if pol.Verdict == domain.VerdictUnsure {
			id := shortID("tkt_c")
			tktID = &id
		}

		finalSrc := sem.Source
		if len(pol.PolicyOverrides) > 0 {
			finalSrc = sem.Source + "+policy_override"
		}

		trace := domain.DecisionTrace{
			TraceID:            traceID,
			OfferIndex:         idx,
			ArchitectureOption: s.Cfg.ArchitectureOption,
			RuleVersion:        s.Cfg.RuleVersion,
			PromptVersion:      s.Cfg.PromptVersion,
			ClientUnitAST:      clientAST,
			SupplierUnitAST:    sAST,
			ConversionStatus:   conv.Status,
			ConversionFormula:  conv.ConversionFormula,
			AnomalyChecks:      conv.AnomalyChecks,
			SemanticProvenance: map[string]any{
				"source":            sem.Source,
				"provider":          sem.Provider,
				"model":             sem.Model,
				"cache_hit":         sem.CacheHit,
				"cascade_escalated": sem.CascadeEscalated,
				"semantic_score":    sem.SemanticScore,
				"confidence":        sem.Confidence,
				"prompt_tokens":     sem.PromptTokens,
				"completion_tokens": sem.CompletionTokens,
				"cost_usd":          sem.CostUSD,
				"latency_ms":        sem.LatencyMS,
			},
			PolicyOverrides:     pol.PolicyOverrides,
			FinalDecisionSource: finalSrc,
		}

		results = append(results, domain.OfferCheckResult{
			OfferIndex:            idx,
			SupplierName:          offer.SupplierName,
			ProductName:           offer.ProductName,
			PackDescription:       offer.PackDescription,
			SupplierPriceIDR:      offer.Price,
			Match:                 pol.Verdict,
			Reason:                pol.Reason,
			ConvertedPriceIDR:     pol.ConvertedPriceIDR,
			DiffIDR:               pol.DiffIDR,
			DiffPct:               pol.DiffPct,
			Flags:                 pol.Flags,
			ClarificationQuestion: pol.ClarificationQuestion,
			DecisionID:            decID,
			ClarificationTicketID: tktID,
			Trace:                 trace,
		})
	}

	conclusion := rules.ApplyRankingAndConclusion(req.ClientItem, req.Offers, results)
	totalLatMS := math.Round(float64(time.Since(t0).Microseconds())/10.0) / 100.0
	resp := domain.PriceCheckResponse{
		RunID:              runID,
		TraceID:            traceID,
		ArchitectureOption: s.Cfg.ArchitectureOption,
		ClientItem:         req.ClientItem,
		Results:            results,
		Conclusion:         &conclusion,
		Metrics: domain.RunMetrics{
			ArchProfile:        profile,
			LLMCalls:           llmCalls,
			CacheHits:          cacheHits,
			QdrantL2Hits:       qdrantL2Hits,
			OllamaLocalHandled: ollamaLocal,
			CascadeEscalations: cascadeEscalations,
			PromptTokens:       promptTokens,
			CompletionTokens:   completionTokens,
			EstimatedCostUSD:   math.Round(costUSD*1_000_000.0) / 1_000_000.0,
			TotalLatencyMS:     totalLatMS,
		},
	}

	_ = s.Audit.SaveRun(ctx, resp, idempotencyKey, req.ClientOrgID, pairHashes)
	if idempotencyKey != nil && *idempotencyKey != "" {
		s.Redis.SetIdempotency(ctx, *idempotencyKey, resp)
	}
	s.Telemetry.Record(resp)
	return resp
}

func (s *LikeForLikeService) CheckBatchSync(ctx context.Context, req domain.BatchCheckRequest, traceID string) domain.BatchCheckResponse {
	t0 := time.Now()
	conc := req.Concurrency
	if conc <= 0 {
		conc = 10
	}
	if conc > 50 {
		conc = 50
	}

	sem := make(chan struct{}, conc)
	itemsOut := make([]map[string]any, len(req.Items))
	var wg sync.WaitGroup

	for i, item := range req.Items {
		wg.Add(1)
		sem <- struct{}{}
		go func(idx int, it domain.BatchCheckItem) {
			defer wg.Done()
			defer func() { <-sem }()
			subReq := domain.PriceCheckRequest{
				ClientItem:        it.ClientItem,
				Offers:            it.Offers,
				ClientOrgID:       req.ClientOrgID,
				SimulateLLMOutage: req.SimulateLLMOutage,
			}
			res := s.CheckSingle(ctx, subReq, fmt.Sprintf("%s_%03d", traceID, idx), nil, "")
			itemID := it.ItemID
			if itemID == "" {
				itemID = fmt.Sprintf("ITEM-%03d", idx+1)
			}
			itemsOut[idx] = map[string]any{"item_id": itemID, "response": res}
		}(i, item)
	}
	wg.Wait()

	wallMS := math.Round(float64(time.Since(t0).Microseconds())/10.0) / 100.0
	totalOffers, totalLLM, totalCache, totalL2, totalLocal, totalEsc, totalP, totalC := 0, 0, 0, 0, 0, 0, 0, 0
	totalCost := 0.0
	for _, x := range itemsOut {
		r := x["response"].(domain.PriceCheckResponse)
		totalOffers += len(r.Results)
		totalLLM += r.Metrics.LLMCalls
		totalCache += r.Metrics.CacheHits
		totalL2 += r.Metrics.QdrantL2Hits
		totalLocal += r.Metrics.OllamaLocalHandled
		totalEsc += r.Metrics.CascadeEscalations
		totalP += r.Metrics.PromptTokens
		totalC += r.Metrics.CompletionTokens
		totalCost += r.Metrics.EstimatedCostUSD
	}
	roundedCost := math.Round(totalCost*1_000_000.0) / 1_000_000.0

	return domain.BatchCheckResponse{
		TraceID:            traceID,
		ArchitectureOption: s.Cfg.ArchitectureOption,
		TotalItems:         len(itemsOut),
		TotalOffers:        totalOffers,
		Items:              itemsOut,
		Summary: map[string]any{
			"wall_clock_ms":        wallMS,
			"total_llm_calls":      totalLLM,
			"total_cache_hits":     totalCache,
			"qdrant_l2_hits":       totalL2,
			"ollama_local_handled": totalLocal,
			"cascade_escalations":  totalEsc,
			"prompt_tokens":        totalP,
			"completion_tokens":    totalC,
			"estimated_cost_usd":   roundedCost,
			"estimated_cost_idr":   math.Round(roundedCost*16000.0*100.0) / 100.0,
		},
	}
}

func (s *LikeForLikeService) StartStreamsWorker(ctx context.Context) {
	consumer := shortID("worker_c")
	go func() {
		for {
			select {
			case <-ctx.Done():
				return
			default:
				entries := s.Redis.ReadJobBatch(ctx, consumer)
				if len(entries) == 0 {
					time.Sleep(80 * time.Millisecond)
					continue
				}
				for _, e := range entries {
					s.processStreamJob(ctx, e.Payload)
					s.Redis.AckJob(ctx, e.ID)
				}
			}
		}
	}()
}

func (s *LikeForLikeService) processStreamJob(ctx context.Context, payload map[string]any) {
	jobID, _ := payload["job_id"].(string)
	traceID, _ := payload["trace_id"].(string)
	var orgID *string
	if o, ok := payload["client_org_id"].(string); ok && o != "" {
		orgID = &o
	}
	simOutage, _ := payload["simulate_llm_outage"].(bool)
	rawItems, _ := payload["items"].([]any)

	t0 := time.Now()
	_ = s.Audit.UpdateBatchJob(ctx, jobID, "RUNNING", 0, 0, 0, []map[string]any{}, []map[string]any{}, 0, 0)

	results := []map[string]any{}
	dlqItems := []map[string]any{}
	totalCost := 0.0

	for idx, rawAny := range rawItems {
		rawItem, _ := rawAny.(map[string]any)
		itemID := fmt.Sprintf("JOBITEM-%03d", idx+1)
		if id, ok := rawItem["item_id"].(string); ok && id != "" {
			itemID = id
		}

		candBytes, _ := json.Marshal(map[string]any{
			"client_item":         rawItem["client_item"],
			"offers":              rawItem["offers"],
			"client_org_id":       orgID,
			"simulate_llm_outage": simOutage,
		})
		var parsed domain.PriceCheckRequest
		err := json.Unmarshal(candBytes, &parsed)
		valid := err == nil &&
			strings.TrimSpace(parsed.ClientItem.Name) != "" &&
			strings.TrimSpace(parsed.ClientItem.Unit) != "" &&
			parsed.ClientItem.Quantity > 0 &&
			(parsed.ClientItem.CurrentPrice == nil || *parsed.ClientItem.CurrentPrice >= 0) &&
			len(parsed.Offers) > 0

		if valid {
			res := s.CheckSingle(ctx, parsed, fmt.Sprintf("%s_%03d", traceID, idx), nil, "")
			totalCost += res.Metrics.EstimatedCostUSD
			results = append(results, map[string]any{"item_id": itemID, "response": res})
		} else {
			errMsg := "ValidationError: invalid client_item or empty offers"
			if err != nil {
				errMsg = "ValidationError: " + err.Error()
			}
			dlq := map[string]any{
				"job_id": jobID, "item_index": idx, "item_id": itemID,
				"error": errMsg, "raw_item": rawItem,
			}
			s.Redis.PushDLQ(ctx, dlq)
			dlqItems = append(dlqItems, dlq)
		}
	}

	elapsedMS := math.Round(float64(time.Since(t0).Microseconds())/10.0) / 100.0
	status := "COMPLETED"
	if len(dlqItems) > 0 && len(results) > 0 {
		status = "PARTIAL"
	} else if len(dlqItems) > 0 {
		status = "FAILED"
	}

	_ = s.Audit.UpdateBatchJob(ctx, jobID, status, len(rawItems), len(results), len(dlqItems), dlqItems, results, math.Round(totalCost*1_000_000.0)/1_000_000.0, elapsedMS)
}
