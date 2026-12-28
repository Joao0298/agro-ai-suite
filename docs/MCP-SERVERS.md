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
- Tools: calcular_frete_porto, paridade_exportacao, registrar_romaneio_exportacao, checar_janela_embarque and auditar_tributacao_lote.
- Resource: agrolog://portos/nacionais.
- Pure calculations use caller-supplied values; FOB/FX and freight are not live quotes.
- TaxWorkbenchAdapter is injected by the host and always runs in non-blocking shadow mode. The default adapter is an explicit local stub.
- Weighbill shrink logic is a prototype formula and must be validated against each commercial contract.
- No tax engine, TMS, carrier, terminal, booking or live market provider is connected.

Install independently from agrolog-mcp with pip install -e ".[dev]", run pytest, then python -m agrolog_mcp.server.
See PRD-AGROLOG-MCP.md for assumptions, acceptance criteria and roadmap.