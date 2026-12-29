"""FastAPI Gateway unificado v2.2: multi-backend (SQLite/PostgreSQL), RBAC+JWT, observabilidade Prometheus, AI backend, EUDR e hierarquia."""

from __future__ import annotations

from dataclasses import asdict
import hmac
import os
from pathlib import Path
import secrets
import shutil
import sys
import time
from typing import Any, Callable, Dict, Optional
import uuid

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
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
from agrolog_copilot.adapters import get_adapters_status
from agrolog_copilot.auth import RBACManager
from agrolog_copilot.ledger import create_audit_ledger
from agrolog_copilot.orchestrator import (
    AgroLogCopilotOrchestrator,
    DossierRequest,
    render_dossier_html,
)
from agrolog_copilot.store import create_copilot_store
from agrolog_mcp.eudr import validar_conformidade_eudr
from arquivos_baixados_mcp.sandbox import DownloadsSandbox
from gateway.ai_service import AIServiceUnavailableError, AgroLogAIService
from gateway.observability import MetricsRegistry, log_structured_event

_COPILOT_ROOT = _REPO_ROOT / "agrolog-copilot"
_STATIC_DIR = _COPILOT_ROOT / "src" / "agrolog_copilot" / "static"
_SAMPLES_DIR = _COPILOT_ROOT / "samples"
_APP_VERSION = "2.2.0"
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


class ExtractOrderBody(BaseModel):
    document_text: str = Field(min_length=1, max_length=100_000)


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
    api_keys: dict[str, tuple[str, str]] | None = None,
    jwt_secret: str | None = None,
    jwt_public_key: str | None = None,
    jwt_issuer: str | None = None,
    jwt_audience: str | None = None,
    metrics_token: str | None = None,
    ai_service: AgroLogAIService | None = None,
    ptax_fetcher: Callable[[str, float], dict[str, Any]] | None = None,
    weather_fetcher: Callable[[str, float], dict[str, Any]] | None = None,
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

    sandbox = DownloadsSandbox(resolved_downloads)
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
    )
    copilot_orchestrator = AgroLogCopilotOrchestrator(
        sandbox,
        ledger,
        store=store,
        ptax_fetcher=ptax_fetcher,
        weather_fetcher=weather_fetcher,
    )
    hierarchy = HierarchicalAgentSystem(agent_orchestrator, learning_engine)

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
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = req_id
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
        """Telemetria operacional protegida por RBAC."""
        rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return {
            "status": "ok",
            "version": _APP_VERSION,
            "storage_backend": storage_backend,
            "auth_enforced": rbac.enforce,
            "jwt_configured": rbac.jwt_configured,
            "ai_configured": resolved_ai_service.is_configured(),
            "skills_loaded": len(agent_orchestrator.skills),
            "sandbox_files": len(sandbox.list_files()),
            "ledger_blocks": len(ledger.list_blocks(limit=10_000)),
            "dossiers_stored": len(store.list_dossiers(limit=500)),
            "learning_events": len(learning_engine.list_events(limit=1000)),
        }

    # --- Backend Seguro de IA (Gemini Interactions API) ---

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

    # --- Agentes, Skills e Gate Humano Persistente ---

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
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/approvals")
    def list_approvals(request: Request, status: Optional[str] = None) -> Dict[str, Any]:
        rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return {
            "approvals": [asdict(a) for a in agent_orchestrator.gate.list_requests(status=status)]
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
            )
            learning_engine.record(
                skill=req.skill,
                outcome="REJECTED",
                actor=decided_by,
                feedback_note=body.note,
            )
            metrics.inc_decision("rejected")
            return {"status": "REJECTED", "approval": asdict(req)}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    # --- Dossiê, Sandbox, MCP Direto, Ledger, EUDR, Adaptadores ---

    @api.get("/api/v1/sandbox/files")
    def sandbox_files(
        request: Request,
        subpasta: str = Query(default=""),
        limite: int = Query(default=100, ge=1, le=200),
    ) -> Dict[str, Any]:
        rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        try:
            files = sandbox.list_files(subpasta, limite)
            return {"files": files, "count": len(files)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.post("/api/v1/dossier/run")
    def run_dossier(payload: DossierRequest, request: Request) -> Dict[str, Any]:
        actor = rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            result = copilot_orchestrator.run_dossier(payload)
            tags = []
            if any("Umidade" in a for a in result.get("alerts", [])):
                tags.append("umidade_alta")
            if any("Divergência de peso" in a for a in result.get("alerts", [])):
                tags.append("divergencia_peso")
            if any("EUDR" in a for a in result.get("alerts", [])):
                tags.append("eudr_pendente")
            learning_engine.record(
                skill="dossier_pipeline",
                outcome="COMPLETED",
                actor=actor.actor_id,
                alert_tags=tags,
                feedback_note=f"lote={payload.lote_id}",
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
        rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        items = store.list_dossiers(limit=limit)
        return {"dossiers": items, "count": len(items)}

    @api.get("/api/v1/dossier/{lote_id}/export")
    def export_dossier(
        lote_id: str,
        request: Request,
        format: str = Query(default="json", pattern="^(json|html)$"),
    ):
        rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        dossier = store.get_latest_dossier(lote_id)
        if dossier is None:
            raise HTTPException(status_code=404, detail=f"Dossiê não encontrado para lote '{lote_id}'")
        if format == "html":
            headers = {**_base_html_headers, "Content-Security-Policy": _export_csp}
            return HTMLResponse(render_dossier_html(dossier), headers=headers)
        return JSONResponse(dossier)

    @api.post("/api/v1/mcp/invoke")
    def mcp_invoke(payload: McpInvokeBody, request: Request) -> Dict[str, Any]:
        rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            return copilot_orchestrator.invoke_mcp_tool(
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
        rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        blocks = ledger.list_blocks(limit=limit)
        return {"blocks": blocks, "count": len(blocks)}

    @api.get("/api/v1/ledger/verify")
    def verify_ledger(request: Request) -> Dict[str, Any]:
        rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return ledger.verify()

    @api.post("/api/v1/eudr/validate")
    def eudr_validate(payload: EudrValidateBody, request: Request) -> Dict[str, Any]:
        rbac.authorize(request, ("operator", "approver", "admin"))
        try:
            return validar_conformidade_eudr(
                car_code=payload.car_code,
                geojson_geometry=payload.geojson_geometry,
                area_ha_declarada=payload.area_ha_declarada,
                data_producao_iso=payload.data_producao_iso,
                cultura=payload.cultura,
                lote_id=payload.lote_id,
            )
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/api/v1/adapters/status")
    def adapters_status(request: Request) -> Dict[str, Any]:
        rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return get_adapters_status(sandbox)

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
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/api/v1/learning/insights")
    def learning_insights(request: Request) -> Dict[str, Any]:
        rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return learning_engine.get_insights()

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
        )
        return {"event": event, "insights": learning_engine.get_insights()}

    return api


app = create_gateway_app()
orchestrator = app.state.agent_orchestrator
