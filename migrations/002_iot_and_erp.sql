-- AgroLog OS v2.3 — Telemetria IoT real de silos e ingestão idempotente de pedidos ERP (PostgreSQL 16+ / Supabase)

CREATE TABLE IF NOT EXISTS silo_telemetry_readings (
    id BIGSERIAL PRIMARY KEY,
    silo_id TEXT NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    volume_t DOUBLE PRECISION NOT NULL,
    umidade_pct DOUBLE PRECISION NOT NULL,
    temperatura_c DOUBLE PRECISION,
    local TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL,
    alert_status TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_silo_telemetry_silo_time
    ON silo_telemetry_readings (silo_id, recorded_at DESC);

CREATE TABLE IF NOT EXISTS erp_orders (
    external_order_id TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL,
    source_system TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    product_name TEXT NOT NULL,
    quantity_ton DOUBLE PRECISION NOT NULL,
    destino TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    payload_json JSONB NOT NULL
);
