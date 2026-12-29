import pytest

from agrolog_mcp.connectors import consultar_clima_corredor, consultar_ptax_bcb
from agrolob_mcp.providers import OpenMeteoWeatherConnector


def test_ptax_weekend_lookback_and_success():
    calls = []

    def fake_fetcher(url: str, timeout_s: float) -> dict:
        calls.append(url)
        # First call (Sunday 2026-12-27) returns empty; second call (Saturday) empty; third (Friday) returns rate
        if "12-25-2026" in url:
            return {
                "value": [
                    {
                        "cotacaoCompra": 5.6420,
                        "cotacaoVenda": 5.6485,
                        "dataHoraCotacao": "2026-12-25 13:05:00.000",
                    }
                ]
            }
        return {"value": []}

    res = consultar_ptax_bcb("2026-12-27", fetcher=fake_fetcher)
    assert res["status"] == "ok"
    assert res["live_market_data"] is True
    assert res["cambio_brl_usd"] == 5.6485
    assert res["data_cotacao"] == "2026-12-25"
    assert len(calls) == 3


def test_ptax_offline_and_failure_fail_closed():
    off = consultar_ptax_bcb(allow_live=False)
    assert off["status"] == "offline_or_unavailable"
    assert off["live_market_data"] is False
    assert off["cambio_brl_usd"] is None

    def failing_fetcher(url: str, timeout_s: float) -> dict:
        raise TimeoutError("network timeout")

    err = consultar_ptax_bcb("2026-12-28", fetcher=failing_fetcher)
    assert err["status"] == "offline_or_unavailable"
    assert err["live_market_data"] is False
    assert err["cambio_brl_usd"] is None
    assert "timeout" in err["error"]


def test_corridor_weather_success_and_validation():
    def fake_weather(url: str, timeout_s: float) -> dict:
        return {
            "daily": {
                "time": ["2026-12-28", "2026-12-29", "2026-12-30"],
                "precipitation_sum": [0.4, 8.2, 12.5],
                "temperature_2m_max": [28.0, 24.5, 23.1],
            }
        }

    res = consultar_clima_corredor("Paranaguá/PR", dias=3, fetcher=fake_weather)
    assert res["status"] == "ok"
    assert res["live_weather_data"] is True
    assert res["dias_chuva_previstos"] == 2
    assert res["precipitacao_mm_total"] == 21.1

    off = consultar_clima_corredor("Toledo", allow_live=False)
    assert off["status"] == "offline_or_unavailable"
    assert off["dias_chuva_previstos"] is None

    with pytest.raises(ValueError):
        consultar_clima_corredor("Cidade Inexistente")
    with pytest.raises(ValueError):
        consultar_clima_corredor("Santos", dias=10)


def test_agrolob_open_meteo_connector_fail_closed():
    conn_off = OpenMeteoWeatherConnector(allow_live=False)
    res = conn_off.get_weather("Toledo/PR")
    assert res["status"] == "offline_or_unavailable"
    assert res["is_real_weather_data"] is False

    def fake_ok(url: str, timeout_s: float) -> dict:
        return {"daily": {"precipitation_sum": [0.0, 5.0]}}

    conn_ok = OpenMeteoWeatherConnector(fetcher=fake_ok)
    ok = conn_ok.get_weather("Paranaguá")
    assert ok["status"] == "ok"
    assert ok["is_real_weather_data"] is True
