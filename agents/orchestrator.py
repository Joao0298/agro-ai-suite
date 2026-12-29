"""AgroLog Maestro — Orquestrador de agentes, skills e servidores MCP unificado ao Cenário B."""

from __future__ import annotations

from dataclasses import asdict
import importlib.util
from pathlib import Path
import re
import sys
from typing import Any, Callable, Dict, Optional

_REPO_ROOT = Path(__file__).resolve().parent.parent
for _extra in (
    _REPO_ROOT / "agrolog-mcp" / "src",
    _REPO_ROOT / "agrolob-mcp" / "src",
    _REPO_ROOT / "arquivos-baixados-mcp" / "src",
    _REPO_ROOT / "agrolog-copilot" / "src",
):
    if _extra.exists() and str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from agents.human_gate import HumanGate
from agents.learning import ContinuousLearningEngine
from agents.registry import SkillDefinition, load_skills

try:
    from agrolog_mcp.connectors import consultar_clima_corredor, consultar_ptax_bcb
    from agrolog_mcp.contracts import calcular_romaneio_contratual
    from agrolog_mcp.core import paridade_exportacao as mcp_paridade_exportacao
    from agrolog_mcp.eudr import validar_conformidade_eudr
    from agrolog_mcp.xml_parser import extrair_documento_fiscal_xml
except ImportError:
    consultar_clima_corredor = None
    consultar_ptax_bcb = None
    calcular_romaneio_contratual = None
    mcp_paridade_exportacao = None
    validar_conformidade_eudr = None
    extrair_documento_fiscal_xml = None


def _load_agrochain_module() -> Any | None:
    server_path = _REPO_ROOT / "agrochain-mcp" / "server.py"
    if not server_path.exists():
        return None
    spec = importlib.util.spec_from_file_location("agrochain_mcp_server", server_path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_AGROCHAIN_MOD = _load_agrochain_module()
estimar_perdas_pos_colheita = getattr(_AGROCHAIN_MOD, "estimar_perdas_pos_colheita", None)
registrar_lote_rastreavel = getattr(_AGROCHAIN_MOD, "registrar_lote_rastreavel", None)
simular_telemetria_iot = getattr(_AGROCHAIN_MOD, "simular_telemetria_iot", None)


class AgroLogOrchestrator:
    """Roteia tarefas para skills/MCPs e aplica gate humano fail-closed em mutações."""

    def __init__(
        self,
        skills_dir: Optional[Path] = None,
        *,
        sandbox: Any = None,
        ledger: Any = None,
        gate_db_path: Optional[Path | str] = None,
        gate_database_url: Optional[str] = None,
        learning_engine: Optional[ContinuousLearningEngine] = None,
        ptax_fetcher: Optional[Callable[[str, float], dict[str, Any]]] = None,
        weather_fetcher: Optional[Callable[[str, float], dict[str, Any]]] = None,
        sandbox_resolver: Optional[Callable[[str], Any]] = None,
    ) -> None:
        self.skills: Dict[str, SkillDefinition] = load_skills(skills_dir)
        self.gate = HumanGate(db_path=gate_db_path, database_url=gate_database_url)
        self.sandbox = sandbox
        self.sandbox_resolver = sandbox_resolver
        self.ledger = ledger
        self.learning_engine = learning_engine or ContinuousLearningEngine()
        self.ptax_fetcher = ptax_fetcher
        self.weather_fetcher = weather_fetcher
        self._tool_handlers: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {
            "agro-ingest-romaneio": self._run_ingest_romaneio,
            "agro-despacho-vrp": self._run_despacho_vrp,
            "agro-paridade-fob": self._run_paridade_fob,
            "agro-controle-perdas": self._run_controle_perdas,
            "agro-rastreabilidade-lote": self._run_rastreabilidade_lote,
            "agro-contrato-romaneio": self._run_contrato_romaneio,
            "agro-auditoria-eudr": self._run_auditoria_eudr,
            "agro-aprendizado-continuo": self._run_aprendizado_continuo,
        }

    def route_skill(self, query: str) -> str:
        q = query.lower()
        if any(k in q for k in ("eudr", "car", "geojson", "desmatamento", "dds")):
            return "agro-auditoria-eudr"
        if any(k in q for k in ("contrato", "avariad", "quebra", "desconto")):
            return "agro-contrato-romaneio"
        if any(k in q for k in ("aprendizado", "feedback", "insight", "evolu")):
            return "agro-aprendizado-continuo"
        if any(k in q for k in ("nf-e", "nfe", "ct-e", "cte", "xml", "romaneio", "pdf", "extrair")):
            return "agro-ingest-romaneio"
        if any(k in q for k in ("fob", "paridade", "exporta", "saca", "câmbio", "cambio")):
            return "agro-paridade-fob"
        if any(k in q for k in ("lote", "blockchain", "hash", "rastrea")):
            return "agro-rastreabilidade-lote"
        if any(k in q for k in ("perda", "iot", "sensor", "umidade", "colheita")):
            return "agro-controle-perdas"
        return "agro-despacho-vrp"

    def dispatch(
        self,
        *,
        skill_name: Optional[str] = None,
        query: str = "",
        arguments: Optional[Dict[str, Any]] = None,
        commit_action: bool = False,
        requested_by: Optional[str] = None,
        tenant_id: str = "default",
    ) -> Dict[str, Any]:
        resolved_name = skill_name or self.route_skill(query)
        if resolved_name not in self.skills:
            raise ValueError(f"Skill desconhecida: {resolved_name}")

        skill = self.skills[resolved_name]
        args = dict(arguments or {})

        # Fail-closed: qualquer mutação/compromisso em skill com human_gate=True aguarda aprovação
        if commit_action and skill.human_gate:
            req = self.gate.request_approval(
                agent=skill.agent,
                skill=skill.name,
                mcp_server=skill.mcp_server,
                tool=f"commit_{skill.name.replace('-', '_')}",
                arguments=args,
                reason="Ação com efeito operacional/comercial requer aprovação humana explícita.",
                requested_by=requested_by,
                tenant_id=tenant_id,
            )
            self.learning_engine.record(
                skill=skill.name,
                outcome="AWAITING_APPROVAL",
                actor=requested_by or "system",
                tenant_id=tenant_id,
            )
            return {
                "status": "AWAITING_APPROVAL",
                "skill": skill.name,
                "agent": skill.agent,
                "mcp_server": skill.mcp_server,
                "tenant_id": tenant_id,
                "approval": asdict(req),
            }

        handler = self._tool_handlers[skill.name]
        if skill.name in {"agro-aprendizado-continuo", "agro-ingest-romaneio", "agro-rastreabilidade-lote"}:
            args.setdefault("_tenant_id", tenant_id)
        result = handler(args)
        self.learning_engine.record(
            skill=skill.name,
            outcome="COMPLETED",
            actor=requested_by or "system",
            tenant_id=tenant_id,
        )
        return {
            "status": "COMPLETED",
            "skill": skill.name,
            "agent": skill.agent,
            "mcp_server": skill.mcp_server,
            "tenant_id": tenant_id,
            "simulated": True,
            "result": result,
        }

    def execute_approved(
        self,
        approval_id: str,
        decided_by: str,
        note: str = "",
        *,
        enforce_segregation: bool = False,
        tenant_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        req = self.gate.approve(
            approval_id,
            decided_by=decided_by,
            note=note,
            enforce_segregation=enforce_segregation,
            tenant_id=tenant_id,
        )
        effective_tenant = req.tenant_id or tenant_id or "default"
        handler = self._tool_handlers[req.skill]
        exec_args = dict(req.arguments)
        if req.skill in {"agro-aprendizado-continuo", "agro-ingest-romaneio", "agro-rastreabilidade-lote"}:
            exec_args.setdefault("_tenant_id", effective_tenant)
        result = handler(exec_args)
        self.learning_engine.record(
            skill=req.skill,
            outcome="EXECUTED_AFTER_APPROVAL",
            actor=decided_by,
            feedback_note=note,
            tenant_id=effective_tenant,
        )
        response: Dict[str, Any] = {
            "status": "EXECUTED_AFTER_APPROVAL",
            "tenant_id": effective_tenant,
            "approval": asdict(req),
            "result": result,
        }
        if self.ledger is not None:
            lote_id = str(
                result.get("lote_id")
                or req.arguments.get("lote_id")
                or req.approval_id
            )
            audit_block = self.ledger.append(
                lote_id,
                "human_approval_executed",
                {
                    "approval_id": req.approval_id,
                    "tenant_id": effective_tenant,
                    "decided_by": decided_by,
                    "skill": req.skill,
                    "mcp_server": req.mcp_server,
                    "human_approval_required": True,
                },
                tenant_id=effective_tenant,
            )
            response["audit_block"] = audit_block
        return response

    # --- Handlers unificados (kit + Cenário B real + Fases 1-4) ---

    def _run_ingest_romaneio(self, args: Dict[str, Any]) -> Dict[str, Any]:
        xml_content = args.get("xml_content")
        if xml_content and extrair_documento_fiscal_xml is not None:
            return extrair_documento_fiscal_xml(str(xml_content))

        file_path = args.get("file_path")
        if file_path is not None:
            tenant_id = str(args.get("_tenant_id") or args.get("tenant_id") or "default")
            active_sandbox = (
                self.sandbox_resolver(tenant_id) if self.sandbox_resolver is not None else self.sandbox
            )
            if active_sandbox is None:
                raise PermissionError("Sandbox (DOWNLOADS_DIR) não configurada para leitura de file_path")
            resolved = active_sandbox.resolve(str(file_path), must_exist=True)
            active_sandbox.validate_file(resolved)
            if resolved.suffix.lower() == ".xml" and extrair_documento_fiscal_xml is not None:
                raw_xml = resolved.read_text(encoding="utf-8-sig", errors="replace")
                parsed = extrair_documento_fiscal_xml(raw_xml)
                parsed["sandbox_file"] = str(file_path)
                return parsed
            return active_sandbox.read_file(str(file_path))

        raw = str(args.get("raw_text", "")).strip()
        lower = raw.lower()
        crop = "Milho" if "milho" in lower else "Suínos" if ("suín" in lower or "suin" in lower) else "Soja"
        weight_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(kg|t|ton)", raw, re.IGNORECASE)
        weight_t = None
        if weight_match:
            val = float(weight_match.group(1).replace(".", "").replace(",", "."))
            weight_t = round(val / 1000.0, 2) if weight_match.group(2).lower() == "kg" else val

        missing = []
        if not raw:
            missing.append("raw_text")
        if weight_t is None:
            missing.append("peso_toneladas")

        return {
            "cultura": crop,
            "peso_toneladas": weight_t,
            "destino": "Paranaguá/PR" if "paranagu" in lower else "Toledo/PR",
            "missing_fields": missing,
        }

    def _run_despacho_vrp(self, args: Dict[str, Any]) -> Dict[str, Any]:
        km = max(1.0, float(args.get("distancia_km", 620)))
        clima = str(args.get("clima", "bom")).lower()
        fila_h = max(0.0, float(args.get("fila_porto_h", 6)))
        speed = {"bom": 68.0, "chuva": 54.0, "severo": 40.0}.get(clima, 65.0)
        transit_h = round(km / speed, 1)
        total_h = round(transit_h + fila_h, 1)
        risco = "alto" if (clima == "severo" or fila_h > 18) else "moderado" if (clima == "chuva" or fila_h > 8) else "baixo"
        output: Dict[str, Any] = {
            "tool": "prever_prazo",
            "distancia_km": km,
            "velocidade_media_kmh": speed,
            "tempo_transito_h": transit_h,
            "prazo_total_h": total_h,
            "risco_atraso": risco,
        }
        if args.get("use_live_weather") and args.get("regiao") and consultar_clima_corredor is not None:
            weather = consultar_clima_corredor(
                str(args["regiao"]),
                dias=int(args.get("dias", 5)),
                allow_live=True,
                fetcher=self.weather_fetcher,
            )
            output["clima_corredor"] = weather
            if weather.get("status") == "ok" and weather.get("dias_chuva_previstos") is not None:
                rain_days = int(weather["dias_chuva_previstos"])
                output["atraso_estimado_chuva_dias_ols"] = round(max(0.0, 0.5 * rain_days + 0.5), 2)
        return output

    def _run_paridade_fob(self, args: Dict[str, Any]) -> Dict[str, Any]:
        use_live_ptax = bool(args.get("use_live_ptax", False))
        ptax_info: Dict[str, Any] | None = None
        if use_live_ptax and consultar_ptax_bcb is not None:
            ptax_info = consultar_ptax_bcb(allow_live=True, fetcher=self.ptax_fetcher)

        if "fob_usd_tonelada" in args and mcp_paridade_exportacao is not None:
            fob = float(args["fob_usd_tonelada"])
            fx_raw = args.get("cambio_brl_usd")
            if fx_raw is None and ptax_info and ptax_info.get("status") == "ok":
                fx_raw = ptax_info["cambio_brl_usd"]
            if fx_raw is None:
                return {
                    "tool": "paridade_exportacao",
                    "status": "missing_fx_rate",
                    "ptax": ptax_info,
                    "live_market_data": False,
                }
            costs = float(args.get("custos_origem_brl_tonelada", 0.0))
            res = mcp_paridade_exportacao(fob, float(fx_raw), costs)
            if ptax_info and ptax_info.get("status") == "ok":
                res["live_market_data"] = True
            return {"tool": "paridade_exportacao", **res, "ptax": ptax_info}

        saca = max(0.0, float(args.get("preco_saca_brl", 132.0)))
        frete = max(0.0, float(args.get("frete_brl_t", 310.0)))
        fx_val = args.get("cambio_usd_brl")
        if fx_val is None and ptax_info and ptax_info.get("status") == "ok":
            fx_val = ptax_info["cambio_brl_usd"]
        fx = max(0.01, float(fx_val if fx_val is not None else 5.75))
        porto = max(0.0, float(args.get("despesas_portuarias_brl_t", 95.0)))
        base_brl_t = round(saca * (1000.0 / 60.0), 2)
        total_fob_brl_t = round(base_brl_t + frete + porto, 2)
        paridade_usd_t = round(total_fob_brl_t / fx, 2)
        output: Dict[str, Any] = {
            "tool": "calcular_paridade_fob",
            "base_brl_t": base_brl_t,
            "total_fob_brl_t": total_fob_brl_t,
            "paridade_usd_t": paridade_usd_t,
            "indicativo": True,
        }
        if ptax_info is not None:
            output["ptax"] = ptax_info
        return output

    def _run_controle_perdas(self, args: Dict[str, Any]) -> Dict[str, Any]:
        vol = float(args.get("volume_toneladas", 1000.0))
        loss_pct = float(args.get("taxa_perda_pct", 12.5))
        price_t = float(args.get("preco_tonelada_brl", 2200.0))
        if estimar_perdas_pos_colheita is not None and simular_telemetria_iot is not None:
            perdas = estimar_perdas_pos_colheita(vol, loss_pct, price_t)
            iot = simular_telemetria_iot(str(args.get("talhao", "Talhão Norte - Toledo/PR")))
            return {"perdas": perdas, "telemetria": iot}
        baseline = 17.5
        delta_t = round(vol * ((baseline - loss_pct) / 100.0), 2)
        return {"delta_toneladas": delta_t, "retorno_brl": round(delta_t * price_t, 2)}

    def _run_rastreabilidade_lote(self, args: Dict[str, Any]) -> Dict[str, Any]:
        tenant_id = str(args.get("_tenant_id") or args.get("tenant_id") or "default")
        cultura = str(args.get("cultura", "Soja Grão"))
        origem = str(args.get("origem", "Toledo/PR"))
        peso = float(args.get("peso_toneladas", 38.0))
        if registrar_lote_rastreavel is not None:
            try:
                return registrar_lote_rastreavel(
                    cultura,
                    origem,
                    peso,
                    ledger=self.ledger,
                    tenant_id=tenant_id,
                )
            except TypeError:
                return registrar_lote_rastreavel(cultura, origem, peso, ledger=self.ledger)
        return {"cultura": cultura, "origem": origem, "peso_toneladas": peso, "tenant_id": tenant_id, "status": "fallback"}

    def _run_contrato_romaneio(self, args: Dict[str, Any]) -> Dict[str, Any]:
        if calcular_romaneio_contratual is None:
            raise RuntimeError("agrolog_mcp.contracts indisponível")
        return calcular_romaneio_contratual(
            peso_bruto_kg=float(args.get("peso_bruto_kg", 38000.0)),
            umidade_percentual=float(args.get("umidade_percentual", 14.0)),
            impureza_percentual=float(args.get("impureza_percentual", 1.0)),
            avariados_percentual=float(args.get("avariados_percentual", 0.0)),
            perfil=str(args.get("perfil", args.get("contrato_perfil", "padrao_exportacao_soja"))),
            regras_custom=args.get("regras_custom"),
        )

    def _run_auditoria_eudr(self, args: Dict[str, Any]) -> Dict[str, Any]:
        if validar_conformidade_eudr is None:
            raise RuntimeError("agrolog_mcp.eudr indisponível")
        return validar_conformidade_eudr(
            car_code=str(args.get("car_code", "")),
            geojson_geometry=args.get("geojson_geometry") or {},
            area_ha_declarada=args.get("area_ha_declarada"),
            data_producao_iso=args.get("data_producao_iso"),
            cultura=str(args.get("cultura", "soja")),
            lote_id=str(args.get("lote_id", "LOTE-EUDR")),
        )

    def _run_aprendizado_continuo(self, args: Dict[str, Any]) -> Dict[str, Any]:
        tenant_id = str(args.get("_tenant_id") or args.get("tenant_id") or "default")
        recorded_event: Optional[Dict[str, Any]] = None
        if args.get("feedback_note"):
            recorded_event = self.learning_engine.record(
                skill=str(args.get("skill", "operator_feedback")),
                outcome=str(args.get("outcome", "FEEDBACK")),
                actor=str(args.get("actor", "operator")),
                alert_tags=args.get("alert_tags") or [],
                feedback_note=str(args["feedback_note"]),
                tenant_id=tenant_id,
            )
        insights = self.learning_engine.get_insights(tenant_id=tenant_id)
        if recorded_event is not None:
            return {
                "committed": args.get("outcome") == "COMMITTED_PLAN",
                "lote_id": args.get("lote_id"),
                "recorded_event": recorded_event,
                "insights": insights,
            }
        return insights
