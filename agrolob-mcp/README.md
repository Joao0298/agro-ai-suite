# AgroLOB MCP

Modular Python MCP server for agricultural commodity references, crop arithmetic and unit conversion. Uses the official MCP Python SDK FastMCP over stdio.

## Install and run
Python 3.11+:
    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -e ".[dev]"
    pytest -q
    agrolob-mcp
Or run python -m agrolob_mcp.server with PYTHONPATH=src.

## Tools
- cotacao_commodity(commodity, moeda="BRL"): explicit stub; price/source are null and is_real_market_data=false. No market provider is connected.
- estimativa_safra(area_ha, produtividade_kg_ha, perdas_percentual=0): deterministic arithmetic from caller inputs. Production is in metric tonnes; net output applies stated loss percentage.
- clima_regional(regiao, data_iso=None): explicit weather stub; no observation or forecast is fabricated.
- converter_unidade_agro(valor, unidade_origem, unidade_destino): converts supported units within a physical dimension: kg/t/ton/g/60 kg sack, ha/m2, km/m, mm/cm and Celsius identity.

## Resource and prompt
- Resource agrolob://fontes/status: machine-readable provider and provenance state.
- Prompt analise_margem_safra: requests margin analysis based only on caller-supplied production, price, cost and loss assumptions; instructs the model not to invent external data.

## Assumptions and validation
Numeric inputs must be finite and non-negative; area, productivity and conversion factors representing quantities must be positive where appropriate. Crop losses are between 0 and 100 percent. Currency is limited to BRL/USD. Commodity identifiers are limited to soja, milho, trigo, cafe and algodao. Cross-dimension conversions are rejected. A 60 kg sack is an explicit conversion unit, not a universal contract standard. Crop output is arithmetic, not a yield forecast.

## Extensible connectors
The default market and weather integrations implement replaceable Protocol contracts in providers.py. Stub providers are injected by default; a future real provider must be explicitly configured and publish provenance metadata.

## Configuration and limitations
MCP_TRANSPORT=stdio is the default. No API keys or external credentials are required. External market/weather integrations must publish source, timestamp, unit and provenance metadata before returning real values. No live prices, weather, yield model, farm records or external APIs are connected.
