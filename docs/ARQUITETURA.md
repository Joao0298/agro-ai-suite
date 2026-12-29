# Arquitetura e Visão Integrada

O ecossistema **Agro AI Suite** é dividido em três camadas que podem evoluir separadamente ou em conjunto:

```text
[Documentos / PDFs / Notas Fiscais]     [Sensores IoT / Silos / Clima]
                 │                                     │
                 ▼                                     ▼
        agrochain-insights                   agrologistics-mcp
       (ETL + ML + Streamlit)          (FastMCP Resources & Tools)
                 │                                     │
                 └──────────────────┬──────────────────┘
                                    ▼
                           agrolog-dashboard
                  (Interface Web + Gemini AI Agents)
```

## Papel de Cada Módulo

- **`agrolog-dashboard`**: camada visual e analítica para operação diária, usando Gemini (`@google/genai`) para estruturar pedidos a partir de texto livre, sugerir rotas otimizadas e gerar previsões agrícolas.
- **`agrologistics-mcp`**: camada de interoperabilidade para agentes de IA (padrão MCP), permitindo que qualquer cliente compatível consulte estoque de silos (`agro://estoque_graos`), alertas de umidade (`listar_silos`), histórico (`status_entrega`) e estimativa de atraso por chuva (`prever_prazo`).
- **`agrochain-insights`**: laboratório de dados e protótipo de ETL/ML focado em integrar notas fiscais e sensores IoT para estimar perdas logísticas e gerar gráficos executivos.

## Camada de Copiloto / Agente MCP (Cenário B — `agrolog-copilot`, `agents/`, `agrochain-mcp/`, `gateway/`)

Para operar sobre os documentos que a empresa já recebe sem substituir o ERP/TMS existente, o ecossistema integra o [`agrolog-copilot`](../agrolog-copilot), o registro de skills e gate humano *fail-closed* em [`agents/`](../agents), o servidor [`agrochain-mcp`](../agrochain-mcp) e o [`gateway/main.py`](../gateway/main.py):

```text
[NF-e / CT-e XML na DOWNLOADS_DIR]      [5 Skills SKILL.md + HumanGate]
              │                                         │
              ▼                                         ▼
   arquivos-baixados-mcp (Sandbox)             agents/orchestrator.py
              │                                         │
              └──────────────────┬──────────────────────┘
                                 ▼
   agrolog-mcp (XML + Romaneio + Frete + PTAX/FOB + Clima + Janela + Tax Shadow)
   + agrolob-mcp + agrochain-mcp (IoT / Perdas / Hash Lote)
                                 │
                                 ▼
   gateway/main.py (FastAPI Unificado + AuditLedger SHA-256 JSONL)
                                 │
                                 ▼
   Interface Web Local (Dossiê, Agentes & Gate Humano, Console MCP, Ledger)
```

- **Segurança & Proveniência**: bloqueio explícito de DTD/XXE em XML, mascaramento de CNPJ/CPF/chave de acesso, conectores públicos opcionais (BCB PTAX e Open-Meteo) *fail-closed* (nunca inventam valores offline), `HumanGate` *fail-closed* para ações de commit e revisão humana obrigatória.

