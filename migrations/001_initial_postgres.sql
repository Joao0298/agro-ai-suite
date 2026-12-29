-- AgroLog OS v2.2 — Schema PostgreSQL 16+ / Supabase (idempotente)

CREATE TABLE IF NOT EXISTS dossiers (
    id BIGSERIAL PRIMARY KEY,
    lote_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    porto_id TEXT,
    ledger_hash TEXT,
    human_approval_required BOOLEAN NOT NULL,
    payload_json JSONB NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dossiers_lote_id ON dossiers (lote_id);

CREATE TABLE IF NOT EXISTS learning_events (
    id BIGSERIAL PRIMARY KEY,
    timestamp_utc TIMESTAMPTZ NOT NULL,
    skill TEXT NOT NULL,
    outcome TEXT NOT NULL,
    actor TEXT NOT NULL,
    alert_tags_json JSONB NOT NULL,
    feedback_note TEXT NOT NULL,
    latency_ms DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS approval_requests (
    approval_id TEXT PRIMARY KEY,
    agent TEXT NOT NULL,
    skill TEXT NOT NULL,
    mcp_server TEXT NOT NULL,
    tool TEXT NOT NULL,
    arguments_json JSONB NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED')),
    created_at TIMESTAMPTZ NOT NULL,
    requested_by TEXT,
    decided_at TIMESTAMPTZ,
    decided_by TEXT,
    note TEXT
);

CREATE INDEX IF NOT EXISTS idx_approval_requests_status ON approval_requests (status);

CREATE TABLE IF NOT EXISTS audit_ledger_blocks (
    block_index BIGINT PRIMARY KEY,
    timestamp_utc TIMESTAMPTZ NOT NULL,
    prev_hash TEXT NOT NULL,
    lote_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload_summary_json JSONB NOT NULL,
    payload_hash TEXT NOT NULL,
    block_hash TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_ledger_lote_id ON audit_ledger_blocks (lote_id);
