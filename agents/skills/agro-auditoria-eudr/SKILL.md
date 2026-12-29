---
name: agro-auditoria-eudr
agent: agente_compliance_eudr
mcp_server: agrolog-mcp
human_gate: true
description: Valida código CAR, geometria GeoJSON (>4 ha exige polígono) e gera pré-DDS EUDR (UE 2023/1115).
---
# Skill: Auditoria de Conformidade EUDR

## Objetivo
Validar requisitos técnicos da EUDR (corte 31/12/2020, código CAR, anel GeoJSON fechado no Brasil e regra >4 ha) via `agrolog-mcp.eudr.validar_conformidade_eudr`.

## Limite Honesto
- Não executa checagem satelital oficial PRODES/DETER; sempre marca `official_satellite_verified: false` e `requires_human_review: true`.

## Gate Humano (Fail-Closed)
- Validação técnica pré-DDS é automática.
- Envio oficial de Declaração de Diligência Devida (DDS) ao TRACES exige aprovação humana.
