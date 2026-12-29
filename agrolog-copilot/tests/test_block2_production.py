"""Testes do Bloco 2 (v2.2): PostgreSQL adapters, JWT/Supabase fail-closed, /ready, X-Request-ID e /metrics."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import shutil
import sqlite3
import sys
from typing import Any

from fastapi.testclient import TestClient
import jwt
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.human_gate import HumanGate
from agrolog_copilot.auth import issue_jwt
from agrolog_copilot.ledger import PostgresAuditLedger
from agrolog_copilot.store import PostgresCopilotStore
from gateway.main import create_gateway_app
from gateway.observability import log_structured_event, sanitize_log_fields

SAMPLES_DIR = ROOT / "agrolog-copilot" / "samples"


def _copy_samples(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for item in SAMPLES_DIR.iterdir():
        if item.is_file():
            shutil.copy2(item, dest / item.name)


class _MockPgCursor:
    def __init__(self, row: Any = None, rows: list[Any] | None = None, rowcount: int = 1) -> None:
        self._row = row
        self._rows = rows if rows is not None else ([] if row is None else [row])
        self.rowcount = rowcount

    def fetchone(self) -> Any:
        return self._row

    def fetchall(self) -> list[Any]:
        return list(self._rows)


class _MockPgConnection:
    """Adaptador leve Postgres -> SQLite para validar queries SQL, JSON, SoD e hash-chain sem servidor externo."""

    def __init__(self, raw_conn: sqlite3.Connection) -> None:
        self._raw = raw_conn

    def __enter__(self) -> _MockPgConnection:
        self._raw.__enter__()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> Any:
        return self._raw.__exit__(exc_type, exc, tb)

    def close(self) -> None:
        # Mantém conexão compartilhada em memória aberta durante o teste
        return None

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> _MockPgCursor:
        normalized = sql.strip()
        if "pg_advisory_xact_lock" in normalized:
            return _MockPgCursor(row=(None,))
        adapted = normalized
        adapted = adapted.replace("BIGSERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
        adapted = adapted.replace("TIMESTAMPTZ", "TEXT")
        adapted = adapted.replace("JSONB", "TEXT")
        adapted = adapted.replace("BOOLEAN", "INTEGER")
        adapted = adapted.replace("DOUBLE PRECISION", "REAL")
        adapted = re.sub(r"\s+FOR UPDATE\b", "", adapted, flags=re.IGNORECASE)
        adapted = adapted.replace("%s", "?")

        if "RETURNING id" in adapted:
            insert_sql = adapted.replace("RETURNING id", "")
            cur = self._raw.execute(insert_sql, tuple(params))
            return _MockPgCursor(row={"id": cur.lastrowid}, rowcount=cur.rowcount)

        cur = self._raw.execute(adapted, tuple(params))
        rows = [dict(r) for r in cur.fetchall()]
        first = rows[0] if rows else None
        return _MockPgCursor(row=first, rows=rows, rowcount=cur.rowcount)


def _make_mock_pg_factory() -> tuple[sqlite3.Connection, Any]:
    raw = sqlite3.connect(":memory:", check_same_thread=False)
    raw.row_factory = sqlite3.Row
    return raw, lambda: _MockPgConnection(raw)


def test_postgres_store_humangate_and_ledger_with_mock_pg() -> None:
    raw, factory = _make_mock_pg_factory()
    try:
        # Store
        store = PostgresCopilotStore("postgresql://mock/agrolog", connection_factory=factory)
        assert store.ping() is True
        store.save_dossier(
            {
                "lote_id": "PG-001",
                "porto": {"id": "paranagua"},
                "ledger_block": {"hash": "abc123"},
                "human_approval_required": True,
            }
        )
        latest = store.get_latest_dossier("PG-001")
        assert latest is not None and latest["lote_id"] == "PG-001"
        assert store.list_dossiers()[0]["porto_id"] == "paranagua"

        ev = store.record_learning_event(
            skill="agro-auditoria-eudr",
            outcome="COMPLETED",
            actor="operador.pg",
            alert_tags=["eudr_pendente"],
            feedback_note="Polígono ok",
            latency_ms=12.5,
        )
        assert ev["id"] == 1
        assert store.list_learning_events()[0]["alert_tags"] == ["eudr_pendente"]

        # HumanGate with SoD
        gate = HumanGate(pg_connection_factory=factory)
        req = gate.request_approval(
            agent="agente_agrochain_campo",
            skill="agro-rastreabilidade-lote",
            mcp_server="agrochain-mcp",
            tool="commit_agro_rastreabilidade_lote",
            arguments={"cultura": "Soja"},
            reason="Teste PG",
            requested_by="op.alice",
        )
        with pytest.raises(PermissionError, match="Segregação"):
            gate.approve(req.approval_id, decided_by="op.alice", enforce_segregation=True)
        approved = gate.approve(req.approval_id, decided_by="gestor.bob", enforce_segregation=True)
        assert approved.status == "APPROVED"
        assert gate.list_requests(status="APPROVED")[0].decided_by == "gestor.bob"
        with pytest.raises(ValueError, match="já decidida"):
            gate.approve(req.approval_id, decided_by="gestor.carol", enforce_segregation=True)

        # Ledger SHA-256 chain + tamper detection
        ledger = PostgresAuditLedger("postgresql://mock/agrolog", connection_factory=factory)
        b1 = ledger.append("PG-001", "dossier_generated", {"porto_id": "paranagua", "alert_count": 0})
        b2 = ledger.append("PG-001", "human_approval_executed", {"porto_id": "paranagua", "alert_count": 0})
        assert b2["prev_hash"] == b1["hash"]
        assert ledger.verify() == {"valid": True, "total_blocks": 2, "broken_at_index": None}
        assert len(ledger.list_blocks(limit=1)) == 1 and ledger.list_blocks(limit=1)[0]["index"] == 2

        raw.execute("UPDATE audit_ledger_blocks SET lote_id = 'TAMPERED' WHERE block_index = 2")
        assert ledger.verify()["valid"] is False
        assert ledger.verify()["broken_at_index"] == 2
    finally:
        raw.close()


def test_jwt_auth_supabase_compat_and_production_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "super-secret-jwt-key-for-tests-32-bytes!"
    sandbox_dir = tmp_path / "sb"
    _copy_samples(sandbox_dir)

    # AGROLOG_ENV=production enforces fail-closed auth automatically
    monkeypatch.setenv("AGROLOG_ENV", "production")
    monkeypatch.delenv("AGROLOG_ENFORCE_AUTH", raising=False)

    app = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
        jwt_secret=secret,
        jwt_issuer="https://auth.agrolog.local",
        jwt_audience="agrolog-api",
    )
    client = TestClient(app)

    assert client.get("/skills").status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401

    # Valid HS256 JWT (operator)
    op_token = issue_jwt(
        "maria.op",
        "operator",
        secret,
        issuer="https://auth.agrolog.local",
        audience="agrolog-api",
    )
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {op_token}"})
    assert me.status_code == 200
    assert me.json() == {
        "actor_id": "maria.op",
        "role": "operator",
        "authenticated": True,
        "auth_method": "jwt",
        "tenant_id": "default",
    }

    # Supabase-style JWT with role=authenticated and elevated app_metadata.role=approver
    now = datetime.now(timezone.utc)
    supa_token = jwt.encode(
        {
            "sub": "uuid-joao-123",
            "role": "authenticated",
            "app_metadata": {"role": "approver"},
            "iss": "https://auth.agrolog.local",
            "aud": "agrolog-api",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=30)).timestamp()),
        },
        secret,
        algorithm="HS256",
    )
    me_supa = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {supa_token}"})
    assert me_supa.status_code == 200
    assert me_supa.json()["role"] == "approver"

    # Expired JWT -> 401
    expired = jwt.encode(
        {
            "sub": "old.user",
            "role": "viewer",
            "iss": "https://auth.agrolog.local",
            "aud": "agrolog-api",
            "exp": int((now - timedelta(minutes=5)).timestamp()),
        },
        secret,
        algorithm="HS256",
    )
    assert client.get("/skills", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    # Wrong signature -> 401
    bad_sig = issue_jwt(
        "evil",
        "admin",
        "different-secret-key-32-bytes-long!!",
        issuer="https://auth.agrolog.local",
        audience="agrolog-api",
    )
    assert client.get("/skills", headers={"Authorization": f"Bearer {bad_sig}"}).status_code == 401

    # Wrong issuer -> 401
    bad_iss = issue_jwt(
        "user",
        "admin",
        secret,
        issuer="https://evil.example",
        audience="agrolog-api",
    )
    assert client.get("/skills", headers={"Authorization": f"Bearer {bad_iss}"}).status_code == 401


def test_observability_request_id_ready_and_prometheus_metrics(tmp_path: Path) -> None:
    sandbox_dir = tmp_path / "sb"
    _copy_samples(sandbox_dir)
    app = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
        metrics_token="prom-scrape-secret",
    )
    client = TestClient(app)

    # X-Request-ID generation and propagation
    h1 = client.get("/health")
    assert h1.status_code == 200
    assert h1.headers.get("X-Request-ID")
    assert h1.json()["version"] == "3.0.0"
    assert h1.json()["storage_backend"] == "sqlite"

    h2 = client.get("/health", headers={"X-Request-ID": "trace-abc-123"})
    assert h2.headers.get("X-Request-ID") == "trace-abc-123"

    # Readiness probe
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["database_ok"] is True

    # Metrics protected by dedicated token
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers={"X-Metrics-Token": "wrong"}).status_code == 401
    m = client.get("/metrics", headers={"X-Metrics-Token": "prom-scrape-secret"})
    assert m.status_code == 200
    assert "agrolog_http_requests_total" in m.text
    assert "agrolog_http_request_duration_seconds_count" in m.text

    # Structured log sanitization
    cleaned = sanitize_log_fields(
        {"method": "GET", "api_key": "raw-secret", "nested": {"database_url": "postgres://u:p@h/db"}}
    )
    assert cleaned["method"] == "GET"
    assert cleaned["api_key"] == "[REDACTED]"
    assert cleaned["nested"]["database_url"] == "[REDACTED]"
    emitted = log_structured_event("test_event", authorization="Bearer abc", path="/health")
    assert emitted["authorization"] == "[REDACTED]"
