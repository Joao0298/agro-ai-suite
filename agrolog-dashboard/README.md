# AgroLog AI Dashboard

## Demanda que Atende
Equipes de logística agrícola frequentemente recebem pedidos e comprovantes em **formatos não estruturados** (texto livre, mensagens, PDFs), o que atrasa o planejamento de frota, aumenta o retrabalho manual e dificulta a visibilidade da cadeia de suprimentos.

## Solução Proposta
Aplicação web interativa em React 19 + TypeScript que consome o **AgroLog OS Gateway (v2.1)** para:
- Extrair dados estruturados de pedidos (`extractDataFromDocument` → `POST /api/v1/ai/extract-order`).
- Prever e explicar rotas otimizadas (`predictOptimalRoute` → `POST /api/v1/ai/predict-route`).
- Gerar previsões agrícolas (`getAgriculturalPrediction` → `POST /api/v1/ai/crop-prediction`).
- Operar o **Copilot Gateway Hub** (dossiê auditável, exportação HTML/PDF autenticada, validador EUDR pré-DDS, fila HumanGate SQLite, hierarquia multi-agente e aprendizado contínuo).
- Reunir visões com *code splitting* (`React.lazy`): **AI Agent Hub**, **Copilot Gateway**, **Overview**, **Fleet Timeline**, **Order Sync List**, **Weather Calendar** e **AI Feedback Kanban**.

> **Segurança:** A `GEMINI_API_KEY` **não é mais** empacotada no frontend. Configure-a apenas no ambiente do backend (`gateway/main.py`).

## Como Executar Localmente

1. Na raiz do repositório, suba o Gateway (opcionalmente com `GEMINI_API_KEY`):

```bash
.venv/bin/uvicorn gateway.main:app --host 127.0.0.1 --port 8000
```

2. Em outro terminal, suba o dashboard:

```bash
cd agrolog-dashboard
npm ci
npm run dev
```

Acesse `http://localhost:3000`. As chamadas `/api`, `/skills`, `/orchestrate`, `/approvals` e `/health` são encaminhadas ao Gateway pelo proxy do Vite.

## Estrutura Principal

- `App.tsx`: navegação com `React.lazy` entre visões ativas.
- `services/gatewayService.ts`: cliente tipado para o Gateway v2.1 (com suporte a RBAC em memória via `X-API-Key` e `X-Actor-Id`).
- `services/geminiService.ts`: fachada que delega chamadas de IA ao backend do Gateway (sem SDK nem chave no navegador).
- `components/`: módulos de UI ativos (`CopilotGatewayHub`, `Dashboard`, `AIAgentHub`, `FleetTimeline`, `OrderSyncList`, `WeatherCalendar`, `AiFeedbackKanban`, `DocumentProcessor`, `Sidebar`, etc.).
- `vite.config.ts`: proxy local para o Gateway e *code splitting* (`react-vendor`, `charts-vendor`).
