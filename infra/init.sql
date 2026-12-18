-- ============================================================================
-- BUYAMIA Like-for-Like Price Check — Shared Production ACID Schema (PG 16)
-- Supports 3 Isolated Architectures: Option A (Python), B (Rust), C (Go)
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Header every sync / batch price check run (Immutable Append-Only)
CREATE TABLE IF NOT EXISTS price_check_runs (
    run_id              TEXT PRIMARY KEY,
    trace_id            TEXT NOT NULL,
    architecture_option TEXT NOT NULL CHECK (architecture_option IN ('A', 'B', 'C')),
    idempotency_key     TEXT,
    client_org_id       TEXT,
    client_item_json    JSONB NOT NULL,
    offer_count         INT NOT NULL CHECK (offer_count >= 0),
    llm_calls           INT NOT NULL DEFAULT 0,
    cache_hits          INT NOT NULL DEFAULT 0,
    prompt_tokens       INT NOT NULL DEFAULT 0,
    completion_tokens   INT NOT NULL DEFAULT 0,
    estimated_cost_usd  NUMERIC(12, 6) NOT NULL DEFAULT 0,
    total_latency_ms    DOUBLE PRECISION NOT NULL DEFAULT 0,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_runs_option_idempotency UNIQUE (architecture_option, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_runs_trace_id ON price_check_runs (trace_id);
CREATE INDEX IF NOT EXISTS idx_runs_option_created ON price_check_runs (architecture_option, created_at DESC);

-- 2. Per-offer detailed decision trace (Immutable Audit & Explainability)
CREATE TABLE IF NOT EXISTS offer_decision_traces (
    decision_id            TEXT PRIMARY KEY,
    run_id                 TEXT NOT NULL REFERENCES price_check_runs(run_id) ON DELETE CASCADE,
    trace_id               TEXT NOT NULL,
    architecture_option    TEXT NOT NULL CHECK (architecture_option IN ('A', 'B', 'C')),
    offer_index            INT NOT NULL,
    supplier_offer_json    JSONB NOT NULL,
    match_verdict          TEXT NOT NULL CHECK (match_verdict IN ('yes', 'no', 'unsure')),
    reason                 TEXT NOT NULL,
    converted_price_idr    NUMERIC(18, 2),
    diff_idr               NUMERIC(18, 2),
    diff_pct               NUMERIC(10, 2),
    flags                  TEXT[] NOT NULL DEFAULT '{}',
    clarification_question TEXT,
    decision_source        TEXT NOT NULL,
    rule_version           TEXT NOT NULL,
    prompt_version         TEXT NOT NULL,
    full_trace_json        JSONB NOT NULL,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_traces_trace_id ON offer_decision_traces (trace_id);
CREATE INDEX IF NOT EXISTS idx_traces_run_id ON offer_decision_traces (run_id);
CREATE INDEX IF NOT EXISTS idx_traces_option_verdict ON offer_decision_traces (architecture_option, match_verdict);

-- 3. Human-in-the-Loop Clarification Queue (Every 'unsure' gets tracked — zero dropped questions)
CREATE TABLE IF NOT EXISTS clarification_tickets (
    ticket_id              TEXT PRIMARY KEY,
    decision_id            TEXT NOT NULL REFERENCES offer_decision_traces(decision_id) ON DELETE CASCADE,
    trace_id               TEXT NOT NULL,
    architecture_option    TEXT NOT NULL CHECK (architecture_option IN ('A', 'B', 'C')),
    pair_hash              TEXT NOT NULL,
    client_signature       TEXT NOT NULL,
    supplier_signature     TEXT NOT NULL,
    question               TEXT NOT NULL,
    status                 TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'RESOLVED', 'DISMISSED')),
    resolved_by            TEXT,
    human_answer           TEXT,
    resolved_at            TIMESTAMPTZ,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_clarifications_option_status ON clarification_tickets (architecture_option, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_clarifications_trace_id ON clarification_tickets (trace_id);

-- 4. Verified Human Equivalences (Compounding Flywheel -> 0 Token on Future Runs)
CREATE TABLE IF NOT EXISTS canonical_equivalences (
    architecture_option    TEXT NOT NULL CHECK (architecture_option IN ('A', 'B', 'C')),
    pair_hash              TEXT NOT NULL,
    client_signature       TEXT NOT NULL,
    supplier_signature     TEXT NOT NULL,
    approved_match         TEXT NOT NULL CHECK (approved_match IN ('yes', 'no')),
    approved_reason        TEXT NOT NULL DEFAULT 'Verified by procurement team',
    resolved_pack_override JSONB,
    approved_by            TEXT NOT NULL,
    source_ticket_id       TEXT REFERENCES clarification_tickets(ticket_id) ON DELETE SET NULL,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (architecture_option, pair_hash)
);

-- 5. Durable Async Bulk Batch Jobs (Backed by Redis Streams + DLQ)
CREATE TABLE IF NOT EXISTS batch_jobs (
    job_id              TEXT PRIMARY KEY,
    trace_id            TEXT NOT NULL,
    architecture_option TEXT NOT NULL CHECK (architecture_option IN ('A', 'B', 'C')),
    idempotency_key     TEXT,
    status              TEXT NOT NULL DEFAULT 'QUEUED' CHECK (status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'PARTIAL', 'FAILED')),
    total_items         INT NOT NULL CHECK (total_items >= 0),
    processed_items     INT NOT NULL DEFAULT 0,
    succeeded_items     INT NOT NULL DEFAULT 0,
    failed_items        INT NOT NULL DEFAULT 0,
    dlq_items_json      JSONB NOT NULL DEFAULT '[]'::jsonb,
    results_json        JSONB NOT NULL DEFAULT '[]'::jsonb,
    total_cost_usd      NUMERIC(12, 6) NOT NULL DEFAULT 0,
    total_latency_ms    DOUBLE PRECISION NOT NULL DEFAULT 0,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_jobs_option_idempotency UNIQUE (architecture_option, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_jobs_option_status ON batch_jobs (architecture_option, status, created_at DESC);

-- 6. Real-Time Head-to-Head Benchmark Summary View (Compare Option A vs B vs C directly in SQL)
CREATE OR REPLACE VIEW v_architecture_benchmark_summary AS
SELECT
    architecture_option,
    COUNT(*) AS total_runs,
    COALESCE(SUM(offer_count), 0) AS total_offers,
    COALESCE(SUM(llm_calls), 0) AS total_llm_calls,
    COALESCE(SUM(cache_hits), 0) AS total_cache_hits,
    COALESCE(SUM(prompt_tokens), 0) AS total_prompt_tokens,
    COALESCE(SUM(completion_tokens), 0) AS total_completion_tokens,
    COALESCE(SUM(estimated_cost_usd), 0) AS total_cost_usd,
    ROUND(AVG(total_latency_ms)::numeric, 2) AS avg_latency_ms,
    ROUND(PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY total_latency_ms)::numeric, 2) AS p50_latency_ms,
    ROUND(PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY total_latency_ms)::numeric, 2) AS p95_latency_ms,
    ROUND(PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY total_latency_ms)::numeric, 2) AS p99_latency_ms
FROM price_check_runs
GROUP BY architecture_option;
