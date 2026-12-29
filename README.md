# Agro AI Suite

Conjunto de três soluções complementares de **Inteligência Artificial, Big Data e Automação para Logística no Agronegócio**, voltadas à redução de perdas operacionais e visibilidade da cadeia de suprimentos (soja, milho e suínos — referência Toledo/PR).

## Demanda e Soluções

| Projeto | Demanda / Problema | Solução | Stack principal | Status |
| :--- | :--- | :--- | :--- | :--- |
| **[AgroLog AI Dashboard](./agrolog-dashboard)** | Dados logísticos espalhados em documentos não estruturados (PDFs/notas), rotas pouco otimizadas e baixa observabilidade operacional. | Painel web React 19 integrado ao Gateway v2.2 (IA Gemini segura no backend, dossiê, EUDR, HumanGate e RBAC via API Key/JWT). | React 19, TypeScript, Vite, Recharts | Ativo (code splitting, sem chave no cliente) |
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

## AgroLog OS v2.2 — Pronto para Produção (PostgreSQL, JWT, Observabilidade & Cloud)

- **Multi-backend (SQLite ↔ PostgreSQL/Supabase):** `PostgresCopilotStore`, `HumanGate` (com `SELECT ... FOR UPDATE`) e `PostgresAuditLedger` (com `pg_advisory_xact_lock`), ativados automaticamente via `DATABASE_URL` usando [`migrations/001_initial_postgres.sql`](./migrations/001_initial_postgres.sql).
- **Autenticação & RBAC Fail-Closed:** suporte a `X-API-Key` e **`Authorization: Bearer <JWT>`** (HS256/RS256/ES256, compatível com Supabase Auth via `app_metadata.role`), com `AGROLOG_ENV=production` forçando autenticação obrigatória.
- **Gemini seguro no backend:** todas as chamadas de IA passam pelo Gateway (`gateway/ai_service.py`), zero chave no frontend.
- **Observabilidade:** middleware `X-Request-ID`, logs JSON estruturados com redação automática de segredos, `GET /ready` e `GET /metrics` (Prometheus).
- **Deploy:** `Dockerfile`, `docker-compose.yml`, `docker-compose.prod.yml`, `deploy/render.yaml`, `deploy/cloudrun-service.yaml` e guia em [`docs/PRODUCTION_DEPLOY.md`](./docs/PRODUCTION_DEPLOY.md).

## AgroLog OS v2.3 — Conectores de Campo, Upload Piloto & Transporte MCP `stdio`

- **EUDR Satelital (INPE TerraBrasilis WFS):** `consultar_terrabrasilis_wfs` em `agrolog-mcp/src/agrolog_mcp/eudr.py` (opcional, *fail-closed* via `allow_live_satellite=true`).
- **Ingestão Real IoT & ERP:** migração [`migrations/002_iot_and_erp.sql`](./migrations/002_iot_and_erp.sql), parser MQTT (`parse_mqtt_silo_payload`) e webhooks `POST /api/v1/iot/telemetry`, `GET /api/v1/iot/silos`, `POST /api/v1/erp/orders/ingest` e `GET /api/v1/erp/orders`.
- **Upload Seguro de Piloto:** `POST /api/v1/sandbox/upload` (`.xml`, `.csv`, `.xlsx`) com bloqueio de *traversal*, limite de tamanho e validação anti-XXE antes de gravar em disco — disponível nas duas UIs.
- **CLI de Piloto & Teste MCP Real:** execute `.venv/bin/python scripts/run_pilot_check.py --input-dir <pasta> --output-dir <saida>` para validar XMLs/planilhas reais e `pytest -v` (que agora valida `agrolog-mcp` e `agrologistics-mcp` via JSON-RPC `stdio` real).

## AgroLog OS v3.0 — Tracks 1–5 (Enterprise, Campo, Arbitragem, EUDR & SaaS)

- **Track 1 — WhatsApp & OCR Multimodal de Balança:** webhook `GET/POST /api/v1/channels/whatsapp/webhook` (Meta Cloud API com HMAC `X-Hub-Signature-256`, Evolution API e formato genérico) + `POST /api/v1/ai/ocr-weighbill` (Gemini multimodal no backend). Confiança `< 0.85` ou umidade `> 14%` abre aprovação automática no `HumanGate`.
- **Track 2 — Arbitragem Multi-Porto & Piso ANTT:** `calcular_piso_minimo_antt` (coeficientes referenciais granel sólido — não consulta API live ANTT) e `simular_arbitragem_multi_porto` (`POST /api/v1/arbitrage/multi-port`) comparando os 5 portos com matriz de sensibilidade `3×3` (FX × FOB) e stress de frete `+10%`.
- **Track 3 — Solver VRP Determinístico (CVRPTW + 2-opt):** `solve_vrp_deterministic` (`POST /api/v1/vrp/solve`) com Haversine × 1,28, capacidade, janelas temporais, clima/chuva (OLS) e piso ANTT; o LLM atua apenas na explicação executiva do plano.
- **Track 4 — Fiscal SEFAZ Mod-11 & Pacote EUDR TRACES NT:** validação de chave 44 dígitos Mod-11, DV de CNPJ e CFOP/NCM agro em `xml_parser.py`, exportação de pacote pré-DDS (`GET /api/v1/dossier/{lote_id}/eudr-package` `.zip` com `manifest_traces_nt.json`, `geometry.geojson`, `dossier.json`, `dossier.html` e `SHA256SUMS.txt`) e mapa vetorial interativo `EudrGeoMap.tsx` (WGS84, pure SVG).
- **Track 5 — Multi-Tenant SaaS & ROI Executivo:** migração [`migrations/003_multitenant_and_roi.sql`](./migrations/003_multitenant_and_roi.sql), isolamento por `tenant_id` (anti-spoofing quando `auth` está ativo) em `store.py`, `HumanGate`, `learning.py`, sandbox de arquivos e painel de ROI (`GET /api/v1/analytics/roi` e `GET /api/v1/analytics/roi/export?format=csv` — valores financeiros protegidos explicitamente indicativos).

## AgroLog OS v3.1 — Hardening Multi-Tenant, Rate Limiting & Migration Runner

- **Ledger SHA-256 Multi-Tenant:** `AuditLedger` (JSONL) e `PostgresAuditLedger` agora gravam e filtram `tenant_id` em `append`, `list_blocks`, `GET /api/v1/ledger` e `GET /api/v1/status`, mantendo compatibilidade retroativa com blocos legados.
- **Sandbox Isolada em `/orchestrate` e Diretório Irmão:** tenants não-default ficam em `.tenants_<sandbox>/<tenant_id>` fora do sandbox `default`, e `AgroLogOrchestrator` usa `sandbox_resolver` em `_run_ingest_romaneio` para impedir leitura cruzada.
- **Allowlist MCP Completa:** `POST /api/v1/mcp/invoke` e o Console MCP da UI estática agora expõem `calcular_piso_minimo_antt`, `simular_arbitragem_multi_porto` e `otimizar_rotas_vrp`.
- **Rate Limiting Deslizante:** [`gateway/rate_limit.py`](./gateway/rate_limit.py) (`AGROLOG_RATE_LIMIT_RPM`, padrão `120` rpm em produção, `0` em dev/testes; `/health`, `/ready` e `/metrics` isentos).
- **Roteamento WhatsApp Multi-Tenant:** `AGROLOG_WHATSAPP_TENANT_MAP` mapeia `phone_number_id` (Meta Cloud API) para `tenant_id` no modo HMAC antes do fallback `X-Tenant-Id`.
- **Runner de Migrações:** `.venv/bin/python scripts/apply_migrations.py --dry-run` (aplica `001`→`002`→`003` em ordem lexical e registra em `schema_migrations`).
- **UI Estática Sincronizada (`v3.1`):** campo `Tenant ID`, download do pacote `EUDR TRACES (.zip)` e presets v3.0 no Console MCP.

## AgroLog OS v3.2 — Alertas Outbound (Anti-SSRF + HMAC) & React Dashboard Live

- **Motor de Alertas Outbound:** [`gateway/notifications.py`](./gateway/notifications.py) com validação anti-SSRF (HTTPS em produção, bloqueio de `localhost`, `.local`, `.internal` e IPs privados/loopback/metadata), assinatura HMAC `X-AgroLog-Signature-256`, histórico isolado por tenant e rotas `GET /api/v1/alerts` e `POST /api/v1/alerts/test` (`approver`/`admin`).
- **Disparos Automáticos:** eventos críticos em `POST /api/v1/iot/telemetry` (umidade/temperatura), `POST /api/v1/ai/ocr-weighbill` (HumanGate) e `POST /api/v1/dossier/run` (umidade alta ou divergência de peso NF-e vs CT-e).
- **Dashboard React Totalmente Unificado:** `Dashboard.tsx` (tela inicial com KPIs reais, gráfico de silos IoT, formulário de telemetria e alertas outbound), `OrderSyncList.tsx` (ERP live + formulário), `AiFeedbackKanban.tsx` (HumanGate real + feedback contínuo), `AIAgentHub.tsx` (fila HumanGate real + solver VRP 2-opt), `WeatherCalendar.tsx` (5 corredores portuários + OLS) e `Sidebar.tsx` em Português.

```bash
# Backend + Testes + Lint
python3 -m venv .venv
.venv/bin/pip install -e ./agrolog-mcp -e ./agrolob-mcp -e ./arquivos-baixados-mcp -e ./agrolog-copilot
.venv/bin/pip install -r gateway/requirements.txt pytest httpx ruff
.venv/bin/ruff check agrolog-mcp agrolob-mcp arquivos-baixados-mcp agrolog-copilot agents gateway agrologistics-mcp agrochain-mcp scripts
.venv/bin/pytest -v
.venv/bin/python scripts/run_pilot_check.py --input-dir agrolog-copilot/samples
.venv/bin/uvicorn gateway.main:app --host 127.0.0.1 --port 8000

# Dashboard React 19 (em outro terminal)
cd agrolog-dashboard && npm ci && npm run dev

# Docker Compose com PostgreSQL (produção)
cp .env.production.example .env
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```
