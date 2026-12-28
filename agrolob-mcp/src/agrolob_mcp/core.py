from __future__ import annotations

from typing import Final

COMMODITIES: Final = {"soja", "milho", "trigo", "cafe", "algodao"}
UNITS: Final = {
    "kg": ("mass", 1.0), "t": ("mass", 1000.0), "ton": ("mass", 1000.0),
    "g": ("mass", 0.001), "saca_60kg": ("mass", 60.0),
    "ha": ("area", 1.0), "m2": ("area", 0.0001),
    "km": ("length", 1000.0), "m": ("length", 1.0),
    "mm": ("rainfall", 1.0), "cm": ("rainfall", 10.0),
    "c": ("temperature", 1.0), "celsius": ("temperature", 1.0),
}


def _number(name: str, value: float, *, allow_zero: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError(f"{name} must be finite")
    if number < 0 or (number == 0 and not allow_zero):
        raise ValueError(f"{name} must be {'non-negative' if allow_zero else 'positive'}")
    return number


def cotacao_commodity_stub(commodity: str, currency: str = "BRL") -> dict:
    commodity = commodity.strip().lower()
    currency = currency.strip().upper()
    if commodity not in COMMODITIES:
        raise ValueError(f"Unsupported commodity. Allowed: {', '.join(sorted(COMMODITIES))}")
    if currency not in {"BRL", "USD"}:
        raise ValueError("currency must be BRL or USD")
    return {
        "commodity": commodity, "currency": currency, "status": "stub_not_connected",
        "source": None, "price": None, "unit": "BRL/t" if currency == "BRL" else "USD/t",
        "is_real_market_data": False,
        "message": "No market provider configured; no quote or price has been retrieved.",
    }


def estimativa_safra(area_ha: float, produtividade_kg_ha: float, perdas_percentual: float = 0.0) -> dict:
    area = _number("area_ha", area_ha)
    yield_kg = _number("produtividade_kg_ha", produtividade_kg_ha)
    losses = _number("perdas_percentual", perdas_percentual, allow_zero=True)
    if losses > 100:
        raise ValueError("perdas_percentual must be between 0 and 100")
    gross_kg = area * yield_kg
    net_kg = gross_kg * (1 - losses / 100)
    return {
        "area_ha": round(area, 4), "produtividade_kg_ha": round(yield_kg, 2),
        "perdas_percentual": round(losses, 3), "producao_bruta_t": round(gross_kg / 1000, 4),
        "producao_estimada_liquida_t": round(net_kg / 1000, 4),
        "premissas": "Arithmetic estimate from caller inputs only; not an agronomic forecast.",
    }


def clima_regional_stub(regiao: str, data_iso: str | None = None) -> dict:
    region = regiao.strip()
    if not region or len(region) > 120:
        raise ValueError("regiao must contain 1..120 characters")
    if data_iso is not None and (not data_iso.strip() or len(data_iso) > 40):
        raise ValueError("data_iso must be a non-empty date/time string up to 40 characters")
    return {
        "regiao": region, "data_solicitada": data_iso, "status": "stub_not_connected",
        "source": None, "observations": None, "forecast": None, "is_real_weather_data": False,
        "message": "No weather provider configured; no observation or forecast is available.",
    }


def converter_unidade_agro(valor: float, unidade_origem: str, unidade_destino: str) -> dict:
    amount = _number("valor", valor, allow_zero=True)
    source = unidade_origem.strip().lower()
    target = unidade_destino.strip().lower()
    if source not in UNITS or target not in UNITS:
        raise ValueError(f"Unsupported unit. Allowed: {', '.join(sorted(UNITS))}")
    source_dimension, source_factor = UNITS[source]
    target_dimension, target_factor = UNITS[target]
    if source_dimension != target_dimension:
        raise ValueError(f"Incompatible dimensions: {source_dimension} and {target_dimension}")
    converted = amount * source_factor / target_factor
    return {
        "valor_origem": amount, "unidade_origem": source,
        "valor_convertido": round(converted, 8), "unidade_destino": target,
        "dimensao": source_dimension,
        "premissa": "Fixed-factor conversion; temperature conversion is Celsius identity only.",
    }
