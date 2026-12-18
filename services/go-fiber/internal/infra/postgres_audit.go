package infra

import (
	"context"
	"encoding/json"
	"fmt"
	"time"

	"buyamia-lfl-option-c-go/internal/config"
	"buyamia-lfl-option-c-go/internal/domain"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

type PostgresAuditRepo struct {
	pool *pgxpool.Pool
	opt  string
}

func NewPostgresAuditRepo(ctx context.Context, cfg config.Settings) (*PostgresAuditRepo, error) {
	pCfg, err := pgxpool.ParseConfig(cfg.DatabaseURL)
	if err != nil {
		return nil, err
	}
	pCfg.MinConns = 2
	pCfg.MaxConns = 15
	pool, err := pgxpool.NewWithConfig(ctx, pCfg)
	if err != nil {
		return nil, err
	}
	return &PostgresAuditRepo{pool: pool, opt: cfg.ArchitectureOption}, nil
}

func (p *PostgresAuditRepo) Close() { p.pool.Close() }

func (p *PostgresAuditRepo) SaveRun(
	ctx context.Context,
	resp domain.PriceCheckResponse,
	idempotencyKey *string,
	clientOrgID *string,
	pairHashes []string,
) error {
	tx, err := p.pool.Begin(ctx)
	if err != nil {
		return err
	}
	defer func() { _ = tx.Rollback(ctx) }()

	clientJSON, _ := json.Marshal(resp.ClientItem)
	_, err = tx.Exec(ctx, `
		INSERT INTO price_check_runs (
			run_id, trace_id, architecture_option, idempotency_key,
			client_org_id, client_item_json, offer_count,
			llm_calls, cache_hits, prompt_tokens, completion_tokens,
			estimated_cost_usd, total_latency_ms
		) VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7,$8,$9,$10,$11,$12::double precision::numeric,$13)
		ON CONFLICT (architecture_option, idempotency_key) DO NOTHING
	`,
		resp.RunID, resp.TraceID, p.opt, idempotencyKey,
		clientOrgID, string(clientJSON), len(resp.Results),
		resp.Metrics.LLMCalls, resp.Metrics.CacheHits, resp.Metrics.PromptTokens, resp.Metrics.CompletionTokens,
		resp.Metrics.EstimatedCostUSD, resp.Metrics.TotalLatencyMS,
	)
	if err != nil {
		return err
	}

	for i, r := range resp.Results {
		offerJSON, _ := json.Marshal(map[string]any{
			"product_name":     r.ProductName,
			"pack_description": r.PackDescription,
			"price":            r.SupplierPriceIDR,
		})
		traceJSON, _ := json.Marshal(r.Trace)
		flags := r.Flags
		if flags == nil {
			flags = []string{}
		}
		_, err = tx.Exec(ctx, `
			INSERT INTO offer_decision_traces (
				decision_id, run_id, trace_id, architecture_option,
				offer_index, supplier_offer_json, match_verdict, reason,
				converted_price_idr, diff_idr, diff_pct, flags,
				clarification_question, decision_source,
				rule_version, prompt_version, full_trace_json
			) VALUES (
				$1,$2,$3,$4,$5,$6::jsonb,$7,$8,
				$9::double precision::numeric,
				$10::double precision::numeric,
				$11::double precision::numeric,
				$12,$13,$14,$15,$16,$17::jsonb
			)
		`,
			r.DecisionID, resp.RunID, resp.TraceID, p.opt,
			r.OfferIndex, string(offerJSON), string(r.Match), r.Reason,
			r.ConvertedPriceIDR, r.DiffIDR, r.DiffPct, flags,
			r.ClarificationQuestion, r.Trace.FinalDecisionSource,
			r.Trace.RuleVersion, r.Trace.PromptVersion, string(traceJSON),
		)
		if err != nil {
			return err
		}

		if r.Match == domain.VerdictUnsure && r.ClarificationTicketID != nil && r.ClarificationQuestion != nil {
			ph := r.DecisionID
			if i < len(pairHashes) {
				ph = pairHashes[i]
			}
			_, err = tx.Exec(ctx, `
				INSERT INTO clarification_tickets (
					ticket_id, decision_id, trace_id, architecture_option,
					pair_hash, client_signature, supplier_signature, question, status
				) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,'OPEN')
			`,
				*r.ClarificationTicketID, r.DecisionID, resp.TraceID, p.opt,
				ph, fmt.Sprintf("%s (%s)", resp.ClientItem.Name, resp.ClientItem.Unit),
				fmt.Sprintf("%s (%s)", r.ProductName, r.PackDescription), *r.ClarificationQuestion,
			)
			if err != nil {
				return err
			}
		}
	}

	return tx.Commit(ctx)
}

func (p *PostgresAuditRepo) GetTrace(ctx context.Context, traceID string) (map[string]any, error) {
	var (
		runID, tid, archOpt string
		idempKey, orgID     *string
		clientRaw           []byte
		offerCnt, llmCalls  int
		cacheHits, pTok     int
		cTok                int
		costUSD, latMS      float64
		createdAt           time.Time
	)
	err := p.pool.QueryRow(ctx, `
		SELECT run_id, trace_id, architecture_option, idempotency_key,
		       client_org_id, client_item_json, offer_count,
		       llm_calls, cache_hits, prompt_tokens, completion_tokens,
		       estimated_cost_usd::float8, total_latency_ms, created_at
		FROM price_check_runs
		WHERE trace_id = $1 AND architecture_option = $2
		ORDER BY created_at DESC LIMIT 1
	`, traceID, p.opt).Scan(
		&runID, &tid, &archOpt, &idempKey, &orgID, &clientRaw,
		&offerCnt, &llmCalls, &cacheHits, &pTok, &cTok, &costUSD, &latMS, &createdAt,
	)
	if err == pgx.ErrNoRows {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}

	var clientObj any
	_ = json.Unmarshal(clientRaw, &clientObj)

	rows, err := p.pool.Query(ctx, `
		SELECT decision_id, offer_index, supplier_offer_json, match_verdict, reason,
		       converted_price_idr::float8, diff_idr::float8, diff_pct::float8,
		       flags, clarification_question, decision_source,
		       rule_version, prompt_version, full_trace_json, created_at
		FROM offer_decision_traces WHERE run_id = $1 ORDER BY offer_index ASC
	`, runID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	decisions := []map[string]any{}
	for rows.Next() {
		var (
			decID, verdict, reason, decSrc, ruleV, promptV string
			offIdx                                         int
			offerRaw, traceRaw                             []byte
			convP, diffI, diffP                            *float64
			flags                                          []string
			clarQ                                          *string
			dt                                             time.Time
		)
		if err := rows.Scan(&decID, &offIdx, &offerRaw, &verdict, &reason, &convP, &diffI, &diffP, &flags, &clarQ, &decSrc, &ruleV, &promptV, &traceRaw, &dt); err == nil {
			var offObj, trObj any
			_ = json.Unmarshal(offerRaw, &offObj)
			_ = json.Unmarshal(traceRaw, &trObj)
			decisions = append(decisions, map[string]any{
				"decision_id":            decID,
				"offer_index":            offIdx,
				"supplier_offer_json":    offObj,
				"match_verdict":          verdict,
				"reason":                 reason,
				"converted_price_idr":    convP,
				"diff_idr":               diffI,
				"diff_pct":               diffP,
				"flags":                  flags,
				"clarification_question": clarQ,
				"decision_source":        decSrc,
				"rule_version":           ruleV,
				"prompt_version":         promptV,
				"full_trace_json":        trObj,
				"created_at":             dt.Format(time.RFC3339),
			})
		}
	}

	tRows, _ := p.pool.Query(ctx, `
		SELECT ticket_id, decision_id, question, status, resolved_by, human_answer, resolved_at
		FROM clarification_tickets WHERE trace_id = $1 AND architecture_option = $2
	`, traceID, p.opt)
	tickets := []map[string]any{}
	if tRows != nil {
		defer tRows.Close()
		for tRows.Next() {
			var tkID, decID, q, st string
			var resBy, hAns *string
			var resAt *time.Time
			if err := tRows.Scan(&tkID, &decID, &q, &st, &resBy, &hAns, &resAt); err == nil {
				var rAtStr *string
				if resAt != nil {
					s := resAt.Format(time.RFC3339)
					rAtStr = &s
				}
				tickets = append(tickets, map[string]any{
					"ticket_id": tkID, "decision_id": decID, "question": q, "status": st,
					"resolved_by": resBy, "human_answer": hAns, "resolved_at": rAtStr,
				})
			}
		}
	}

	return map[string]any{
		"run": map[string]any{
			"run_id": runID, "trace_id": tid, "architecture_option": archOpt,
			"idempotency_key": idempKey, "client_org_id": orgID, "client_item_json": clientObj,
			"offer_count": offerCnt, "llm_calls": llmCalls, "cache_hits": cacheHits,
			"prompt_tokens": pTok, "completion_tokens": cTok, "estimated_cost_usd": costUSD,
			"total_latency_ms": latMS, "created_at": createdAt.Format(time.RFC3339),
		},
		"decisions":             decisions,
		"clarification_tickets": tickets,
	}, nil
}

func (p *PostgresAuditRepo) ListClarifications(ctx context.Context, status string, limit int) ([]map[string]any, error) {
	rows, err := p.pool.Query(ctx, `
		SELECT ticket_id, decision_id, trace_id, pair_hash, client_signature,
		       supplier_signature, question, status, resolved_by, human_answer, resolved_at, created_at
		FROM clarification_tickets
		WHERE architecture_option = $1 AND status = $2
		ORDER BY created_at DESC LIMIT $3
	`, p.opt, status, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := []map[string]any{}
	for rows.Next() {
		var tkID, decID, tid, ph, cs, ss, q, st string
		var resBy, hAns *string
		var resAt *time.Time
		var cAt time.Time
		if err := rows.Scan(&tkID, &decID, &tid, &ph, &cs, &ss, &q, &st, &resBy, &hAns, &resAt, &cAt); err == nil {
			var rAtStr *string
			if resAt != nil {
				s := resAt.Format(time.RFC3339)
				rAtStr = &s
			}
			out = append(out, map[string]any{
				"ticket_id": tkID, "decision_id": decID, "trace_id": tid, "pair_hash": ph,
				"client_signature": cs, "supplier_signature": ss, "question": q, "status": st,
				"resolved_by": resBy, "human_answer": hAns, "resolved_at": rAtStr,
				"created_at": cAt.Format(time.RFC3339),
			})
		}
	}
	return out, nil
}

func (p *PostgresAuditRepo) ResolveClarification(
	ctx context.Context,
	ticketID, approvedMatch, humanAnswer, resolvedBy string,
	packOverride map[string]any,
) (map[string]any, error) {
	tx, err := p.pool.Begin(ctx)
	if err != nil {
		return nil, err
	}
	defer func() { _ = tx.Rollback(ctx) }()

	var ph, cs, ss string
	err = tx.QueryRow(ctx, `
		UPDATE clarification_tickets
		SET status = 'RESOLVED', resolved_by = $2, human_answer = $3, resolved_at = NOW()
		WHERE ticket_id = $1 AND architecture_option = $4
		RETURNING pair_hash, client_signature, supplier_signature
	`, ticketID, resolvedBy, humanAnswer, p.opt).Scan(&ph, &cs, &ss)
	if err == pgx.ErrNoRows {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}

	var packRaw *string
	if packOverride != nil {
		b, _ := json.Marshal(packOverride)
		s := string(b)
		packRaw = &s
	}

	_, err = tx.Exec(ctx, `
		INSERT INTO canonical_equivalences (
			architecture_option, pair_hash, client_signature, supplier_signature,
			approved_match, approved_reason, resolved_pack_override, approved_by, source_ticket_id
		) VALUES ($1,$2,$3,$4,$5,$6,$7::jsonb,$8,$9)
		ON CONFLICT (architecture_option, pair_hash) DO UPDATE SET
			approved_match = EXCLUDED.approved_match,
			approved_reason = EXCLUDED.approved_reason,
			resolved_pack_override = EXCLUDED.resolved_pack_override,
			approved_by = EXCLUDED.approved_by,
			source_ticket_id = EXCLUDED.source_ticket_id
	`, p.opt, ph, cs, ss, approvedMatch, humanAnswer, packRaw, resolvedBy, ticketID)
	if err != nil {
		return nil, err
	}
	if err := tx.Commit(ctx); err != nil {
		return nil, err
	}
	return map[string]any{
		"ticket_id": ticketID, "pair_hash": ph, "approved_match": approvedMatch,
		"human_answer": humanAnswer, "resolved_by": resolvedBy, "resolved_pack_override": packOverride,
	}, nil
}

func (p *PostgresAuditRepo) GetCanonicalEquivalence(ctx context.Context, pairHash string) (map[string]any, bool) {
	var approvedMatch, approvedReason, approvedBy string
	var packRaw []byte
	err := p.pool.QueryRow(ctx, `
		SELECT approved_match, approved_reason, resolved_pack_override, approved_by
		FROM canonical_equivalences
		WHERE architecture_option = $1 AND pair_hash = $2
	`, p.opt, pairHash).Scan(&approvedMatch, &approvedReason, &packRaw, &approvedBy)
	if err != nil {
		return nil, false
	}
	var packObj map[string]any
	if len(packRaw) > 0 {
		_ = json.Unmarshal(packRaw, &packObj)
	}
	return map[string]any{
		"approved_match":         approvedMatch,
		"approved_reason":        approvedReason,
		"resolved_pack_override": packObj,
		"approved_by":            approvedBy,
	}, true
}

func (p *PostgresAuditRepo) CreateBatchJob(ctx context.Context, jobID, traceID string, totalItems int, idempKey *string) error {
	_, err := p.pool.Exec(ctx, `
		INSERT INTO batch_jobs (job_id, trace_id, architecture_option, idempotency_key, status, total_items)
		VALUES ($1,$2,$3,$4,'QUEUED',$5)
		ON CONFLICT (architecture_option, idempotency_key) DO NOTHING
	`, jobID, traceID, p.opt, idempKey, totalItems)
	return err
}

func (p *PostgresAuditRepo) UpdateBatchJob(
	ctx context.Context,
	jobID, status string,
	processed, succeeded, failed int,
	dlqItems, results []map[string]any,
	totalCost, totalLatency float64,
) error {
	dlqB, _ := json.Marshal(dlqItems)
	resB, _ := json.Marshal(results)
	_, err := p.pool.Exec(ctx, `
		UPDATE batch_jobs
		SET status = $2, processed_items = $3, succeeded_items = $4, failed_items = $5,
		    dlq_items_json = $6::jsonb, results_json = $7::jsonb,
		    total_cost_usd = $8::double precision::numeric, total_latency_ms = $9, updated_at = NOW()
		WHERE job_id = $1 AND architecture_option = $10
	`, jobID, status, processed, succeeded, failed, string(dlqB), string(resB), totalCost, totalLatency, p.opt)
	return err
}

func (p *PostgresAuditRepo) GetBatchJob(ctx context.Context, jobID string) (*domain.BatchJobStatusResponse, error) {
	var (
		res             domain.BatchJobStatusResponse
		dlqRaw, resRaw  []byte
		created, upd    time.Time
	)
	err := p.pool.QueryRow(ctx, `
		SELECT job_id, trace_id, architecture_option, status,
		       total_items, processed_items, succeeded_items, failed_items,
		       dlq_items_json, results_json, total_cost_usd::float8, total_latency_ms,
		       created_at, updated_at
		FROM batch_jobs WHERE job_id = $1 AND architecture_option = $2
	`, jobID, p.opt).Scan(
		&res.JobID, &res.TraceID, &res.ArchitectureOption, &res.Status,
		&res.TotalItems, &res.ProcessedItems, &res.SucceededItems, &res.FailedItems,
		&dlqRaw, &resRaw, &res.TotalCostUSD, &res.TotalLatencyMS, &created, &upd,
	)
	if err == pgx.ErrNoRows {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	res.DLQItems = []map[string]any{}
	res.Results = []map[string]any{}
	_ = json.Unmarshal(dlqRaw, &res.DLQItems)
	_ = json.Unmarshal(resRaw, &res.Results)
	res.CreatedAt = created.Format(time.RFC3339)
	res.UpdatedAt = upd.Format(time.RFC3339)
	return &res, nil
}

func (p *PostgresAuditRepo) Health(ctx context.Context) map[string]any {
	var one int
	if err := p.pool.QueryRow(ctx, "SELECT 1").Scan(&one); err != nil {
		return map[string]any{"status": "error", "backend": "postgres", "error": err.Error()}
	}
	return map[string]any{"status": "ok", "backend": "postgres"}
}
