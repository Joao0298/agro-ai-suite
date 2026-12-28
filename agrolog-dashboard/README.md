# AgroLog AI Dashboard

## Demanda que Atende
Equipes de logística agrícola frequentemente recebem pedidos e comprovantes em **formatos não estruturados** (texto livre, mensagens, PDFs), o que atrasa o planejamento de frota, aumenta o retrabalho manual e dificulta a visibilidade da cadeia de suprimentos.

## Solução Proposta
Aplicação web interativa em React + TypeScript que utiliza **Gemini API (`@google/genai`)** para:
- Extrair dados estruturados de pedidos a partir de documentos (`extractDataFromDocument`).
- Prever e explicar rotas otimizadas considerando capacidade e restrições (`predictOptimalRoute`).
- Gerar previsões agrícolas com janelas de colheita e fatores de risco (`getAgriculturalPrediction`).
- Reunir visões de **AI Agent Hub**, **Overview**, **Fleet Timeline**, **Order Sync List**, **Weather Calendar** e **AI Feedback Kanban**.

## Como Executar Localmente

```bash
cd agrolog-dashboard
npm install
cp .env.example .env
# Preencha GEMINI_API_KEY no arquivo .env
npm run dev
```

Acesse `http://localhost:3000`.

## Estrutura Principal

- `App.tsx`: navegação entre visões ativas.
- `services/geminiService.ts`: schemas JSON e chamadas ao SDK `@google/genai`.
- `components/`: módulos de UI ativos (`Dashboard`, `AIAgentHub`, `FleetTimeline`, `OrderSyncList`, `WeatherCalendar`, `AiFeedbackKanban`, `DocumentProcessor`, `Sidebar`, etc.).
- `vite.config.ts`: mapeia `GEMINI_API_KEY` do `.env` para `process.env.API_KEY`.

## Pendências Conhecidas

Os arquivos abaixo estão vazios (`0 bytes`) na exportação original do AI Studio e **não são importados** pelo `App.tsx`:
- `components/Header.tsx`
- `components/Footer.tsx`
- `components/TabNavigation.tsx`
- `components/LogisticsHub.tsx`
- `components/AuditTrail.tsx`
- `components/AiObservatory.tsx`
- `components/CropIntelligence.tsx`
