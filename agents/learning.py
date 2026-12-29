"""Motor de aprendizado contínuo e feedback operacional com isolamento multi-tenant."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any


class ContinuousLearningEngine:
    """Registra execuções, decisões do HumanGate e recomendações evolutivas (SQLite/PostgreSQL ou memória)."""

    def __init__(self, store: Any = None) -> None:
        self.store = store
        self._memory_events: list[dict[str, Any]] = []

    def record(
        self,
        *,
        skill: str,
        outcome: str,
        actor: str = "system",
        alert_tags: list[str] | None = None,
        feedback_note: str = "",
        latency_ms: float = 0.0,
        tenant_id: str = "default",
    ) -> dict[str, Any]:
        if self.store is not None:
            return self.store.record_learning_event(
                skill=skill,
                outcome=outcome,
                actor=actor,
                alert_tags=alert_tags,
                feedback_note=feedback_note,
                latency_ms=latency_ms,
                tenant_id=tenant_id,
            )
        event = {
            "id": len(self._memory_events) + 1,
            "tenant_id": tenant_id,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "skill": skill,
            "outcome": outcome,
            "actor": actor,
            "alert_tags": list(alert_tags or []),
            "feedback_note": feedback_note,
            "latency_ms": float(latency_ms),
        }
        self._memory_events.append(event)
        return event

    def list_events(self, limit: int = 200, *, tenant_id: str = "default") -> list[dict[str, Any]]:
        if self.store is not None:
            return self.store.list_learning_events(limit=limit, tenant_id=tenant_id)
        filtered = [e for e in self._memory_events if e.get("tenant_id", "default") == tenant_id]
        return list(reversed(filtered[-limit:]))

    def get_insights(self, *, tenant_id: str = "default") -> dict[str, Any]:
        events = self.list_events(limit=500, tenant_id=tenant_id)
        total = len(events)
        outcomes = Counter(e["outcome"] for e in events)
        by_skill = Counter(e["skill"] for e in events)
        alert_counter: Counter[str] = Counter()
        for e in events:
            for tag in e.get("alert_tags", []):
                alert_counter[str(tag)] += 1

        approved = outcomes.get("APPROVED", 0) + outcomes.get("EXECUTED_AFTER_APPROVAL", 0)
        rejected = outcomes.get("REJECTED", 0)
        decided = approved + rejected
        approval_rate = round((approved / decided) * 100.0, 1) if decided > 0 else None

        recommendations: list[str] = []
        if alert_counter.get("umidade_alta", 0) > 0:
            recommendations.append(
                "Recorrência de umidade >14%: priorizar secagem preventiva e aplicar perfil contratual escalonado."
            )
        if alert_counter.get("eudr_pendente", 0) > 0:
            recommendations.append(
                "Pendências EUDR detectadas: exigir polígono GeoJSON (>4 ha) e código CAR na originação antes do embarque."
            )
        if alert_counter.get("divergencia_peso", 0) > 0:
            recommendations.append(
                "Divergências NF-e vs CT-e: acionar conferência automática de balança antes da liberação de frete."
            )
        if rejected > 0:
            recommendations.append(
                f"{rejected} decisão(ões) rejeitada(s) no HumanGate: revisar notas de feedback para ajustar limites de alerta."
            )
        if not recommendations:
            recommendations.append(
                "Operação sem anomalias recorrentes registradas. Continue coletando feedback humano para calibração contínua."
            )

        return {
            "tenant_id": tenant_id,
            "total_events": total,
            "outcomes": dict(outcomes),
            "skills_coverage": dict(by_skill),
            "approval_rate_pct": approval_rate,
            "top_alerts": [{"tag": k, "count": v} for k, v in alert_counter.most_common(5)],
            "recommendations": recommendations,
            "persisted": self.store is not None,
        }
