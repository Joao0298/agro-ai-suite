# AgroLogistics MCP Server

## Demanda que Atende
Gestores e analistas de logística agro precisam consultar rapidamente **riscos em silos** (como umidade elevada), **status de entregas** e **previsão de prazo sob chuva** sem alternar entre planilhas, ERPs e mensagens. Agentes de IA também não conseguem consumir esses dados sem uma interface padronizada.

## Solução Proposta
Um servidor **Model Context Protocol (MCP)** em Python (`FastMCP`) que expõe dados e modelos preditivos de forma tipada para qualquer cliente ou agente LLM compatível:

- **Resource `agro://estoque_graos`**: estoque atual dos silos em JSON.
- **Tool `listar_silos`**: retorna silos com alerta automático de umidade (`> 14%`).
- **Tool `status_entrega`**: consulta histórico de entregas por ID.
- **Tool `prever_prazo`**: modelo de regressão linear (`scikit-learn`) que soma o tempo base da rota ao atraso estimado por dias de chuva.

Inclui ainda `agro_client.py`, que executa o servidor via `stdio`, funciona em **modo local** (sem chave) e integra opcionalmente com **Claude (`ANTHROPIC_API_KEY`)** para gerar alertas executivos.

## Como Executar

```bash
cd agrologistics-mcp
pip install -r requirements.txt
cp .env.example .env
# Opcional: preencha ANTHROPIC_API_KEY para habilitar o resumo via Claude
python agro_client.py
```

## Dados e Limitações

Os silos (`S001`, `S002`) e as 6 entregas de exemplo (`E001`–`E006`) são **simulados** para demonstração de arquitetura MCP.
