---
name: agro-despacho-vrp
agent: agente_logistica_vrp
mcp_server: agrologistics-mcp
human_gate: true
description: Consulta silos, status de entrega, previsão de prazo e otimização de rotas VRP.
---
# Skill: Despacho e Otimização VRP

## Objetivo
Consultar `listar_silos`, `status_entrega` e `prever_prazo` no servidor `agrologistics-mcp` e propor plano de despacho otimizado.

## Entradas
- `distancia_km`, `clima` (`bom` | `chuva` | `severo`), `fila_porto_h`.

## Regras de Execução
1. Calcular velocidade média, tempo de trânsito, prazo total e risco de atraso.
2. Comparar cenário atual vs. cenário otimizado (km e frete).

## Gate Humano (Fail-Closed)
- Consultas e simulações são automáticas.
- Alterar rota em andamento ou confirmar despacho exige aprovação humana.
