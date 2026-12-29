"""Autenticação multi-método (API Key e JWT/OAuth2/Supabase), RBAC e isolamento Multi-Tenant."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hmac
import json
import os
import re
from typing import Any, Iterable

from fastapi import HTTPException, Request

ROLE_HIERARCHY = {
    "viewer": 1,
    "operator": 2,
    "approver": 3,
    "admin": 4,
}
_TENANT_RE = re.compile(r"^[a-z0-9_-]{1,48}$")


def sanitize_tenant_id(raw: str | None) -> str:
    """Normaliza tenant_id para ^[a-z0-9_-]{1,48}$ com fallback seguro 'default'."""
    if not raw:
        return "default"
    cleaned = raw.strip().lower()
    if _TENANT_RE.fullmatch(cleaned):
        return cleaned
    return "default"


@dataclass(frozen=True)
class ActorContext:
    actor_id: str
    role: str
    authenticated: bool
    auth_method: str = "none"  # none | api_key | jwt
    tenant_id: str = "default"


def is_production_env() -> bool:
    return os.getenv("AGROLOG_ENV", "").strip().lower() in {"prod", "production"}


def parse_api_keys_env(raw: str | None) -> dict[str, tuple[str, ...]]:
    """Parse AGROLOG_API_KEYS JSON: '{"k": ["actor", "role"]}' ou '{"k": ["actor", "role", "tenant_id"]}'."""
    if not raw or not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"AGROLOG_API_KEYS contains invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("AGROLOG_API_KEYS must be a JSON object")
    result: dict[str, tuple[str, ...]] = {}
    for key, val in data.items():
        if not isinstance(key, str) or not key.strip():
            continue
        if isinstance(val, (list, tuple)) and len(val) in (2, 3):
            actor_id, role = str(val[0]).strip(), str(val[1]).strip().lower()
            tenant_id = sanitize_tenant_id(str(val[2])) if len(val) == 3 else "default"
            if actor_id and role in ROLE_HIERARCHY:
                result[key.strip()] = (actor_id, role, tenant_id)
    return result


def issue_jwt(
    actor_id: str,
    role: str,
    secret: str,
    *,
    tenant_id: str = "default",
    ttl_seconds: int = 3600,
    issuer: str | None = None,
    audience: str | None = None,
) -> str:
    """Emite JWT HS256 compatível com RBACManager e isolamento Multi-Tenant."""
    clean_actor = actor_id.strip()
    clean_role = role.strip().lower()
    if not clean_actor:
        raise ValueError("actor_id must be non-empty")
    if clean_role not in ROLE_HIERARCHY:
        raise ValueError(f"Invalid role '{role}'. Allowed: {sorted(ROLE_HIERARCHY)}")
    if not secret:
        raise ValueError("secret must be non-empty")
    if ttl_seconds < 1:
        raise ValueError("ttl_seconds must be positive")

    import jwt

    now = datetime.now(timezone.utc)
    claims: dict[str, Any] = {
        "sub": clean_actor,
        "role": clean_role,
        "agrolog_role": clean_role,
        "tenant_id": sanitize_tenant_id(tenant_id),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    if issuer:
        claims["iss"] = issuer
    if audience:
        claims["aud"] = audience
    return jwt.encode(claims, secret, algorithm="HS256")


class RBACManager:
    """Resolve identidade/tenant do ator (API Key ou JWT/Supabase) e aplica RBAC fail-closed."""

    def __init__(
        self,
        api_keys: dict[str, tuple[str, ...]] | None = None,
        *,
        enforce: bool | None = None,
        jwt_secret: str | None = None,
        jwt_public_key: str | None = None,
        jwt_algorithms: tuple[str, ...] | None = None,
        jwt_issuer: str | None = None,
        jwt_audience: str | None = None,
        default_jwt_role: str = "operator",
    ) -> None:
        if enforce is None:
            env_flag = os.getenv("AGROLOG_ENFORCE_AUTH", "").strip().lower()
            if env_flag in {"1", "true", "yes"}:
                enforce = True
            elif is_production_env():
                enforce = True
            else:
                enforce = False
        self.enforce = bool(enforce)
        raw_keys = (
            api_keys if api_keys is not None else parse_api_keys_env(os.getenv("AGROLOG_API_KEYS"))
        )
        normalized_keys: dict[str, tuple[str, str, str]] = {}
        for k, val in raw_keys.items():
            if len(val) == 3:
                normalized_keys[k] = (str(val[0]), str(val[1]).lower(), sanitize_tenant_id(str(val[2])))
            elif len(val) == 2:
                normalized_keys[k] = (str(val[0]), str(val[1]).lower(), "default")
        self.api_keys = normalized_keys
        self.jwt_secret = (
            jwt_secret
            if jwt_secret is not None
            else (os.getenv("AGROLOG_JWT_SECRET") or os.getenv("SUPABASE_JWT_SECRET") or "")
        ).strip() or None
        self.jwt_public_key = (
            jwt_public_key if jwt_public_key is not None else (os.getenv("AGROLOG_JWT_PUBLIC_KEY") or "")
        ).strip() or None
        self.jwt_issuer = (
            jwt_issuer if jwt_issuer is not None else (os.getenv("AGROLOG_JWT_ISSUER") or "")
        ).strip() or None
        self.jwt_audience = (
            jwt_audience if jwt_audience is not None else (os.getenv("AGROLOG_JWT_AUDIENCE") or "")
        ).strip() or None
        self.default_jwt_role = default_jwt_role.strip().lower()
        if self.default_jwt_role not in ROLE_HIERARCHY:
            self.default_jwt_role = "viewer"

        if jwt_algorithms is not None:
            self.jwt_algorithms = jwt_algorithms
        elif self.jwt_public_key:
            self.jwt_algorithms = ("RS256", "ES256")
        else:
            self.jwt_algorithms = ("HS256",)

    @property
    def jwt_configured(self) -> bool:
        return bool(self.jwt_secret or self.jwt_public_key)

    def _match_api_key(self, token: str) -> tuple[str, str, str] | None:
        if not token:
            return None
        matched: tuple[str, str, str] | None = None
        for stored_key, identity in self.api_keys.items():
            if hmac.compare_digest(token, stored_key):
                matched = identity
        return matched

    def _verify_jwt(self, token: str) -> tuple[str, str, str]:
        import jwt

        key = self.jwt_public_key if self.jwt_public_key else self.jwt_secret
        if not key:
            raise HTTPException(status_code=401, detail="JWT não configurado no servidor")

        decode_kwargs: dict[str, Any] = {
            "algorithms": list(self.jwt_algorithms),
            "options": {"require": ["exp"]},
        }
        if self.jwt_issuer:
            decode_kwargs["issuer"] = self.jwt_issuer
        if self.jwt_audience:
            decode_kwargs["audience"] = self.jwt_audience
        else:
            decode_kwargs["options"]["verify_aud"] = False

        try:
            claims = jwt.decode(token, key, **decode_kwargs)
        except jwt.ExpiredSignatureError as exc:
            raise HTTPException(status_code=401, detail="Token JWT expirado") from exc
        except jwt.InvalidTokenError as exc:
            raise HTTPException(status_code=401, detail=f"Token JWT inválido: {exc}") from exc

        actor_id = str(
            claims.get("sub") or claims.get("email") or claims.get("preferred_username") or ""
        ).strip()
        if not actor_id:
            raise HTTPException(status_code=401, detail="Token JWT sem identificador de usuário (sub/email)")

        app_meta = claims.get("app_metadata") if isinstance(claims.get("app_metadata"), dict) else {}
        user_meta = claims.get("user_metadata") if isinstance(claims.get("user_metadata"), dict) else {}
        raw_role = (
            claims.get("agrolog_role")
            or app_meta.get("role")
            or user_meta.get("role")
            or claims.get("role")
            or ""
        )
        role = str(raw_role).strip().lower()
        if role == "authenticated" or not role:
            role = self.default_jwt_role
        if role not in ROLE_HIERARCHY:
            raise HTTPException(status_code=403, detail=f"Papel JWT inválido: '{role}'")

        raw_tenant = (
            claims.get("tenant_id")
            or claims.get("org_id")
            or app_meta.get("tenant_id")
            or "default"
        )
        return actor_id, role, sanitize_tenant_id(str(raw_tenant))

    def resolve_actor(self, request: Request) -> ActorContext:
        header_actor = (request.headers.get("X-Actor-Id") or "").strip()
        header_tenant = sanitize_tenant_id(request.headers.get("X-Tenant-Id"))
        api_key_header = (request.headers.get("X-API-Key") or "").strip()
        auth_header = (request.headers.get("Authorization") or "").strip()
        bearer_token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""

        if api_key_header:
            matched = self._match_api_key(api_key_header)
            if matched is not None:
                return ActorContext(
                    actor_id=matched[0],
                    role=matched[1],
                    authenticated=True,
                    auth_method="api_key",
                    tenant_id=matched[2],
                )
            if self.enforce:
                raise HTTPException(status_code=401, detail="API key inválida")

        if bearer_token:
            matched = self._match_api_key(bearer_token)
            if matched is not None:
                return ActorContext(
                    actor_id=matched[0],
                    role=matched[1],
                    authenticated=True,
                    auth_method="api_key",
                    tenant_id=matched[2],
                )
            if self.jwt_configured:
                actor_id, role, tenant_id = self._verify_jwt(bearer_token)
                return ActorContext(
                    actor_id=actor_id,
                    role=role,
                    authenticated=True,
                    auth_method="jwt",
                    tenant_id=tenant_id,
                )
            if self.enforce:
                raise HTTPException(status_code=401, detail="Token Bearer inválido")

        if not self.enforce:
            return ActorContext(
                actor_id=header_actor or "local-operator",
                role="admin",
                authenticated=False,
                auth_method="none",
                tenant_id=header_tenant,
            )

        raise HTTPException(status_code=401, detail="Credenciais ausentes ou inválidas (API Key ou JWT)")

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
