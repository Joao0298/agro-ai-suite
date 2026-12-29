"""Repositório persistente multi-backend (SQLite local e PostgreSQL/Supabase)."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from typing import Any, Callable, Protocol


class StoreProtocol(Protocol):
    def save_dossier(self, dossier: dict[str, Any]) -> None: ...
    def get_latest_dossier(self, lote_id: str) -> dict[str, Any] | None: ...
    def list_dossiers(self, limit: int = 50) -> list[dict[str, Any]]: ...
    def record_learning_event(
        self,
        *,
        skill: str,
        outcome: str,
        actor: str = "system",
        alert_tags: list[str] | None = None,
        feedback_note: str = "",
        latency_ms: float = 0.0,
    ) -> dict[str, Any]: ...
    def list_learning_events(self, limit: int = 200) -> list[dict[str, Any]]: ...
    def ping(self) -> bool: ...


def _decode_json(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, (bytes, bytearray)):
        return json.loads(value.decode("utf-8"))
    if isinstance(value, str):
        return json.loads(value)
    return value


def _iso_str(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _is_postgres_dsn(dsn: str | None) -> bool:
    if not dsn:
        return False
    lower = dsn.strip().lower()
    return lower.startswith("postgres://") or lower.startswith("postgresql://")


class SQLiteCopilotStore:
    """Implementação SQLite para dossiês de exportação e eventos de aprendizado contínuo."""

    backend_name = "sqlite"

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS dossiers (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        lote_id TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        porto_id TEXT,
                        ledger_hash TEXT,
                        human_approval_required INTEGER NOT NULL,
                        payload_json TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS learning_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp_utc TEXT NOT NULL,
                        skill TEXT NOT NULL,
                        outcome TEXT NOT NULL,
                        actor TEXT NOT NULL,
                        alert_tags_json TEXT NOT NULL,
                        feedback_note TEXT NOT NULL,
                        latency_ms REAL NOT NULL
                    )
                    """
                )
                conn.execute("CREATE INDEX IF NOT EXISTS idx_dossiers_lote ON dossiers (lote_id)")

    def ping(self) -> bool:
        try:
            with closing(self._connect()) as conn:
                row = conn.execute("SELECT 1").fetchone()
            return row is not None and row[0] == 1
        except Exception:
            return False

    def save_dossier(self, dossier: dict[str, Any]) -> None:
        lote_id = str(dossier.get("lote_id", "UNKNOWN"))
        created_at = datetime.now(timezone.utc).isoformat()
        porto_id = (dossier.get("porto") or {}).get("id")
        ledger_hash = (dossier.get("ledger_block") or {}).get("hash")
        human_req = 1 if dossier.get("human_approval_required") else 0
        with closing(self._connect()) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO dossiers (lote_id, created_at, porto_id, ledger_hash, human_approval_required, payload_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (lote_id, created_at, porto_id, ledger_hash, human_req, json.dumps(dossier, ensure_ascii=False)),
                )

    def get_latest_dossier(self, lote_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT payload_json FROM dossiers WHERE lote_id = ? ORDER BY id DESC LIMIT 1",
                (lote_id,),
            ).fetchone()
        return json.loads(row["payload_json"]) if row is not None else None

    def list_dossiers(self, limit: int = 50) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT id, lote_id, created_at, porto_id, ledger_hash, human_approval_required
                FROM dossiers ORDER BY id DESC LIMIT ?
                """,
                (max(1, min(limit, 500)),),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "lote_id": r["lote_id"],
                "created_at": r["created_at"],
                "porto_id": r["porto_id"],
                "ledger_hash": r["ledger_hash"],
                "human_approval_required": bool(r["human_approval_required"]),
            }
            for r in rows
        ]

    def record_learning_event(
        self,
        *,
        skill: str,
        outcome: str,
        actor: str = "system",
        alert_tags: list[str] | None = None,
        feedback_note: str = "",
        latency_ms: float = 0.0,
    ) -> dict[str, Any]:
        ts = datetime.now(timezone.utc).isoformat()
        tags = list(alert_tags or [])
        with closing(self._connect()) as conn:
            with conn:
                cur = conn.execute(
                    """
                    INSERT INTO learning_events (timestamp_utc, skill, outcome, actor, alert_tags_json, feedback_note, latency_ms)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (ts, skill, outcome, actor, json.dumps(tags, ensure_ascii=False), feedback_note, float(latency_ms)),
                )
                event_id = cur.lastrowid
        return {
            "id": event_id,
            "timestamp_utc": ts,
            "skill": skill,
            "outcome": outcome,
            "actor": actor,
            "alert_tags": tags,
            "feedback_note": feedback_note,
            "latency_ms": float(latency_ms),
        }

    def list_learning_events(self, limit: int = 200) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM learning_events ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 1000)),),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "timestamp_utc": r["timestamp_utc"],
                "skill": r["skill"],
                "outcome": r["outcome"],
                "actor": r["actor"],
                "alert_tags": json.loads(r["alert_tags_json"]),
                "feedback_note": r["feedback_note"],
                "latency_ms": r["latency_ms"],
            }
            for r in rows
        ]


class PostgresCopilotStore:
    """Implementação PostgreSQL/Supabase para dossiês e aprendizado contínuo."""

    backend_name = "postgres"

    def __init__(
        self,
        dsn: str,
        *,
        connection_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.dsn = dsn
        self._connection_factory = connection_factory
        self._init_db()

    def _connect(self) -> Any:
        if self._connection_factory is not None:
            return self._connection_factory()
        import psycopg

        return psycopg.connect(self.dsn, connect_timeout=10)

    def _init_db(self) -> None:
        with closing(self._connect()) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS dossiers (
                        id BIGSERIAL PRIMARY KEY,
                        lote_id TEXT NOT NULL,
                        created_at TIMESTAMPTZ NOT NULL,
                        porto_id TEXT,
                        ledger_hash TEXT,
                        human_approval_required BOOLEAN NOT NULL,
                        payload_json JSONB NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS learning_events (
                        id BIGSERIAL PRIMARY KEY,
                        timestamp_utc TIMESTAMPTZ NOT NULL,
                        skill TEXT NOT NULL,
                        outcome TEXT NOT NULL,
                        actor TEXT NOT NULL,
                        alert_tags_json JSONB NOT NULL,
                        feedback_note TEXT NOT NULL,
                        latency_ms DOUBLE PRECISION NOT NULL
                    )
                    """
                )
                conn.execute("CREATE INDEX IF NOT EXISTS idx_dossiers_lote_id ON dossiers (lote_id)")

    def ping(self) -> bool:
        try:
            with closing(self._connect()) as conn:
                row = conn.execute("SELECT 1").fetchone()
            if row is None:
                return False
            if isinstance(row, dict):
                return next(iter(row.values()), None) == 1
            return row[0] == 1
        except Exception:
            return False

    def save_dossier(self, dossier: dict[str, Any]) -> None:
        lote_id = str(dossier.get("lote_id", "UNKNOWN"))
        created_at = datetime.now(timezone.utc).isoformat()
        porto_id = (dossier.get("porto") or {}).get("id")
        ledger_hash = (dossier.get("ledger_block") or {}).get("hash")
        human_req = bool(dossier.get("human_approval_required"))
        payload = json.dumps(dossier, ensure_ascii=False)
        with closing(self._connect()) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO dossiers (lote_id, created_at, porto_id, ledger_hash, human_approval_required, payload_json)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (lote_id, created_at, porto_id, ledger_hash, human_req, payload),
                )

    def get_latest_dossier(self, lote_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT payload_json FROM dossiers WHERE lote_id = %s ORDER BY id DESC LIMIT 1",
                (lote_id,),
            ).fetchone()
        if row is None:
            return None
        raw = row["payload_json"] if isinstance(row, dict) else row[0]
        return _decode_json(raw)

    def list_dossiers(self, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(limit, 500))
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT id, lote_id, created_at, porto_id, ledger_hash, human_approval_required
                FROM dossiers ORDER BY id DESC LIMIT %s
                """,
                (safe_limit,),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for r in rows:
            if isinstance(r, dict):
                items.append({
                    "id": r["id"],
                    "lote_id": r["lote_id"],
                    "created_at": _iso_str(r["created_at"]),
                    "porto_id": r["porto_id"],
                    "ledger_hash": r["ledger_hash"],
                    "human_approval_required": bool(r["human_approval_required"]),
                })
            else:
                items.append({
                    "id": r[0],
                    "lote_id": r[1],
                    "created_at": _iso_str(r[2]),
                    "porto_id": r[3],
                    "ledger_hash": r[4],
                    "human_approval_required": bool(r[5]),
                })
        return items

    def record_learning_event(
        self,
        *,
        skill: str,
        outcome: str,
        actor: str = "system",
        alert_tags: list[str] | None = None,
        feedback_note: str = "",
        latency_ms: float = 0.0,
    ) -> dict[str, Any]:
        ts = datetime.now(timezone.utc).isoformat()
        tags = list(alert_tags or [])
        with closing(self._connect()) as conn:
            with conn:
                row = conn.execute(
                    """
                    INSERT INTO learning_events (timestamp_utc, skill, outcome, actor, alert_tags_json, feedback_note, latency_ms)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (ts, skill, outcome, actor, json.dumps(tags, ensure_ascii=False), feedback_note, float(latency_ms)),
                ).fetchone()
                event_id = row["id"] if isinstance(row, dict) else row[0]
        return {
            "id": event_id,
            "timestamp_utc": ts,
            "skill": skill,
            "outcome": outcome,
            "actor": actor,
            "alert_tags": tags,
            "feedback_note": feedback_note,
            "latency_ms": float(latency_ms),
        }

    def list_learning_events(self, limit: int = 200) -> list[dict[str, Any]]:
        safe_limit = max(1, min(limit, 1000))
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT id, timestamp_utc, skill, outcome, actor, alert_tags_json, feedback_note, latency_ms
                FROM learning_events ORDER BY id DESC LIMIT %s
                """,
                (safe_limit,),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for r in rows:
            if isinstance(r, dict):
                items.append({
                    "id": r["id"],
                    "timestamp_utc": _iso_str(r["timestamp_utc"]),
                    "skill": r["skill"],
                    "outcome": r["outcome"],
                    "actor": r["actor"],
                    "alert_tags": _decode_json(r["alert_tags_json"]),
                    "feedback_note": r["feedback_note"],
                    "latency_ms": float(r["latency_ms"]),
                })
            else:
                items.append({
                    "id": r[0],
                    "timestamp_utc": _iso_str(r[1]),
                    "skill": r[2],
                    "outcome": r[3],
                    "actor": r[4],
                    "alert_tags": _decode_json(r[5]),
                    "feedback_note": r[6],
                    "latency_ms": float(r[7]),
                })
        return items


def create_copilot_store(
    db_path: str | Path,
    database_url: str | None = None,
) -> StoreProtocol:
    """Seleciona PostgresCopilotStore quando DATABASE_URL for PostgreSQL; caso contrário SQLite."""
    dsn = database_url if database_url is not None else os.getenv("DATABASE_URL")
    if _is_postgres_dsn(dsn):
        return PostgresCopilotStore(str(dsn).strip())
    return SQLiteCopilotStore(db_path)
