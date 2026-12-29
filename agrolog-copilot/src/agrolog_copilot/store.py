"""Repositório persistente SQLite (com StoreProtocol pronto para Postgres/Supabase)."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Protocol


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


class SQLiteCopilotStore:
    """Implementação SQLite para dossiês de exportação e eventos de aprendizado contínuo."""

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
