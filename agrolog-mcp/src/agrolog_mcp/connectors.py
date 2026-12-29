"""Optional public connectors (BCB PTAX and Open-Meteo) with fail-closed behavior."""

from __future__ import annotations

import json
import unicodedata
import urllib.parse
import urllib.request
from datetime import date, timedelta
from typing import Any, Callable

JsonFetcher = Callable[[str, float], dict[str, Any]]

CORREDOR_COORDS: dict[str, dict[str, Any]] = {
    "toledo_pr": {"nome": "Toledo/PR", "lat": -24.7136, "lon": -53.7431},
    "cascavel_pr": {"nome": "Cascavel/PR", "lat": -24.9555, "lon": -53.4552},
    "paranagua_pr": {"nome": "Paranaguá/PR", "lat": -25.5163, "lon": -48.5225},
    "santos_sp": {"nome": "Santos/SP", "lat": -23.9608, "lon": -46.3336},
    "rio_grande_rs": {"nome": "Rio Grande/RS", "lat": -32.0350, "lon": -52.0986},
    "itaqui_ma": {"nome": "Itaqui/MA", "lat": -2.5789, "lon": -44.3672},
    "sao_francisco_do_sul_sc": {
        "nome": "São Francisco do Sul/SC",
        "lat": -26.2433,
        "lon": -48.6383,
    },
}

_REGION_ALIASES: dict[str, str] = {
    "toledo": "toledo_pr",
    "toledo/pr": "toledo_pr",
    "toledo_pr": "toledo_pr",
    "cascavel": "cascavel_pr",
    "cascavel/pr": "cascavel_pr",
    "cascavel_pr": "cascavel_pr",
    "paranagua": "paranagua_pr",
    "paranagua/pr": "paranagua_pr",
    "porto de paranagua": "paranagua_pr",
    "paranagua_pr": "paranagua_pr",
    "santos": "santos_sp",
    "santos/sp": "santos_sp",
    "porto de santos": "santos_sp",
    "santos_sp": "santos_sp",
    "rio grande": "rio_grande_rs",
    "rio_grande": "rio_grande_rs",
    "rio grande/rs": "rio_grande_rs",
    "porto de rio grande": "rio_grande_rs",
    "rio_grande_rs": "rio_grande_rs",
    "itaqui": "itaqui_ma",
    "itaqui/ma": "itaqui_ma",
    "porto do itaqui": "itaqui_ma",
    "itaqui_ma": "itaqui_ma",
    "sao francisco do sul": "sao_francisco_do_sul_sc",
    "sao francisco do sul/sc": "sao_francisco_do_sul_sc",
    "porto de sao francisco do sul": "sao_francisco_do_sul_sc",
    "sao_francisco_do_sul": "sao_francisco_do_sul_sc",
    "sao_francisco_do_sul_sc": "sao_francisco_do_sul_sc",
}


def _strip_accents(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def _resolve_corridor_region(regiao: str) -> tuple[str, dict[str, Any]]:
    key = _strip_accents(regiao.strip().lower()).replace(" - ", "/")
    if key in _REGION_ALIASES:
        canonical = _REGION_ALIASES[key]
        return canonical, CORREDOR_COORDS[canonical]
    allowed = ", ".join(sorted(CORREDOR_COORDS))
    raise ValueError(f"Unsupported corridor region '{regiao}'. Allowed: {allowed}")


def _default_json_fetcher(url: str, timeout_s: float) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "agrolog-mcp/0.1"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:  # noqa: S310 - fixed HTTPS APIs
        raw = resp.read().decode("utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Expected JSON object response")
    return data


def consultar_ptax_bcb(
    data_iso: str | None = None,
    *,
    allow_live: bool = True,
    timeout_s: float = 5.0,
    fetcher: JsonFetcher | None = None,
) -> dict[str, Any]:
    """Fetch official USD/BRL PTAX rate from Banco Central Olinda API (fail-closed)."""
    if data_iso is not None:
        base_date = date.fromisoformat(data_iso.strip()[:10])
    else:
        base_date = date.today()

    if not allow_live:
        return {
            "status": "offline_or_unavailable",
            "source": "bcb_ptax_olinda",
            "live_market_data": False,
            "cambio_brl_usd": None,
            "cotacao_compra": None,
            "cotacao_venda": None,
            "data_cotacao": None,
            "error": "Live network calls disabled (allow_live=False)",
        }

    fetch = fetcher or _default_json_fetcher
    last_error = "No PTAX quote returned in lookback window"
    for offset in range(0, 6):
        candidate = base_date - timedelta(days=offset)
        formatted = candidate.strftime("%m-%d-%Y")
        url = (
            "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
            f"CotacaoDolarDia(dataCotacao=@dataCotacao)?@dataCotacao='{formatted}'"
            "&$top=10&$format=json"
        )
        try:
            payload = fetch(url, timeout_s)
        except Exception as exc:
            last_error = str(exc)
            return {
                "status": "offline_or_unavailable",
                "source": "bcb_ptax_olinda",
                "live_market_data": False,
                "cambio_brl_usd": None,
                "cotacao_compra": None,
                "cotacao_venda": None,
                "data_cotacao": None,
                "error": last_error,
            }
        values = payload.get("value") if isinstance(payload, dict) else None
        if isinstance(values, list) and values:
            latest = values[-1]
            venda = latest.get("cotacaoVenda")
            compra = latest.get("cotacaoCompra")
            if venda is None:
                last_error = "PTAX response missing cotacaoVenda"
                continue
            return {
                "status": "ok",
                "source": "bcb_ptax_olinda",
                "live_market_data": True,
                "cambio_brl_usd": round(float(venda), 4),
                "cotacao_compra": round(float(compra), 4) if compra is not None else None,
                "cotacao_venda": round(float(venda), 4),
                "data_cotacao": candidate.isoformat(),
                "data_hora_cotacao": latest.get("dataHoraCotacao"),
            }

    return {
        "status": "offline_or_unavailable",
        "source": "bcb_ptax_olinda",
        "live_market_data": False,
        "cambio_brl_usd": None,
        "cotacao_compra": None,
        "cotacao_venda": None,
        "data_cotacao": None,
        "error": last_error,
    }


def consultar_clima_corredor(
    regiao: str,
    dias: int = 5,
    *,
    allow_live: bool = True,
    timeout_s: float = 5.0,
    fetcher: JsonFetcher | None = None,
) -> dict[str, Any]:
    """Fetch corridor weather forecast from Open-Meteo (fail-closed)."""
    canonical, info = _resolve_corridor_region(regiao)
    if not isinstance(dias, int) or isinstance(dias, bool) or not 1 <= dias <= 7:
        raise ValueError("dias must be an integer between 1 and 7")

    if not allow_live:
        return {
            "status": "offline_or_unavailable",
            "source": "open_meteo",
            "regiao_id": canonical,
            "regiao": info["nome"],
            "live_weather_data": False,
            "dias_chuva_previstos": None,
            "precipitacao_mm_total": None,
            "error": "Live network calls disabled (allow_live=False)",
        }

    query = urllib.parse.urlencode({
        "latitude": info["lat"],
        "longitude": info["lon"],
        "daily": "precipitation_sum,temperature_2m_max",
        "timezone": "America/Sao_Paulo",
        "forecast_days": dias,
    })
    url = f"https://api.open-meteo.com/v1/forecast?{query}"
    fetch = fetcher or _default_json_fetcher
    try:
        payload = fetch(url, timeout_s)
        daily = payload.get("daily")
        if not isinstance(daily, dict):
            raise ValueError("Open-Meteo response missing 'daily' block")
        precip = daily.get("precipitation_sum") or []
        temps = daily.get("temperature_2m_max") or []
        times = daily.get("time") or []
        if not isinstance(precip, list) or not precip:
            raise ValueError("Open-Meteo response missing precipitation_sum values")
        precip_floats = [float(p or 0.0) for p in precip]
        rain_days = sum(1 for p in precip_floats if p >= 2.0)
        total_mm = sum(precip_floats)
        return {
            "status": "ok",
            "source": "open_meteo",
            "regiao_id": canonical,
            "regiao": info["nome"],
            "live_weather_data": True,
            "dias_analisados": len(precip_floats),
            "dias_chuva_previstos": rain_days,
            "precipitacao_mm_total": round(total_mm, 2),
            "previsao_diaria": [
                {
                    "data": times[i] if i < len(times) else None,
                    "precipitacao_mm": round(precip_floats[i], 2),
                    "temp_max_c": round(float(temps[i]), 1) if i < len(temps) and temps[i] is not None else None,
                }
                for i in range(len(precip_floats))
            ],
        }
    except Exception as exc:
        return {
            "status": "offline_or_unavailable",
            "source": "open_meteo",
            "regiao_id": canonical,
            "regiao": info["nome"],
            "live_weather_data": False,
            "dias_chuva_previstos": None,
            "precipitacao_mm_total": None,
            "error": str(exc),
        }
