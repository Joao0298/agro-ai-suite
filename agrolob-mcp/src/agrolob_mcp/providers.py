from __future__ import annotations

from typing import Protocol

from .core import clima_regional_stub, cotacao_commodity_stub


class CommodityQuoteConnector(Protocol):
    """Replaceable contract for a licensed commodity-price provider."""
    def quote(self, commodity: str, currency: str = "BRL") -> dict: ...


class WeatherConnector(Protocol):
    """Replaceable contract for a regional weather provider."""
    def get_weather(self, region: str, date_iso: str | None = None) -> dict: ...


class StubCommodityQuoteConnector:
    """Safe default: no provider, no source and no invented price."""
    def quote(self, commodity: str, currency: str = "BRL") -> dict:
        return cotacao_commodity_stub(commodity, currency)


class StubWeatherConnector:
    """Safe default: no provider, no observation and no invented forecast."""
    def get_weather(self, region: str, date_iso: str | None = None) -> dict:
        return clima_regional_stub(region, date_iso)


class OpenMeteoWeatherConnector:
    """Optional WeatherConnector backed by Open-Meteo (fail-closed, never fabricates data)."""

    COORDS: dict[str, tuple[float, float]] = {
        "toledo": (-24.7136, -53.7431),
        "cascavel": (-24.9555, -53.4552),
        "paranagua": (-25.5163, -48.5225),
        "santos": (-23.9608, -46.3336),
        "rio grande": (-32.0350, -52.0986),
        "itaqui": (-2.5789, -44.3672),
    }

    def __init__(self, *, allow_live: bool = True, timeout_s: float = 5.0, fetcher=None) -> None:
        self.allow_live = allow_live
        self.timeout_s = timeout_s
        self.fetcher = fetcher

    def get_weather(self, region: str, date_iso: str | None = None) -> dict:
        import json
        import unicodedata
        import urllib.parse
        import urllib.request

        clean = region.strip()
        if not clean:
            raise ValueError("regiao must be non-empty")
        if not self.allow_live:
            return {
                "regiao": clean,
                "data_solicitada": date_iso,
                "status": "offline_or_unavailable",
                "source": "open_meteo",
                "observations": None,
                "forecast": None,
                "is_real_weather_data": False,
                "message": "Live weather calls disabled (allow_live=False).",
            }

        norm = "".join(
            ch for ch in unicodedata.normalize("NFKD", clean.lower())
            if not unicodedata.combining(ch)
        )
        matched = next((coords for key, coords in self.COORDS.items() if key in norm), None)
        if matched is None:
            return {
                "regiao": clean,
                "data_solicitada": date_iso,
                "status": "region_not_mapped",
                "source": "open_meteo",
                "observations": None,
                "forecast": None,
                "is_real_weather_data": False,
                "message": "Region coordinates not mapped in OpenMeteoWeatherConnector.",
            }

        lat, lon = matched
        query = urllib.parse.urlencode({
            "latitude": lat,
            "longitude": lon,
            "daily": "precipitation_sum,temperature_2m_max",
            "timezone": "America/Sao_Paulo",
            "forecast_days": 5,
        })
        url = f"https://api.open-meteo.com/v1/forecast?{query}"
        try:
            if self.fetcher is not None:
                payload = self.fetcher(url, self.timeout_s)
            else:
                req = urllib.request.Request(url, headers={"User-Agent": "agrolob-mcp/0.1"})
                with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:  # noqa: S310
                    payload = json.loads(resp.read().decode("utf-8"))
            daily = payload.get("daily")
            if not isinstance(daily, dict):
                raise ValueError("Missing daily block in Open-Meteo response")
            return {
                "regiao": clean,
                "data_solicitada": date_iso,
                "status": "ok",
                "source": "open_meteo",
                "observations": None,
                "forecast": daily,
                "is_real_weather_data": True,
                "message": "Forecast retrieved from Open-Meteo.",
            }
        except Exception as exc:
            return {
                "regiao": clean,
                "data_solicitada": date_iso,
                "status": "offline_or_unavailable",
                "source": "open_meteo",
                "observations": None,
                "forecast": None,
                "is_real_weather_data": False,
                "message": f"Open-Meteo unavailable: {exc}",
            }

