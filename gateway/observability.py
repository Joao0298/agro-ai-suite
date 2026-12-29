"""Observabilidade de produção: logs JSON estruturados (com redação) e métricas Prometheus."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import json
import logging
import re
import threading
from typing import Any

_logger = logging.getLogger("agrolog.gateway")
if not _logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(_handler)
    _logger.setLevel(logging.INFO)
    _logger.propagate = False

_SENSITIVE_KEY_RE = re.compile(
    r"(api[_-]?key|token|authorization|secret|password|passwd|credential|database_url|dsn)",
    re.IGNORECASE,
)


def sanitize_log_fields(fields: dict[str, Any]) -> dict[str, Any]:
    """Mascara valores de chaves sensíveis antes de emitir logs estruturados."""
    clean: dict[str, Any] = {}
    for key, value in fields.items():
        if _SENSITIVE_KEY_RE.search(str(key)):
            clean[key] = "[REDACTED]"
        elif isinstance(value, dict):
            clean[key] = sanitize_log_fields(value)
        else:
            clean[key] = value
    return clean


def log_structured_event(event: str, **fields: Any) -> dict[str, Any]:
    """Emite um evento estruturado em JSON de uma linha no logger agrolog.gateway."""
    payload = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **sanitize_log_fields(fields),
    }
    _logger.info(json.dumps(payload, ensure_ascii=False, default=str))
    return payload


def _esc_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", " ").replace('"', '\\"')


class MetricsRegistry:
    """Registro thread-safe de métricas em memória com saída Prometheus (text/plain 0.0.4)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests_total: dict[tuple[str, str, str], int] = defaultdict(int)
        self._duration_sum: dict[tuple[str, str], float] = defaultdict(float)
        self._duration_count: dict[tuple[str, str], int] = defaultdict(int)
        self._in_flight: int = 0
        self._decisions_total: dict[str, int] = defaultdict(int)

    def inc_in_flight(self) -> None:
        with self._lock:
            self._in_flight += 1

    def dec_in_flight(self) -> None:
        with self._lock:
            self._in_flight = max(0, self._in_flight - 1)

    def observe_request(self, method: str, path: str, status_code: int, duration_s: float) -> None:
        m = method.upper()
        p = path or "/"
        s = str(status_code)
        dur = max(0.0, float(duration_s))
        with self._lock:
            self._requests_total[(m, p, s)] += 1
            self._duration_sum[(m, p)] += dur
            self._duration_count[(m, p)] += 1

    def inc_decision(self, action: str) -> None:
        clean = action.strip().lower()
        with self._lock:
            self._decisions_total[clean] += 1

    def render_prometheus(self) -> str:
        with self._lock:
            in_flight = self._in_flight
            reqs = dict(self._requests_total)
            dur_sum = dict(self._duration_sum)
            dur_cnt = dict(self._duration_count)
            decs = dict(self._decisions_total)

        lines: list[str] = [
            "# HELP agrolog_http_requests_total Total de requisições HTTP atendidas pelo Gateway.",
            "# TYPE agrolog_http_requests_total counter",
        ]
        for (method, path, status), count in sorted(reqs.items()):
            lines.append(
                f'agrolog_http_requests_total{{method="{_esc_label(method)}",path="{_esc_label(path)}",status="{_esc_label(status)}"}} {count}'
            )

        lines.extend([
            "# HELP agrolog_http_request_duration_seconds Duração acumulada das requisições HTTP em segundos.",
            "# TYPE agrolog_http_request_duration_seconds summary",
        ])
        for (method, path), total_s in sorted(dur_sum.items()):
            cnt = dur_cnt.get((method, path), 0)
            lines.append(
                f'agrolog_http_request_duration_seconds_sum{{method="{_esc_label(method)}",path="{_esc_label(path)}"}} {total_s:.6f}'
            )
            lines.append(
                f'agrolog_http_request_duration_seconds_count{{method="{_esc_label(method)}",path="{_esc_label(path)}"}} {cnt}'
            )

        lines.extend([
            "# HELP agrolog_http_requests_in_flight Requisições HTTP em processamento simultâneo.",
            "# TYPE agrolog_http_requests_in_flight gauge",
            f"agrolog_http_requests_in_flight {in_flight}",
        ])

        lines.extend([
            "# HELP agrolog_humangate_decisions_total Total de decisões humanas no HumanGate.",
            "# TYPE agrolog_humangate_decisions_total counter",
        ])
        for action, count in sorted(decs.items()):
            lines.append(
                f'agrolog_humangate_decisions_total{{action="{_esc_label(action)}"}} {count}'
            )

        return "\n".join(lines) + "\n"
