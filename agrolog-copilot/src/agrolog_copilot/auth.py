"""Autenticação opcional por API Key e RBAC com segregação de funções."""

from __future__ import annotations

from dataclasses import dataclass
import hmac
import json
import os
from typing import Iterable

from fastapi import HTTPException, Request

ROLE_HIERARCHY = {
    "viewer": 1,
    "operator": 2,
    "approver": 3,
    "admin": 4,
}


@dataclass(frozen=True)
class ActorContext:
    actor_id: str
    role: str
    authenticated: bool


def parse_api_keys_env(raw: str | None) -> dict[str, tuple[str, str]]:
    """Parse AGROLOG_API_KEYS JSON: '{"secret-key": ["actor_id", "role"]}'."""
    if not raw or not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"AGROLOG_API_KEYS contains invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("AGROLOG_API_KEYS must be a JSON object")
    result: dict[str, tuple[str, str]] = {}
    for key, val in data.items():
        if not isinstance(key, str) or not key.strip():
            continue
        if isinstance(val, (list, tuple)) and len(val) == 2:
            actor_id, role = str(val[0]).strip(), str(val[1]).strip().lower()
            if actor_id and role in ROLE_HIERARCHY:
                result[key.strip()] = (actor_id, role)
    return result


class RBACManager:
    """Resolve identidade do ator e aplica RBAC quando enforce=True."""

    def __init__(
        self,
        api_keys: dict[str, tuple[str, str]] | None = None,
        *,
        enforce: bool | None = None,
    ) -> None:
        if enforce is None:
            enforce = os.getenv("AGROLOG_ENFORCE_AUTH", "false").lower() in {"1", "true", "yes"}
        self.enforce = bool(enforce)
        self.api_keys = api_keys if api_keys is not None else parse_api_keys_env(os.getenv("AGROLOG_API_KEYS"))

    def resolve_actor(self, request: Request) -> ActorContext:
        header_actor = (request.headers.get("X-Actor-Id") or "").strip()
        if not self.enforce:
            return ActorContext(
                actor_id=header_actor or "local-operator",
                role="admin",
                authenticated=False,
            )

        token = (request.headers.get("X-API-Key") or "").strip()
        if not token:
            auth_header = (request.headers.get("Authorization") or "").strip()
            if auth_header.lower().startswith("bearer "):
                token = auth_header[7:].strip()

        matched: tuple[str, str] | None = None
        if token:
            for stored_key, identity in self.api_keys.items():
                if hmac.compare_digest(token, stored_key):
                    matched = identity
        if matched is None:
            raise HTTPException(status_code=401, detail="API key ausente ou inválida")

        actor_id, role = matched
        return ActorContext(actor_id=actor_id, role=role, authenticated=True)

    def authorize(self, request: Request, allowed_roles: Iterable[str]) -> ActorContext:
        actor = self.resolve_actor(request)
        if not self.enforce:
            return actor
        allowed = {r.lower() for r in allowed_roles}
        if actor.role not in allowed:
            raise HTTPException(
                status_code=403,
                detail=f"Acesso negado: papel '{actor.role}' sem permissão (requer {sorted(allowed)})",
            )
        return actor
