"""Motor de alertas outbound com proteção anti-SSRF, assinatura HMAC-SHA256 e histórico por tenant."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import ipaddress
import json
import threading
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request
import uuid


def _norm_tenant(tenant_id: str | None) -> str:
    val = (tenant_id or "").strip()
    return val if val else "default"


def validate_webhook_url(url: str, *, allow_http: bool = False) -> str:
    """Valida URL de webhook outbound com bloqueio anti-SSRF para redes internas/loopback/metadata."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise ValueError("URL de webhook vazia")
    parsed = urllib.parse.urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme == "https":
        pass
    elif scheme == "http" and allow_http:
        pass
    else:
        allowed = "https/http" if allow_http else "https"
        raise ValueError(f"Esquema de webhook não permitido ({scheme!r}); use {allowed}")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise ValueError("URL de webhook sem hostname válido")

    if (
        hostname == "localhost"
        or hostname.endswith(".localhost")
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
    ):
        raise ValueError(f"Hostname interno bloqueado por política anti-SSRF: '{hostname}'")

    # Bloqueia IPs literais privados, loopback, link-local (ex.: 169.254.169.254), reservado ou multicast.
    try:
        ip_obj = ipaddress.ip_address(hostname)
    except ValueError:
        ip_obj = None

    if ip_obj is not None and (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        raise ValueError(f"Endereço IP bloqueado por política anti-SSRF: '{hostname}'")

    return cleaned


def sign_webhook_payload(raw_body: bytes, secret: str) -> str:
    """Gera assinatura HMAC-SHA256 no formato 'sha256=<hex>'."""
    digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _default_http_sender(url: str, body: bytes, headers: dict[str, str]) -> int:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=5.0) as resp:  # noqa: S310 (URL validada por validate_webhook_url)
        return int(resp.getcode() or 200)


class NotificationDispatcher:
    """Despacha alertas outbound assinados e mantém histórico thread-safe isolado por tenant."""

    def __init__(
        self,
        webhook_url: str | None = None,
        webhook_secret: str | None = None,
        *,
        allow_http: bool = False,
        sender: Callable[[str, bytes, dict[str, str]], int] | None = None,
        max_history_per_tenant: int = 200,
    ) -> None:
        raw_url = (webhook_url or "").strip()
        self.webhook_url: str | None = (
            validate_webhook_url(raw_url, allow_http=allow_http) if raw_url else None
        )
        self.webhook_secret: str | None = (webhook_secret or "").strip() or None
        self._sender = sender or _default_http_sender
        self._max_history = max(10, int(max_history_per_tenant))
        self._lock = threading.Lock()
        self._history: dict[str, list[dict[str, Any]]] = {}

    def is_configured(self) -> bool:
        return bool(self.webhook_url)

    def emit(
        self,
        event_type: str,
        title: str,
        message: str,
        *,
        severity: str = "medium",
        tenant_id: str = "default",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Registra o alerta no histórico do tenant e envia webhook (fail-safe sem lançar exceção)."""
        tid = _norm_tenant(tenant_id)
        sev = (severity or "medium").strip().lower()
        if sev not in {"low", "medium", "high", "critical"}:
            sev = "medium"

        event: dict[str, Any] = {
            "alert_id": f"alt-{uuid.uuid4().hex[:12]}",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "tenant_id": tid,
            "event_type": str(event_type).strip() or "operational_alert",
            "severity": sev,
            "title": str(title).strip()[:160],
            "message": str(message).strip()[:600],
            "metadata": dict(metadata or {}),
            "delivery_status": "skipped_no_webhook",
            "http_status": None,
            "delivery_error": None,
        }

        if self.webhook_url:
            raw_body = json.dumps(event, ensure_ascii=False).encode("utf-8")
            headers = {
                "Content-Type": "application/json",
                "User-Agent": "AgroLog-OS-Alerts/3.2",
            }
            if self.webhook_secret:
                headers["X-AgroLog-Signature-256"] = sign_webhook_payload(raw_body, self.webhook_secret)
            try:
                status_code = int(self._sender(self.webhook_url, raw_body, headers))
                event["http_status"] = status_code
                event["delivery_status"] = "delivered" if 200 <= status_code < 300 else "failed"
                if event["delivery_status"] == "failed":
                    event["delivery_error"] = f"HTTP {status_code}"
            except urllib.error.HTTPError as exc:
                event["http_status"] = exc.code
                event["delivery_status"] = "failed"
                event["delivery_error"] = f"HTTPError {exc.code}"
            except Exception as exc:
                event["delivery_status"] = "failed"
                event["delivery_error"] = type(exc).__name__

        with self._lock:
            bucket = self._history.setdefault(tid, [])
            bucket.append(event)
            if len(bucket) > self._max_history:
                del bucket[: len(bucket) - self._max_history]

        return event

    def list_alerts(self, *, tenant_id: str = "default", limit: int = 50) -> list[dict[str, Any]]:
        tid = _norm_tenant(tenant_id)
        safe_limit = max(1, min(int(limit), self._max_history))
        with self._lock:
            items = list(self._history.get(tid, []))
        items.reverse()
        return items[:safe_limit]
