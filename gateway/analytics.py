"""Painel executivo de ROI e exportação CSV gerencial por tenant (valores protegidos indicativos)."""

from __future__ import annotations

import csv
import io
from typing import Any

# Valores unitários referenciais (indicativos) para estimativa de proteção financeira por alerta evitado.
_UNIT_VALUE_UMIDADE_BRL = 3_800.0
_UNIT_VALUE_DIVERGENCIA_PESO_BRL = 2_600.0
_UNIT_VALUE_EUDR_AUDIT_BRL = 1_500.0
_UNIT_VALUE_REJEICAO_GATE_BRL = 4_200.0


def compute_roi_summary(
    store: Any,
    gate: Any,
    *,
    tenant_id: str = "default",
) -> dict[str, Any]:
    """Consolida KPIs reais de operação e estimativa indicativa de ROI por tenant."""
    dossiers = store.list_dossiers(limit=500, tenant_id=tenant_id)
    events = store.list_learning_events(limit=1000, tenant_id=tenant_id)
    silo_readings = store.list_latest_silo_readings(limit=500, tenant_id=tenant_id)
    erp_orders = store.list_erp_orders(limit=500, tenant_id=tenant_id)
    approvals = gate.list_requests(tenant_id=tenant_id)

    high_moisture_events = sum(
        1 for e in events if "umidade_alta" in (e.get("alert_tags") or [])
    )
    high_moisture_silos = sum(
        1 for s in silo_readings if "Umidade" in str(s.get("alert_status") or "")
    )
    high_moisture_total = high_moisture_events + high_moisture_silos

    weight_divergences = sum(
        1 for e in events if "divergencia_peso" in (e.get("alert_tags") or [])
    )
    eudr_checks = sum(
        1
        for e in events
        if "eudr" in str(e.get("skill") or "").lower()
        or "eudr_pendente" in (e.get("alert_tags") or [])
    )

    approved_count = sum(1 for a in approvals if a.status == "APPROVED")
    rejected_count = sum(1 for a in approvals if a.status == "REJECTED")
    pending_count = sum(1 for a in approvals if a.status == "PENDING")
    decided = approved_count + rejected_count
    approval_rate_pct = round((approved_count / decided) * 100.0, 1) if decided > 0 else None

    val_umidade = round(high_moisture_total * _UNIT_VALUE_UMIDADE_BRL, 2)
    val_div_peso = round(weight_divergences * _UNIT_VALUE_DIVERGENCIA_PESO_BRL, 2)
    val_eudr = round(eudr_checks * _UNIT_VALUE_EUDR_AUDIT_BRL, 2)
    val_rejeicoes = round(rejected_count * _UNIT_VALUE_REJEICAO_GATE_BRL, 2)
    protected_total = round(val_umidade + val_div_peso + val_eudr + val_rejeicoes, 2)

    return {
        "tenant_id": tenant_id,
        "dossiers_audited": len(dossiers),
        "erp_orders_ingested": len(erp_orders),
        "iot_readings_ingested": len(silo_readings),
        "high_moisture_alerts": high_moisture_total,
        "weight_divergences_caught": weight_divergences,
        "eudr_validations": eudr_checks,
        "approvals_pending": pending_count,
        "approvals_approved": approved_count,
        "approvals_rejected": rejected_count,
        "approvals_decided": decided,
        "approval_rate_pct": approval_rate_pct,
        "protected_value_brl": protected_total,
        "breakdown_brl": {
            "umidade_prevenida": val_umidade,
            "divergencia_peso_nf_cte": val_div_peso,
            "conformidade_eudr": val_eudr,
            "bloqueios_humangate": val_rejeicoes,
        },
        "indicative_estimate": True,
        "assumptions": {
            "umidade_alta_brl_por_alerta": _UNIT_VALUE_UMIDADE_BRL,
            "divergencia_peso_brl_por_alerta": _UNIT_VALUE_DIVERGENCIA_PESO_BRL,
            "eudr_audit_brl_por_validacao": _UNIT_VALUE_EUDR_AUDIT_BRL,
            "rejeicao_humangate_brl_por_decisao": _UNIT_VALUE_REJEICAO_GATE_BRL,
        },
    }


def render_roi_csv(summary: dict[str, Any]) -> str:
    """Exporta resumo de ROI e KPIs em CSV UTF-8."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["tenant_id", "metric", "value", "note"])
    tid = summary.get("tenant_id", "default")
    rows = [
        ("dossiers_audited", summary.get("dossiers_audited"), "real_count"),
        ("erp_orders_ingested", summary.get("erp_orders_ingested"), "real_count"),
        ("iot_readings_ingested", summary.get("iot_readings_ingested"), "real_count"),
        ("high_moisture_alerts", summary.get("high_moisture_alerts"), "real_count"),
        ("weight_divergences_caught", summary.get("weight_divergences_caught"), "real_count"),
        ("eudr_validations", summary.get("eudr_validations"), "real_count"),
        ("approvals_pending", summary.get("approvals_pending"), "real_count"),
        ("approvals_approved", summary.get("approvals_approved"), "real_count"),
        ("approvals_rejected", summary.get("approvals_rejected"), "real_count"),
        ("approval_rate_pct", summary.get("approval_rate_pct"), "real_pct"),
        ("protected_value_brl", summary.get("protected_value_brl"), "indicative_estimate"),
    ]
    for metric, value, note in rows:
        writer.writerow([tid, metric, "" if value is None else value, note])
    for key, val in (summary.get("breakdown_brl") or {}).items():
        writer.writerow([tid, f"breakdown_{key}_brl", val, "indicative_estimate"])
    return buf.getvalue()
