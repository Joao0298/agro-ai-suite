---
name: agro-rastreabilidade-lote
agent: agente_agrochain_campo
mcp_server: agrochain-mcp
human_gate: true
description: Registra e verifica lotes agrícolas com hash determinístico no ledger do AgroChain.
---
# Skill: Rastreabilidade de Lote (AgroChain)

## Objetivo
Gerar registro auditável de lote com cultura, origem, data e hash SHA-256 verificável.

## Entradas
- `cultura`, `origem`, `peso_toneladas`, `silo_id`.

## Gate Humano (Fail-Closed)
- Verificação de hash é automática.
- Gravação definitiva de novo lote no ledger/Supabase exige aprovação humana.
