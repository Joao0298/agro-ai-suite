---
name: agro-controle-perdas
agent: agente_agrochain_campo
mcp_server: agrochain-mcp
human_gate: false
description: Monitora telemetria IoT e estima perdas pós-colheita frente ao baseline de 15-20%.
---
# Skill: Controle de Perdas e Telemetria IoT

## Objetivo
Consumir `simular_telemetria_iot` e `estimar_perdas_pos_colheita` no `agrochain-mcp` para quantificar perdas e retorno financeiro da mitigação.

## Entradas
- `volume_toneladas`, `taxa_perda_pct`, `preco_tonelada_brl` (opcional, padrão 2200).

## Regras de Execução
1. Comparar `taxa_perda_pct` com a referência de baseline `17.5%` (faixa 15–20%).
2. Retornar delta em toneladas e em R$, além de recomendações de manejo.
