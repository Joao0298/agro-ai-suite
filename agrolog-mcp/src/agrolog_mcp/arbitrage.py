"""Arbitragem multi-porto com referência de Piso Mínimo ANTT (granel sólido) e matriz de sensibilidade."""

from __future__ import annotations

import math
from typing import Any, Callable

from .connectors import consultar_clima_corredor, consultar_ptax_bcb
from .contracts import calcular_romaneio_contratual
from .core import paridade_exportacao

# Coeficientes referenciais ANTT (Resolução 5.867/2020 — carga geral/granel sólido, R$/km e carga/descarga R$).
# Mantidos explicitamente como tabela de referência configurável (não consulta live da ANTT).
ANTT_GRANEL_SOLIDO_COEFFS: dict[int, dict[str, float]] = {
    5: {"ccd_brl_km": 5.38, "cc_brl": 498.12},
    6: {"ccd_brl_km": 6.12, "cc_brl": 548.45},
    7: {"ccd_brl_km": 6.84, "cc_brl": 592.30},
    9: {"ccd_brl_km": 7.96, "cc_brl": 648.90},
}

PORT_CATALOG: dict[str, dict[str, Any]] = {
    "paranagua": {
        "id": "paranagua",
        "nome": "Porto de Paranaguá",
        "uf": "PR",
        "clima_key": "paranagua_pr",
        "despesas_portuarias_brl_t": 95.0,
        "risco_fila_base_h": 14.0,
    },
    "santos": {
        "id": "santos",
        "nome": "Porto de Santos",
        "uf": "SP",
        "clima_key": "santos_sp",
        "despesas_portuarias_brl_t": 112.0,
        "risco_fila_base_h": 18.0,
    },
    "sao_francisco_do_sul": {
        "id": "sao_francisco_do_sul",
        "nome": "Porto de São Francisco do Sul",
        "uf": "SC",
        "clima_key": "sao_francisco_do_sul_sc",
        "despesas_portuarias_brl_t": 92.0,
        "risco_fila_base_h": 11.0,
    },
    "rio_grande": {
        "id": "rio_grande",
        "nome": "Porto de Rio Grande",
        "uf": "RS",
        "clima_key": "rio_grande_rs",
        "despesas_portuarias_brl_t": 89.0,
        "risco_fila_base_h": 10.0,
    },
    "itaqui": {
        "id": "itaqui",
        "nome": "Porto do Itaqui",
        "uf": "MA",
        "clima_key": "itaqui_ma",
        "despesas_portuarias_brl_t": 98.0,
        "risco_fila_base_h": 12.0,
    },
}

# Distâncias rodoviárias (km) e pedágio estimado (R$/viagem) para caminhão bitrem/rodotrem.
CORRIDOR_MATRIX: dict[str, dict[str, dict[str, float]]] = {
    "toledo_pr": {
        "paranagua": {"distancia_km": 620.0, "pedagio_brl": 460.0},
        "sao_francisco_do_sul": {"distancia_km": 695.0, "pedagio_brl": 490.0},
        "santos": {"distancia_km": 1020.0, "pedagio_brl": 820.0},
        "rio_grande": {"distancia_km": 1160.0, "pedagio_brl": 640.0},
        "itaqui": {"distancia_km": 2860.0, "pedagio_brl": 510.0},
    },
    "cascavel_pr": {
        "paranagua": {"distancia_km": 585.0, "pedagio_brl": 430.0},
        "sao_francisco_do_sul": {"distancia_km": 660.0, "pedagio_brl": 470.0},
        "santos": {"distancia_km": 975.0, "pedagio_brl": 790.0},
        "rio_grande": {"distancia_km": 1130.0, "pedagio_brl": 620.0},
        "itaqui": {"distancia_km": 2810.0, "pedagio_brl": 500.0},
    },
    "sorriso_mt": {
        "paranagua": {"distancia_km": 2120.0, "pedagio_brl": 690.0},
        "sao_francisco_do_sul": {"distancia_km": 2210.0, "pedagio_brl": 720.0},
        "santos": {"distancia_km": 2040.0, "pedagio_brl": 980.0},
        "rio_grande": {"distancia_km": 2690.0, "pedagio_brl": 860.0},
        "itaqui": {"distancia_km": 2180.0, "pedagio_brl": 310.0},
    },
    "rio_verde_go": {
        "paranagua": {"distancia_km": 1340.0, "pedagio_brl": 610.0},
        "sao_francisco_do_sul": {"distancia_km": 1460.0, "pedagio_brl": 650.0},
        "santos": {"distancia_km": 960.0, "pedagio_brl": 780.0},
        "rio_grande": {"distancia_km": 2050.0, "pedagio_brl": 740.0},
        "itaqui": {"distancia_km": 1950.0, "pedagio_brl": 280.0},
    },
    "lem_ba": {
        "paranagua": {"distancia_km": 2090.0, "pedagio_brl": 540.0},
        "sao_francisco_do_sul": {"distancia_km": 2210.0, "pedagio_brl": 580.0},
        "santos": {"distancia_km": 1680.0, "pedagio_brl": 690.0},
        "rio_grande": {"distancia_km": 2760.0, "pedagio_brl": 710.0},
        "itaqui": {"distancia_km": 1240.0, "pedagio_brl": 180.0},
    },
}

_ORIGIN_ALIASES = {
    "toledo": "toledo_pr",
    "toledo/pr": "toledo_pr",
    "toledo_pr": "toledo_pr",
    "cascavel": "cascavel_pr",
    "cascavel/pr": "cascavel_pr",
    "cascavel_pr": "cascavel_pr",
    "sorriso": "sorriso_mt",
    "sorriso/mt": "sorriso_mt",
    "sorriso_mt": "sorriso_mt",
    "rio verde": "rio_verde_go",
    "rio verde/go": "rio_verde_go",
    "rio_verde_go": "rio_verde_go",
    "lem": "lem_ba",
    "luis eduardo magalhaes": "lem_ba",
    "lem/ba": "lem_ba",
    "lem_ba": "lem_ba",
}


def _normalize_origin(origem: str) -> str:
    key = (origem or "").strip().lower().replace(" - ", "/")
    if key in _ORIGIN_ALIASES:
        return _ORIGIN_ALIASES[key]
    allowed = ", ".join(sorted(CORRIDOR_MATRIX))
    raise ValueError(f"Origem não suportada '{origem}'. Use: {allowed}")


def calcular_piso_minimo_antt(
    distancia_km: float,
    eixos: int = 9,
    retorno_vazio: bool = False,
) -> dict[str, Any]:
    """Calcula piso mínimo referencial ANTT (granel sólido) para frete rodoviário."""
    dist = float(distancia_km)
    if not math.isfinite(dist) or dist <= 0:
        raise ValueError("distancia_km must be finite and positive")
    coeffs = ANTT_GRANEL_SOLIDO_COEFFS.get(int(eixos))
    if coeffs is None:
        allowed = ", ".join(str(k) for k in sorted(ANTT_GRANEL_SOLIDO_COEFFS))
        raise ValueError(f"Quantidade de eixos não suportada ({eixos}). Use: {allowed}")

    ccd = coeffs["ccd_brl_km"]
    cc = coeffs["cc_brl"]
    base_floor = dist * ccd + cc
    empty_return_extra = (dist * ccd * 0.92) if retorno_vazio else 0.0
    total = round(base_floor + empty_return_extra, 2)
    return {
        "distancia_km": round(dist, 2),
        "eixos": int(eixos),
        "retorno_vazio": bool(retorno_vazio),
        "ccd_brl_km": ccd,
        "cc_brl": cc,
        "piso_base_brl": round(base_floor, 2),
        "adicional_retorno_vazio_brl": round(empty_return_extra, 2),
        "piso_minimo_brl": total,
        "source": "referencia_antt_granel_solido",
        "live_antt_api": False,
    }


def _build_sensitivity_matrix(
    fob_usd_t: float,
    cambio: float,
    custos_origem_t: float,
) -> dict[str, Any]:
    fx_factors = (-0.05, 0.0, 0.05)
    fob_factors = (-0.05, 0.0, 0.05)
    cells: list[dict[str, Any]] = []
    for dfx in fx_factors:
        fx_val = round(cambio * (1.0 + dfx), 4)
        for dfob in fob_factors:
            fob_val = round(fob_usd_t * (1.0 + dfob), 2)
            par = paridade_exportacao(fob_val, fx_val, custos_origem_t)
            cells.append({
                "cambio_delta_pct": int(round(dfx * 100)),
                "fob_delta_pct": int(round(dfob * 100)),
                "cambio_brl_usd": fx_val,
                "fob_usd_tonelada": fob_val,
                "paridade_liquida_brl_saca": par["paridade_liquida_brl_saca"],
            })
    stress_freight = paridade_exportacao(fob_usd_t, cambio, custos_origem_t * 1.10)
    return {
        "grid_3x3": cells,
        "stress_frete_plus_10_pct_brl_saca": stress_freight["paridade_liquida_brl_saca"],
    }


def simular_arbitragem_multi_porto(
    origem: str,
    peso_bruto_kg: float,
    umidade_percentual: float,
    impureza_percentual: float,
    fob_usd_tonelada: float,
    cambio_brl_usd: float | None = None,
    *,
    avariados_percentual: float = 0.0,
    contrato_perfil: str = "padrao_exportacao_soja",
    eixos: int = 9,
    retorno_vazio: bool = False,
    frete_override_por_porto: dict[str, float] | None = None,
    fob_premio_por_porto_usd: dict[str, float] | None = None,
    use_live_ptax: bool = False,
    use_live_weather: bool = False,
    ptax_fetcher: Callable[[str, float], dict[str, Any]] | None = None,
    weather_fetcher: Callable[[str, float], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compara o mesmo lote nos 5 portos exportadores considerando quebra, ANTT, chuva e câmbio."""
    origin_key = _normalize_origin(origem)
    fob = float(fob_usd_tonelada)
    if not math.isfinite(fob) or fob <= 0:
        raise ValueError("fob_usd_tonelada must be finite and positive")

    romaneio = calcular_romaneio_contratual(
        peso_bruto_kg=peso_bruto_kg,
        umidade_percentual=umidade_percentual,
        impureza_percentual=impureza_percentual,
        avariados_percentual=avariados_percentual,
        perfil=contrato_perfil,
    )
    peso_liq_ton = max(0.001, float(romaneio["peso_liquido_kg"]) / 1000.0)
    sacas_liq = float(romaneio["sacas_exportaveis"])

    ptax_info = consultar_ptax_bcb(allow_live=use_live_ptax, fetcher=ptax_fetcher)
    fx = cambio_brl_usd
    if use_live_ptax and ptax_info.get("status") == "ok" and ptax_info.get("cambio_brl_usd"):
        fx = float(ptax_info["cambio_brl_usd"])
    if fx is None or not math.isfinite(float(fx)) or float(fx) <= 0:
        raise ValueError("cambio_brl_usd ausente (ou PTAX offline). Informe um câmbio positivo.")
    fx_val = float(fx)

    overrides = {k.strip().lower(): float(v) for k, v in (frete_override_por_porto or {}).items()}
    premios = {k.strip().lower(): float(v) for k, v in (fob_premio_por_porto_usd or {}).items()}

    results: list[dict[str, Any]] = []
    for port_id, port_meta in PORT_CATALOG.items():
        corridor = CORRIDOR_MATRIX[origin_key][port_id]
        dist_km = corridor["distancia_km"]
        pedagio_brl = corridor["pedagio_brl"]
        antt = calcular_piso_minimo_antt(dist_km, eixos=eixos, retorno_vazio=retorno_vazio)
        piso_brl = antt["piso_minimo_brl"]

        if port_id in overrides:
            frete_viagem_brl = max(0.0, overrides[port_id])
            frete_source = "caller_override"
        else:
            frete_viagem_brl = piso_brl
            frete_source = "referencia_antt_granel_solido"

        abaixo_piso = frete_viagem_brl + 0.01 < piso_brl
        weather = consultar_clima_corredor(
            port_meta["clima_key"],
            dias=5,
            allow_live=use_live_weather,
            fetcher=weather_fetcher,
        )
        rain_days = (
            int(weather["dias_chuva_previstos"])
            if weather.get("status") == "ok" and weather.get("dias_chuva_previstos") is not None
            else 0
        )
        extra_queue_h = round(rain_days * 4.5, 1)
        fila_total_h = round(port_meta["risco_fila_base_h"] + extra_queue_h, 1)
        # Custo indicativo de espera/demurrage acima de 12h de fila (R$ 4,50/t por 12h extras)
        custo_risco_fila_t = round(max(0.0, fila_total_h - 12.0) * (4.5 / 12.0), 2)

        frete_pedagio_t = (frete_viagem_brl + pedagio_brl) / peso_liq_ton
        despesas_port_t = float(port_meta["despesas_portuarias_brl_t"])
        custos_totais_t = round(frete_pedagio_t + despesas_port_t + custo_risco_fila_t, 2)

        premio_usd = premios.get(port_id, 0.0)
        fob_efetivo_usd = round(fob + premio_usd, 2)
        paridade_obj = paridade_exportacao(fob_efetivo_usd, fx_val, custos_totais_t)
        par_saca = float(paridade_obj["paridade_liquida_brl_saca"])
        receita_liq_lote = round(par_saca * sacas_liq, 2)

        results.append({
            "porto_id": port_id,
            "porto_nome": port_meta["nome"],
            "uf": port_meta["uf"],
            "distancia_km": dist_km,
            "pedagio_brl": pedagio_brl,
            "frete_viagem_brl": round(frete_viagem_brl, 2),
            "frete_source": frete_source,
            "piso_minimo_antt_brl": piso_brl,
            "abaixo_piso_antt": abaixo_piso,
            "despesas_portuarias_brl_t": despesas_port_t,
            "dias_chuva_previstos": rain_days if weather.get("status") == "ok" else None,
            "fila_estimada_h": fila_total_h,
            "custo_risco_fila_brl_t": custo_risco_fila_t,
            "custos_totais_brl_t": custos_totais_t,
            "fob_efetivo_usd_t": fob_efetivo_usd,
            "premio_porto_usd_t": premio_usd,
            "paridade_liquida_brl_t": paridade_obj["paridade_liquida_brl_tonelada"],
            "paridade_liquida_brl_saca": par_saca,
            "receita_liquida_lote_brl": receita_liq_lote,
            "live_weather_data": weather.get("status") == "ok",
        })

    ranking = sorted(results, key=lambda item: item["paridade_liquida_brl_saca"], reverse=True)
    for idx, row in enumerate(ranking, start=1):
        row["rank"] = idx

    best = ranking[0]
    worst = ranking[-1]
    spread_saca = round(best["paridade_liquida_brl_saca"] - worst["paridade_liquida_brl_saca"], 3)
    gain_total = round(best["receita_liquida_lote_brl"] - worst["receita_liquida_lote_brl"], 2)

    sensitivity = _build_sensitivity_matrix(
        best["fob_efetivo_usd_t"],
        fx_val,
        best["custos_totais_brl_t"],
    )

    return {
        "origem": origin_key,
        "eixos": int(eixos),
        "retorno_vazio": bool(retorno_vazio),
        "cambio_brl_usd_utilizado": fx_val,
        "live_ptax_data": ptax_info.get("status") == "ok",
        "romaneio": romaneio,
        "melhor_corredor": best,
        "pior_corredor": worst,
        "ganho_vs_pior_brl_saca": spread_saca,
        "ganho_total_lote_brl": gain_total,
        "ranking": ranking,
        "sensitivity": sensitivity,
        "source": "deterministic_arbitrage_antt_ref",
        "note": "Tabela ANTT e despesas portuárias são referenciais; valide cotações finais com transportadora/terminal.",
    }
