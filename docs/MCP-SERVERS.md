# MCP servers: agricultural helpers and safe Downloads

Two additional independent Python MCP servers use the official MCP Python SDK and stdio transport. Install each package separately.

## Quick start
    cd agrolob-mcp
    python -m pip install -e ".[dev]"
    pytest -q
    python -m agrolob_mcp.server

    cd ..\arquivos-baixados-mcp
    python -m pip install -e ".[dev]"
    $env:DOWNLOADS_DIR = "$HOME\Downloads"
    pytest -q
    python -m arquivos_baixados_mcp.server

See each package README for complete contracts, limits, assumptions and examples. Secret-free client configuration: mcp-servers.example.json.

## Agrolob MCP
Tools: cotacao_commodity, estimativa_safra, clima_regional, converter_unidade_agro. Resource: agrolob://fontes/status. Prompt: analise_margem_safra. Market and weather connectors are labelled stubs and never return fabricated real-world data.

## Downloads MCP
Tools: listar_arquivos, ler_arquivo, buscar_arquivos, organizar_arquivo. Formats: CSV, XLSX, PDF, JSON, TXT and XML (XML parsing uses defusedxml to reject entity expansion). Paths are confined to DOWNLOADS_DIR; traversal, absolute paths and symlinks are rejected. Move/rename/delete are preview-only unless confirmar=true is explicitly provided. Move destinations are allowlisted. File content is bounded and common personal/credential patterns are redacted.

Each package declares dependencies in pyproject.toml; no shared global environment or API secrets are required.

## AgroLog Export Logistics

The separate agrolog-mcp package provides:
- Tools: calcular_frete_porto, paridade_exportacao, registrar_romaneio_exportacao, calcular_romaneio_contratual, checar_janela_embarque, auditar_tributacao_lote, extrair_documento_fiscal_xml, consultar_ptax_bcb, consultar_clima_corredor and validar_conformidade_eudr.
- Resource: agrolog://portos/nacionais.
- Pure calculations use caller-supplied values; FOB/FX and freight are not live quotes.
- calcular_romaneio_contratual supports configurable profiles (`padrao_exportacao_soja`, `milho_cooperativa_pr`, `soja_premium_eudr`) with stepped moisture discounts above critical thresholds.
- validar_conformidade_eudr validates CAR format, Brazil WGS84 GeoJSON (>4 ha requires Polygon/MultiPolygon), cutoff date (2020-12-31) and pre-DDS SHA-256 hash (`official_satellite_verified=False`).
- extrair_documento_fiscal_xml parses SEFAZ NF-e/CT-e XML safely (DTD/XXE rejected, defusedxml, masked CNPJ/CPF/access keys, requires_human_review=True).
- consultar_ptax_bcb (Banco Central Olinda) and consultar_clima_corredor (Open-Meteo) are optional, fail-closed public connectors: if offline or disabled, they return status=offline_or_unavailable and None values rather than fabricated data.
- TaxWorkbenchAdapter is injected by the host and always runs in non-blocking shadow mode (`ShadowCBSIBSTaxAdapter` in `agrolog-copilot` provides indicative shadow-only estimates).
- Weighbill shrink logic is a prototype formula and must be validated against each commercial contract.
- No tax engine, TMS, carrier or booking provider is connected.

In agrolob-mcp, `OpenMeteoWeatherConnector` is available as an optional `WeatherConnector` implementation; `StubWeatherConnector` and `StubCommodityQuoteConnector` remain the safe defaults.

For end-to-end orchestration with Gateway v2.0 (FastAPI, SQLite store, RBAC, SHA-256 JSONL audit ledger, hierarchical multi-agent loop and continuous learning), see `gateway/main.py` and `docs/LEARNING_AND_HIERARCHY.md`.

Install independently from agrolog-mcp with pip install -e ".[dev]", run pytest, then python -m agrolog_mcp.server.
See PRD-AGROLOG-MCP.md for assumptions, acceptance criteria and roadmap.