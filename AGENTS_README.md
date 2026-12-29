# AgroLog OS — Kit de Agentes, Skills, MCP e Gateway Unificado

Integrado ao repositório `agro-ai-suite` e unificado com o **Cenário B** (`agrolog-copilot`, parser seguro NF-e/CT-e, conectores PTAX/Open-Meteo *fail-closed* e `AuditLedger` SHA-256 persistente).

## Estrutura

```text
agents/
  skills/
    agro-ingest-romaneio/SKILL.md
    agro-despacho-vrp/SKILL.md
    agro-paridade-fob/SKILL.md
    agro-controle-perdas/SKILL.md
    agro-rastreabilidade-lote/SKILL.md
  __init__.py
  human_gate.py
  registry.py
  orchestrator.py       # Unificado com XML parser, sandbox, PTAX/Open-Meteo e AuditLedger
  tests/
    test_orchestrator.py
    test_gateway_integration.py
agrochain-mcp/
  __init__.py
  server.py             # SDK oficial mcp.server.fastmcp + integração opcional com AuditLedger
  requirements.txt
gateway/
  __init__.py
  main.py               # Gateway FastAPI unificado (agentes + HumanGate + Cenário B + UI web)
  requirements.txt
```

## Como executar localmente

1. Instale os pacotes e dependências no `.venv`:
   ```bash
   .venv/bin/pip install -e ./agrolog-mcp -e ./agrolob-mcp -e ./arquivos-baixados-mcp -e ./agrolog-copilot
   .venv/bin/pip install -r gateway/requirements.txt pytest httpx
   ```
2. Rode todos os testes (todos os módulos + integração):
   ```bash
   .venv/bin/pytest -v
   ```
3. Suba o **Gateway Unificado** (UI web com abas Dossiê, Agentes & Gate Humano, Console MCP e Ledger SHA-256):
   ```bash
   .venv/bin/uvicorn gateway.main:app --host 127.0.0.1 --port 8000
   ```
4. Opcionalmente, execute o servidor MCP `agrochain-mcp` standalone:
   ```bash
   .venv/bin/python agrochain-mcp/server.py
   ```
