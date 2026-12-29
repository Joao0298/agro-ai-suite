"""Deterministic copilot orchestrator chaining existing MCP Python modules."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import html as _html
from typing import Any, Callable

from pydantic import BaseModel, Field

from agrolob_mcp.core import (
    clima_regional_stub,
    converter_unidade_agro,
    cotacao_commodity_stub,
    estimativa_safra,
)
from agrolog_mcp.arbitrage import calcular_piso_minimo_antt, simular_arbitragem_multi_porto
from agrolog_mcp.connectors import consultar_clima_corredor, consultar_ptax_bcb
from agrolog_mcp.contracts import calcular_romaneio_contratual
from agrolog_mcp.core import (
    TaxAuditRequest,
    TaxWorkbenchAdapter,
    auditar_tributacao_lote,
    calcular_frete_porto,
    checar_janela_embarque,
    paridade_exportacao,
    registrar_romaneio_exportacao,
)
from agrolog_mcp.eudr import validar_conformidade_eudr
from agrolog_mcp.vrp_solver import solve_vrp_deterministic
from agrolog_mcp.xml_parser import extrair_documento_fiscal_xml
from arquivos_baixados_mcp.sandbox import DownloadsSandbox

from .adapters import ShadowCBSIBSTaxAdapter, read_weighbill_from_sandbox
from .ledger import AuditLedger
from .store import StoreProtocol

PORTS_MAP: dict[str, dict[str, str]] = {
    "paranagua": {"id": "paranagua", "nome": "Porto de Paranaguá", "uf": "PR", "clima_key": "paranagua_pr"},
    "santos": {"id": "santos", "nome": "Porto de Santos", "uf": "SP", "clima_key": "santos_sp"},
    "rio_grande": {"id": "rio_grande", "nome": "Porto de Rio Grande", "uf": "RS", "clima_key": "rio_grande_rs"},
    "itaqui": {"id": "itaqui", "nome": "Porto do Itaqui", "uf": "MA", "clima_key": "itaqui_ma"},
    "sao_francisco_do_sul": {
        "id": "sao_francisco_do_sul",
        "nome": "Porto de São Francisco do Sul",
        "uf": "SC",
        "clima_key": "sao_francisco_do_sul_sc",
    },
}

# OLS fitted on agrologistics-mcp HISTORICO_ENTREGAS (E001..E006):
# chuva_dias=[2,0,3,0,1,2], atraso_chuva=[1,1,2,0,1,2] -> slope=0.5, intercept=0.5
BASE_TRANSIT_DAYS: dict[str, dict[str, int]] = {
    "toledo": {"paranagua": 3, "santos": 4},
    "cascavel": {"paranagua": 2, "santos": 4},
}


def _default_cutoff_iso() -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=36)).replace(microsecond=0).isoformat()


def _predict_rain_delay_days(rain_days: int) -> float:
    return round(max(0.0, 0.5 * rain_days + 0.5), 2)


def render_dossier_html(dossier: dict[str, Any]) -> str:
    """Renderiza dossiê auditável em HTML limpo, imprimível para PDF, com selo SHA-256."""
    esc = lambda v: _html.escape("" if v is None else str(v))
    lote = esc(dossier.get("lote_id"))
    porto = esc((dossier.get("porto") or {}).get("nome"))
    rom = dossier.get("romaneio") or {}
    frete = dossier.get("frete") or {}
    par = dossier.get("paridade_exportacao") or {}
    jan = dossier.get("janela_embarque") or {}
    block = dossier.get("ledger_block") or {}
    tax = dossier.get("auditoria_tributaria_shadow") or {}
    eudr = dossier.get("eudr") or {}
    alerts_html = "".join(f"<li>{esc(a)}</li>" for a in dossier.get("alerts", []))
    steps_html = "".join(
        f"<tr><td>{esc(s.get('step'))}</td><td>{esc(s.get('server'))}</td><td>{esc(s.get('tool'))}</td><td>{esc(s.get('status'))}</td></tr>"
        for s in dossier.get("steps", [])
    )
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8" />
<title>Dossiê {lote} — AgroLog OS</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #16221c; max-width: 900px; margin: 24px auto; padding: 0 16px; line-height: 1.45; }}
  h1 {{ margin: 0 0 4px; font-size: 22px; }}
  .meta {{ color: #4b5d54; font-size: 13px; margin-bottom: 18px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; margin: 14px 0; }}
  .card {{ border: 1px solid #d0d8d3; border-radius: 8px; padding: 10px 12px; background: #f8faf9; }}
  .label {{ font-size: 11px; text-transform: uppercase; color: #4b5d54; }}
  .value {{ font-size: 16px; font-weight: 700; margin-top: 2px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 10px 0 18px; font-size: 13px; }}
  th, td {{ border: 1px solid #d0d8d3; padding: 7px 9px; text-align: left; }}
  th {{ background: #eef2ef; }}
  .seal {{ border: 2px solid #146c43; border-radius: 8px; padding: 12px; background: #e6f4ec; font-family: ui-monospace, monospace; font-size: 12px; word-break: break-all; }}
  .warn {{ background: #fff6db; border: 1px solid #e6c675; padding: 10px 14px; border-radius: 8px; }}
  @media print {{ body {{ margin: 0; }} }}
</style>
</head>
<body>
  <h1>Dossiê de Exportação — {lote}</h1>
  <div class="meta">Porto destino: {porto} | Perfil contratual: {esc(rom.get('perfil_aplicado', 'padrao_exportacao_soja'))} | Revisão humana obrigatória: {'SIM' if dossier.get('human_approval_required') else 'NÃO'}</div>
  <div class="grid">
    <div class="card"><div class="label">Peso Líquido</div><div class="value">{esc(rom.get('peso_liquido_kg'))} kg</div></div>
    <div class="card"><div class="label">Frete Total</div><div class="value">R$ {esc(frete.get('custo_total_brl'))}</div></div>
    <div class="card"><div class="label">Paridade Líquida</div><div class="value">R$ {esc(par.get('paridade_liquida_brl_saca'))}/sc</div></div>
    <div class="card"><div class="label">Janela Embarque</div><div class="value">{esc(jan.get('status'))}</div></div>
  </div>
  {f'<div class="warn"><strong>Alertas ({len(dossier.get("alerts", []))}):</strong><ul>{alerts_html}</ul></div>' if alerts_html else ''}
  <h2>Auditoria Tributária (Shadow Mode)</h2>
  <p>Regime: {esc(tax.get('regime'))} | CBS shadow: R$ {esc(tax.get('estimativa_shadow_cbs_brl', 0))} | IBS shadow: R$ {esc(tax.get('estimativa_shadow_ibs_brl', 0))} (não vinculante, blocking={esc(tax.get('blocking'))}).</p>
  {f'<h2>Conformidade EUDR (Pré-DDS)</h2><p>CAR: {esc(eudr.get("car_code"))} | Status: {esc(eudr.get("status"))} | Hash DDS: <code>{esc(eudr.get("dds_hash_sha256"))}</code> (verificação satelital oficial pendente).</p>' if eudr else ''}
  <h2>Rastreabilidade de Execução (MCP Trace)</h2>
  <table><thead><tr><th>#</th><th>Servidor</th><th>Tool</th><th>Status</th></tr></thead><tbody>{steps_html}</tbody></table>
  <div class="seal">
    <strong>SELO DE INTEGRIDADE SHA-256 (AuditLedger)</strong><br/>
    Bloco: #{esc(block.get('index', 'N/A'))} | Hash: {esc(block.get('hash', 'não registrado'))}<br/>
    PrevHash: {esc(block.get('prev_hash', 'N/A'))}
  </div>
</body>
</html>"""


def build_eudr_traces_package_zip(
    dossier: dict[str, Any],
    geojson_geometry: dict[str, Any] | None = None,
) -> bytes:
    """Empacota dossiê EUDR (manifest TRACES NT, GeoJSON RFC 7946, JSON/HTML e SHA256SUMS) em ZIP."""
    import hashlib
    import io
    import json
    import zipfile

    eudr = dossier.get("eudr") or {}
    lote_id = str(dossier.get("lote_id") or "LOTE")
    block = dossier.get("ledger_block") or {}
    geometry = geojson_geometry or eudr.get("geojson_geometry") or {
        "type": "Polygon",
        "coordinates": [],
    }

    manifest = {
        "standard": "EU_EUDR_2023_1115_PRE_DDS",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "lote_id": lote_id,
        "car_code": eudr.get("car_code"),
        "cultura": eudr.get("cultura", "soja"),
        "eudr_cutoff_date": eudr.get("eudr_cutoff_date", "2020-12-31"),
        "status": eudr.get("status", "pendente_validacao_eudr"),
        "dds_hash_sha256": eudr.get("dds_hash_sha256"),
        "official_satellite_verified": bool(eudr.get("official_satellite_verified", False)),
        "ledger_block_index": block.get("index"),
        "ledger_block_hash": block.get("hash"),
        "human_approval_required": bool(dossier.get("human_approval_required", True)),
        "note": "Pacote pré-DDS gerado pelo AgroLog OS para revisão e submissão humana no EU TRACES NT.",
    }

    feature_collection = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "lote_id": lote_id,
                    "car_code": eudr.get("car_code"),
                    "cultura": eudr.get("cultura", "soja"),
                    "area_ha_estimada": eudr.get("area_ha_estimada"),
                    "area_ha_declarada": eudr.get("area_ha_declarada"),
                    "status": eudr.get("status"),
                    "official_satellite_verified": bool(eudr.get("official_satellite_verified", False)),
                },
                "geometry": geometry,
            }
        ],
    }

    files: dict[str, bytes] = {
        "manifest_traces_nt.json": json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        "geometry.geojson": json.dumps(feature_collection, ensure_ascii=False, indent=2).encode("utf-8"),
        "dossier.json": json.dumps(dossier, ensure_ascii=False, indent=2).encode("utf-8"),
        "dossier.html": render_dossier_html(dossier).encode("utf-8"),
    }
    sums_lines = [
        f"{hashlib.sha256(content).hexdigest()}  {filename}"
        for filename, content in sorted(files.items())
    ]
    files["SHA256SUMS.txt"] = ("\n".join(sums_lines) + "\n").encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for filename, content in sorted(files.items()):
            zf.writestr(filename, content)
    return buf.getvalue()


class DossierRequest(BaseModel):
    lote_id: str = Field(min_length=1, max_length=64)
    nfe_relative_path: str | None = None
    nfe_xml: str | None = None
    cte_relative_path: str | None = None
    cte_xml: str | None = None
    weighbill_relative_path: str | None = None
    contrato_perfil: str = "padrao_exportacao_soja"
    avariados_percentual: float = Field(default=0.0, ge=0, le=100)
    eudr_input: dict[str, Any] | None = None
    porto_id: str = "paranagua"
    fob_usd_tonelada: float = Field(gt=0)
    cambio_brl_usd: float | None = Field(default=None, gt=0)
    use_live_ptax: bool = False
    use_live_weather: bool = False
    frete_brl_override: float | None = Field(default=None, ge=0)
    pedagio_brl: float = Field(default=0.0, ge=0)
    estadia_brl: float = Field(default=0.0, ge=0)
    outros_custos_origem_brl_tonelada: float = Field(default=0.0, ge=0)
    umidade_percentual: float | None = Field(default=None, ge=0, le=100)
    impureza_percentual: float | None = Field(default=None, ge=0, le=100)
    cutoff_iso: str = Field(default_factory=_default_cutoff_iso)
    booking_confirmado: bool = True
    documentos_pendentes: list[str] = Field(default_factory=list)
    regime_tributario: str = "cbs_ibs_ativo_revisar_tabela"
    registrar_no_ledger: bool = True


def _first_not_none(*values: Any, default: Any = None) -> Any:
    for val in values:
        if val is not None:
            return val
    return default


class AgroLogCopilotOrchestrator:
    """Orchestrates deterministic MCP tools over existing NF-e/CT-e XMLs."""

    def __init__(
        self,
        sandbox: DownloadsSandbox,
        ledger: AuditLedger,
        *,
        store: StoreProtocol | None = None,
        tax_adapter: TaxWorkbenchAdapter | None = None,
        ptax_fetcher: Callable[[str, float], dict[str, Any]] | None = None,
        weather_fetcher: Callable[[str, float], dict[str, Any]] | None = None,
    ) -> None:
        self.sandbox = sandbox
        self.ledger = ledger
        self.store = store
        self.tax_adapter = tax_adapter or ShadowCBSIBSTaxAdapter()
        self.ptax_fetcher = ptax_fetcher
        self.weather_fetcher = weather_fetcher

    def _read_sandbox_xml(self, relative_path: str) -> str:
        path = self.sandbox.resolve(relative_path, must_exist=True)
        self.sandbox.validate_file(path)
        if path.suffix.lower() != ".xml":
            raise ValueError(f"Expected .xml file, got {path.suffix.lower()}")
        return path.read_text(encoding="utf-8-sig", errors="replace")

    def run_dossier(self, req: DossierRequest, *, tenant_id: str = "default") -> dict[str, Any]:
        steps: list[dict[str, Any]] = []
        alerts: list[str] = []
        human_reasons: list[str] = []

        porto = PORTS_MAP.get(req.porto_id.strip().lower())
        if porto is None:
            raise ValueError(f"Unsupported porto_id '{req.porto_id}'. Allowed: {', '.join(sorted(PORTS_MAP))}")

        # Step 1: Load XMLs from sandbox (or inline payload)
        nfe_xml = req.nfe_xml
        cte_xml = req.cte_xml
        loaded_sources: dict[str, str] = {}
        if not nfe_xml and req.nfe_relative_path:
            nfe_xml = self._read_sandbox_xml(req.nfe_relative_path)
            loaded_sources["nfe"] = f"sandbox:{req.nfe_relative_path}"
        elif nfe_xml:
            loaded_sources["nfe"] = "inline_xml"

        if not cte_xml and req.cte_relative_path:
            cte_xml = self._read_sandbox_xml(req.cte_relative_path)
            loaded_sources["cte"] = f"sandbox:{req.cte_relative_path}"
        elif cte_xml:
            loaded_sources["cte"] = "inline_xml"

        steps.append({
            "step": 1,
            "server": "arquivos-baixados-mcp",
            "tool": "resolve_xml_inputs",
            "status": "ok" if loaded_sources else "skipped",
            "output": {"loaded_sources": loaded_sources},
        })

        # Step 2: Parse NF-e and CT-e XML safely
        nfe_data: dict[str, Any] | None = None
        cte_data: dict[str, Any] | None = None
        if nfe_xml:
            nfe_data = extrair_documento_fiscal_xml(nfe_xml)
            if nfe_data["document_type"] != "nfe":
                raise ValueError("nfe input did not parse as NF-e")
            for w in nfe_data.get("validation_warnings", []):
                alerts.append(f"NF-e: {w}")
            human_reasons.append("Extração NF-e XML exige revisão humana")
        if cte_xml:
            cte_data = extrair_documento_fiscal_xml(cte_xml)
            if cte_data["document_type"] != "cte":
                raise ValueError("cte input did not parse as CT-e")
            for w in cte_data.get("validation_warnings", []):
                alerts.append(f"CT-e: {w}")
            human_reasons.append("Extração CT-e XML exige revisão humana")

        steps.append({
            "step": 2,
            "server": "agrolog-mcp",
            "tool": "extrair_documento_fiscal_xml",
            "status": "ok" if (nfe_data or cte_data) else "skipped",
            "output": {"nfe": nfe_data, "cte": cte_data},
        })

        # Cross-check weight & moisture from documents
        peso_bruto_kg = float(
            _first_not_none(
                nfe_data.get("peso_bruto_kg") if nfe_data else None,
                cte_data.get("peso_kg") if cte_data else None,
                default=38_000.0,
            )
        )
        nfe_meta = (nfe_data or {}).get("metadados_romaneio", {})
        umidade_pct = (
            req.umidade_percentual
            if req.umidade_percentual is not None
            else (nfe_meta.get("umidade_percentual") if nfe_meta.get("umidade_percentual") is not None else 14.0)
        )
        impureza_pct = (
            req.impureza_percentual
            if req.impureza_percentual is not None
            else (nfe_meta.get("impureza_percentual") if nfe_meta.get("impureza_percentual") is not None else 1.0)
        )

        # Optional weighbill CSV/XLSX from sandbox
        weighbill_meta: dict[str, Any] = {}
        if req.weighbill_relative_path:
            weighbill_meta = read_weighbill_from_sandbox(self.sandbox, req.weighbill_relative_path)
            loaded_sources["weighbill"] = f"sandbox:{req.weighbill_relative_path}"
            if weighbill_meta.get("peso_bruto_kg") is not None:
                peso_bruto_kg = float(weighbill_meta["peso_bruto_kg"])
            if req.umidade_percentual is None and weighbill_meta.get("umidade_percentual") is not None:
                umidade_pct = float(weighbill_meta["umidade_percentual"])
            if req.impureza_percentual is None and weighbill_meta.get("impureza_percentual") is not None:
                impureza_pct = float(weighbill_meta["impureza_percentual"])

        avariados_pct = (
            float(weighbill_meta["avariados_percentual"])
            if req.avariados_percentual == 0.0 and weighbill_meta.get("avariados_percentual") is not None
            else req.avariados_percentual
        )

        # Cross-document divergence check
        if nfe_data and cte_data and nfe_data.get("peso_bruto_kg") and cte_data.get("peso_kg"):
            diff_kg = abs(nfe_data["peso_bruto_kg"] - cte_data["peso_kg"])
            if diff_kg > 100:
                alerts.append(
                    f"Divergência de peso entre NF-e ({nfe_data['peso_bruto_kg']} kg) e CT-e ({cte_data['peso_kg']} kg): diferença de {diff_kg:.1f} kg."
                )
                human_reasons.append("Divergência de peso NF-e vs CT-e")

        if umidade_pct > 14.0:
            alerts.append(f"Umidade acima do padrão ({umidade_pct:.1f}% > 14,0%): risco pós-colheita e quebra técnica.")
            human_reasons.append("Umidade acima de 14%")

        # Step 3: Contractual weighbill shrink calculation
        romaneio = {
            "lote_id": req.lote_id,
            "persisted_to_tms": False,
            **calcular_romaneio_contratual(
                peso_bruto_kg,
                umidade_pct,
                impureza_pct,
                avariados_percentual=avariados_pct,
                perfil=req.contrato_perfil,
            ),
        }
        if romaneio.get("alerta_critico"):
            alerts.append(
                f"Umidade crítica no perfil '{romaneio['perfil_aplicado']}': fator escalonado aplicado."
            )
        human_reasons.append("Fórmula de romaneio requer validação contratual")
        steps.append({
            "step": 3,
            "server": "agrolog-mcp",
            "tool": "calcular_romaneio_contratual",
            "status": "ok",
            "output": romaneio,
        })

        # Step 4: Port freight calculation
        peso_toneladas = max(0.001, peso_bruto_kg / 1000.0)
        frete_brl = (
            req.frete_brl_override
            if req.frete_brl_override is not None
            else ((cte_data.get("valor_frete_brl") if cte_data else None) or 0.0)
        )
        frete_source = (
            "caller_override"
            if req.frete_brl_override is not None
            else ("cte_xml" if (cte_data and cte_data.get("valor_frete_brl") is not None) else "not_provided")
        )
        if frete_source == "not_provided":
            alerts.append("Valor de frete não encontrado no CT-e nem informado pelo chamador; assumido R$ 0,00.")
        frete = {
            "lote_id": req.lote_id,
            "source": frete_source,
            "live_quote": False,
            **calcular_frete_porto(peso_toneladas, frete_brl, req.pedagio_brl, req.estadia_brl),
        }
        steps.append({
            "step": 4,
            "server": "agrolog-mcp",
            "tool": "calcular_frete_porto",
            "status": "ok",
            "output": frete,
        })

        # Step 5: FX (optional live PTAX) & FOB export parity
        ptax_info: dict[str, Any]
        cambio_usado: float | None = req.cambio_brl_usd
        caller_fx_overridden = False
        if req.use_live_ptax and cambio_usado is None:
            ptax_info = consultar_ptax_bcb(allow_live=True, fetcher=self.ptax_fetcher)
            if ptax_info.get("status") == "ok" and ptax_info.get("cambio_brl_usd"):
                cambio_usado = float(ptax_info["cambio_brl_usd"])
            else:
                alerts.append("PTAX BCB indisponível no momento; informe cambio_brl_usd manualmente para calcular paridade.")
                human_reasons.append("Câmbio PTAX indisponível")
        elif req.use_live_ptax and cambio_usado is not None:
            ptax_info = consultar_ptax_bcb(allow_live=True, fetcher=self.ptax_fetcher)
            if ptax_info.get("status") == "ok" and ptax_info.get("cambio_brl_usd"):
                cambio_usado = float(ptax_info["cambio_brl_usd"])
                caller_fx_overridden = True
                alerts.append(
                    f"PTAX BCB live ({cambio_usado:.4f}) substituiu o câmbio manual informado ({req.cambio_brl_usd:.4f})."
                )
            else:
                alerts.append("PTAX BCB indisponível; usando cambio_brl_usd fornecido pelo chamador (não live).")
        else:
            ptax_info = consultar_ptax_bcb(allow_live=False, fetcher=self.ptax_fetcher)

        custos_origem_t = frete["custo_brl_tonelada"] + req.outros_custos_origem_brl_tonelada
        paridade: dict[str, Any]
        if cambio_usado is not None:
            paridade = {
                "lote_id": req.lote_id,
                "source": ptax_info["source"] if ptax_info.get("status") == "ok" else "caller_supplied_values",
                "cambio_brl_usd_utilizado": cambio_usado,
                "ptax_status": ptax_info["status"],
                **paridade_exportacao(req.fob_usd_tonelada, cambio_usado, custos_origem_t),
            }
            if caller_fx_overridden:
                paridade["caller_fx_overridden"] = True
                paridade["caller_fx_brl_usd"] = req.cambio_brl_usd
            if ptax_info.get("status") == "ok":
                paridade["live_market_data"] = True
            paridade_status = "ok"
        else:
            paridade = {
                "lote_id": req.lote_id,
                "status": "missing_fx_rate",
                "ptax_status": ptax_info["status"],
                "live_market_data": False,
                "paridade_liquida_brl_tonelada": None,
                "paridade_liquida_brl_saca": None,
            }
            paridade_status = "incomplete"

        steps.append({
            "step": 5,
            "server": "agrolog-mcp",
            "tool": "consultar_ptax_bcb + paridade_exportacao",
            "status": paridade_status,
            "output": {"ptax": ptax_info, "paridade": paridade},
        })

        # Step 6: Corridor weather (optional live Open-Meteo) + rain delay estimate
        weather_info = consultar_clima_corredor(
            porto["clima_key"],
            dias=5,
            allow_live=req.use_live_weather,
            fetcher=self.weather_fetcher,
        )
        origem_mun = ((nfe_data or {}).get("emitente", {}).get("municipio") or (cte_data or {}).get("origem", {}).get("municipio") or "Toledo").lower()
        origem_key = "cascavel" if "cascavel" in origem_mun else "toledo"
        base_days = BASE_TRANSIT_DAYS.get(origem_key, {}).get(porto["id"], 3)
        if weather_info.get("status") == "ok" and weather_info.get("dias_chuva_previstos") is not None:
            rain_days = int(weather_info["dias_chuva_previstos"])
            delay_days = _predict_rain_delay_days(rain_days)
            previsao_prazo = {
                "origem_referencia": origem_key.title(),
                "destino_referencia": porto["nome"],
                "dias_base": base_days,
                "dias_chuva_previstos": rain_days,
                "atraso_estimado_dias": delay_days,
                "dias_totais_estimados": round(base_days + delay_days, 2),
                "modelo": "OLS(agrologistics-mcp E001..E006: 0.5*chuva + 0.5)",
                "live_weather_data": True,
            }
        else:
            previsao_prazo = {
                "origem_referencia": origem_key.title(),
                "destino_referencia": porto["nome"],
                "dias_base": base_days,
                "dias_chuva_previstos": None,
                "atraso_estimado_dias": None,
                "dias_totais_estimados": base_days,
                "modelo": "baseline_sem_previsao_clima",
                "live_weather_data": False,
            }
        steps.append({
            "step": 6,
            "server": "agrolog-mcp + agrologistics-mcp",
            "tool": "consultar_clima_corredor + prever_prazo",
            "status": "ok" if weather_info.get("status") == "ok" else "offline_or_skipped",
            "output": {"clima": weather_info, "previsao_prazo": previsao_prazo},
        })

        # Step 7: Shipping window check
        janela = {
            "lote_id": req.lote_id,
            "carrier_connected": False,
            **checar_janela_embarque(req.cutoff_iso, req.booking_confirmado, req.documentos_pendentes),
        }
        if not janela["pronto_para_revisao_operacional"]:
            alerts.append(f"Janela de embarque com pendência: {janela['status']}.")
        human_reasons.append("Confirmação humana obrigatória para embarque")
        steps.append({
            "step": 7,
            "server": "agrolog-mcp",
            "tool": "checar_janela_embarque",
            "status": "ok",
            "output": janela,
        })

        # Step 8: Non-blocking shadow tax audit
        valor_lote_brl = _first_not_none(
            nfe_data.get("valor_total_brl") if nfe_data else None,
            cte_data.get("valor_carga_brl") if cte_data else None,
            default=round(req.fob_usd_tonelada * (cambio_usado or 0.0) * peso_toneladas, 2),
        )
        data_op = ((nfe_data or {}).get("data_emissao") or datetime.now(timezone.utc).isoformat())[:10]
        tax_audit = auditar_tributacao_lote(
            TaxAuditRequest(
                lote_id=req.lote_id,
                data_operacao_iso=data_op,
                regime=req.regime_tributario,
                valor_brl=float(valor_lote_brl),
                origem_dados="agrolog-copilot",
            ),
            adapter=self.tax_adapter,
        )
        steps.append({
            "step": 8,
            "server": "agrolog-mcp",
            "tool": "auditar_tributacao_lote",
            "status": "shadow_only",
            "output": tax_audit,
        })

        # Optional EUDR validation (only appended to steps when eudr_input is provided)
        eudr_result: dict[str, Any] | None = None
        if req.eudr_input:
            eudr_result = validar_conformidade_eudr(
                car_code=str(req.eudr_input.get("car_code", "")),
                geojson_geometry=req.eudr_input.get("geojson_geometry") or {},
                area_ha_declarada=req.eudr_input.get("area_ha_declarada"),
                data_producao_iso=req.eudr_input.get("data_producao_iso"),
                cultura=str(req.eudr_input.get("cultura", "soja")),
                lote_id=req.lote_id,
            )
            eudr_result["geojson_geometry"] = req.eudr_input.get("geojson_geometry") or {}
            if not eudr_result.get("compliant_geometry"):
                alerts.extend([f"EUDR: {e}" for e in eudr_result.get("errors", [])])
            human_reasons.append("Pré-DDS EUDR exige verificação satelital oficial e revisão humana")
            steps.append({
                "step": len(steps) + 1,
                "server": "agrolog-mcp",
                "tool": "validar_conformidade_eudr",
                "status": "ok" if eudr_result.get("compliant_geometry") else "non_compliant",
                "output": eudr_result,
            })

        human_approval_required = bool(human_reasons or alerts)
        ledger_payload = {
            "porto_id": porto["id"],
            "peso_liquido_kg": romaneio["peso_liquido_kg"],
            "paridade_liquida_brl_saca": paridade.get("paridade_liquida_brl_saca"),
            "custo_total_frete_brl": frete["custo_total_brl"],
            "janela_status": janela["status"],
            "human_approval_required": human_approval_required,
            "alert_count": len(alerts),
            "nfe_numero": nfe_data.get("numero_nf") if nfe_data else None,
            "cte_numero": cte_data.get("numero_ct") if cte_data else None,
            "eudr_dds_hash": eudr_result.get("dds_hash_sha256") if eudr_result else None,
        }

        ledger_block: dict[str, Any] | None = None
        if req.registrar_no_ledger:
            ledger_block = self.ledger.append(
                req.lote_id,
                "dossier_generated",
                ledger_payload,
                tenant_id=tenant_id,
            )
            steps.append({
                "step": len(steps) + 1,
                "server": "agrolog-copilot",
                "tool": "audit_ledger.append",
                "status": "ok",
                "output": ledger_block,
            })

        result = {
            "lote_id": req.lote_id,
            "porto": porto,
            "loaded_sources": loaded_sources,
            "romaneio": romaneio,
            "frete": frete,
            "paridade_exportacao": paridade,
            "clima_e_prazo": {"clima": weather_info, "previsao_prazo": previsao_prazo},
            "janela_embarque": janela,
            "auditoria_tributaria_shadow": tax_audit,
            "eudr": eudr_result,
            "alerts": alerts,
            "human_approval_required": human_approval_required,
            "human_review_reasons": list(dict.fromkeys(human_reasons)),
            "ledger_block": ledger_block,
            "tenant_id": tenant_id,
            "steps": steps,
        }
        if self.store is not None:
            self.store.save_dossier(result, tenant_id=tenant_id)
        return result

    def invoke_mcp_tool(
        self,
        server: str,
        tool: str,
        arguments: dict[str, Any],
        *,
        allow_mutations: bool = True,
    ) -> dict[str, Any]:
        """Allowlisted local dispatcher invoking real Python MCP module functions."""
        s = server.strip().lower()
        t = tool.strip()
        args = arguments or {}

        if s == "agrolog-mcp":
            if t == "paridade_exportacao":
                return {
                    "server": s, "tool": t, "source": "caller_supplied_values",
                    "result": paridade_exportacao(
                        args["fob_usd_tonelada"],
                        args["cambio_brl_usd"],
                        args.get("custos_origem_brl_tonelada", 0),
                        args.get("kg_por_saca", 60),
                    ),
                }
            if t == "calcular_frete_porto":
                return {
                    "server": s, "tool": t, "source": "caller_supplied_values",
                    "result": calcular_frete_porto(
                        args["peso_toneladas"],
                        args["frete_brl"],
                        args.get("pedagio_brl", 0),
                        args.get("estadia_brl", 0),
                        args.get("kg_por_saca", 60),
                    ),
                }
            if t == "registrar_romaneio_exportacao":
                return {
                    "server": s, "tool": t, "persisted_to_tms": False,
                    "result": registrar_romaneio_exportacao(
                        args["peso_bruto_kg"],
                        args["umidade_percentual"],
                        args["impureza_percentual"],
                        args.get("umidade_base_percentual", 14),
                        args.get("impureza_base_percentual", 1),
                        args.get("kg_por_saca", 60),
                    ),
                }
            if t == "checar_janela_embarque":
                return {
                    "server": s, "tool": t, "carrier_connected": False,
                    "result": checar_janela_embarque(
                        args["cutoff_iso"],
                        args["booking_confirmado"],
                        args.get("documentos_pendentes"),
                        args.get("agora_iso"),
                    ),
                }
            if t == "auditar_tributacao_lote":
                return {
                    "server": s, "tool": t, "mode": "shadow",
                    "result": auditar_tributacao_lote(
                        TaxAuditRequest(
                            lote_id=args["lote_id"],
                            data_operacao_iso=args["data_operacao_iso"],
                            regime=args["regime"],
                            valor_brl=float(args["valor_brl"]),
                        ),
                        adapter=self.tax_adapter,
                    ),
                }
            if t == "extrair_documento_fiscal_xml":
                return {
                    "server": s, "tool": t,
                    "result": extrair_documento_fiscal_xml(args["xml_content"]),
                }
            if t == "calcular_romaneio_contratual":
                return {
                    "server": s, "tool": t, "persisted_to_tms": False,
                    "result": calcular_romaneio_contratual(
                        args["peso_bruto_kg"],
                        args["umidade_percentual"],
                        args["impureza_percentual"],
                        args.get("avariados_percentual", 0.0),
                        args.get("perfil", "padrao_exportacao_soja"),
                        args.get("regras_custom"),
                        args.get("kg_por_saca", 60.0),
                    ),
                }
            if t == "validar_conformidade_eudr":
                return {
                    "server": s, "tool": t,
                    "result": validar_conformidade_eudr(
                        car_code=args["car_code"],
                        geojson_geometry=args["geojson_geometry"],
                        area_ha_declarada=args.get("area_ha_declarada"),
                        data_producao_iso=args.get("data_producao_iso"),
                        cultura=args.get("cultura", "soja"),
                        lote_id=args.get("lote_id", "LOTE-EUDR"),
                    ),
                }
            if t == "consultar_ptax_bcb":
                return {
                    "server": s, "tool": t,
                    "result": consultar_ptax_bcb(
                        args.get("data_iso"),
                        allow_live=bool(args.get("allow_live", False)),
                        fetcher=self.ptax_fetcher,
                    ),
                }
            if t == "consultar_clima_corredor":
                return {
                    "server": s, "tool": t,
                    "result": consultar_clima_corredor(
                        args["regiao"],
                        int(args.get("dias", 5)),
                        allow_live=bool(args.get("allow_live", False)),
                        fetcher=self.weather_fetcher,
                    ),
                }
            if t == "calcular_piso_minimo_antt":
                return {
                    "server": s, "tool": t,
                    "result": calcular_piso_minimo_antt(
                        distancia_km=float(args["distancia_km"]),
                        eixos=int(args.get("eixos", 9)),
                        retorno_vazio=bool(args.get("retorno_vazio", False)),
                    ),
                }
            if t == "simular_arbitragem_multi_porto":
                return {
                    "server": s, "tool": t,
                    "result": simular_arbitragem_multi_porto(
                        origem=str(args["origem"]),
                        peso_bruto_kg=float(args["peso_bruto_kg"]),
                        umidade_percentual=float(args["umidade_percentual"]),
                        impureza_percentual=float(args.get("impureza_percentual", 1.0)),
                        fob_usd_tonelada=float(args["fob_usd_tonelada"]),
                        cambio_brl_usd=float(args["cambio_brl_usd"]) if args.get("cambio_brl_usd") is not None else None,
                        avariados_percentual=float(args.get("avariados_percentual", 0.0)),
                        contrato_perfil=str(args.get("contrato_perfil", "padrao_exportacao_soja")),
                        eixos=int(args.get("eixos", 9)),
                        retorno_vazio=bool(args.get("retorno_vazio", False)),
                        frete_override_por_porto=args.get("frete_override_por_porto"),
                        fob_premio_por_porto_usd=args.get("fob_premio_por_porto_usd"),
                        use_live_ptax=bool(args.get("use_live_ptax", False)),
                        use_live_weather=bool(args.get("use_live_weather", False)),
                        ptax_fetcher=self.ptax_fetcher,
                        weather_fetcher=self.weather_fetcher,
                    ),
                }
            if t == "otimizar_rotas_vrp":
                return {
                    "server": s, "tool": t,
                    "result": solve_vrp_deterministic(
                        depot=args["depot"],
                        stops=args["stops"],
                        vehicle_capacity_ton=float(args.get("vehicle_capacity_ton", 37.0)),
                        clima=str(args.get("clima", "bom")),
                        rain_days=int(args.get("rain_days", 0)),
                        eixos=int(args.get("eixos", 9)),
                        cost_per_km_brl=float(args.get("cost_per_km_brl", 7.8)),
                    ),
                }

        if s == "agrolob-mcp":
            if t == "estimativa_safra":
                return {
                    "server": s, "tool": t,
                    "result": estimativa_safra(
                        args["area_ha"],
                        args["produtividade_kg_ha"],
                        args.get("perdas_percentual", 0.0),
                    ),
                }
            if t == "converter_unidade_agro":
                return {
                    "server": s, "tool": t,
                    "result": converter_unidade_agro(
                        args["valor"],
                        args["unidade_origem"],
                        args["unidade_destino"],
                    ),
                }
            if t == "cotacao_commodity":
                return {
                    "server": s, "tool": t,
                    "result": cotacao_commodity_stub(
                        args["commodity"],
                        args.get("moeda", "BRL"),
                    ),
                }
            if t == "clima_regional":
                return {
                    "server": s, "tool": t,
                    "result": clima_regional_stub(
                        args["regiao"],
                        args.get("data_iso"),
                    ),
                }

        if s == "arquivos-baixados-mcp":
            if t in {"listar_arquivos", "listar_baixados"}:
                return {
                    "server": s, "tool": t,
                    "result": self.sandbox.list_files(args.get("subpasta", ""), int(args.get("limite", 100))),
                }
            if t in {"ler_arquivo", "ler_arquivo_baixado"}:
                return {
                    "server": s, "tool": t,
                    "result": self.sandbox.read_file(args["caminho_relativo"]),
                }
            if t in {"buscar_arquivos", "buscar_nos_baixados"}:
                return {
                    "server": s, "tool": t,
                    "result": self.sandbox.search_files(
                        args["termo"], args.get("subpasta", ""), int(args.get("limite", 50))
                    ),
                }
            if t == "organizar_arquivo":
                confirmar = bool(args.get("confirmar", False))
                if confirmar and not allow_mutations:
                    raise PermissionError(
                        "Mutação de arquivo com confirmar=true bloqueada em /mcp/invoke; utilize /orchestrate com aprovação HumanGate."
                    )
                return {
                    "server": s, "tool": t,
                    "result": self.sandbox.organize_file(
                        args["caminho_relativo"],
                        args["acao"],
                        destination_folder=args.get("pasta_destino"),
                        new_name=args.get("novo_nome"),
                        confirmar=confirmar,
                    ),
                }

        if s == "agrochain-mcp":
            import importlib.util
            from pathlib import Path
            import threading

            global _AGROCHAIN_MOD_CACHE, _AGROCHAIN_MOD_LOCK
            if "_AGROCHAIN_MOD_LOCK" not in globals():
                _AGROCHAIN_MOD_LOCK = threading.Lock()
            with _AGROCHAIN_MOD_LOCK:
                mod = globals().get("_AGROCHAIN_MOD_CACHE")
                if mod is None:
                    server_path = Path(__file__).resolve().parents[3] / "agrochain-mcp" / "server.py"
                    if not server_path.exists():
                        raise ValueError("agrochain-mcp/server.py not found")
                    spec = importlib.util.spec_from_file_location("agrochain_mcp_server_copilot", server_path)
                    if spec is None or spec.loader is None:
                        raise ValueError("Unable to load agrochain-mcp/server.py")
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    _AGROCHAIN_MOD_CACHE = mod
            if t == "simular_telemetria_iot":
                return {
                    "server": s, "tool": t,
                    "result": mod.simular_telemetria_iot(str(args.get("talhao", "Talhão Norte - Toledo/PR"))),
                }
            if t == "estimar_perdas_pos_colheita":
                return {
                    "server": s, "tool": t,
                    "result": mod.estimar_perdas_pos_colheita(
                        float(args["volume_toneladas"]),
                        float(args["taxa_perda_pct"]),
                        float(args.get("preco_tonelada_brl", 2200.0)),
                    ),
                }
            if t == "registrar_lote_rastreavel":
                if not allow_mutations:
                    raise PermissionError(
                        "Gravação de lote no ledger bloqueada em /mcp/invoke; utilize /orchestrate (skill agro-rastreabilidade-lote) com aprovação HumanGate."
                    )
                return {
                    "server": s, "tool": t,
                    "result": mod.registrar_lote_rastreavel(
                        str(args["cultura"]),
                        str(args["origem"]),
                        float(args["peso_toneladas"]),
                        ledger=self.ledger,
                    ),
                }
            if t == "verificar_lote":
                return {
                    "server": s, "tool": t,
                    "result": mod.verificar_lote(str(args["lote_id"])),
                }

        raise ValueError(f"Tool '{server}.{tool}' is not allowlisted")
