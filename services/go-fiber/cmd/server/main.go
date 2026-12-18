package main

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"math"
	"os"
	"runtime"
	"strconv"
	"strings"

	"buyamia-lfl-option-c-go/internal/config"
	"buyamia-lfl-option-c-go/internal/domain"
	"buyamia-lfl-option-c-go/internal/infra"
	"buyamia-lfl-option-c-go/internal/service"
	"github.com/gofiber/fiber/v3"
	"github.com/google/uuid"
)

func memRSSBytes() uint64 {
	var m runtime.MemStats
	runtime.ReadMemStats(&m)
	return m.Sys
}

func traceFromFiber(c fiber.Ctx) string {
	if tid := c.Get("X-Trace-Id"); tid != "" {
		return strings.Clone(tid)
	}
	return "trc_c_" + strings.ReplaceAll(uuid.NewString(), "-", "")[:12]
}

func sendJSON(c fiber.Ctx, status int, traceID string, payload any) error {
	if traceID != "" {
		c.Set("X-Trace-Id", traceID)
	}
	c.Set("X-Architecture-Option", "C")
	return c.Status(status).JSON(payload)
}

func main() {
	ctx := context.Background()
	cfg := config.Load()

	redisStore, err := infra.NewRedisStore(cfg)
	if err != nil {
		log.Fatalf("connect Redis 7: %v", err)
	}
	defer redisStore.Close()

	pgRepo, err := infra.NewPostgresAuditRepo(ctx, cfg)
	if err != nil {
		log.Fatalf("connect PostgreSQL 16: %v", err)
	}
	defer pgRepo.Close()

	qdrantCache := infra.NewQdrantSemanticCache(cfg)
	svc := service.NewLikeForLikeService(cfg, redisStore, qdrantCache, pgRepo)
	svc.StartStreamsWorker(ctx)

	app := fiber.New(fiber.Config{
		AppName:   "BUYAMIA Option C (Go 1.27.5 Fiber v3)",
		BodyLimit: 16 * 1024 * 1024,
	})

	app.Get("/v1/health", func(c fiber.Ctx) error {
		reqCtx := c.Context()
		pgH := svc.Audit.Health(reqCtx)
		rdH := svc.Redis.Health(reqCtx)
		qdH := svc.Qdrant.Health(reqCtx)
		overall := "ok"
		if pgH["status"] != "ok" || rdH["status"] != "ok" || qdH["status"] != "ok" {
			overall = "degraded"
		}
		rssMB := math.Round((float64(memRSSBytes())/(1024.0*1024.0))*100.0) / 100.0
		return sendJSON(c, fiber.StatusOK, traceFromFiber(c), map[string]any{
			"status":              overall,
			"architecture_option": cfg.ArchitectureOption,
			"framework":           "fiber/v3",
			"service":             cfg.ServiceName,
			"rule_version":        cfg.RuleVersion,
			"prompt_version":      cfg.PromptVersion,
			"primary_llm":         "gemini/" + cfg.GeminiModel,
			"tier2_llm":           "gemini/" + cfg.GeminiTier2Model,
			"embed_model":         "gemini/" + cfg.GeminiEmbedModel,
			"rss_memory_mb":       rssMB,
			"dependencies": map[string]any{
				"postgres": pgH,
				"redis":    rdH,
				"qdrant":   qdH,
			},
		})
	})

	app.Get("/metrics", func(c fiber.Ctx) error {
		t := svc.Telemetry
		cost := float64(t.CostMicroUSDTotal.Load()) / 1_000_000.0
		latMS := float64(t.LatencyUSSum.Load()) / 1000.0
		c.Set("Content-Type", "text/plain; charset=utf-8")
		return c.Status(fiber.StatusOK).SendString(fmt.Sprintf(
			"lfl_requests_total{option=\"C\"} %d\n"+
				"lfl_offers_total{option=\"C\"} %d\n"+
				"lfl_llm_calls_total{option=\"C\"} %d\n"+
				"lfl_cache_hits_total{option=\"C\"} %d\n"+
				"lfl_qdrant_l2_hits_total{option=\"C\"} %d\n"+
				"lfl_unsure_total{option=\"C\"} %d\n"+
				"lfl_llm_cost_usd_total{option=\"C\"} %.6f\n"+
				"lfl_latency_ms_sum{option=\"C\"} %.2f\n"+
				"lfl_process_rss_bytes{option=\"C\"} %d\n",
			t.RequestsTotal.Load(),
			t.OffersTotal.Load(),
			t.LLMCallsTotal.Load(),
			t.CacheHitsTotal.Load(),
			t.QdrantL2HitsTotal.Load(),
			t.UnsureTotal.Load(),
			cost,
			latMS,
			memRSSBytes(),
		))
	})

	app.Post("/v1/check", func(c fiber.Ctx) error {
		tid := traceFromFiber(c)
		var req domain.PriceCheckRequest
		if err := c.Bind().Body(&req); err != nil {
			return sendJSON(c, fiber.StatusUnprocessableEntity, tid, map[string]string{"detail": err.Error()})
		}
		var idemp *string
		if k := c.Get("Idempotency-Key"); k != "" {
			keyCopy := strings.Clone(k)
			idemp = &keyCopy
		}
		profile := strings.Clone(c.Get("X-Arch-Profile"))
		resp := svc.CheckSingle(c.Context(), req, tid, idemp, profile)
		return sendJSON(c, fiber.StatusOK, tid, resp)
	})

	app.Post("/v1/check/batch", func(c fiber.Ctx) error {
		tid := traceFromFiber(c)
		var req domain.BatchCheckRequest
		if err := c.Bind().Body(&req); err != nil {
			return sendJSON(c, fiber.StatusUnprocessableEntity, tid, map[string]string{"detail": err.Error()})
		}
		resp := svc.CheckBatchSync(c.Context(), req, tid)
		return sendJSON(c, fiber.StatusOK, tid, resp)
	})

	app.Post("/v1/jobs/batch", func(c fiber.Ctx) error {
		tid := traceFromFiber(c)
		var req domain.DurableBatchJobRequest
		if err := c.Bind().Body(&req); err != nil {
			return sendJSON(c, fiber.StatusUnprocessableEntity, tid, map[string]string{"detail": err.Error()})
		}
		reqCtx := c.Context()
		var idemp *string
		if k := c.Get("Idempotency-Key"); k != "" {
			keyCopy := strings.Clone(k)
			idemp = &keyCopy
			if raw, ok := svc.Redis.GetIdempotency(reqCtx, "job:"+keyCopy); ok {
				var cached map[string]any
				if json.Unmarshal(raw, &cached) == nil {
					cached["idempotency_replayed"] = true
					return sendJSON(c, fiber.StatusOK, tid, cached)
				}
			}
		}

		jobID := "job_c_" + strings.ReplaceAll(uuid.NewString(), "-", "")[:12]
		_ = svc.Audit.CreateBatchJob(reqCtx, jobID, tid, len(req.Items), idemp)
		streamMsgID, _ := svc.Redis.EnqueueBatchJob(reqCtx, map[string]any{
			"job_id": jobID, "trace_id": tid, "items": req.Items,
			"client_org_id": req.ClientOrgID, "simulate_llm_outage": req.SimulateLLMOutage,
		})
		ack := map[string]any{
			"job_id":              jobID,
			"trace_id":            tid,
			"architecture_option": cfg.ArchitectureOption,
			"status":              "QUEUED",
			"total_items":         len(req.Items),
			"stream_message_id":   streamMsgID,
		}
		if idemp != nil {
			svc.Redis.SetIdempotency(reqCtx, "job:"+*idemp, ack)
		}
		return sendJSON(c, fiber.StatusOK, tid, ack)
	})

	app.Get("/v1/jobs/:job_id", func(c fiber.Ctx) error {
		tid := traceFromFiber(c)
		jobID := strings.Clone(c.Params("job_id"))
		job, err := svc.Audit.GetBatchJob(c.Context(), jobID)
		if err != nil {
			return sendJSON(c, fiber.StatusInternalServerError, tid, map[string]string{"detail": err.Error()})
		}
		if job == nil {
			return sendJSON(c, fiber.StatusNotFound, tid, map[string]string{"detail": "Job not found"})
		}
		return sendJSON(c, fiber.StatusOK, tid, job)
	})

	app.Get("/v1/traces/:trace_id", func(c fiber.Ctx) error {
		tid := traceFromFiber(c)
		target := strings.Clone(c.Params("trace_id"))
		tr, err := svc.Audit.GetTrace(c.Context(), target)
		if err != nil {
			return sendJSON(c, fiber.StatusInternalServerError, tid, map[string]string{"detail": err.Error()})
		}
		if tr == nil {
			return sendJSON(c, fiber.StatusNotFound, tid, map[string]string{"detail": "Trace not found"})
		}
		return sendJSON(c, fiber.StatusOK, tid, tr)
	})

	app.Get("/v1/clarifications", func(c fiber.Ctx) error {
		tid := traceFromFiber(c)
		status := strings.Clone(c.Query("status", "OPEN"))
		limit := 100
		if lStr := c.Query("limit"); lStr != "" {
			if n, err := strconv.Atoi(lStr); err == nil && n > 0 {
				limit = n
			}
		}
		tickets, err := svc.Audit.ListClarifications(c.Context(), status, limit)
		if err != nil {
			return sendJSON(c, fiber.StatusInternalServerError, tid, map[string]string{"detail": err.Error()})
		}
		return sendJSON(c, fiber.StatusOK, tid, map[string]any{
			"architecture_option": cfg.ArchitectureOption,
			"count":               len(tickets),
			"tickets":             tickets,
		})
	})

	app.Post("/v1/clarifications/:ticket_id/resolve", func(c fiber.Ctx) error {
		tid := traceFromFiber(c)
		ticketID := strings.Clone(c.Params("ticket_id"))
		var req domain.ResolveClarificationRequest
		if err := c.Bind().Body(&req); err != nil {
			return sendJSON(c, fiber.StatusUnprocessableEntity, tid, map[string]string{"detail": err.Error()})
		}
		if req.ResolvedBy == "" {
			req.ResolvedBy = "procurement_staff"
		}
		resolved, err := svc.Audit.ResolveClarification(c.Context(), ticketID, req.ApprovedMatch, req.HumanAnswer, req.ResolvedBy, req.ResolvedPackOverride)
		if err != nil {
			return sendJSON(c, fiber.StatusInternalServerError, tid, map[string]string{"detail": err.Error()})
		}
		if resolved == nil {
			return sendJSON(c, fiber.StatusNotFound, tid, map[string]string{"detail": "Clarification ticket not found"})
		}
		resolved["status"] = "resolved"
		resolved["architecture_option"] = cfg.ArchitectureOption
		return sendJSON(c, fiber.StatusOK, tid, resolved)
	})

	app.Post("/v1/cache/clear", func(c fiber.Ctx) error {
		tid := traceFromFiber(c)
		reqCtx := c.Context()
		deleted := svc.Redis.ClearNamespace(reqCtx)
		_ = svc.Qdrant.Clear(reqCtx)
		return sendJSON(c, fiber.StatusOK, tid, map[string]any{
			"status":              "cleared",
			"architecture_option": cfg.ArchitectureOption,
			"deleted_keys":        deleted,
			"qdrant_cleared":      true,
		})
	})

	host := os.Getenv("BIND_HOST")
	if host == "" {
		host = "127.0.0.1"
	}
	addr := fmt.Sprintf("%s:%d", host, cfg.Port)
	log.Printf("BUYAMIA Option C (Go 1.27.5 Fiber v3 + Full Cloud Gemini) listening on http://%s", addr)
	if err := app.Listen(addr, fiber.ListenConfig{DisableStartupMessage: true}); err != nil {
		log.Fatalf("server error: %v", err)
	}
}
