from __future__ import annotations

import json
import math
import os

from mcp.server.fastmcp import FastMCP

from .core import converter_unidade_agro as convert_units
from .core import estimativa_safra as estimate_crop
from .providers import StubCommodityQuoteConnector, StubWeatherConnector

mcp = FastMCP("agrolob-mcp")
market_connector = StubCommodityQuoteConnector()
weather_connector = StubWeatherConnector()


@mcp.tool()
def cotacao_commodity(commodity: str, moeda: str = "BRL") -> dict:
    """Explicit connector stub: no real market source is configured."""
    return market_connector.quote(commodity, moeda)


@mcp.tool()
def estimativa_safra(area_ha: float, produtividade_kg_ha: float, perdas_percentual: float = 0.0) -> dict:
    """Estimate crop output in metric tonnes from caller-supplied values."""
    return estimate_crop(area_ha, produtividade_kg_ha, perdas_percentual)


@mcp.tool()
def clima_regional(regiao: str, data_iso: str | None = None) -> dict:
    """Explicit connector stub: no real weather source is configured."""
    return weather_connector.get_weather(regiao, data_iso)


@mcp.tool()
def converter_unidade_agro(valor: float, unidade_origem: str, unidade_destino: str) -> dict:
    """Convert compatible agricultural units (mass, area, length or rainfall)."""
    return convert_units(valor, unidade_origem, unidade_destino)


@mcp.resource("agrolob://fontes/status")
def fontes_status() -> str:
    """Machine-readable provenance state for external data connectors."""
    return json.dumps({
        "server": "agrolob-mcp",
        "status": "operational_local_helpers",
        "market_data": {"status": "stub_not_connected", "provider": None, "real_data": False},
        "weather_data": {"status": "stub_not_connected", "provider": None, "real_data": False},
        "crop_estimation": {"status": "deterministic_user_inputs", "real_data": False},
        "unit_conversion": {"status": "deterministic", "real_data": False},
    }, ensure_ascii=True)


@mcp.prompt()
def analise_margem_safra(cultura: str, producao_t: float, preco_brl_t: float,
                         custo_total_brl: float, perdas_percentual: float = 0.0) -> str:
    """Prompt for margin analysis with explicit assumptions and missing-data checks."""
    if not cultura.strip() or len(cultura) > 80:
        raise ValueError("cultura must contain 1..80 characters")
    for name, value in (
        ("producao_t", producao_t),
        ("preco_brl_t", preco_brl_t),
        ("custo_total_brl", custo_total_brl),
    ):
        number = float(value)
        if not math.isfinite(number) or number < 0:
            raise ValueError(f"{name} must be finite and non-negative")
    losses = float(perdas_percentual)
    if not math.isfinite(losses) or not 0 <= losses <= 100:
        raise ValueError("perdas_percentual must be between 0 and 100")
    return (
        f"Analise a margem da safra de {cultura}. Entradas informadas: producao={producao_t} t; "
        f"preco informado=R$ {preco_brl_t}/t; custo total informado=R$ {custo_total_brl}; "
        f"perdas estimadas={perdas_percentual}%. Calcule receita bruta e margem somente a partir "
        "dessas entradas. Declare unidades, formulas, limitacoes e dados ausentes. Nao invente "
        "cotacoes, clima, produtividade, custos, impostos ou dados externos. Separe fatos informados de "
        "hipoteses e recomende validacao agronomica/comercial."
    )


def main() -> None:
    mcp.run(transport=os.getenv("MCP_TRANSPORT", "stdio"))


if __name__ == "__main__":
    main()
