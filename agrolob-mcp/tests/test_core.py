import pytest

from agrolob_mcp.core import (
    clima_regional_stub, converter_unidade_agro, cotacao_commodity_stub, estimativa_safra,
)
from agrolob_mcp.providers import StubCommodityQuoteConnector, StubWeatherConnector
from agrolob_mcp.server import analise_margem_safra, fontes_status


def test_market_stub_is_explicit_and_has_no_price():
    result = cotacao_commodity_stub("soja")
    assert result["status"] == "stub_not_connected"
    assert result["price"] is None and result["is_real_market_data"] is False


def test_weather_stub_and_validation():
    result = clima_regional_stub("Oeste do Parana")
    assert result["status"] == "stub_not_connected" and result["observations"] is None
    with pytest.raises(ValueError):
        clima_regional_stub(" ")


def test_provider_interfaces_have_safe_stub_defaults():
    market = StubCommodityQuoteConnector().quote("milho")
    weather = StubWeatherConnector().get_weather("South")
    assert market["source"] is None and market["price"] is None
    assert weather["source"] is None and weather["forecast"] is None


def test_crop_estimate_and_losses():
    result = estimativa_safra(100, 4000, 10)
    assert result["producao_bruta_t"] == 400
    assert result["producao_estimada_liquida_t"] == 360
    with pytest.raises(ValueError):
        estimativa_safra(1, 2, 101)


def test_unit_conversions():
    assert converter_unidade_agro(2, "t", "kg")["valor_convertido"] == 2000
    assert converter_unidade_agro(3, "ha", "m2")["valor_convertido"] == 30000
    assert converter_unidade_agro(120, "saca_60kg", "kg")["valor_convertido"] == 7200
    with pytest.raises(ValueError):
        converter_unidade_agro(1, "ha", "kg")


def test_status_resource_and_margin_prompt():
    status = fontes_status()
    assert "stub_not_connected" in status and "real_data" in status
    prompt = analise_margem_safra("soja", 100, 1200, 80000, 5)
    assert "nao invente" in prompt.lower()
    with pytest.raises(ValueError):
        analise_margem_safra("", 100, 1, 1)
    with pytest.raises(ValueError):
        analise_margem_safra("soja", float("inf"), 1, 1)
