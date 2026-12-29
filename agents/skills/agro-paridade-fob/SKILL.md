---
name: agro-paridade-fob
agent: agente_comercial_exportacao
mcp_server: agrolog-mcp
human_gate: true
description: Calcula paridade FOB indicativa, frete determinístico e conversão de unidades agrícolas.
---
# Skill: Paridade FOB e Margem de Exportação

## Objetivo
Executar cálculo determinístico via `agrolog-mcp` e conversões de unidades via `agrolob-mcp`, sem cálculos aproximados por LLM.

## Entradas
- `preco_saca_brl`, `frete_brl_t`, `cambio_usd_brl`, `despesas_portuarias_brl_t`.

## Regras de Execução
1. Converter saca de 60 kg para R$/t (`preco_saca_brl * 1000 / 60`).
2. Somar frete e despesas portuárias e dividir pelo câmbio.
3. Declarar explicitamente que o valor é indicativo (dados simulados até integração de cotações reais).

## Gate Humano (Fail-Closed)
- Simulação de paridade é automática.
- Travamento de preço ou emissão de proposta comercial exige aprovação humana.
