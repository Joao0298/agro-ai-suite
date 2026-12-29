"""FastAPI Gateway unificado v3.1: Hardening Multi-Tenant (Ledger/Sandbox), Rate Limiting, WhatsApp Routing e Arbitragem/VRP/EUDR."""

from __future__ import annotations

import base64
from dataclasses import asdict
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
import time
from typing import Any, Callable, Dict, Optional
import uuid

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

_REPO_ROOT = Path(__file__).resolve().parent.parent
for _extra in (
    _REPO_ROOT / "agrolog-mcp" / "src",
    _REPO_ROOT / "agrolob-mcp" / "src",
    _REPO_ROOT / "arquivos-baixados-mcp" / "src",
    _REPO_ROOT / "agrolog-copilot" / "src",
):
    if _extra.exists() and str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from agents.hierarchy import HierarchicalAgentSystem
from agents.learning import ContinuousLearningEngine
from agents.orchestrator import AgroLogOrchestrator
from agents.registry import list_skill_summaries
from agrolog_copilot.adapters import (
    LocalSiloTelemetryAdapter,
    get_adapters_status,
    parse_mqtt_silo_payload,
)
from agrolog_copilot.auth import RBACManager, is_production_env, sanitize_tenant_id
from agrolog_copilot.ledger import create_audit_ledger
from agrolog_copilot.orchestrator import (
    AgroLogCopilotOrchestrator,
    DossierRequest,
    build_eudr_traces_package_zip,
    render_dossier_html,
)
from agrolog_copilot.store import create_copilot_store
from agrolog_mcp.arbitrage import simular_arbitragem_multi_porto
from agrolog_mcp.contracts import calcular_romaneio_contratual
from agrolog_mcp.eudr import validar_conformidade_eudr
from agrolog_mcp.vrp_solver import solve_vrp_deterministic
from agrolog_mcp.xml_parser import extrair_documento_fiscal_xml
from arquivos_baixados_mcp.sandbox import DownloadsSandbox
from gateway.ai_service import AIServiceUnavailableError, AgroLogAIService
from gateway.analytics import compute_roi_summary, render_roi_csv
from gateway.channels import (
    handle_whatsapp_message,
    parse_whatsapp_tenant_map,
    parse_whatsapp_webhook,
    verify_meta_signature,
)
from gateway.notifications import NotificationDispatcher
from gateway.observability import MetricsRegistry, log_structured_event
from gateway.rate_limit import SlidingWindowRateLimiter

_COPILOT_ROOT = _REPO_ROOT / "agrolog-copilot"
_STATIC_DIR = _COPILOT_ROOT / "src" / "agrolog_copilot" / "static"
_SAMPLES_DIR = _COPILOT_ROOT / "samples"
_APP_VERSION = "3.2.0"
_SAFE_UPLOAD_FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,120}$")
_ALLOWED_UPLOAD_EXTENSIONS = frozenset({".xml", ".csv", ".xlsx"})
_SAFE_LOTE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_RATE_LIMIT_EXEMPT_PATHS = frozenset({"/health", "/ready", "/metrics"})
_DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def _resolve_cors_origins() -> list[str]:
    raw = os.getenv("AGROLOG_CORS_ORIGINS", "").strip()
    if not raw:
        return list(_DEFAULT_CORS_ORIGINS)
    origins = [item.strip() for item in raw.split(",") if item.strip()]
    return origins or list(_DEFAULT_CORS_ORIGINS)


class OrchestrateBody(BaseModel):
    skill_name: Optional[str] = None
    query: str = ""
    arguments: Dict[str, Any] = Field(default_factory=dict)
    commit_action: bool = False


class DecisionBody(BaseModel):
    decided_by: Optional[str] = None
    note: str = ""


class McpInvokeBody(BaseModel):
    server: str = Field(min_length=1)
    tool: str = Field(min_length=1)
    arguments: Dict[str, Any] = Field(default_factory=dict)


class EudrValidateBody(BaseModel):
    car_code: str
    geojson_geometry: Dict[str, Any]
    area_ha_declarada: Optional[float] = None
    data_producao_iso: Optional[str] = None
    cultura: str = "soja"
    lote_id: str = "LOTE-EUDR"
    allow_live_satellite: bool = False


class SandboxUploadBody(BaseModel):
    filename: str = Field(min_length=1, max_length=120)
    content_text: Optional[str] = None
    content_base64: Optional[str] = None


class SiloTelemetryBody(BaseModel):
    silo_id: str = Field(min_length=1, max_length=64)
    volume_t: float = Field(ge=0)
    umidade_pct: float = Field(ge=0, le=100)
    temperatura_c: Optional[float] = Field(default=None, ge=-20, le=90)
    local: str = ""
    source: str = "iot_webhook"


class ErpOrderIngestBody(BaseModel):
    external_order_id: str = Field(min_length=1, max_length=80)
    source_system: str = Field(default="erp_webhook", min_length=1, max_length=64)
    customer_name: str = Field(min_length=1, max_length=200)
    product_name: str = Field(min_length=1, max_length=120)
    quantity_ton: float = Field(gt=0)
    destino: str = ""
    status: str = "RECEIVED"
    payload: Dict[str, Any] = Field(default_factory=dict)


class HierarchyRunBody(BaseModel):
    objective: str = Field(min_length=1)
    payload: Dict[str, Any] = Field(default_factory=dict)
    commit_action: bool = False
    max_rounds: int = Field(default=3, ge=1, le=5)


class LearningFeedbackBody(BaseModel):
    skill: str = "operator_feedback"
    outcome: str = "FEEDBACK"
    alert_tags: list[str] = Field(default_factory=list)
    feedback_note: str = Field(min_length=1)


class AlertTestBody(BaseModel):
    title: str = Field(default="Teste de alerta AgroLog OS", min_length=1, max_length=160)
    message: str = Field(default="Verificação operacional do webhook de alertas.", min_length=1, max_length=600)
    severity: str = Field(default="low", pattern="^(low|medium|high|critical)$")


class ExtractOrderBody(BaseModel):
    document_text: str = Field(min_length=1, max_length=100_000)


class OcrWeighbillBody(BaseModel):
    content_base64: str = Field(min_length=1)
    mime_type: str = Field(min_length=3, max_length=80)
    filename: str = ""
    lote_id: Optional[str] = None
    contrato_perfil: str = "padrao_exportacao_soja"


class MultiPortArbitrageBody(BaseModel):
    origem: str = Field(default="toledo_pr", min_length=2, max_length=64)
    peso_bruto_kg: float = Field(gt=0)
    umidade_percentual: float = Field(ge=0, le=100)
    impureza_percentual: float = Field(default=1.0, ge=0, le=100)
    avariados_percentual: float = Field(default=0.0, ge=0, le=100)
    contrato_perfil: str = "padrao_exportacao_soja"
    fob_usd_tonelada: float = Field(gt=0)
    cambio_brl_usd: Optional[float] = Field(default=None, gt=0)
    eixos: int = Field(default=9)
    retorno_vazio: bool = False
    frete_override_por_porto: Optional[Dict[str, float]] = None
    fob_premio_por_porto_usd: Optional[Dict[str, float]] = None
    use_live_ptax: bool = False
    use_live_weather: bool = False


class VrpSolveBody(BaseModel):
    depot: Dict[str, Any]
    stops: list[Dict[str, Any]] = Field(min_length=1, max_length=200)
    vehicle_capacity_ton: float = Field(default=37.0, gt=0)
    clima: str = "bom"
    rain_days: int = Field(default=0, ge=0, le=30)
    eixos: int = 9
    cost_per_km_brl: float = Field(default=7.8, ge=0)
    explain_with_ai: bool = True


class PredictRouteBody(BaseModel):
    orders: list[dict[str, Any]] = Field(min_length=1, max_length=200)


class CropPredictionBody(BaseModel):
    region: str = Field(min_length=1, max_length=200)
    crop_type: str = Field(min_length=1, max_length=120)


def _seed_default_sandbox(target_dir: Path) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    if _SAMPLES_DIR.exists() and not any(target_dir.iterdir()):
        for sample in _SAMPLES_DIR.iterdir():
            if sample.is_file() and sample.suffix.lower() in {".xml", ".csv", ".xlsx"}:
                shutil.copy2(sample, target_dir / sample.name)


def create_gateway_app(
    downloads_dir: Path | None = None,
    ledger_path: Path | None = None,
    *,
    db_path: Path | None = None,
    database_url: str | None = None,
    enforce_auth: bool | None = None,
    api_keys: dict[str, tuple[str, ...]] | None = None,
    jwt_secret: str | None = None,
    jwt_public_key: str | None = None,
    jwt_issuer: str | None = None,
    jwt_audience: str | None = None,
    metrics_token: str | None = None,
    whatsapp_verify_token: str | None = None,
    whatsapp_app_secret: str | None = None,
    whatsapp_tenant_map: dict[str, str] | None = None,
    rate_limit_rpm: int | None = None,
    alert_webhook_url: str | None = None,
    alert_webhook_secret: str | None = None,
    alert_sender: Callable[[str, bytes, dict[str, str]], int] | None = None,
    ai_service: AgroLogAIService | None = None,
    ptax_fetcher: Callable[[str, float], dict[str, Any]] | None = None,
    weather_fetcher: Callable[[str, float], dict[str, Any]] | None = None,
    satellite_fetcher: Callable[[str, float], dict[str, Any]] | None = None,
) -> FastAPI:
    env_downloads = os.getenv("DOWNLOADS_DIR")
    if downloads_dir is not None:
        resolved_downloads = Path(downloads_dir)
        resolved_downloads.mkdir(parents=True, exist_ok=True)
    elif env_downloads:
        resolved_downloads = Path(env_downloads)
        resolved_downloads.mkdir(parents=True, exist_ok=True)
    else:
        resolved_downloads = _COPILOT_ROOT / "data" / "sandbox"
        _seed_default_sandbox(resolved_downloads)

    env_ledger = os.getenv("AGROLOG_LEDGER_PATH")
    if ledger_path is not None:
        resolved_ledger = Path(ledger_path)
    elif env_ledger:
        resolved_ledger = Path(env_ledger)
    else:
        resolved_ledger = _COPILOT_ROOT / "data" / "audit_ledger.jsonl"

    env_db = os.getenv("AGROLOG_DB_PATH")
    if db_path is not None:
        resolved_db = Path(db_path)
    elif env_db:
        resolved_db = Path(env_db)
    else:
        resolved_db = resolved_ledger.parent / "agrolog_state.db"

    resolved_db_url = (
        database_url if database_url is not None else os.getenv("DATABASE_URL")
    )
    resolved_metrics_token = (
        metrics_token if metrics_token is not None else (os.getenv("AGROLOG_METRICS_TOKEN") or "")
    ).strip() or None
    resolved_wa_verify_token = (
        whatsapp_verify_token
        if whatsapp_verify_token is not None
        else (os.getenv("AGROLOG_WHATSAPP_VERIFY_TOKEN") or "")
    ).strip() or None
    resolved_wa_app_secret = (
        whatsapp_app_secret
        if whatsapp_app_secret is not None
        else (os.getenv("AGROLOG_WHATSAPP_APP_SECRET") or "")
    ).strip() or None
    resolved_alert_url = (
        alert_webhook_url
        if alert_webhook_url is not None
        else (os.getenv("AGROLOG_ALERT_WEBHOOK_URL") or "")
    ).strip() or None
    resolved_alert_secret = (
        alert_webhook_secret
        if alert_webhook_secret is not None
        else (os.getenv("AGROLOG_ALERT_WEBHOOK_SECRET") or "")
    ).strip() or None

    if whatsapp_tenant_map is not None:
        resolved_wa_tenant_map: dict[str, str] = {
            str(k).strip(): sanitize_tenant_id(str(v))
            for k, v in whatsapp_tenant_map.items()
            if str(k).strip()
        }
    else:
        resolved_wa_tenant_map = parse_whatsapp_tenant_map(os.getenv("AGROLOG_WHATSAPP_TENANT_MAP"))

    if rate_limit_rpm is not None:
        resolved_rpm = max(0, int(rate_limit_rpm))
    else:
        raw_rpm = (os.getenv("AGROLOG_RATE_LIMIT_RPM") or "").strip()
        if raw_rpm:
            resolved_rpm = max(0, int(raw_rpm))
        elif is_production_env():
            resolved_rpm = 120
        else:
            resolved_rpm = 0

    rate_limiter = SlidingWindowRateLimiter(resolved_rpm, 60.0) if resolved_rpm > 0 else None
    notifier = NotificationDispatcher(
        resolved_alert_url,
        resolved_alert_secret,
        allow_http=not is_production_env(),
        sender=alert_sender,
    )

    sandbox = DownloadsSandbox(resolved_downloads)
    tenant_sandbox_root = resolved_downloads.parent / f".tenants_{resolved_downloads.name}"

    def _sandbox_for_tenant(tenant_id: str) -> DownloadsSandbox:
        safe_tid = sanitize_tenant_id(tenant_id)
        if safe_tid == "default":
            return sandbox
        tenant_dir = tenant_sandbox_root / safe_tid
        tenant_dir.mkdir(parents=True, exist_ok=True)
        return DownloadsSandbox(tenant_dir)

    ledger = create_audit_ledger(resolved_ledger, database_url=resolved_db_url)
    store = create_copilot_store(resolved_db, database_url=resolved_db_url)
    storage_backend = getattr(store, "backend_name", "sqlite")
    rbac = RBACManager(
        api_keys=api_keys,
        enforce=enforce_auth,
        jwt_secret=jwt_secret,
        jwt_public_key=jwt_public_key,
        jwt_issuer=jwt_issuer,
        jwt_audience=jwt_audience,
    )
    resolved_ai_service = ai_service or AgroLogAIService()
    metrics = MetricsRegistry()
    learning_engine = ContinuousLearningEngine(store=store)
    agent_orchestrator = AgroLogOrchestrator(
        sandbox=sandbox,
        ledger=ledger,
        gate_db_path=resolved_db,
        gate_database_url=resolved_db_url,
        learning_engine=learning_engine,
        ptax_fetcher=ptax_fetcher,
        weather_fetcher=weather_fetcher,
        sandbox_resolver=_sandbox_for_tenant,
    )
    copilot_orchestrator = AgroLogCopilotOrchestrator(
        sandbox,
        ledger,
        store=store,
        ptax_fetcher=ptax_fetcher,
        weather_fetcher=weather_fetcher,
    )
    hierarchy = HierarchicalAgentSystem(agent_orchestrator, learning_engine)

    def _copilot_for_tenant(tenant_id: str) -> AgroLogCopilotOrchestrator:
        safe_tid = sanitize_tenant_id(tenant_id)
        if safe_tid == "default":
            return copilot_orchestrator
        return AgroLogCopilotOrchestrator(
            _sandbox_for_tenant(safe_tid),
            ledger,
            store=store,
            ptax_fetcher=ptax_fetcher,
            weather_fetcher=weather_fetcher,
        )

    api = FastAPI(title="AgroLog OS Gateway", version=_APP_VERSION)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=_resolve_cors_origins(),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    api.state.sandbox = sandbox
    api.state.ledger = ledger
    api.state.store = store
    api.state.rbac = rbac
    api.state.metrics = metrics
    api.state.metrics_token = resolved_metrics_token
    api.state.rate_limiter = rate_limiter
    api.state.notifier = notifier
    api.state.whatsapp_tenant_map = resolved_wa_tenant_map
    api.state.ai_service = resolved_ai_service
    api.state.learning_engine = learning_engine
    api.state.agent_orchestrator = agent_orchestrator
    api.state.copilot_orchestrator = copilot_orchestrator
    api.state.hierarchy = hierarchy

    @api.middleware("http")
    async def observability_middleware(request: Request, call_next: Callable[[Request], Any]):
        req_id = (request.headers.get("X-Request-ID") or "").strip() or uuid.uuid4().hex[:16]
        request.state.request_id = req_id
        started = time.perf_counter()
        metrics.inc_in_flight()
        status_code = 500
        remaining_quota: int | None = None
        try:
            if rate_limiter is not None and request.url.path not in _RATE_LIMIT_EXEMPT_PATHS:
                raw_api_key = (request.headers.get("X-API-Key") or "").strip()
                if raw_api_key:
                    rl_key = "k:" + hashlib.sha256(raw_api_key.encode("utf-8")).hexdigest()[:16]
                else:
                    client_host = request.client.host if request.client else "unknown"
                    rl_key = f"ip:{client_host}"
                allowed, remaining, retry_after = rate_limiter.check(rl_key)
                if not allowed:
                    status_code = 429
                    return JSONResponse(
                        {"detail": "Limite de requisições excedido"},
                        status_code=429,
                        headers={
                            "Retry-After": str(retry_after),
                            "X-RateLimit-Remaining": "0",
                            "X-Request-ID": req_id,
                        },
                    )
                remaining_quota = remaining

            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = req_id
            if remaining_quota is not None and remaining_quota >= 0:
                response.headers["X-RateLimit-Remaining"] = str(remaining_quota)
            return response
        finally:
            duration_s = time.perf_counter() - started
            metrics.dec_in_flight()
            route = request.scope.get("route")
            route_label = getattr(route, "path", request.url.path)
            metrics.observe_request(request.method, route_label, status_code, duration_s)
            log_structured_event(
                "http_request",
                request_id=req_id,
                method=request.method,
                path=route_label,
                status_code=status_code,
                duration_ms=round(duration_s * 1000.0, 2),
            )

    _base_html_headers = {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "same-origin",
        "X-Frame-Options": "SAMEORIGIN",
    }
    _export_csp = (
        "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; frame-ancestors 'self'; form-action 'none'"
    )

    @api.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        html_file = _STATIC_DIR / "index.html"
        if not html_file.exists():
            raise HTTPException(status_code=404, detail="UI static/index.html not found")
        nonce = secrets.token_urlsafe(16)
        rendered = html_file.read_text(encoding="utf-8").replace("__CSP_NONCE__", nonce)
        headers = {
            **_base_html_headers,
            "Content-Security-Policy": (
                f"default-src 'self'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; "
                "connect-src 'self'; img-src 'self' data:; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'self'; form-action 'self'"
            ),
        }
        return HTMLResponse(rendered, headers=headers)

    @api.get("/health")
    def health() -> Dict[str, Any]:
        """Liveness probe leve e sem vazamento de contagens internas."""
        return {
            "status": "ok",
            "version": _APP_VERSION,
            "storage_backend": storage_backend,
            "ai_configured": resolved_ai_service.is_configured(),
        }

    @api.get("/ready")
    def readiness() -> JSONResponse:
        """Readiness probe validando conectividade do repositório de dados."""
        db_ok = bool(store.ping())
        payload = {
            "status": "ready" if db_ok else "not_ready",
            "version": _APP_VERSION,
            "storage_backend": storage_backend,
            "database_ok": db_ok,
        }
        return JSONResponse(payload, status_code=200 if db_ok else 503)

    @api.get("/metrics", response_class=PlainTextResponse)
    def prometheus_metrics(request: Request) -> PlainTextResponse:
        """Exposição de métricas no formato Prometheus (protegida por token dedicado ou RBAC)."""
        if resolved_metrics_token:
            provided = (request.headers.get("X-Metrics-Token") or "").strip()
            if not provided:
                auth_header = (request.headers.get("Authorization") or "").strip()
                if auth_header.lower().startswith("bearer "):
                    provided = auth_header[7:].strip()
            if not provided or not hmac.compare_digest(provided, resolved_metrics_token):
                raise HTTPException(status_code=401, detail="Metrics token ausente ou inválido")
        else:
            rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return PlainTextResponse(
            metrics.render_prometheus(),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )

    @api.get("/api/v1/auth/me")
    def auth_me(request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return asdict(actor)

    @api.get("/api/v1/status")
    def status(request: Request) -> Dict[str, Any]:
        """Telemetria operacional protegida por RBAC e isolada por tenant."""
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        tenant_sb = _sandbox_for_tenant(actor.tenant_id)
        return {
            "status": "ok",
            "version": _APP_VERSION,
            "tenant_id": actor.tenant_id,
            "storage_backend": storage_backend,
            "auth_enforced": rbac.enforce,
            "jwt_configured": rbac.jwt_configured,
            "ai_configured": resolved_ai_service.is_configured(),
            "whatsapp_webhook_hmac": bool(resolved_wa_app_secret),
            "alert_webhook_configured": notifier.is_configured(),
            "alerts_recorded": len(notifier.list_alerts(tenant_id=actor.tenant_id, limit=200)),
            "skills_loaded": len(agent_orchestrator.skills),
            "sandbox_files": len(tenant_sb.list_files()),
            "ledger_blocks": len(ledger.list_blocks(limit=10_000, tenant_id=actor.tenant_id)),
            "dossiers_stored": len(store.list_dossiers(limit=500, tenant_id=actor.tenant_id)),
            "learning_events": len(learning_engine.list_events(limit=1000, tenant_id=actor.tenant_id)),
        }

    # --- Alertas Outbound (Anti-SSRF + HMAC) ---

    @api.get("/api/v1/alerts")
    def list_alerts(request: Request, limit: int = Query(default=50, ge=1, le=200)) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        items = notifier.list_alerts(tenant_id=actor.tenant_id, limit=limit)
        return {
            "tenant_id": actor.tenant_id,
            "webhook_configured": notifier.is_configured(),
            "alerts": items,
            "count": len(items),
        }

    @api.post("/api/v1/alerts/test")
    def test_alert(body: AlertTestBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("approver", "admin"))
        return notifier.emit(
            "manual_test_alert",
            body.title,
            body.message,
            severity=body.severity,
            tenant_id=actor.tenant_id,
            metadata={"triggered_by": actor.actor_id},
        )

    # --- Backend Seguro de IA (Gemini Interactions API) & OCR Multimodal ---

    @api.post("/api/v1/ai/extract-order")
    def ai_extract_order(body: ExtractOrderBody, request: Request) -> Dict[str, Any]:
        rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            return resolved_ai_service.extract_order(body.document_text)
        except AIServiceUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Falha ao chamar backend Gemini: {exc}") from exc

    @api.post("/api/v1/ai/ocr-weighbill")
    def ai_ocr_weighbill(body: OcrWeighbillBody, request: Request) -> Dict[str, Any]:
        """OCR multimodal de ticket de balança (imagem/PDF) com cálculo contratual e HumanGate automático."""
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            ocr = resolved_ai_service.extract_weighbill_from_media(
                body.content_base64,
                body.mime_type,
                filename=body.filename,
            )
        except AIServiceUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Falha ao executar OCR multimodal: {exc}") from exc

        conf = float(ocr.get("confidence_score") or 0.0)
        peso_bruto = float(ocr.get("peso_bruto_kg") or 0.0)
        umidade = float(ocr.get("umidade_percentual") or 0.0)
        impureza = float(ocr.get("impureza_percentual") or 0.0)
        avariados = float(ocr.get("avariados_percentual") or 0.0)

        romaneio = None
        if peso_bruto > 0:
            romaneio = calcular_romaneio_contratual(
                peso_bruto_kg=peso_bruto,
                umidade_percentual=umidade,
                impureza_percentual=impureza,
                avariados_percentual=avariados,
                perfil=body.contrato_perfil,
            )

        needs_gate = conf < 0.85 or umidade > 14.0
        approval = None
        if needs_gate:
            reasons = []
            if conf < 0.85:
                reasons.append(f"confiança OCR baixa ({conf:.2f})")
            if umidade > 14.0:
                reasons.append(f"umidade alta ({umidade:.1f}%)")
            req = agent_orchestrator.gate.request_approval(
                agent="ocr_weighbill_copilot",
                skill="agro-contrato-romaneio",
                mcp_server="agrolog-mcp",
                tool="confirm_ocr_weighbill",
                arguments={
                    "ocr": ocr,
                    "romaneio": romaneio,
                    "lote_id": body.lote_id or ocr.get("numero_ticket") or "OCR-API",
                },
                reason=f"Ticket OCR exige revisão humana: {', '.join(reasons)}.",
                requested_by=actor.actor_id,
                tenant_id=actor.tenant_id,
            )
            approval = asdict(req)
            tags = ["umidade_alta"] if umidade > 14.0 else []
            learning_engine.record(
                skill="ocr_weighbill",
                outcome="AWAITING_APPROVAL",
                actor=actor.actor_id,
                alert_tags=tags,
                feedback_note=", ".join(reasons),
                tenant_id=actor.tenant_id,
            )
            notifier.emit(
                "ocr_humangate_required",
                "Revisão humana necessária para ticket OCR",
                f"Lote/ticket {body.lote_id or ocr.get('numero_ticket') or 'OCR-API'}: {', '.join(reasons)}.",
                severity="medium",
                tenant_id=actor.tenant_id,
                metadata={
                    "approval_id": req.approval_id,
                    "confidence_score": conf,
                    "umidade_percentual": umidade,
                },
            )

        return {
            "tenant_id": actor.tenant_id,
            "ocr": ocr,
            "romaneio": romaneio,
            "human_gate_triggered": needs_gate,
            "approval": approval,
        }

    @api.post("/api/v1/ai/predict-route")
    def ai_predict_route(body: PredictRouteBody, request: Request) -> Dict[str, Any]:
        rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            return resolved_ai_service.predict_route(body.orders)
        except AIServiceUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Falha ao chamar backend Gemini: {exc}") from exc

    @api.post("/api/v1/ai/crop-prediction")
    def ai_crop_prediction(body: CropPredictionBody, request: Request) -> Dict[str, Any]:
        rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            return resolved_ai_service.crop_prediction(body.region, body.crop_type)
        except AIServiceUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Falha ao chamar backend Gemini: {exc}") from exc

    # --- Canal WhatsApp (Meta Cloud API / Evolution API / genérico) ---

    @api.get("/api/v1/channels/whatsapp/webhook", response_class=PlainTextResponse)
    def whatsapp_verify(
        hub_mode: Optional[str] = Query(default=None, alias="hub.mode"),
        hub_verify_token: Optional[str] = Query(default=None, alias="hub.verify_token"),
        hub_challenge: Optional[str] = Query(default=None, alias="hub.challenge"),
    ) -> PlainTextResponse:
        if not resolved_wa_verify_token:
            raise HTTPException(status_code=403, detail="Webhook WhatsApp verify token não configurado")
        if hub_mode != "subscribe" or not hub_verify_token:
            raise HTTPException(status_code=403, detail="Parâmetros hub.mode/hub.verify_token inválidos")
        if not hmac.compare_digest(hub_verify_token, resolved_wa_verify_token):
            raise HTTPException(status_code=403, detail="Verify token inválido")
        return PlainTextResponse(hub_challenge or "", status_code=200)

    @api.post("/api/v1/channels/whatsapp/webhook")
    async def whatsapp_webhook(request: Request) -> Dict[str, Any]:
        raw_body = await request.body()
        hmac_mode = bool(resolved_wa_app_secret)
        if hmac_mode:
            sig = request.headers.get("X-Hub-Signature-256")
            if not verify_meta_signature(raw_body, sig, resolved_wa_app_secret):
                raise HTTPException(status_code=403, detail="Assinatura HMAC X-Hub-Signature-256 inválida")
            requested_by = "whatsapp-webhook"
            fallback_tenant = sanitize_tenant_id(request.headers.get("X-Tenant-Id"))
        else:
            actor = rbac.authorize(request, ("operator", "approver", "admin"))
            fallback_tenant = actor.tenant_id
            requested_by = actor.actor_id

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"JSON inválido no webhook WhatsApp: {exc}") from exc

        try:
            normalized = parse_whatsapp_webhook(payload)
            if hmac_mode:
                phone_id = normalized.get("phone_number_id")
                mapped_tenant = resolved_wa_tenant_map.get(phone_id) if phone_id else None
                tenant_id = mapped_tenant if mapped_tenant else fallback_tenant
            else:
                tenant_id = fallback_tenant
            return handle_whatsapp_message(
                normalized,
                ai_service=resolved_ai_service,
                agent_orchestrator=agent_orchestrator,
                store=store,
                tenant_id=tenant_id,
                requested_by=requested_by,
            )
        except AIServiceUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # --- Arbitragem Multi-Porto & Solver VRP Determinístico ---

    @api.post("/api/v1/arbitrage/multi-port")
    def arbitrage_multi_port(body: MultiPortArbitrageBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            result = simular_arbitragem_multi_porto(
                origem=body.origem,
                peso_bruto_kg=body.peso_bruto_kg,
                umidade_percentual=body.umidade_percentual,
                impureza_percentual=body.impureza_percentual,
                fob_usd_tonelada=body.fob_usd_tonelada,
                cambio_brl_usd=body.cambio_brl_usd,
                avariados_percentual=body.avariados_percentual,
                contrato_perfil=body.contrato_perfil,
                eixos=body.eixos,
                retorno_vazio=body.retorno_vazio,
                frete_override_por_porto=body.frete_override_por_porto,
                fob_premio_por_porto_usd=body.fob_premio_por_porto_usd,
                use_live_ptax=body.use_live_ptax,
                use_live_weather=body.use_live_weather,
                ptax_fetcher=ptax_fetcher,
                weather_fetcher=weather_fetcher,
            )
            result["tenant_id"] = actor.tenant_id
            return result
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.post("/api/v1/vrp/solve")
    def vrp_solve(body: VrpSolveBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            plan = solve_vrp_deterministic(
                depot=body.depot,
                stops=body.stops,
                vehicle_capacity_ton=body.vehicle_capacity_ton,
                clima=body.clima,
                rain_days=body.rain_days,
                eixos=body.eixos,
                cost_per_km_brl=body.cost_per_km_brl,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        explanation = (
            resolved_ai_service.explain_vrp_plan(plan)
            if body.explain_with_ai
            else ""
        )
        return {
            **plan,
            "tenant_id": actor.tenant_id,
            "explanation": explanation,
        }

    # --- Agentes, Skills e Gate Humano Persistente (Multi-Tenant) ---

    @api.get("/skills")
    def get_skills(request: Request) -> Dict[str, Any]:
        rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return {"skills": list_skill_summaries()}

    @api.post("/orchestrate")
    def orchestrate(body: OrchestrateBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            return agent_orchestrator.dispatch(
                skill_name=body.skill_name,
                query=body.query,
                arguments=body.arguments,
                commit_action=body.commit_action,
                requested_by=actor.actor_id,
                tenant_id=actor.tenant_id,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/approvals")
    def list_approvals(request: Request, status: Optional[str] = None) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return {
            "tenant_id": actor.tenant_id,
            "approvals": [
                asdict(a)
                for a in agent_orchestrator.gate.list_requests(
                    status=status,
                    tenant_id=actor.tenant_id,
                )
            ],
        }

    @api.post("/approvals/{approval_id}/approve")
    def approve(approval_id: str, body: DecisionBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("approver", "admin"))
        decided_by = actor.actor_id if rbac.enforce else (body.decided_by or actor.actor_id)
        try:
            res = agent_orchestrator.execute_approved(
                approval_id=approval_id,
                decided_by=decided_by,
                note=body.note,
                enforce_segregation=rbac.enforce,
                tenant_id=actor.tenant_id,
            )
            metrics.inc_decision("approved")
            return res
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @api.post("/approvals/{approval_id}/reject")
    def reject(approval_id: str, body: DecisionBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("approver", "admin"))
        decided_by = actor.actor_id if rbac.enforce else (body.decided_by or actor.actor_id)
        try:
            req = agent_orchestrator.gate.reject(
                approval_id=approval_id,
                decided_by=decided_by,
                note=body.note,
                tenant_id=actor.tenant_id,
            )
            learning_engine.record(
                skill=req.skill,
                outcome="REJECTED",
                actor=decided_by,
                feedback_note=body.note,
                tenant_id=actor.tenant_id,
            )
            metrics.inc_decision("rejected")
            return {"status": "REJECTED", "approval": asdict(req)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    # --- Sandbox, Upload Seguro, Dossiê, IoT/ERP Webhooks, EUDR ---

    @api.get("/api/v1/sandbox/files")
    def sandbox_files(
        request: Request,
        subpasta: str = Query(default=""),
        limite: int = Query(default=100, ge=1, le=200),
    ) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        tenant_sb = _sandbox_for_tenant(actor.tenant_id)
        try:
            files = tenant_sb.list_files(subpasta, limite)
            return {"tenant_id": actor.tenant_id, "files": files, "count": len(files)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.post("/api/v1/sandbox/upload")
    def sandbox_upload(payload: SandboxUploadBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        tenant_sb = _sandbox_for_tenant(actor.tenant_id)
        filename = payload.filename.strip()
        if (
            ".." in filename
            or "/" in filename
            or "\\" in filename
            or not _SAFE_UPLOAD_FILENAME_RE.fullmatch(filename)
        ):
            raise HTTPException(status_code=400, detail="Nome de arquivo inválido para upload seguro")
        suffix = Path(filename).suffix.lower()
        if suffix not in _ALLOWED_UPLOAD_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Extensão não permitida ({suffix}). Use {sorted(_ALLOWED_UPLOAD_EXTENSIONS)}",
            )

        raw_bytes: bytes
        if payload.content_base64 is not None:
            try:
                raw_bytes = base64.b64decode(payload.content_base64, validate=True)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"content_base64 inválido: {exc}") from exc
        elif payload.content_text is not None:
            raw_bytes = payload.content_text.encode("utf-8")
        else:
            raise HTTPException(status_code=400, detail="Informe content_text ou content_base64")

        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Arquivo vazio não permitido")
        if len(raw_bytes) > tenant_sb.max_bytes:
            raise HTTPException(status_code=413, detail="Arquivo excede o limite de tamanho da sandbox")

        xml_preview: dict[str, Any] | None = None
        if suffix == ".xml":
            try:
                xml_text = raw_bytes.decode("utf-8-sig")
                parsed = extrair_documento_fiscal_xml(xml_text)
                xml_preview = {
                    "document_type": parsed.get("document_type"),
                    "numero": parsed.get("numero_nf") or parsed.get("numero_ct"),
                    "fiscal_validation": parsed.get("fiscal_validation"),
                }
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"XML rejeitado na validação de segurança: {exc}") from exc

        try:
            target = tenant_sb.resolve(filename, must_exist=False)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw_bytes)
        return {
            "uploaded": True,
            "tenant_id": actor.tenant_id,
            "relative_path": filename,
            "size_bytes": len(raw_bytes),
            "format": suffix.lstrip("."),
            "xml_preview": xml_preview,
        }

    @api.post("/api/v1/iot/telemetry")
    def ingest_iot_telemetry(payload: SiloTelemetryBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            normalized = parse_mqtt_silo_payload(payload.model_dump())
            saved = store.record_silo_reading(normalized, tenant_id=actor.tenant_id)
            if normalized["alert_status"] != "OK":
                tags = []
                if "Umidade" in normalized["alert_status"]:
                    tags.append("umidade_alta")
                if "Temperatura" in normalized["alert_status"]:
                    tags.append("temperatura_critica")
                learning_engine.record(
                    skill="iot_telemetry",
                    outcome="ALERT",
                    actor=actor.actor_id,
                    alert_tags=tags,
                    feedback_note=f"silo={normalized['silo_id']} {normalized['alert_status']}",
                    tenant_id=actor.tenant_id,
                )
                notifier.emit(
                    "iot_silo_alert",
                    f"Alerta IoT no silo {normalized['silo_id']}",
                    f"{normalized['alert_status']} (umidade={normalized['umidade_pct']}%, temp={normalized['temperatura_c']}°C).",
                    severity="high",
                    tenant_id=actor.tenant_id,
                    metadata={
                        "silo_id": normalized["silo_id"],
                        "umidade_pct": normalized["umidade_pct"],
                        "temperatura_c": normalized["temperatura_c"],
                    },
                )
            return saved
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/api/v1/iot/silos")
    def list_iot_silos(request: Request, limit: int = Query(default=50, ge=1, le=500)) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        real_readings = store.list_latest_silo_readings(limit=limit, tenant_id=actor.tenant_id)
        if real_readings:
            return {
                "tenant_id": actor.tenant_id,
                "readings": real_readings,
                "count": len(real_readings),
                "simulated_fallback": False,
                "fallback_silos": [],
            }
        fallback = LocalSiloTelemetryAdapter().list_silos()["silos"]
        return {
            "tenant_id": actor.tenant_id,
            "readings": [],
            "count": 0,
            "simulated_fallback": True,
            "fallback_silos": fallback,
        }

    @api.post("/api/v1/erp/orders/ingest")
    def ingest_erp_order(payload: ErpOrderIngestBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            saved = store.upsert_erp_order(payload.model_dump(), tenant_id=actor.tenant_id)
            return {"ingested": True, "order": saved}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @api.get("/api/v1/erp/orders")
    def list_erp_orders(request: Request, limit: int = Query(default=100, ge=1, le=500)) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        items = store.list_erp_orders(limit=limit, tenant_id=actor.tenant_id)
        return {"tenant_id": actor.tenant_id, "orders": items, "count": len(items)}

    @api.post("/api/v1/dossier/run")
    def run_dossier(payload: DossierRequest, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        tenant_copilot = _copilot_for_tenant(actor.tenant_id)
        try:
            result = tenant_copilot.run_dossier(payload, tenant_id=actor.tenant_id)
            tags = []
            if any("Umidade" in a for a in result.get("alerts", [])):
                tags.append("umidade_alta")
            if any("Divergência de peso" in a for a in result.get("alerts", [])):
                tags.append("divergencia_peso")
            if any("EUDR" in a for a in result.get("alerts", [])):
                tags.append("eudr_pendente")
            if "umidade_alta" in tags or "divergencia_peso" in tags:
                notifier.emit(
                    "dossier_alert",
                    f"Alerta no dossiê {payload.lote_id}",
                    "; ".join(result.get("alerts", [])[:3]),
                    severity="medium",
                    tenant_id=actor.tenant_id,
                    metadata={"lote_id": payload.lote_id, "alert_tags": tags},
                )
            learning_engine.record(
                skill="dossier_pipeline",
                outcome="COMPLETED",
                actor=actor.actor_id,
                alert_tags=tags,
                feedback_note=f"lote={payload.lote_id}",
                tenant_id=actor.tenant_id,
            )
            return result
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/api/v1/dossiers")
    def list_dossiers(request: Request, limit: int = Query(default=50, ge=1, le=500)) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        items = store.list_dossiers(limit=limit, tenant_id=actor.tenant_id)
        return {"tenant_id": actor.tenant_id, "dossiers": items, "count": len(items)}

    @api.get("/api/v1/dossier/{lote_id}/export")
    def export_dossier(
        lote_id: str,
        request: Request,
        format: str = Query(default="json", pattern="^(json|html)$"),
    ):
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        dossier = store.get_latest_dossier(lote_id, tenant_id=actor.tenant_id)
        if dossier is None:
            raise HTTPException(status_code=404, detail=f"Dossiê não encontrado para lote '{lote_id}'")
        if format == "html":
            headers = {**_base_html_headers, "Content-Security-Policy": _export_csp}
            return HTMLResponse(render_dossier_html(dossier), headers=headers)
        return JSONResponse(dossier)

    @api.get("/api/v1/dossier/{lote_id}/eudr-package")
    def export_eudr_package(lote_id: str, request: Request) -> Response:
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        dossier = store.get_latest_dossier(lote_id, tenant_id=actor.tenant_id)
        if dossier is None:
            raise HTTPException(status_code=404, detail=f"Dossiê não encontrado para lote '{lote_id}'")
        zip_bytes = build_eudr_traces_package_zip(dossier)
        safe_lote = _SAFE_LOTE_FILENAME_RE.sub("_", lote_id).strip("_") or "lote"
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="eudr_traces_{safe_lote}.zip"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    @api.post("/api/v1/mcp/invoke")
    def mcp_invoke(payload: McpInvokeBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        tenant_copilot = _copilot_for_tenant(actor.tenant_id)
        try:
            return tenant_copilot.invoke_mcp_tool(
                payload.server,
                payload.tool,
                payload.arguments,
                allow_mutations=False,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/api/v1/ledger")
    def get_ledger(request: Request, limit: int = Query(default=100, ge=1, le=500)) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        blocks = ledger.list_blocks(limit=limit, tenant_id=actor.tenant_id)
        return {"tenant_id": actor.tenant_id, "blocks": blocks, "count": len(blocks)}

    @api.get("/api/v1/ledger/verify")
    def verify_ledger(request: Request) -> Dict[str, Any]:
        rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return ledger.verify()

    @api.post("/api/v1/eudr/validate")
    def eudr_validate(payload: EudrValidateBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            res = validar_conformidade_eudr(
                car_code=payload.car_code,
                geojson_geometry=payload.geojson_geometry,
                area_ha_declarada=payload.area_ha_declarada,
                data_producao_iso=payload.data_producao_iso,
                cultura=payload.cultura,
                lote_id=payload.lote_id,
                allow_live_satellite=payload.allow_live_satellite,
                satellite_fetcher=satellite_fetcher,
            )
            learning_engine.record(
                skill="eudr_validate",
                outcome="COMPLETED" if res.get("compliant_geometry") else "NON_COMPLIANT",
                actor=actor.actor_id,
                alert_tags=[] if res.get("compliant_geometry") else ["eudr_pendente"],
                feedback_note=f"car={payload.car_code}",
                tenant_id=actor.tenant_id,
            )
            return res
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/api/v1/adapters/status")
    def adapters_status(request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return get_adapters_status(
            _sandbox_for_tenant(actor.tenant_id),
            store=store,
            tenant_id=actor.tenant_id,
        )

    # --- ROI Executivo Multi-Tenant (SaaS Analytics) ---

    @api.get("/api/v1/analytics/roi")
    def analytics_roi(request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return compute_roi_summary(
            store,
            agent_orchestrator.gate,
            tenant_id=actor.tenant_id,
        )

    @api.get("/api/v1/analytics/roi/export")
    def analytics_roi_export(
        request: Request,
        format: str = Query(default="csv", pattern="^(csv|json)$"),
    ):
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        summary = compute_roi_summary(
            store,
            agent_orchestrator.gate,
            tenant_id=actor.tenant_id,
        )
        if format == "json":
            return JSONResponse(summary)
        csv_text = render_roi_csv(summary)
        safe_tid = sanitize_tenant_id(actor.tenant_id)
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="agrolog_roi_{safe_tid}.csv"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    # --- Hierarquia Multi-Agente & Aprendizado Contínuo ---

    @api.post("/api/v1/hierarchy/run")
    def run_hierarchy(payload: HierarchyRunBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            return hierarchy.run(
                objective=payload.objective,
                payload=payload.payload,
                commit_action=payload.commit_action,
                requested_by=actor.actor_id,
                max_rounds=payload.max_rounds,
                tenant_id=actor.tenant_id,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/api/v1/learning/insights")
    def learning_insights(request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return learning_engine.get_insights(tenant_id=actor.tenant_id)

    @api.post("/api/v1/learning/feedback")
    def learning_feedback(payload: LearningFeedbackBody, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        allowed_outcomes = {"FEEDBACK", "NOTE", "OBSERVATION"}
        if payload.outcome.upper() not in allowed_outcomes:
            raise HTTPException(
                status_code=400,
                detail=f"outcome inválido para feedback manual; use {sorted(allowed_outcomes)}",
            )
        event = learning_engine.record(
            skill=payload.skill,
            outcome=payload.outcome.upper(),
            actor=actor.actor_id,
            alert_tags=payload.alert_tags,
            feedback_note=payload.feedback_note,
            tenant_id=actor.tenant_id,
        )
        return {
            "event": event,
            "insights": learning_engine.get_insights(tenant_id=actor.tenant_id),
        }

    return api


app = create_gateway_app()
orchestrator = app.state.agent_orchestrator
