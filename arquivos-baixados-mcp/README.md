# Arquivos Baixados MCP

Independent stdio MCP server sandboxed to DOWNLOADS_DIR (defaults to the current user's Downloads folder).

## Tools
The PRD-compatible tools are listar_baixados, ler_arquivo_baixado, buscar_nos_baixados and mover_arquivo_baixado. Existing aliases listar_arquivos, ler_arquivo, buscar_arquivos and organizar_arquivo remain available.

## Security
- Relative paths only; resolve and containment checks keep access below DOWNLOADS_DIR.
- Symlink components are rejected and external links are skipped.
- Supported formats: CSV, XLSX, PDF, JSON, TXT and XML.
- Default file size cap is 5 MB; extraction is bounded (CSV rows, spreadsheet sheets/columns/rows, PDF pages and text length).
- Sensitive values such as email, CPF, CNPJ, phone and credential-like JSON keys are redacted in extracted content.
- Organize operations are preview-only by default. Move, rename or delete requires explicit confirmar=true. Destination folders are allowlisted and overwrite is disabled.
- No file execution tool exists.

## Run
Create a Python 3.11+ virtual environment, install this module with pip install -e ".[dev]", then run pytest and arquivos-baixados-mcp. Set DOWNLOADS_DIR to the exact folder the MCP may access.

PDF OCR, archive extraction and direct external cloud access are not included.
## Dependency versions and setup
Python 3.11 or newer is required. Runtime dependencies are declared in pyproject.toml and requirements.txt: the official MCP SDK, openpyxl, pypdf and defusedxml. Development dependencies include pytest and pytest-cov.

From this package directory:
    python -m pip install -e ".[dev]"
    $env:DOWNLOADS_DIR = "<ABSOLUTE_PATH_TO_DOWNLOADS>"
    $env:MCP_TRANSPORT = "stdio"
    pytest -q
    arquivos-baixados-mcp

## Tool contracts and limits
- listar_arquivos / listar_baixados: up to 200 supported file entries by default, maximum 200 per call.
- ler_arquivo / ler_arquivo_baixado: one supported file at a time; default maximum file size 5,000,000 bytes.
- buscar_arquivos / buscar_nos_baixados: case-insensitive search over extracted text; bounded result count and snippets.
- organizar_arquivo: action is move, rename or delete. The default confirmar=false returns a plan and changes nothing. Pass confirmar=true only after reviewing the plan.
- Move destinations are exactly AgroLog/Processados, AgroLog/Relatorios and AgroLog/Temporarios. Rename remains in the same directory. Overwrite is disabled.

Format handling: CSV reads up to 500 rows; XLSX reads up to 10 sheets, 200 rows and 40 columns per sheet; PDF extracts text from up to 30 pages (no OCR); JSON is parsed with credential and personal-field redaction; TXT is bounded to 100,000 characters; XML is parsed with defusedxml to reject entity expansion.

## Client configuration
See ../docs/mcp-servers.example.json for the secret-free MCP client example. Set DOWNLOADS_DIR to the exact directory the server is allowed to access; do not point it at a drive root or a general documents folder.

## Security boundary
All requested paths must be relative. Every resolution uses Path.resolve() and checks is_relative_to() against the canonical sandbox root. Traversal components, absolute paths and symlink/junction escapes are rejected. Content redaction is defensive and pattern/field based; it is not a substitute for data classification or a guarantee that arbitrary unstructured personal information can always be detected. Do not expose this server to untrusted clients or use it to process files outside the intended Downloads sandbox.
