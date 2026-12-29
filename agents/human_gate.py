"""Gate de aprovação humana fail-closed inspirado em nexia-agent-tools."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid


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
    decided_at: Optional[str] = None
    decided_by: Optional[str] = None
    note: Optional[str] = None


class HumanGate:
    """Mantém fila auditável de ações sensíveis com política fail-closed."""

    def __init__(self) -> None:
        self._requests: Dict[str, ApprovalRequest] = {}

    def request_approval(
        self,
        *,
        agent: str,
        skill: str,
        mcp_server: str,
        tool: str,
        arguments: Dict[str, Any],
        reason: str,
    ) -> ApprovalRequest:
        approval_id = f"apr-{uuid.uuid4().hex[:10]}"
        req = ApprovalRequest(
            approval_id=approval_id,
            agent=agent,
            skill=skill,
            mcp_server=mcp_server,
            tool=tool,
            arguments=arguments,
            reason=reason,
        )
        self._requests[approval_id] = req
        return req

    def approve(self, approval_id: str, decided_by: str, note: str = "") -> ApprovalRequest:
        req = self._get_pending(approval_id)
        req.status = "APPROVED"
        req.decided_by = decided_by
        req.note = note or None
        req.decided_at = datetime.now(timezone.utc).isoformat()
        return req

    def reject(self, approval_id: str, decided_by: str, note: str = "") -> ApprovalRequest:
        req = self._get_pending(approval_id)
        req.status = "REJECTED"
        req.decided_by = decided_by
        req.note = note or None
        req.decided_at = datetime.now(timezone.utc).isoformat()
        return req

    def list_requests(self, status: Optional[str] = None) -> List[ApprovalRequest]:
        items = list(self._requests.values())
        if status:
            return [item for item in items if item.status == status]
        return items

    def get(self, approval_id: str) -> Optional[ApprovalRequest]:
        return self._requests.get(approval_id)

    def _get_pending(self, approval_id: str) -> ApprovalRequest:
        req = self._requests.get(approval_id)
        if req is None:
            raise KeyError(f"Aprovação não encontrada: {approval_id}")
        if req.status != "PENDING":
            raise ValueError(
                f"Aprovação {approval_id} já decidida com status {req.status}"
            )
        return req
