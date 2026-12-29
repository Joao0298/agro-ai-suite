"""Append-only SHA-256 hash-chained audit ledger persisted in JSONL."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import threading
from typing import Any

GENESIS_HASH = "0" * 64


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


class AuditLedger:
    """Append-only JSONL ledger protected by a process lock and verifiable SHA-256 chaining."""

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
            summary = {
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
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(block, ensure_ascii=False) + "\n")
            return block

    def list_blocks(self, limit: int = 100) -> list[dict[str, Any]]:
        blocks = self._read_all()
        if limit <= 0:
            return []
        return blocks[-limit:]

    def verify(self) -> dict[str, Any]:
        blocks = self._read_all()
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
