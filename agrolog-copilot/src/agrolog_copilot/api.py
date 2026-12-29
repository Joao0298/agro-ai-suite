"""FastAPI backend for AgroLog Copilot (Scenario B)."""

from __future__ import annotations

import os
import secrets
import shutil
from pathlib import Path
from typing import Any, Callable

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from arquivos_baixados_mcp.sandbox import DownloadsSandbox

from .ledger import AuditLedger
from .orchestrator import AgroLogCopilotOrchestrator, DossierRequest

PKG_DIR = Path(__file__).resolve().parent
STATIC_DIR = PKG_DIR / "static"
SAMPLES_DIR = PKG_DIR.parent.parent / "samples"


class McpInvokeRequest(BaseModel):
    server: str = Field(min_length=1)
    tool: str = Field(min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)


def _seed_default_sandbox(target_dir: Path) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    if SAMPLES_DIR.exists() and not any(target_dir.iterdir()):
        for sample in SAMPLES_DIR.glob("*.xml"):
            shutil.copy2(sample, target_dir / sample.name)


def create_app(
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
        resolved_downloads = PKG_DIR.parent.parent / "data" / "sandbox"
        _seed_default_sandbox(resolved_downloads)

    env_ledger = os.getenv("AGROLOG_LEDGER_PATH")
    if ledger_path is not None:
        resolved_ledger = Path(ledger_path)
    elif env_ledger:
        resolved_ledger = Path(env_ledger)
    else:
        resolved_ledger = PKG_DIR.parent.parent / "data" / "audit_ledger.jsonl"

    sandbox = DownloadsSandbox(resolved_downloads)
    ledger = AuditLedger(resolved_ledger)
    orchestrator = AgroLogCopilotOrchestrator(
        sandbox,
        ledger,
        ptax_fetcher=ptax_fetcher,
        weather_fetcher=weather_fetcher,
    )

    app = FastAPI(
        title="AgroLog Copilot API",
        version="0.1.0",
        description="Camada de copiloto e orquestração MCP determinística sobre documentos fiscais agrícolas.",
    )
    app.state.sandbox = sandbox
    app.state.ledger = ledger
    app.state.orchestrator = orchestrator

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        html_file = STATIC_DIR / "index.html"
        if not html_file.exists():
            raise HTTPException(status_code=404, detail="UI static/index.html not found")
        nonce = secrets.token_urlsafe(16)
        rendered = html_file.read_text(encoding="utf-8").replace("__CSP_NONCE__", nonce)
        headers = {
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "same-origin",
            "X-Frame-Options": "SAMEORIGIN",
            "Content-Security-Policy": (
                f"default-src 'self'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; "
                "connect-src 'self'; img-src 'self' data:; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'self'; form-action 'self'"
            ),
        }
        return HTMLResponse(rendered, headers=headers)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "agrolog-copilot",
            "version": "0.1.0",
            "sandbox_files": len(sandbox.list_files()),
            "ledger_blocks": len(ledger.list_blocks(limit=10_000)),
        }

    @app.get("/api/v1/sandbox/files")
    def sandbox_files(
        subpasta: str = Query(default=""),
        limite: int = Query(default=100, ge=1, le=200),
    ) -> dict[str, Any]:
        try:
            files = sandbox.list_files(subpasta, limite)
            return {"files": files, "count": len(files)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/dossier/run")
    def run_dossier(payload: DossierRequest) -> dict[str, Any]:
        try:
            return orchestrator.run_dossier(payload)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/mcp/invoke")
    def mcp_invoke(payload: McpInvokeRequest) -> dict[str, Any]:
        try:
            return orchestrator.invoke_mcp_tool(payload.server, payload.tool, payload.arguments)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/ledger")
    def get_ledger(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
        blocks = ledger.list_blocks(limit=limit)
        return {"blocks": blocks, "count": len(blocks)}

    @app.get("/api/v1/ledger/verify")
    def verify_ledger() -> dict[str, Any]:
        return ledger.verify()

    return app


app = create_app()


def main() -> None:
    host = os.getenv("AGROLOG_HOST", "127.0.0.1")
    port = int(os.getenv("AGROLOG_PORT", "8080"))
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
