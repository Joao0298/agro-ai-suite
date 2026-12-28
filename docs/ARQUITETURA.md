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
