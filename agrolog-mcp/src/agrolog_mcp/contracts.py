"""Regras contratuais configuráveis de quebra e descontos de romaneio agrícola."""

from __future__ import annotations

import math
from typing import Any

CONTRACT_PROFILES: dict[str, dict[str, float]] = {
    "padrao_exportacao_soja": {
        "umidade_base": 14.0,
        "impureza_base": 1.0,
        "avariados_base": 8.0,
        "umidade_critica": 16.0,
        "fator_umidade_critica": 1.5,
    },
    "milho_cooperativa_pr": {
        "umidade_base": 14.0,
        "impureza_base": 1.5,
        "avariados_base": 6.0,
        "umidade_critica": 17.0,
        "fator_umidade_critica": 1.35,
    },
    "soja_premium_eudr": {
        "umidade_base": 13.5,
        "impureza_base": 0.8,
        "avariados_base": 6.0,
        "umidade_critica": 15.0,
        "fator_umidade_critica": 1.6,
    },
}


def _positive(name: str, value: float) -> float:
    num = float(value)
    if not math.isfinite(num) or num <= 0:
        raise ValueError(f"{name} must be finite and positive")
    return num


def _pct(name: str, value: float) -> float:
    num = float(value)
    if not math.isfinite(num) or num < 0 or num > 100:
        raise ValueError(f"{name} must be finite and between 0 and 100")
    return num


def calcular_romaneio_contratual(
    peso_bruto_kg: float,
    umidade_percentual: float,
    impureza_percentual: float,
    avariados_percentual: float = 0.0,
    perfil: str = "padrao_exportacao_soja",
    regras_custom: dict[str, float] | None = None,
    kg_por_saca: float = 60.0,
) -> dict[str, Any]:
    """Calcula descontos escalonados de umidade, impureza e avariados conforme perfil contratual."""
    gross = _positive("peso_bruto_kg", peso_bruto_kg)
    moist = _pct("umidade_percentual", umidade_percentual)
    imp = _pct("impureza_percentual", impureza_percentual)
    damaged = _pct("avariados_percentual", avariados_percentual)
    kg_saca = _positive("kg_por_saca", kg_por_saca)

    profile_key = perfil.strip().lower()
    if profile_key not in CONTRACT_PROFILES:
        allowed = ", ".join(sorted(CONTRACT_PROFILES))
        raise ValueError(f"Unsupported contract profile '{perfil}'. Allowed: {allowed}")

    rules = dict(CONTRACT_PROFILES[profile_key])
    if regras_custom:
        for k, v in regras_custom.items():
            if k not in rules:
                raise ValueError(f"Unknown rule override '{k}'")
            num = float(v)
            if not math.isfinite(num):
                raise ValueError(f"{k} must be finite")
            if k == "fator_umidade_critica":
                if num < 1.0:
                    raise ValueError("fator_umidade_critica must be >= 1.0")
            else:
                if num < 0 or num > 100:
                    raise ValueError(f"{k} must be between 0 and 100")
            rules[k] = num

    if rules["umidade_critica"] < rules["umidade_base"]:
        raise ValueError("umidade_critica must be >= umidade_base")

    umidade_base = rules["umidade_base"]
    umidade_critica = rules["umidade_critica"]
    fator_critico = rules["fator_umidade_critica"]

    if moist <= umidade_base:
        desc_umidade = 0.0
    elif moist <= umidade_critica:
        desc_umidade = moist - umidade_base
    else:
        faixa_normal = max(0.0, umidade_critica - umidade_base)
        faixa_critica = moist - umidade_critica
        desc_umidade = faixa_normal + (faixa_critica * fator_critico)

    desc_impureza = max(0.0, imp - rules["impureza_base"])
    desc_avariados = max(0.0, damaged - rules["avariados_base"])

    desc_total_pct = desc_umidade + desc_impureza + desc_avariados
    if desc_total_pct > 100.0:
        raise ValueError("Total contractual discount exceeds 100 percent")

    loss_kg = gross * desc_total_pct / 100.0
    net_kg = gross - loss_kg
    alerta_critico = moist > umidade_critica

    return {
        "peso_bruto_kg": round(gross, 3),
        "perfil_aplicado": profile_key,
        "regras_aplicadas": rules,
        "desconto_umidade_percentual": round(desc_umidade, 4),
        "desconto_impureza_percentual": round(desc_impureza, 4),
        "desconto_avariados_percentual": round(desc_avariados, 4),
        "desconto_total_percentual": round(desc_total_pct, 4),
        "desconto_total_kg": round(loss_kg, 3),
        "peso_liquido_kg": round(net_kg, 3),
        "sacas_exportaveis": round(net_kg / kg_saca, 4),
        "alerta_critico": alerta_critico,
        "requires_contract_validation": True,
    }
