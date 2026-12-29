"""FastAPI Gateway unificado v2.1: agentes/skills + gate humano SQLite + RBAC + AI backend + EUDR + hierarquia + aprendizado contínuo."""

from __future__ import annotations

from dataclasses import asdict
import os
from pathlib import Path
import secrets
import shutil
import sys
from typing import Any, Callable, Dict, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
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
from agrolog_copilot.ledger import AuditLedger
from agrolog_copilot.orchestrator import (
    AgroLogCopilotOrchestrator,
    DossierRequest,
    render_dossier_html,
)
from agrolog_copilot.store import SQLiteCopilotStore
from agrolog_mcp.eudr import validar_conformidade_eudr
from arquivos_baixados_mcp.sandbox import DownloadsSandbox
from gateway.ai_service import AIServiceUnavailableError, AgroLogAIService

_COPILOT_ROOT = _REPO_ROOT / "agrolog-copilot"
_STATIC_DIR = _COPILOT_ROOT / "src" / "agrolog_copilot" / "static"
_SAMPLES_DIR = _COPILOT_ROOT / "samples"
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
    enforce_auth: bool | None = None,
    api_keys: dict[str, tuple[str, str]] | None = None,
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

    sandbox = DownloadsSandbox(resolved_downloads)
    ledger = AuditLedger(resolved_ledger)
    store = SQLiteCopilotStore(resolved_db)
    rbac = RBACManager(api_keys=api_keys, enforce=enforce_auth)
    resolved_ai_service = ai_service or AgroLogAIService()
    learning_engine = ContinuousLearningEngine(store=store)
    agent_orchestrator = AgroLogOrchestrator(
        sandbox=sandbox,
        ledger=ledger,
        gate_db_path=resolved_db,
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

    api = FastAPI(title="AgroLog OS Gateway", version="2.1.0")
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
    api.state.ai_service = resolved_ai_service
    api.state.learning_engine = learning_engine
    api.state.agent_orchestrator = agent_orchestrator
    api.state.copilot_orchestrator = copilot_orchestrator
    api.state.hierarchy = hierarchy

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
        """Liveness leve e sem vazamento de contagens internas."""
        return {
            "status": "ok",
            "version": "2.1.0",
            "ai_configured": resolved_ai_service.is_configured(),
        }

    @api.get("/api/v1/status")
    def status(request: Request) -> Dict[str, Any]:
        """Telemetria operacional protegida por RBAC."""
        rbac.authorize(request, ("viewer", "operator", "approver", "admin"))
        return {
            "status": "ok",
            "version": "2.1.0",
            "auth_enforced": rbac.enforce,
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
            return agent_orchestrator.execute_approved(
                approval_id=approval_id,
                decided_by=decided_by,
                note=body.note,
                enforce_segregation=rbac.enforce,
            )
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
