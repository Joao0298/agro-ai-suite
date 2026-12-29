---
name: agro-contrato-romaneio
agent: agente_contratual_balanca
mcp_server: agrolog-mcp
human_gate: true
description: Aplica tabelas contratuais configuráveis de quebra de umidade, impureza e avariados no romaneio.
---
# Skill: Romaneio Contratual Configurável

## Objetivo
Calcular descontos escalonados (umidade normal vs. umidade crítica, impureza e avariados) via `agrolog-mcp.contracts.calcular_romaneio_contratual`.

## Perfis disponíveis
- `padrao_exportacao_soja`
- `milho_cooperativa_pr`
- `soja_premium_eudr`

## Gate Humano (Fail-Closed)
- Simulação de quebra é automática.
- Aceite definitivo do romaneio ou contestação comercial exige aprovação humana.
