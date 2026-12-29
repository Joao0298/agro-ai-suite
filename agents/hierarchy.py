"""Hierarquia multi-agente com loop Pesquisa -> Arquitetura -> Especialistas -> Validador/Crítico -> Aprendizado."""

from __future__ import annotations

from dataclasses import asdict
import re
import time
from typing import Any

from agents.learning import ContinuousLearningEngine


GLOBAL_TRENDS_KNOWLEDGE: list[dict[str, str]] = [
    {
        "id": "eudr_2026",
        "topic": "EUDR (Regulação UE 2023/1115)",
        "rule": "Exigência de rastreabilidade geoespacial (Polygon/MultiPolygon para áreas >4 ha) e corte em 2020-12-31.",
        "keywords": "eudr europa ue car poligono geojson desmatamento exportacao soja",
    },
    {
        "id": "cbs_ibs_shadow",
        "topic": "Reforma Tributária Brasil (CBS/IBS)",
        "rule": "Auditoria tributária em modo shadow não-bloqueante para mitigar risco fiscal em NF-e/CT-e.",
        "keywords": "tributo fiscal cbs ibs imposto nfe cte nota",
    },
    {
        "id": "agentic_supply_chain",
        "topic": "Agentic AI & Verifier Loops (2026)",
        "rule": "Separação entre planejador, especialistas determinísticos, validador/crítico e gate humano fail-closed.",
        "keywords": "agente vrp rota frete paridade fob romaneio balanca perda iot",
    },
    {
        "id": "post_harvest_iot",
        "topic": "Mitigação Pós-Colheita & Termometria",
        "rule": "Umidade >14% exige alerta imediato e cálculo contratual escalonado de quebra técnica.",
        "keywords": "umidade silo perda pos-colheita iot temperatura contrato romaneio",
    },
]


def _has_keyword(text: str, keyword: str) -> bool:
    """Casamento por fronteira de palavra para evitar falsos positivos (ex.: 'car' em 'carga')."""
    return bool(re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", text))


class ResearchAgent:
    """Agente pesquisador: relaciona tendências globais e lições do motor de aprendizado contínuo."""

    def __init__(self, learning_engine: ContinuousLearningEngine) -> None:
        self.learning_engine = learning_engine

    def analyze(self, objective: str, context: dict[str, Any], *, tenant_id: str = "default") -> dict[str, Any]:
        q = f"{objective} {context}".lower()
        matched_trends = [
            {"id": t["id"], "topic": t["topic"], "rule": t["rule"]}
            for t in GLOBAL_TRENDS_KNOWLEDGE
            if any(_has_keyword(q, kw) for kw in t["keywords"].split())
        ]
        if not matched_trends:
            matched_trends = [
                {
                    "id": GLOBAL_TRENDS_KNOWLEDGE[2]["id"],
                    "topic": GLOBAL_TRENDS_KNOWLEDGE[2]["topic"],
                    "rule": GLOBAL_TRENDS_KNOWLEDGE[2]["rule"],
                }
            ]
        insights = self.learning_engine.get_insights(tenant_id=tenant_id)
        return {
            "agent": "research_agent",
            "objective": objective,
            "applicable_trends": matched_trends,
            "learned_recommendations": insights["recommendations"],
            "prior_events_count": insights["total_events"],
        }


class ArchitectAgent:
    """Agente arquiteto: define o plano de especialistas e invariantes de validação."""

    def design(self, research: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        specialists: list[str] = []
        invariants: list[str] = ["no_unverified_live_data", "human_review_tracked"]
        q = research["objective"].lower()
        trend_ids = {t["id"] for t in research["applicable_trends"]}

        if (
            payload.get("xml_content")
            or payload.get("nfe_relative_path")
            or payload.get("raw_text")
            or _has_keyword(q, "nfe")
            or _has_keyword(q, "nf-e")
            or _has_keyword(q, "xml")
        ):
            specialists.append("agro-ingest-romaneio")
        if (
            payload.get("peso_bruto_kg") is not None
            or payload.get("umidade_percentual") is not None
            or "post_harvest_iot" in trend_ids
            or _has_keyword(q, "romaneio")
        ):
            specialists.append("agro-contrato-romaneio")
            invariants.append("contractual_weighbill_calculated")
        if (
            payload.get("fob_usd_tonelada") is not None
            or payload.get("preco_saca_brl") is not None
            or _has_keyword(q, "fob")
            or _has_keyword(q, "paridade")
        ):
            specialists.append("agro-paridade-fob")
        if (
            payload.get("distancia_km") is not None
            or payload.get("use_live_weather")
            or _has_keyword(q, "vrp")
            or _has_keyword(q, "rota")
        ):
            specialists.append("agro-despacho-vrp")
        if (
            payload.get("car_code")
            or payload.get("geojson_geometry")
            or "eudr_2026" in trend_ids
        ):
            specialists.append("agro-auditoria-eudr")
            invariants.append("eudr_compliance_checked")
        if (
            payload.get("volume_toneladas") is not None
            or _has_keyword(q, "perda")
            or _has_keyword(q, "perdas")
            or _has_keyword(q, "iot")
        ):
            specialists.append("agro-controle-perdas")
        if (
            payload.get("cultura")
            and payload.get("origem")
            and (_has_keyword(q, "lote") or _has_keyword(q, "ledger") or _has_keyword(q, "rastreabilidade"))
        ):
            specialists.append("agro-rastreabilidade-lote")

        if not specialists:
            specialists = ["agro-contrato-romaneio", "agro-paridade-fob"]
            invariants.append("contractual_weighbill_calculated")

        return {
            "agent": "architect_agent",
            "specialists_plan": list(dict.fromkeys(specialists)),
            "invariants": list(dict.fromkeys(invariants)),
        }


class ValidatorCriticAgent:
    """Agente validador/crítico: testa invariantes e solicita especialistas adicionais em loop."""

    def __init__(self, agent_orchestrator: Any) -> None:
        self.agent_orchestrator = agent_orchestrator

    def verify_and_iterate(
        self,
        outputs: dict[str, dict[str, Any]],
        payload: dict[str, Any],
        invariants: list[str],
        *,
        max_rounds: int = 3,
        tenant_id: str = "default",
    ) -> dict[str, Any]:
        rounds: list[dict[str, Any]] = []
        alert_tags: list[str] = []

        for round_idx in range(1, max_rounds + 1):
            findings: list[str] = []
            remediation_skills: list[str] = []

            # Invariante ativa: no_unverified_live_data
            if "no_unverified_live_data" in invariants:
                for skill_name, out in outputs.items():
                    if not isinstance(out, dict):
                        continue
                    ptax = out.get("ptax")
                    if out.get("live_market_data") is True and (
                        not isinstance(ptax, dict) or ptax.get("status") != "ok"
                    ):
                        if "unverified_live_data" not in alert_tags:
                            alert_tags.append("unverified_live_data")
                        findings.append(
                            f"Especialista '{skill_name}' marcou live_market_data=True sem ptax.status=='ok'."
                        )
                    clima = out.get("clima_corredor")
                    if out.get("live_weather_data") is True and (
                        not isinstance(clima, dict) or clima.get("status") != "ok"
                    ):
                        if "unverified_live_data" not in alert_tags:
                            alert_tags.append("unverified_live_data")
                        findings.append(
                            f"Especialista '{skill_name}' marcou live_weather_data=True sem clima_corredor.status=='ok'."
                        )

            # Invariante ativa: human_review_tracked (captura erros de especialistas)
            if "human_review_tracked" in invariants:
                for skill_name, out in outputs.items():
                    if isinstance(out, dict) and out.get("status") == "error":
                        if "specialist_error" not in alert_tags:
                            alert_tags.append("specialist_error")
                        findings.append(
                            f"Especialista '{skill_name}' falhou: {out.get('error', 'erro desconhecido')}"
                        )

            # Invariante 1: umidade alta extraída da NF-e ou payload sem cálculo contratual
            nfe_out = outputs.get("agro-ingest-romaneio", {})
            nfe_meta = nfe_out.get("metadados_romaneio", {}) if isinstance(nfe_out, dict) else {}
            umid = payload.get("umidade_percentual")
            if umid is None:
                umid = nfe_meta.get("umidade_percentual")
            if umid is not None and float(umid) > 14.0:
                if "umidade_alta" not in alert_tags:
                    alert_tags.append("umidade_alta")
                if "agro-contrato-romaneio" not in outputs:
                    findings.append(
                        f"Umidade elevada ({umid}%) detectada sem cálculo contratual de quebra."
                    )
                    remediation_skills.append("agro-contrato-romaneio")
                if "agro-controle-perdas" not in outputs:
                    findings.append(
                        "Umidade >14% sem análise de impacto em perdas pós-colheita."
                    )
                    remediation_skills.append("agro-controle-perdas")

            # Invariante 2: EUDR exigido no plano ou com CAR/GeoJSON sem validação executada
            if "eudr_compliance_checked" in invariants and "agro-auditoria-eudr" not in outputs:
                if payload.get("car_code") and payload.get("geojson_geometry"):
                    findings.append("Plano exige auditoria EUDR mas o especialista ainda não executou.")
                    remediation_skills.append("agro-auditoria-eudr")
                else:
                    if "eudr_pendente" not in alert_tags:
                        alert_tags.append("eudr_pendente")
                    findings.append("Dados EUDR incompletos (car_code e geojson_geometry ausentes).")

            # Invariante 3: se EUDR rodou e falhou geometria, registrar alerta
            eudr_out = outputs.get("agro-auditoria-eudr")
            if isinstance(eudr_out, dict) and eudr_out.get("compliant_geometry") is False:
                if "eudr_pendente" not in alert_tags:
                    alert_tags.append("eudr_pendente")
                findings.append(f"EUDR não conforme: {'; '.join(eudr_out.get('errors', []))}")

            # Invariante 4: cálculo contratual exigido pelo arquiteto
            if "contractual_weighbill_calculated" in invariants and "agro-contrato-romaneio" not in outputs:
                findings.append("Cálculo contratual de romaneio pendente.")
                remediation_skills.append("agro-contrato-romaneio")

            invoked_now: list[str] = []
            for skill in dict.fromkeys(remediation_skills):
                if skill not in outputs and skill in self.agent_orchestrator.skills:
                    spec_args = dict(payload)
                    if skill == "agro-contrato-romaneio":
                        peso_fallback = nfe_out.get("peso_bruto_kg") if isinstance(nfe_out, dict) else None
                        spec_args.setdefault("peso_bruto_kg", peso_fallback if peso_fallback is not None else 38000.0)
                        if umid is not None:
                            spec_args.setdefault("umidade_percentual", umid)
                        imp = nfe_meta.get("impureza_percentual")
                        if imp is not None:
                            spec_args.setdefault("impureza_percentual", imp)
                    if skill == "agro-controle-perdas":
                        spec_args.setdefault("volume_toneladas", 1000.0)
                        spec_args.setdefault("taxa_perda_pct", 16.5 if (umid is not None and float(umid) > 14.0) else 12.5)
                    try:
                        res = self.agent_orchestrator.dispatch(
                            skill_name=skill,
                            arguments=spec_args,
                            commit_action=False,
                            tenant_id=tenant_id,
                        )
                        outputs[skill] = res["result"]
                    except Exception as exc:
                        outputs[skill] = {"status": "error", "error": str(exc)}
                        if "specialist_error" not in alert_tags:
                            alert_tags.append("specialist_error")
                        findings.append(f"Especialista de remediação '{skill}' falhou: {exc}")
                    invoked_now.append(skill)

            rounds.append({
                "round": round_idx,
                "findings": findings,
                "remediation_specialists_invoked": invoked_now,
                "passed": len(findings) == 0,
            })

            if not invoked_now:
                break

        final_passed = bool(rounds[-1]["passed"]) if rounds else True
        return {
            "agent": "validator_critic_agent",
            "rounds": rounds,
            "total_rounds": len(rounds),
            "validation_passed": final_passed,
            "alert_tags": alert_tags,
        }


class HierarchicalAgentSystem:
    """Coordena Pesquisa -> Arquitetura -> Especialistas -> Validador/Crítico -> Aprendizado Contínuo."""

    def __init__(
        self,
        agent_orchestrator: Any,
        learning_engine: ContinuousLearningEngine,
    ) -> None:
        self.agent_orchestrator = agent_orchestrator
        self.learning_engine = learning_engine
        self.researcher = ResearchAgent(learning_engine)
        self.architect = ArchitectAgent()
        self.critic = ValidatorCriticAgent(agent_orchestrator)

    def run(
        self,
        objective: str,
        payload: dict[str, Any] | None = None,
        *,
        commit_action: bool = False,
        requested_by: str = "system",
        max_rounds: int = 3,
        tenant_id: str = "default",
    ) -> dict[str, Any]:
        started = time.perf_counter()
        args = dict(payload or {})

        # 1) Pesquisa (tendências + memória de aprendizado)
        research = self.researcher.analyze(objective, args, tenant_id=tenant_id)

        # 2) Arquitetura (seleção de especialistas + invariantes)
        design = self.architect.design(research, args)

        # 3) Execução dos Especialistas (com isolamento de exceções)
        specialist_outputs: dict[str, dict[str, Any]] = {}
        for skill in design["specialists_plan"]:
            if skill in self.agent_orchestrator.skills:
                try:
                    res = self.agent_orchestrator.dispatch(
                        skill_name=skill,
                        arguments=args,
                        commit_action=False,
                        tenant_id=tenant_id,
                    )
                    specialist_outputs[skill] = res["result"]
                except Exception as exc:
                    specialist_outputs[skill] = {"status": "error", "error": str(exc)}

        # 4) Validador / Crítico com loop de re-chamada de especialista
        validation = self.critic.verify_and_iterate(
            specialist_outputs,
            args,
            design["invariants"],
            max_rounds=max_rounds,
            tenant_id=tenant_id,
        )

        # 5) Gate Humano se commit_action=True
        approval_record: dict[str, Any] | None = None
        final_status = (
            "COMPLETED_VERIFIED" if validation["validation_passed"] else "COMPLETED_WITH_FINDINGS"
        )
        if commit_action:
            req = self.agent_orchestrator.gate.request_approval(
                agent="hierarchical_orchestrator",
                skill="agro-aprendizado-continuo",
                mcp_server="agrolog-copilot",
                tool="commit_hierarchical_plan",
                arguments={
                    "objective": objective,
                    "specialists": list(specialist_outputs.keys()),
                    "lote_id": str(args.get("lote_id") or "HIERARCHY-PLAN"),
                    "skill": "hierarchical_cycle",
                    "outcome": "COMMITTED_PLAN",
                    "actor": requested_by,
                    "alert_tags": list(validation["alert_tags"]),
                    "feedback_note": (
                        f"Plano hierárquico aprovado: {objective[:180]} "
                        f"(especialistas={', '.join(specialist_outputs.keys())})"
                    ),
                },
                reason="Execução hierárquica com commit requer aprovação humana explícita.",
                requested_by=requested_by,
                tenant_id=tenant_id,
            )
            approval_record = asdict(req)
            final_status = "AWAITING_APPROVAL"

        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)

        # 6) Aprendizado Contínuo
        learning_event = self.learning_engine.record(
            skill="hierarchical_cycle",
            outcome=final_status,
            actor=requested_by,
            alert_tags=validation["alert_tags"],
            feedback_note=(
                f"Especialistas: {', '.join(specialist_outputs.keys())}; "
                f"rodadas={validation['total_rounds']}"
            ),
            latency_ms=latency_ms,
            tenant_id=tenant_id,
        )

        return {
            "status": final_status,
            "tenant_id": tenant_id,
            "objective": objective,
            "research": research,
            "architecture": design,
            "specialist_outputs": specialist_outputs,
            "validation": validation,
            "approval": approval_record,
            "learning_event": learning_event,
            "learning_insights": self.learning_engine.get_insights(tenant_id=tenant_id),
            "latency_ms": latency_ms,
        }
