# PRD — AgroLog MCP

## Objetivo
Servidores MCP modulares para logística de exportação agrícola dos corredores produtivos brasileiros a portos nacionais.

## Módulos
- agrolog-mcp: cálculos determinísticos, catálogo estático de portos e adapter tributário em shadow mode.
- arquivos-baixados-mcp: leitura e movimentação controlada em DOWNLOADS_DIR.
- agrobr-mcp / mcp-agro-brasil: conectores opcionais e independentes.
- Workbench tributário: adapter plugável; nenhuma conexão ou regra fiscal é presumida.

## Requisitos
FR-01 conciliação futura com lote_id; FR-02 funções puras; FR-03 data_operacao_iso e flags de regime via adapter; FR-04 proveniência/stub explícitos; FR-05 catálogo de portos e cut-off.
RNF: confinamento do filesystem, defesa traversal/symlink, limites de leitura, stdio e isolamento de falhas externas.

## Aceite
Meta 100% cobertura dos módulos puros, filesystem e adapter; testes traversal/symlink; contrato adapter documentado; nenhuma integração live sem evidência.

## Premissas v0.1
Frete, FOB e câmbio são entradas do chamador. Fórmula de romaneio é protótipo percentual, não padrão comercial universal; exige validação contratual. O servidor de arquivos já extrai texto de PDF e dados tabulares de XLSX com limites; OCR de documentos escaneados, parsers fiscais validados NF-e/CT-e/DUE, TMS, booking real, lineup, transmissão fiscal e cálculo tributário permanecem fora do v0.1.

## Roadmap
1. Fundação e testes.
2. Parsers XML NF-e/CT-e, XLSX e PDF com revisão humana.
3. Workbench em shadow mode.
4. TMS, pátio, terminais e fontes de mercado.
