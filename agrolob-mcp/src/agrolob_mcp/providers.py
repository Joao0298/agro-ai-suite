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
