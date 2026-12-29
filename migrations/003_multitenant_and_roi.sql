-- AgroLog OS v3.0 — Isolamento Multi-Tenant SaaS (PostgreSQL 16+ / Supabase, idempotente)

ALTER TABLE dossiers ADD COLUMN IF NOT EXISTS tenant_id TEXT NOT NULL DEFAULT 'default';
CREATE INDEX IF NOT EXISTS idx_dossiers_tenant_lote ON dossiers (tenant_id, lote_id);

ALTER TABLE learning_events ADD COLUMN IF NOT EXISTS tenant_id TEXT NOT NULL DEFAULT 'default';
CREATE INDEX IF NOT EXISTS idx_learning_events_tenant_time ON learning_events (tenant_id, timestamp_utc DESC);

ALTER TABLE silo_telemetry_readings ADD COLUMN IF NOT EXISTS tenant_id TEXT NOT NULL DEFAULT 'default';
CREATE INDEX IF NOT EXISTS idx_silo_telemetry_tenant_time ON silo_telemetry_readings (tenant_id, recorded_at DESC);

ALTER TABLE erp_orders ADD COLUMN IF NOT EXISTS tenant_id TEXT NOT NULL DEFAULT 'default';
CREATE INDEX IF NOT EXISTS idx_erp_orders_tenant_created ON erp_orders (tenant_id, created_at DESC);

ALTER TABLE approval_requests ADD COLUMN IF NOT EXISTS tenant_id TEXT NOT NULL DEFAULT 'default';
CREATE INDEX IF NOT EXISTS idx_approval_requests_tenant_status ON approval_requests (tenant_id, status);

ALTER TABLE audit_ledger_blocks ADD COLUMN IF NOT EXISTS tenant_id TEXT NOT NULL DEFAULT 'default';
CREATE INDEX IF NOT EXISTS idx_audit_ledger_tenant_lote ON audit_ledger_blocks (tenant_id, lote_id);
