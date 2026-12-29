"""Append-only SHA-256 hash-chained audit ledger (JSONL local ou PostgreSQL/Supabase)."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import threading
from typing import Any, Callable, Protocol

GENESIS_HASH = "0" * 64
_PG_LEDGER_ADVISORY_LOCK_KEY = 7281946201


class LedgerProtocol(Protocol):
    def append(self, lote_id: str, event_type: str, payload: dict[str, Any]) -> dict[str, Any]: ...
    def list_blocks(self, limit: int = 100) -> list[dict[str, Any]]: ...
    def verify(self) -> dict[str, Any]: ...


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _compute_block_hash(block: dict[str, Any]) -> str:
    envelope = {
        "index": block["index"],
        "timestamp_utc": block["timestamp_utc"],
        "prev_hash": block["prev_hash"],
        "lote_id": block["lote_id"],
        "event_type": block["event_type"],
        "payload_summary": block["payload_summary"],
        "payload_hash": block["payload_hash"],
    }
    return _sha256_hex(_canonical_json(envelope))


def _build_summary(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        key: payload[key]
        for key in (
            "porto_id",
            "peso_liquido_kg",
            "paridade_liquida_brl_saca",
            "custo_total_frete_brl",
            "janela_status",
            "human_approval_required",
            "alert_count",
            "eudr_dds_hash",
        )
        if key in payload
    }


def _verify_blocks(blocks: list[dict[str, Any]]) -> dict[str, Any]:
    expected_prev = GENESIS_HASH
    for idx, block in enumerate(blocks, start=1):
        try:
            if block["index"] != idx:
                return {"valid": False, "total_blocks": len(blocks), "broken_at_index": idx}
            if block["prev_hash"] != expected_prev:
                return {"valid": False, "total_blocks": len(blocks), "broken_at_index": idx}
            if block["hash"] != _compute_block_hash(block):
                return {"valid": False, "total_blocks": len(blocks), "broken_at_index": idx}
        except (KeyError, TypeError):
            return {"valid": False, "total_blocks": len(blocks), "broken_at_index": idx}
        expected_prev = block["hash"]
    return {"valid": True, "total_blocks": len(blocks), "broken_at_index": None}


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


class AuditLedger:
    """Append-only JSONL ledger protected by a process lock and verifiable SHA-256 chaining."""

    backend_name = "jsonl"

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.touch()

    def _read_all(self) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = []
        if not self.path.exists():
            return blocks
        for raw_line in self.path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            blocks.append(json.loads(line))
        return blocks

    def append(self, lote_id: str, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not lote_id.strip():
            raise ValueError("lote_id must be non-empty")
        if not event_type.strip():
            raise ValueError("event_type must be non-empty")
        with self._lock:
            existing = self._read_all()
            prev_hash = existing[-1]["hash"] if existing else GENESIS_HASH
            index = len(existing) + 1
            payload_hash = _sha256_hex(_canonical_json(payload))
            block: dict[str, Any] = {
                "index": index,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "prev_hash": prev_hash,
                "lote_id": lote_id.strip(),
                "event_type": event_type.strip(),
                "payload_summary": _build_summary(payload),
                "payload_hash": payload_hash,
            }
            block["hash"] = _compute_block_hash(block)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(block, ensure_ascii=False) + "\n")
            return block

    def list_blocks(self, limit: int = 100) -> list[dict[str, Any]]:
        blocks = self._read_all()
        if limit <= 0:
            return []
        return blocks[-limit:]

    def verify(self) -> dict[str, Any]:
        return _verify_blocks(self._read_all())


class PostgresAuditLedger:
    """Append-only SHA-256 ledger on PostgreSQL/Supabase protected by pg_advisory_xact_lock."""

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
                    CREATE TABLE IF NOT EXISTS audit_ledger_blocks (
                        block_index BIGINT PRIMARY KEY,
                        timestamp_utc TIMESTAMPTZ NOT NULL,
                        prev_hash TEXT NOT NULL,
                        lote_id TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        payload_summary_json JSONB NOT NULL,
                        payload_hash TEXT NOT NULL,
                        block_hash TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_audit_ledger_lote_id ON audit_ledger_blocks (lote_id)"
                )

    @staticmethod
    def _row_to_block(row: Any) -> dict[str, Any]:
        if isinstance(row, dict):
            return {
                "index": int(row["block_index"]),
                "timestamp_utc": _iso_str(row["timestamp_utc"]),
                "prev_hash": row["prev_hash"],
                "lote_id": row["lote_id"],
                "event_type": row["event_type"],
                "payload_summary": _decode_json(row["payload_summary_json"]),
                "payload_hash": row["payload_hash"],
                "hash": row["block_hash"],
            }
        return {
            "index": int(row[0]),
            "timestamp_utc": _iso_str(row[1]),
            "prev_hash": row[2],
            "lote_id": row[3],
            "event_type": row[4],
            "payload_summary": _decode_json(row[5]),
            "payload_hash": row[6],
            "hash": row[7],
        }

    def append(self, lote_id: str, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not lote_id.strip():
            raise ValueError("lote_id must be non-empty")
        if not event_type.strip():
            raise ValueError("event_type must be non-empty")
        with closing(self._connect()) as conn:
            with conn:
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (_PG_LEDGER_ADVISORY_LOCK_KEY,))
                last = conn.execute(
                    "SELECT block_index, block_hash FROM audit_ledger_blocks ORDER BY block_index DESC LIMIT 1"
                ).fetchone()
                if last is None:
                    index = 1
                    prev_hash = GENESIS_HASH
                elif isinstance(last, dict):
                    index = int(last["block_index"]) + 1
                    prev_hash = str(last["block_hash"])
                else:
                    index = int(last[0]) + 1
                    prev_hash = str(last[1])

                summary = _build_summary(payload)
                payload_hash = _sha256_hex(_canonical_json(payload))
                block: dict[str, Any] = {
                    "index": index,
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    "prev_hash": prev_hash,
                    "lote_id": lote_id.strip(),
                    "event_type": event_type.strip(),
                    "payload_summary": summary,
                    "payload_hash": payload_hash,
                }
                block["hash"] = _compute_block_hash(block)
                conn.execute(
                    """
                    INSERT INTO audit_ledger_blocks (
                        block_index, timestamp_utc, prev_hash, lote_id, event_type,
                        payload_summary_json, payload_hash, block_hash
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        block["index"],
                        block["timestamp_utc"],
                        block["prev_hash"],
                        block["lote_id"],
                        block["event_type"],
                        json.dumps(summary, ensure_ascii=False),
                        block["payload_hash"],
                        block["hash"],
                    ),
                )
                return block

    def list_blocks(self, limit: int = 100) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT block_index, timestamp_utc, prev_hash, lote_id, event_type,
                       payload_summary_json, payload_hash, block_hash
                FROM audit_ledger_blocks
                ORDER BY block_index DESC
                LIMIT %s
                """,
                (min(limit, 10_000),),
            ).fetchall()
        blocks = [self._row_to_block(row) for row in rows]
        blocks.reverse()
        return blocks

    def verify(self) -> dict[str, Any]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT block_index, timestamp_utc, prev_hash, lote_id, event_type,
                       payload_summary_json, payload_hash, block_hash
                FROM audit_ledger_blocks
                ORDER BY block_index ASC
                """
            ).fetchall()
        return _verify_blocks([self._row_to_block(row) for row in rows])


def create_audit_ledger(
    path: str | Path,
    database_url: str | None = None,
) -> AuditLedger | PostgresAuditLedger:
    """Seleciona PostgresAuditLedger quando DATABASE_URL for PostgreSQL; caso contrário JSONL."""
    dsn = database_url if database_url is not None else os.getenv("DATABASE_URL")
    if _is_postgres_dsn(dsn):
        return PostgresAuditLedger(str(dsn).strip())
    return AuditLedger(path)
