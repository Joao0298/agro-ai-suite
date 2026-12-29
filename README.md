# Agro AI Suite

Conjunto de três soluções complementares de **Inteligência Artificial, Big Data e Automação para Logística no Agronegócio**, voltadas à redução de perdas operacionais e visibilidade da cadeia de suprimentos (soja, milho e suínos — referência Toledo/PR).

## Demanda e Soluções

| Projeto | Demanda / Problema | Solução | Stack principal | Status |
| :--- | :--- | :--- | :--- | :--- |
| **[AgroLog AI Dashboard](./agrolog-dashboard)** | Dados logísticos espalhados em documentos não estruturados (PDFs/notas), rotas pouco otimizadas e baixa observabilidade operacional. | Painel web com IA generativa (Gemini) para extração estruturada de pedidos, previsão de rotas (VRP) e inteligência agrícola. | React 19, TypeScript, Vite, Recharts, `@google/genai` | MVP funcional (7 componentes auxiliares vazios no roadmap) |
| **[AgroLogistics MCP Server](./agrologistics-mcp)** | Agentes de IA e copilotos não têm acesso padronizado a dados de silos IoT, status de entregas e prazos logísticos. | Servidor **Model Context Protocol (MCP)** expondo recursos e ferramentas (`listar_silos`, `status_entrega`, `prever_prazo`) com cliente integrável ao Claude ou modo local. | Python, FastMCP, Pydantic, scikit-learn, Anthropic SDK | Pronto para teste local (dados simulados) |
| **[AgroChain Insights](./agrochain-insights)** | Perdas logísticas de 15–20% (conforme PDR de referência) agravadas por falta de integração entre notas fiscais e sensores IoT. | Pipeline ETL + modelo preditivo (regressão linear) e dashboard interativo para monitorar perdas previstas e simular retorno operacional. | Python, pandas, scikit-learn, Matplotlib, Streamlit | MVP corrigido (dados simulados) |

## Estrutura do Repositório

```text
agro-ai-suite/
├── docs/
│   └── ARQUITETURA.md
├── agrolog-dashboard/        # Aplicação web (React + Vite + Gemini API)
├── agrologistics-mcp/        # Servidor e cliente MCP (Python + FastMCP)
├── agrochain-insights/       # Pipeline ETL/ML e dashboard (Streamlit)
├── .gitignore
├── LICENSE
└── README.md
```

## Início Rápido

Cada módulo é independente e pode ser executado isoladamente:

1. **AgroLog AI Dashboard**: veja [`agrolog-dashboard/README.md`](./agrolog-dashboard/README.md) (`npm install`, configure `.env`, `npm run dev`).
2. **AgroLogistics MCP Server**: veja [`agrologistics-mcp/README.md`](./agrologistics-mcp/README.md) (`pip install -r requirements.txt`, `python agro_client.py`).
3. **AgroChain Insights**: veja [`agrochain-insights/README.md`](./agrochain-insights/README.md) (`pip install -r requirements.txt`, `python etl_ml_pipeline.py`, `streamlit run app.py`).

## Como Subir para o GitHub

```bash
git init
git add .
git commit -m "chore: estrutura inicial do repositório agro-ai-suite"
git branch -M main
git remote add origin https://github.com/Joao0298/agro-ai-suite.git
git push -u origin main
```

## Próximos Passos (Roadmap)

- Substituir dados simulados de silos, entregas e notas fiscais por APIs/bancos reais (ex.: PostgreSQL/Supabase e API do INMET para clima).
- Implementar ou remover os 7 componentes vazios (`0 bytes`) listados em `agrolog-dashboard/README.md`.
- Adicionar testes automatizados (unitários para ETL e tools MCP) e CI via GitHub Actions.
- Expor o servidor MCP do `agrologistics-mcp` como backend consultável pelo painel `agrolog-dashboard`.

## Nota sobre Dados e Simulações

Os exemplos de notas fiscais, sensores IoT, rotas e histórico de entregas presentes nos projetos são **dados simulados para demonstração e prototipagem**.

## Autor

**João Felipe Nunes da Silva** — Big Data no Agronegócio & Inteligência Artificial.

## AgroLog MCP — Export Logistics Foundation

The export logistics foundation is being developed as two independent MCP servers:
- [agrolog-mcp](./agrolog-mcp): deterministic freight, indicative FOB parity, weighbill and shipment-window tools, plus a non-blocking tax shadow adapter.
- [arquivos-baixados-mcp](./arquivos-baixados-mcp): sandboxed CSV/XLSX/PDF/JSON/TXT/XML discovery and extraction under DOWNLOADS_DIR, with redaction and explicitly confirmed organization.
- [PRD](./docs/PRD-AGROLOG-MCP.md): requirements, assumptions, security boundaries and roadmap.

These modules do not replace the existing [AgroLogistics demo MCP](./agrologistics-mcp). External market feeds, TMS/terminal integrations, fiscal engine connectivity and OCR for scanned documents, live market feeds, TMS/terminal integrations and fiscal engine connectivity are not connected in this foundation.

## Additional MCP servers (AgroLOB + Downloads)

- [AgroLOB MCP](./agrolob-mcp): commodity quote stub, crop estimate, weather stub, agricultural unit conversion, source-status resource and crop-margin prompt.
- [Downloads MCP](./arquivos-baixados-mcp): sandboxed CSV/XLSX/PDF/JSON/TXT/XML listing, reading, search and explicitly confirmed organization.
- [Complete setup, contracts, security and client configuration](./docs/MCP-SERVERS.md).

## AgroLog OS v2.0 — Todas as 4 Fases + Hierarquia Multi-Agente

O ecossistema integra [agrolog-dashboard](./agrolog-dashboard) (React 19), [agrolog-copilot](./agrolog-copilot), [agents](./agents) (8 skills `SKILL.md`), [agrochain-mcp](./agrochain-mcp) e [gateway](./gateway) v2.0:
- **Fase 1 (Base & CI):** `HumanGate` persistente em **SQLite** com segregação de funções, **`agrolog-dashboard` conectado ao Gateway** (`CopilotGatewayHub.tsx`) e CI no GitHub Actions (`.github/workflows/ci.yml`).
- **Fase 2 (Piloto Operacional):** Regras contratuais escalonadas (`calcular_romaneio_contratual`), ingestão de planilha de balança (CSV/XLSX) e exportação de dossiê **HTML/PDF e JSON** com selo SHA-256.
- **Fase 3 (Multi-usuário & RBAC):** `SQLiteCopilotStore` (pronto para Postgres/Supabase via `StoreProtocol`) e `RBACManager` (`viewer`, `operator`, `approver`, `admin`) via `AGROLOG_ENFORCE_AUTH=true`.
- **Fase 4 (EUDR, Adaptadores & Hierarquia):** Validador **EUDR** (CAR + GeoJSON >4 ha + pré-DDS SHA-256), adaptadores corporativos (`FileDropERPAdapter`, `ShadowCBSIBSTaxAdapter`, stubs explícitos TOTVS/MQTT), **Hierarquia Multi-Agente** (Pesquisa → Arquitetura → Especialistas → Validador/Crítico em loop) e **`ContinuousLearningEngine`**. Veja [`docs/LEARNING_AND_HIERARCHY.md`](./docs/LEARNING_AND_HIERARCHY.md).

```bash
# Backend + Testes
python3 -m venv .venv
.venv/bin/pip install -e ./agrolog-mcp -e ./agrolob-mcp -e ./arquivos-baixados-mcp -e ./agrolog-copilot
.venv/bin/pip install -r gateway/requirements.txt pytest httpx
.venv/bin/pytest -v
.venv/bin/uvicorn gateway.main:app --host 127.0.0.1 --port 8000

# Dashboard React 19 (em outro terminal)
cd agrolog-dashboard && npm install && npm run dev
```

