"""Testes de hardening AgroLog OS v3.1: Ledger multi-tenant, Sandbox /orchestrate, Rate Limit, WhatsApp routing, MCP allowlist e migration runner."""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
import shutil
import sqlite3
import sys

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agrolog_copilot.ledger import AuditLedger, PostgresAuditLedger
from gateway.ai_service import AgroLogAIService
from gateway.channels import parse_whatsapp_tenant_map
from gateway.main import create_gateway_app
from gateway.rate_limit import SlidingWindowRateLimiter
from scripts.apply_migrations import apply_migrations

SAMPLES_DIR = ROOT / "agrolog-copilot" / "samples"


def _copy_samples(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for item in SAMPLES_DIR.iterdir():
        if item.is_file():
            shutil.copy2(item, dest / item.name)


def _make_mock_pg_factory():
    import re

    raw = sqlite3.connect(":memory:", check_same_thread=False)
    raw.row_factory = sqlite3.Row

    class _Cur:
        def __init__(self, row=None, rows=None, rowcount=1):
            self._row = row
            self._rows = rows if rows is not None else ([] if row is None else [row])
            self.rowcount = rowcount

        def fetchone(self):
            return self._row

        def fetchall(self):
            return list(self._rows)

    class _Conn:
        def __enter__(self):
            raw.__enter__()
            return self

        def __exit__(self, *args):
            return raw.__exit__(*args)

        def close(self):
            return None

        def execute(self, sql, params=()):
            norm = sql.strip()
            if "pg_advisory_xact_lock" in norm:
                return _Cur(row=(None,))
            adapted = (
                norm.replace("BIGSERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
                .replace("TIMESTAMPTZ", "TEXT")
                .replace("JSONB", "TEXT")
                .replace("BOOLEAN", "INTEGER")
                .replace("DOUBLE PRECISION", "REAL")
                .replace("%s", "?")
            )
            adapted = re.sub(r"\s+FOR UPDATE\b", "", adapted, flags=re.IGNORECASE)
            cur = raw.execute(adapted, tuple(params))
            rows = [dict(r) for r in cur.fetchall()]
            return _Cur(row=rows[0] if rows else None, rows=rows, rowcount=cur.rowcount)

    return raw, _Conn


def test_v31_multitenant_ledger_jsonl_postgres_and_gateway(tmp_path: Path) -> None:
    # 1) JSONL AuditLedger multi-tenant + chain verification
    ledger = AuditLedger(tmp_path / "ledger.jsonl")
    ledger.append("L-A1", "dossier_generated", {"porto_id": "paranagua"}, tenant_id="tenant-a")
    ledger.append("L-B1", "dossier_generated", {"porto_id": "santos"}, tenant_id="tenant-b")
    ledger.append("L-A2", "dossier_generated", {"porto_id": "itaqui"}, tenant_id="tenant-a")

    assert [b["lote_id"] for b in ledger.list_blocks(tenant_id="tenant-a")] == ["L-A1", "L-A2"]
    assert [b["lote_id"] for b in ledger.list_blocks(tenant_id="tenant-b")] == ["L-B1"]
    assert len(ledger.list_blocks()) == 3
    assert ledger.verify() == {"valid": True, "total_blocks": 3, "broken_at_index": None}

    # 2) PostgresAuditLedger multi-tenant via mock PG
    raw, factory = _make_mock_pg_factory()
    try:
        pg_ledger = PostgresAuditLedger("postgresql://mock/agrolog", connection_factory=factory)
        pg_ledger.append("PG-A1", "dossier_generated", {"porto_id": "paranagua"}, tenant_id="tenant-a")
        pg_ledger.append("PG-B1", "dossier_generated", {"porto_id": "santos"}, tenant_id="tenant-b")
        assert [b["lote_id"] for b in pg_ledger.list_blocks(tenant_id="tenant-a")] == ["PG-A1"]
        assert [b["lote_id"] for b in pg_ledger.list_blocks(tenant_id="tenant-b")] == ["PG-B1"]
        assert pg_ledger.verify() == {"valid": True, "total_blocks": 2, "broken_at_index": None}
    finally:
        raw.close()

    # 3) Gateway /api/v1/ledger and /api/v1/status isolate blocks per tenant
    sb = tmp_path / "sb"
    _copy_samples(sb)
    app = create_gateway_app(
        downloads_dir=sb,
        ledger_path=tmp_path / "gw_ledger.jsonl",
        db_path=tmp_path / "gw.db",
        enforce_auth=True,
        api_keys={
            "key-a": ("op.a", "operator", "tenant-a"),
            "key-b": ("op.b", "operator", "tenant-b"),
        },
    )
    client = TestClient(app)

    r_a = client.post(
        "/api/v1/dossier/run",
        headers={"X-API-Key": "key-a"},
        json={"lote_id": "LOTE-A", "fob_usd_tonelada": 430, "cambio_brl_usd": 5.6},
    )
    r_b = client.post(
        "/api/v1/dossier/run",
        headers={"X-API-Key": "key-b"},
        json={"lote_id": "LOTE-B", "fob_usd_tonelada": 440, "cambio_brl_usd": 5.7},
    )
    assert r_a.status_code == 200 and r_b.status_code == 200

    led_a = client.get("/api/v1/ledger", headers={"X-API-Key": "key-a"}).json()
    led_b = client.get("/api/v1/ledger", headers={"X-API-Key": "key-b"}).json()
    assert [b["lote_id"] for b in led_a["blocks"]] == ["LOTE-A"]
    assert [b["lote_id"] for b in led_b["blocks"]] == ["LOTE-B"]
    assert client.get("/api/v1/status", headers={"X-API-Key": "key-a"}).json()["ledger_blocks"] == 1
    assert client.get("/api/v1/status", headers={"X-API-Key": "key-b"}).json()["ledger_blocks"] == 1
    assert client.get("/api/v1/ledger/verify", headers={"X-API-Key": "key-a"}).json()["valid"] is True


def test_v31_sandbox_isolation_in_orchestrate_and_default(tmp_path: Path) -> None:
    sb = tmp_path / "sb"
    _copy_samples(sb)
    app = create_gateway_app(
        downloads_dir=sb,
        ledger_path=tmp_path / "l.jsonl",
        db_path=tmp_path / "s.db",
        enforce_auth=True,
        api_keys={
            "key-def": ("op.def", "operator", "default"),
            "key-a": ("op.a", "operator", "tenant-a"),
            "key-b": ("op.b", "operator", "tenant-b"),
        },
    )
    client = TestClient(app)

    # Tenant A uploads a private file
    up = client.post(
        "/api/v1/sandbox/upload",
        headers={"X-API-Key": "key-a"},
        json={"filename": "segredo_a.csv", "content_text": "peso_bruto_kg,umidade_pct\n38000,13.0\n"},
    )
    assert up.status_code == 200

    # Tenant default must NOT see tenant-a directory or files
    def_files = [f["relative_path"] for f in client.get("/api/v1/sandbox/files", headers={"X-API-Key": "key-def"}).json()["files"]]
    assert all("segredo_a" not in p and "tenant-a" not in p for p in def_files)

    # Tenant A can ingest its own file via /orchestrate
    ok_orch = client.post(
        "/orchestrate",
        headers={"X-API-Key": "key-a"},
        json={"skill_name": "agro-ingest-romaneio", "arguments": {"file_path": "segredo_a.csv"}},
    )
    assert ok_orch.status_code == 200

    # Tenant B must be blocked (404) trying to read Tenant A's file via /orchestrate
    bad_orch = client.post(
        "/orchestrate",
        headers={"X-API-Key": "key-b"},
        json={"skill_name": "agro-ingest-romaneio", "arguments": {"file_path": "segredo_a.csv"}},
    )
    assert bad_orch.status_code == 404


def test_v31_rate_limiter_and_gateway_429(tmp_path: Path) -> None:
    now = [100.0]
    limiter = SlidingWindowRateLimiter(2, 60.0, clock=lambda: now[0])
    assert limiter.check("u1") == (True, 1, 0)
    assert limiter.check("u1") == (True, 0, 0)
    allowed, rem, retry = limiter.check("u1")
    assert allowed is False and rem == 0 and retry >= 1
    now[0] += 61.0
    assert limiter.check("u1")[0] is True

    sb = tmp_path / "sb"
    _copy_samples(sb)
    app = create_gateway_app(
        downloads_dir=sb,
        ledger_path=tmp_path / "l.jsonl",
        db_path=tmp_path / "s.db",
        rate_limit_rpm=2,
    )
    client = TestClient(app)

    r1 = client.get("/skills")
    r2 = client.get("/skills")
    r3 = client.get("/skills")
    assert r1.status_code == 200 and r1.headers.get("X-RateLimit-Remaining") == "1"
    assert r2.status_code == 200 and r2.headers.get("X-RateLimit-Remaining") == "0"
    assert r3.status_code == 429 and int(r3.headers.get("Retry-After", "0")) >= 1
    # Health probe remains exempt
    assert client.get("/health").status_code == 200


def test_v31_whatsapp_tenant_map_routing(tmp_path: Path) -> None:
    parsed_map = parse_whatsapp_tenant_map('{"111222333": "Coop-Alfa", "444555666": "../bad"}')
    assert parsed_map == {"111222333": "coop-alfa", "444555666": "default"}

    sb = tmp_path / "sb"
    _copy_samples(sb)
    wa_secret = "wa-secret-v31"
    app = create_gateway_app(
        downloads_dir=sb,
        ledger_path=tmp_path / "l.jsonl",
        db_path=tmp_path / "s.db",
        whatsapp_app_secret=wa_secret,
        whatsapp_tenant_map={"111222333": "coop-alfa"},
        ai_service=AgroLogAIService(runner=lambda p, s: {"summary": "ok"}),
    )
    client = TestClient(app)

    meta_payload = json.dumps(
        {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "metadata": {"phone_number_id": "111222333"},
                                "messages": [
                                    {
                                        "from": "5545999001122",
                                        "type": "text",
                                        "text": {"body": "status do lote"},
                                    }
                                ],
                            }
                        }
                    ]
                }
            ]
        }
    ).encode("utf-8")
    sig = hmac.new(wa_secret.encode("utf-8"), meta_payload, hashlib.sha256).hexdigest()

    # Even if header attempts another tenant, phone_number_id mapping takes precedence
    resp = client.post(
        "/api/v1/channels/whatsapp/webhook",
        content=meta_payload,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": f"sha256={sig}",
            "X-Tenant-Id": "spoofed-tenant",
        },
    )
    assert resp.status_code == 200
    assert "coop-alfa" in resp.json()["reply_text"]


def test_v31_mcp_invoke_v3_tools_and_migration_dry_run(tmp_path: Path) -> None:
    sb = tmp_path / "sb"
    _copy_samples(sb)
    app = create_gateway_app(
        downloads_dir=sb,
        ledger_path=tmp_path / "l.jsonl",
        db_path=tmp_path / "s.db",
    )
    client = TestClient(app)

    r_antt = client.post(
        "/api/v1/mcp/invoke",
        json={"server": "agrolog-mcp", "tool": "calcular_piso_minimo_antt", "arguments": {"distancia_km": 620, "eixos": 9}},
    )
    assert r_antt.status_code == 200
    assert r_antt.json()["result"]["piso_minimo_brl"] > 0

    r_arb = client.post(
        "/api/v1/mcp/invoke",
        json={
            "server": "agrolog-mcp",
            "tool": "simular_arbitragem_multi_porto",
            "arguments": {
                "origem": "toledo_pr",
                "peso_bruto_kg": 38000,
                "umidade_percentual": 14.5,
                "fob_usd_tonelada": 435,
                "cambio_brl_usd": 5.65,
            },
        },
    )
    assert r_arb.status_code == 200
    assert len(r_arb.json()["result"]["ranking"]) == 5

    r_vrp = client.post(
        "/api/v1/mcp/invoke",
        json={
            "server": "agrolog-mcp",
            "tool": "otimizar_rotas_vrp",
            "arguments": {
                "depot": {"id": "TOLEDO", "lat": -24.7136, "lon": -53.7431},
                "stops": [
                    {"id": "P1", "lat": -24.96, "lon": -53.46, "demand_ton": 18},
                    {"id": "P2", "lat": -24.56, "lon": -54.06, "demand_ton": 16},
                ],
            },
        },
    )
    assert r_vrp.status_code == 200
    assert r_vrp.json()["result"]["deterministic"] is True

    # Migration runner dry-run lists 001, 002, 003 in lexical order
    found = apply_migrations(ROOT / "migrations", dry_run=True)
    assert found == [
        "001_initial_postgres.sql",
        "002_iot_and_erp.sql",
        "003_multitenant_and_roi.sql",
    ]
