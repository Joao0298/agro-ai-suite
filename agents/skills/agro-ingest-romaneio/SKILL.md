---
name: agro-ingest-romaneio
agent: agente_documental
mcp_server: arquivos-baixados-mcp
human_gate: true
description: Descobre e extrai romaneios, NF-es, CSVs, XLSX e PDFs de carga em sandbox (DOWNLOADS_DIR).
---
# Skill: Ingestão de Romaneio e NF-e

## Objetivo
Ler documentos de carga sob `DOWNLOADS_DIR` ou texto colado pelo operador e retornar JSON estruturado validado.

## Entradas
- `raw_text` (string) ou `file_path` validado dentro de `DOWNLOADS_DIR`.

## Regras de Execução
1. Nunca acessar caminhos fora de `DOWNLOADS_DIR`.
2. Extrair `cultura`, `peso_toneladas`, `origem`, `destino` e `frete_estimado_brl`.
3. Sinalizar explicitamente qualquer campo ausente em `missing_fields`.

## Gate Humano (Fail-Closed)
- Leitura e extração são livres.
- Criar rota operacional a partir do documento exige aprovação humana explícita.
