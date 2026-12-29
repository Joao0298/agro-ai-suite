#!/usr/bin/env python3
"""CLI de validação de piloto real sobre pasta de XMLs (NF-e/CT-e) e balança (CSV/XLSX)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

_REPO_ROOT = Path(__file__).resolve().parent.parent
for _extra in (
    _REPO_ROOT / "agrolog-mcp" / "src",
    _REPO_ROOT / "agrolob-mcp" / "src",
    _REPO_ROOT / "arquivos-baixados-mcp" / "src",
    _REPO_ROOT / "agrolog-copilot" / "src",
):
    if _extra.exists() and str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from agrolog_copilot.ledger import AuditLedger
from agrolog_copilot.orchestrator import (
    AgroLogCopilotOrchestrator,
    DossierRequest,
    render_dossier_html,
)
from agrolog_mcp.xml_parser import extrair_documento_fiscal_xml
from arquivos_baixados_mcp.sandbox import DownloadsSandbox


def _discover_inputs(sandbox_dir: Path) -> tuple[str | None, str | None, str | None]:
    nfe_rel: str | None = None
    cte_rel: str | None = None
    wb_rel: str | None = None

    for item in sorted(sandbox_dir.iterdir(), key=lambda p: p.name.casefold()):
        if not item.is_file():
            continue
        suffix = item.suffix.lower()
        if suffix == ".xml" and (nfe_rel is None or cte_rel is None):
            try:
                parsed = extrair_documento_fiscal_xml(item.read_text(encoding="utf-8-sig", errors="replace"))
                doc_type = parsed.get("document_type")
                if doc_type == "nfe" and nfe_rel is None:
                    nfe_rel = item.name
                elif doc_type == "cte" and cte_rel is None:
                    cte_rel = item.name
            except Exception:
                continue
        elif suffix in {".csv", ".xlsx"} and wb_rel is None:
            wb_rel = item.name

    return nfe_rel, cte_rel, wb_rel


def run_pilot(
    input_dir: Path,
    *,
    output_dir: Path | None = None,
    lote_prefix: str = "PILOTO",
    porto_id: str = "paranagua",
    fob_usd: float = 435.0,
    cambio: float = 5.65,
    contrato_perfil: str = "padrao_exportacao_soja",
) -> dict:
    if not input_dir.is_dir():
        raise FileNotFoundError(f"Diretório de entrada não encontrado: {input_dir}")

    with tempfile.TemporaryDirectory(prefix="agrolog_pilot_") as tmp:
        tmp_path = Path(tmp)
        sb_dir = tmp_path / "sandbox"
        sb_dir.mkdir(parents=True, exist_ok=True)
        copied = 0
        for item in sorted(input_dir.iterdir()):
            if item.is_file() and item.suffix.lower() in {".xml", ".csv", ".xlsx"}:
                shutil.copy2(item, sb_dir / item.name)
                copied += 1

        if copied == 0:
            raise ValueError(f"Nenhum arquivo .xml/.csv/.xlsx encontrado em {input_dir}")

        nfe_rel, cte_rel, wb_rel = _discover_inputs(sb_dir)
        ledger_path = tmp_path / "pilot_ledger.jsonl"
        ledger = AuditLedger(ledger_path)
        orch = AgroLogCopilotOrchestrator(DownloadsSandbox(sb_dir), ledger)

        lote_id = f"{lote_prefix}-001"
        dossier = orch.run_dossier(
            DossierRequest(
                lote_id=lote_id,
                nfe_relative_path=nfe_rel,
                cte_relative_path=cte_rel,
                weighbill_relative_path=wb_rel,
                contrato_perfil=contrato_perfil,
                porto_id=porto_id,
                fob_usd_tonelada=fob_usd,
                cambio_brl_usd=cambio,
                registrar_no_ledger=True,
            )
        )
        verification = ledger.verify()

        exported_files: dict[str, str] = {}
        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)
            json_path = output_dir / f"{lote_id}.json"
            html_path = output_dir / f"{lote_id}.html"
            json_path.write_text(json.dumps(dossier, ensure_ascii=False, indent=2), encoding="utf-8")
            html_path.write_text(render_dossier_html(dossier), encoding="utf-8")
            exported_files = {"json": str(json_path), "html": str(html_path)}

        return {
            "status": "ok" if verification["valid"] else "ledger_invalid",
            "lote_id": lote_id,
            "files_copied": copied,
            "detected_inputs": {"nfe": nfe_rel, "cte": cte_rel, "weighbill": wb_rel},
            "peso_liquido_kg": (dossier.get("romaneio") or {}).get("peso_liquido_kg"),
            "paridade_liquida_brl_saca": (dossier.get("paridade_exportacao") or {}).get("paridade_liquida_brl_saca"),
            "alerts_count": len(dossier.get("alerts") or []),
            "ledger_verify": verification,
            "exported_files": exported_files,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validação de piloto AgroLog OS sobre XMLs/balança reais.")
    parser.add_argument("--input-dir", required=True, type=Path, help="Pasta contendo arquivos .xml, .csv ou .xlsx")
    parser.add_argument("--output-dir", type=Path, default=None, help="Pasta opcional para exportar dossiê HTML/JSON")
    parser.add_argument("--lote-prefix", default="PILOTO", help="Prefixo do ID do lote gerado")
    parser.add_argument("--porto", default="paranagua", help="Porto destino")
    parser.add_argument("--fob-usd", type=float, default=435.0, help="Preço FOB USD/t")
    parser.add_argument("--cambio", type=float, default=5.65, help="Taxa BRL/USD manual")
    parser.add_argument("--perfil", default="padrao_exportacao_soja", help="Perfil contratual de romaneio")
    args = parser.parse_args(argv)

    summary = run_pilot(
        args.input_dir,
        output_dir=args.output_dir,
        lote_prefix=args.lote_prefix,
        porto_id=args.porto,
        fob_usd=args.fob_usd,
        cambio=args.cambio,
        contrato_perfil=args.perfil,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
