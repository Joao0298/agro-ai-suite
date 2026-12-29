"""FastAPI Gateway unificado: agentes/skills + gate humano fail-closed + Cenário B (copilot/sandbox/ledger)."""

from __future__ import annotations

from dataclasses import asdict
import os
from pathlib import Path
import shutil
import sys
from typing import Any, Callable, Dict, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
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

from agents.orchestrator import AgroLogOrchestrator
from agents.registry import list_skill_summaries
from agrolog_copilot.ledger import AuditLedger
from agrolog_copilot.orchestrator import AgroLogCopilotOrchestrator, DossierRequest
from arquivos_baixados_mcp.sandbox import DownloadsSandbox

_COPILOT_ROOT = _REPO_ROOT / "agrolog-copilot"
_STATIC_DIR = _COPILOT_ROOT / "src" / "agrolog_copilot" / "static"
_SAMPLES_DIR = _COPILOT_ROOT / "samples"


class OrchestrateBody(BaseModel):
    skill_name: Optional[str] = None
    query: str = ""
    arguments: Dict[str, Any] = Field(default_factory=dict)
    commit_action: bool = False


class DecisionBody(BaseModel):
    decided_by: str
    note: str = ""


class McpInvokeBody(BaseModel):
    server: str = Field(min_length=1)
    tool: str = Field(min_length=1)
    arguments: Dict[str, Any] = Field(default_factory=dict)


def _seed_default_sandbox(target_dir: Path) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    if _SAMPLES_DIR.exists() and not any(target_dir.iterdir()):
        for sample in _SAMPLES_DIR.glob("*.xml"):
            shutil.copy2(sample, target_dir / sample.name)


def create_gateway_app(
    downloads_dir: Path | None = None,
    ledger_path: Path | None = None,
    *,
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

    sandbox = DownloadsSandbox(resolved_downloads)
    ledger = AuditLedger(resolved_ledger)
    agent_orchestrator = AgroLogOrchestrator(
        sandbox=sandbox,
        ledger=ledger,
        ptax_fetcher=ptax_fetcher,
        weather_fetcher=weather_fetcher,
    )
    copilot_orchestrator = AgroLogCopilotOrchestrator(
        sandbox,
        ledger,
        ptax_fetcher=ptax_fetcher,
        weather_fetcher=weather_fetcher,
    )

    api = FastAPI(title="AgroLog OS Gateway", version="1.1.0")
    api.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    api.state.sandbox = sandbox
    api.state.ledger = ledger
    api.state.agent_orchestrator = agent_orchestrator
    api.state.copilot_orchestrator = copilot_orchestrator

    @api.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        html_file = _STATIC_DIR / "index.html"
        if not html_file.exists():
            raise HTTPException(status_code=404, detail="UI static/index.html not found")
        return HTMLResponse(html_file.read_text(encoding="utf-8"))

    @api.get("/health")
    def health() -> Dict[str, Any]:
        return {
            "status": "ok",
            "version": "1.1.0",
            "skills_loaded": len(agent_orchestrator.skills),
            "sandbox_files": len(sandbox.list_files()),
            "ledger_blocks": len(ledger.list_blocks(limit=10_000)),
        }

    # --- Endpoints de Agentes, Skills e Gate Humano ---

    @api.get("/skills")
    def get_skills() -> Dict[str, Any]:
        return {"skills": list_skill_summaries()}

    @api.post("/orchestrate")
    def orchestrate(body: OrchestrateBody) -> Dict[str, Any]:
        try:
            return agent_orchestrator.dispatch(
                skill_name=body.skill_name,
                query=body.query,
                arguments=body.arguments,
                commit_action=body.commit_action,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/approvals")
    def list_approvals(status: Optional[str] = None) -> Dict[str, Any]:
        return {
            "approvals": [asdict(a) for a in agent_orchestrator.gate.list_requests(status=status)]
        }

    @api.post("/approvals/{approval_id}/approve")
    def approve(approval_id: str, body: DecisionBody) -> Dict[str, Any]:
        try:
            return agent_orchestrator.execute_approved(
                approval_id=approval_id,
                decided_by=body.decided_by,
                note=body.note,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @api.post("/approvals/{approval_id}/reject")
    def reject(approval_id: str, body: DecisionBody) -> Dict[str, Any]:
        try:
            req = agent_orchestrator.gate.reject(
                approval_id=approval_id,
                decided_by=body.decided_by,
                note=body.note,
            )
            return {"status": "REJECTED", "approval": asdict(req)}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    # --- Endpoints do Cenário B (Dossiê, Sandbox, MCP Direto, Ledger SHA-256) ---

    @api.get("/api/v1/sandbox/files")
    def sandbox_files(
        subpasta: str = Query(default=""),
        limite: int = Query(default=100, ge=1, le=200),
    ) -> Dict[str, Any]:
        try:
            files = sandbox.list_files(subpasta, limite)
            return {"files": files, "count": len(files)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.post("/api/v1/dossier/run")
    def run_dossier(payload: DossierRequest) -> Dict[str, Any]:
        try:
            return copilot_orchestrator.run_dossier(payload)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.post("/api/v1/mcp/invoke")
    def mcp_invoke(payload: McpInvokeBody) -> Dict[str, Any]:
        try:
            return copilot_orchestrator.invoke_mcp_tool(payload.server, payload.tool, payload.arguments)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/api/v1/ledger")
    def get_ledger(limit: int = Query(default=100, ge=1, le=500)) -> Dict[str, Any]:
        blocks = ledger.list_blocks(limit=limit)
        return {"blocks": blocks, "count": len(blocks)}

    @api.get("/api/v1/ledger/verify")
    def verify_ledger() -> Dict[str, Any]:
        return ledger.verify()

    return api


app = create_gateway_app()
orchestrator = app.state.agent_orchestrator
