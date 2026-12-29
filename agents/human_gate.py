"""Gate de aprovação humana fail-closed com persistência atômica (memória, SQLite ou PostgreSQL/Supabase), segregação de funções e isolamento multi-tenant."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Callable, Dict, List, Optional
import uuid

VALID_STATUSES = frozenset({"PENDING", "APPROVED", "REJECTED"})


def _norm_tenant(tenant_id: Optional[str]) -> str:
    val = (tenant_id or "").strip()
    return val if val else "default"


def _is_postgres_dsn(dsn: Optional[str]) -> bool:
    if not dsn:
        return False
    lower = dsn.strip().lower()
    return lower.startswith("postgres://") or lower.startswith("postgresql://")


def _decode_json(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, (bytes, bytearray)):
        return json.loads(value.decode("utf-8"))
    if isinstance(value, str):
        return json.loads(value)
    return value


def _iso_or_none(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


@dataclass
class ApprovalRequest:
    approval_id: str
    agent: str
    skill: str
    mcp_server: str
    tool: str
    arguments: Dict[str, Any]
    reason: str
    status: str = "PENDING"  # PENDING | APPROVED | REJECTED
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    requested_by: Optional[str] = None
    decided_at: Optional[str] = None
    decided_by: Optional[str] = None
    note: Optional[str] = None
    tenant_id: str = "default"


class HumanGate:
    """Mantém fila auditável de ações sensíveis com política fail-closed e isolamento multi-tenant."""

    def __init__(
        self,
        db_path: Optional[Path | str] = None,
        *,
        database_url: Optional[str] = None,
        pg_connection_factory: Optional[Callable[[], Any]] = None,
    ) -> None:
        self.database_url: Optional[str] = (
            database_url.strip() if _is_postgres_dsn(database_url) else None
        )
        self._pg_connection_factory = pg_connection_factory
        self._use_postgres = bool(self.database_url or self._pg_connection_factory is not None)
        self.db_path: Optional[Path] = (
            None if self._use_postgres else (Path(db_path) if db_path is not None else None)
        )
        self._requests: Dict[str, ApprovalRequest] = {}
        if self._use_postgres:
            self._init_pg_db()
        elif self.db_path is not None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._init_db()

    def _connect(self) -> sqlite3.Connection:
        assert self.db_path is not None
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _connect_pg(self) -> Any:
        if self._pg_connection_factory is not None:
            return self._pg_connection_factory()
        assert self.database_url is not None
        import psycopg

        return psycopg.connect(self.database_url, connect_timeout=10)

    def _init_db(self) -> None:
        with closing(self._connect()) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS approval_requests (
                        approval_id TEXT PRIMARY KEY,
                        tenant_id TEXT NOT NULL DEFAULT 'default',
                        agent TEXT NOT NULL,
                        skill TEXT NOT NULL,
                        mcp_server TEXT NOT NULL,
                        tool TEXT NOT NULL,
                        arguments_json TEXT NOT NULL,
                        reason TEXT NOT NULL,
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        requested_by TEXT,
                        decided_at TEXT,
                        decided_by TEXT,
                        note TEXT
                    )
                    """
                )
                cols = {row[1] for row in conn.execute("PRAGMA table_info(approval_requests)").fetchall()}
                if "tenant_id" not in cols:
                    conn.execute(
                        "ALTER TABLE approval_requests ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'default'"
                    )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_approval_requests_tenant_status ON approval_requests (tenant_id, status)"
                )

    def _init_pg_db(self) -> None:
        with closing(self._connect_pg()) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS approval_requests (
                        approval_id TEXT PRIMARY KEY,
                        tenant_id TEXT NOT NULL DEFAULT 'default',
                        agent TEXT NOT NULL,
                        skill TEXT NOT NULL,
                        mcp_server TEXT NOT NULL,
                        tool TEXT NOT NULL,
                        arguments_json JSONB NOT NULL,
                        reason TEXT NOT NULL,
                        status TEXT NOT NULL,
                        created_at TIMESTAMPTZ NOT NULL,
                        requested_by TEXT,
                        decided_at TIMESTAMPTZ,
                        decided_by TEXT,
                        note TEXT
                    )
                    """
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_approval_requests_status ON approval_requests (status)"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_approval_requests_tenant_status ON approval_requests (tenant_id, status)"
                )

    def _insert_row(self, req: ApprovalRequest) -> None:
        args_json = json.dumps(req.arguments, ensure_ascii=False)
        if self._use_postgres:
            with closing(self._connect_pg()) as conn:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO approval_requests (
                            approval_id, tenant_id, agent, skill, mcp_server, tool, arguments_json,
                            reason, status, created_at, requested_by, decided_at, decided_by, note
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            req.approval_id,
                            req.tenant_id,
                            req.agent,
                            req.skill,
                            req.mcp_server,
                            req.tool,
                            args_json,
                            req.reason,
                            req.status,
                            req.created_at,
                            req.requested_by,
                            req.decided_at,
                            req.decided_by,
                            req.note,
                        ),
                    )
            return

        if self.db_path is None:
            self._requests[req.approval_id] = req
            return

        with closing(self._connect()) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO approval_requests (
                        approval_id, tenant_id, agent, skill, mcp_server, tool, arguments_json,
                        reason, status, created_at, requested_by, decided_at, decided_by, note
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        req.approval_id,
                        req.tenant_id,
                        req.agent,
                        req.skill,
                        req.mcp_server,
                        req.tool,
                        args_json,
                        req.reason,
                        req.status,
                        req.created_at,
                        req.requested_by,
                        req.decided_at,
                        req.decided_by,
                        req.note,
                    ),
                )

    @staticmethod
    def _row_to_req(row: Any) -> ApprovalRequest:
        if isinstance(row, (sqlite3.Row, dict)):
            keys = row.keys()
            tenant_val = row["tenant_id"] if "tenant_id" in keys else "default"
            return ApprovalRequest(
                approval_id=row["approval_id"],
                agent=row["agent"],
                skill=row["skill"],
                mcp_server=row["mcp_server"],
                tool=row["tool"],
                arguments=_decode_json(row["arguments_json"]),
                reason=row["reason"],
                status=row["status"],
                created_at=str(_iso_or_none(row["created_at"])),
                requested_by=row["requested_by"],
                decided_at=_iso_or_none(row["decided_at"]),
                decided_by=row["decided_by"],
                note=row["note"],
                tenant_id=_norm_tenant(tenant_val),
            )
        # Positional tuple order matches SELECT ... approval_id, tenant_id, agent, ...
        if len(row) >= 14:
            return ApprovalRequest(
                approval_id=row[0],
                tenant_id=_norm_tenant(row[1]),
                agent=row[2],
                skill=row[3],
                mcp_server=row[4],
                tool=row[5],
                arguments=_decode_json(row[6]),
                reason=row[7],
                status=row[8],
                created_at=str(_iso_or_none(row[9])),
                requested_by=row[10],
                decided_at=_iso_or_none(row[11]),
                decided_by=row[12],
                note=row[13],
            )
        return ApprovalRequest(
            approval_id=row[0],
            agent=row[1],
            skill=row[2],
            mcp_server=row[3],
            tool=row[4],
            arguments=_decode_json(row[5]),
            reason=row[6],
            status=row[7],
            created_at=str(_iso_or_none(row[8])),
            requested_by=row[9],
            decided_at=_iso_or_none(row[10]),
            decided_by=row[11],
            note=row[12],
        )

    @staticmethod
    def _check_segregation(req: ApprovalRequest, decider: str, enforce_segregation: bool) -> None:
        if not enforce_segregation:
            return
        if not req.requested_by:
            raise PermissionError("Segregação de funções: solicitante desconhecido (fail-closed)")
        if req.requested_by.strip().lower() == decider.lower():
            raise PermissionError(
                "Segregação de funções: o solicitante não pode aprovar a própria requisição"
            )

    @staticmethod
    def _check_tenant(req: ApprovalRequest, tenant_id: Optional[str]) -> None:
        if tenant_id is None:
            return
        if _norm_tenant(req.tenant_id) != _norm_tenant(tenant_id):
            raise PermissionError("Isolamento multi-tenant: aprovação pertence a outro tenant")

    def request_approval(
        self,
        *,
        agent: str,
        skill: str,
        mcp_server: str,
        tool: str,
        arguments: Dict[str, Any],
        reason: str,
        requested_by: Optional[str] = None,
        tenant_id: str = "default",
    ) -> ApprovalRequest:
        approval_id = f"apr-{uuid.uuid4().hex[:16]}"
        req = ApprovalRequest(
            approval_id=approval_id,
            agent=agent,
            skill=skill,
            mcp_server=mcp_server,
            tool=tool,
            arguments=arguments,
            reason=reason,
            requested_by=requested_by.strip() if isinstance(requested_by, str) and requested_by.strip() else None,
            tenant_id=_norm_tenant(tenant_id),
        )
        self._insert_row(req)
        return req

    def _transition(
        self,
        approval_id: str,
        target_status: str,
        decided_by: str,
        note: str = "",
        *,
        enforce_segregation: bool = False,
        tenant_id: Optional[str] = None,
    ) -> ApprovalRequest:
        if not decided_by or not decided_by.strip():
            raise ValueError("decided_by must be non-empty")
        decider = decided_by.strip()
        now_iso = datetime.now(timezone.utc).isoformat()
        clean_note = note or None

        if self._use_postgres:
            with closing(self._connect_pg()) as conn:
                with conn:
                    row = conn.execute(
                        """
                        SELECT approval_id, tenant_id, agent, skill, mcp_server, tool, arguments_json,
                               reason, status, created_at, requested_by, decided_at, decided_by, note
                        FROM approval_requests WHERE approval_id = %s FOR UPDATE
                        """,
                        (approval_id,),
                    ).fetchone()
                    if row is None:
                        raise KeyError(f"Aprovação não encontrada: {approval_id}")
                    req = self._row_to_req(row)
                    self._check_tenant(req, tenant_id)
                    if req.status != "PENDING":
                        raise ValueError(
                            f"Aprovação {approval_id} já decidida com status {req.status}"
                        )
                    self._check_segregation(req, decider, enforce_segregation)
                    cur = conn.execute(
                        """
                        UPDATE approval_requests
                        SET status = %s, decided_by = %s, note = %s, decided_at = %s
                        WHERE approval_id = %s AND status = 'PENDING'
                        """,
                        (target_status, decider, clean_note, now_iso, approval_id),
                    )
                    if getattr(cur, "rowcount", 1) != 1:
                        raise ValueError(f"Aprovação {approval_id} já decidida concorrentemente")
                    req.status = target_status
                    req.decided_by = decider
                    req.note = clean_note
                    req.decided_at = now_iso
                    return req

        if self.db_path is None:
            req = self._get_pending(approval_id, tenant_id=tenant_id)
            self._check_segregation(req, decider, enforce_segregation)
            req.status = target_status
            req.decided_by = decider
            req.note = clean_note
            req.decided_at = now_iso
            return req

        with closing(self._connect()) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT * FROM approval_requests WHERE approval_id = ?",
                    (approval_id,),
                ).fetchone()
                if row is None:
                    raise KeyError(f"Aprovação não encontrada: {approval_id}")
                req = self._row_to_req(row)
                self._check_tenant(req, tenant_id)
                if req.status != "PENDING":
                    raise ValueError(
                        f"Aprovação {approval_id} já decidida com status {req.status}"
                    )
                self._check_segregation(req, decider, enforce_segregation)
                cur = conn.execute(
                    """
                    UPDATE approval_requests
                    SET status = ?, decided_by = ?, note = ?, decided_at = ?
                    WHERE approval_id = ? AND status = 'PENDING'
                    """,
                    (target_status, decider, clean_note, now_iso, approval_id),
                )
                if cur.rowcount != 1:
                    raise ValueError(f"Aprovação {approval_id} já decidida concorrentemente")
                req.status = target_status
                req.decided_by = decider
                req.note = clean_note
                req.decided_at = now_iso
                return req

    def approve(
        self,
        approval_id: str,
        decided_by: str,
        note: str = "",
        *,
        enforce_segregation: bool = False,
        tenant_id: Optional[str] = None,
    ) -> ApprovalRequest:
        return self._transition(
            approval_id,
            "APPROVED",
            decided_by,
            note,
            enforce_segregation=enforce_segregation,
            tenant_id=tenant_id,
        )

    def reject(
        self,
        approval_id: str,
        decided_by: str,
        note: str = "",
        *,
        enforce_segregation: bool = False,
        tenant_id: Optional[str] = None,
    ) -> ApprovalRequest:
        return self._transition(
            approval_id,
            "REJECTED",
            decided_by,
            note,
            enforce_segregation=enforce_segregation,
            tenant_id=tenant_id,
        )

    def list_requests(
        self,
        status: Optional[str] = None,
        *,
        tenant_id: str = "default",
    ) -> List[ApprovalRequest]:
        if status is not None and status not in VALID_STATUSES:
            raise ValueError(f"Status inválido: {status}. Use {sorted(VALID_STATUSES)}")
        tid = _norm_tenant(tenant_id)
        if self._use_postgres:
            with closing(self._connect_pg()) as conn:
                if status:
                    rows = conn.execute(
                        """
                        SELECT approval_id, tenant_id, agent, skill, mcp_server, tool, arguments_json,
                               reason, status, created_at, requested_by, decided_at, decided_by, note
                        FROM approval_requests WHERE tenant_id = %s AND status = %s ORDER BY created_at ASC
                        """,
                        (tid, status),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT approval_id, tenant_id, agent, skill, mcp_server, tool, arguments_json,
                               reason, status, created_at, requested_by, decided_at, decided_by, note
                        FROM approval_requests WHERE tenant_id = %s ORDER BY created_at ASC
                        """,
                        (tid,),
                    ).fetchall()
            return [self._row_to_req(row) for row in rows]

        if self.db_path is None:
            items = [i for i in self._requests.values() if _norm_tenant(i.tenant_id) == tid]
            if status:
                return [item for item in items if item.status == status]
            return items
        with closing(self._connect()) as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM approval_requests WHERE tenant_id = ? AND status = ? ORDER BY created_at ASC",
                    (tid, status),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM approval_requests WHERE tenant_id = ? ORDER BY created_at ASC",
                    (tid,),
                ).fetchall()
        return [self._row_to_req(row) for row in rows]

    def get(self, approval_id: str, *, tenant_id: Optional[str] = None) -> Optional[ApprovalRequest]:
        req: Optional[ApprovalRequest] = None
        if self._use_postgres:
            with closing(self._connect_pg()) as conn:
                row = conn.execute(
                    """
                    SELECT approval_id, tenant_id, agent, skill, mcp_server, tool, arguments_json,
                           reason, status, created_at, requested_by, decided_at, decided_by, note
                    FROM approval_requests WHERE approval_id = %s
                    """,
                    (approval_id,),
                ).fetchone()
            req = self._row_to_req(row) if row is not None else None
        elif self.db_path is None:
            req = self._requests.get(approval_id)
        else:
            with closing(self._connect()) as conn:
                row = conn.execute(
                    "SELECT * FROM approval_requests WHERE approval_id = ?",
                    (approval_id,),
                ).fetchone()
            req = self._row_to_req(row) if row is not None else None
        if req is not None:
            self._check_tenant(req, tenant_id)
        return req

    def _get_pending(self, approval_id: str, *, tenant_id: Optional[str] = None) -> ApprovalRequest:
        req = self.get(approval_id, tenant_id=tenant_id)
        if req is None:
            raise KeyError(f"Aprovação não encontrada: {approval_id}")
        if req.status != "PENDING":
            raise ValueError(
                f"Aprovação {approval_id} já decidida com status {req.status}"
            )
        return req
