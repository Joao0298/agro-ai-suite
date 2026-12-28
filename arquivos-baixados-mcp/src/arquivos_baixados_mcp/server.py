import os
from pathlib import Path
from mcp.server.fastmcp import FastMCP
from .sandbox import DownloadsSandbox

mcp = FastMCP("arquivos-baixados-mcp")
sandbox = DownloadsSandbox(os.getenv("DOWNLOADS_DIR", str(Path.home() / "Downloads")))


@mcp.tool()
def listar_arquivos(subpasta: str = "", limite: int = 100) -> list[dict]:
    """Lista apenas arquivos suportados dentro de DOWNLOADS_DIR, com metadados limitados."""
    return sandbox.list_files(subpasta, limite)


@mcp.tool()
def ler_arquivo(caminho_relativo: str) -> dict:
    """Lê CSV, XLSX, PDF, JSON, TXT ou XML com limites e redação de dados sensíveis."""
    return sandbox.read_file(caminho_relativo)


@mcp.tool()
def buscar_arquivos(termo: str, subpasta: str = "", limite: int = 50) -> list[dict]:
    """Busca texto em arquivos suportados; resultados passam por redação de dados sensíveis."""
    return sandbox.search_files(termo, subpasta, limite)


@mcp.tool()
def organizar_arquivo(caminho_relativo: str, acao: str,
                      pasta_destino: str | None = None, novo_nome: str | None = None,
                      confirmar: bool = False) -> dict:
    """Pré-visualiza mover/renomear/excluir; nenhuma mutação sem confirmar=true explícito."""
    return sandbox.organize_file(caminho_relativo, acao, destination_folder=pasta_destino,
                                 new_name=novo_nome, confirmar=confirmar)


def main() -> None:
    mcp.run(transport=os.getenv("MCP_TRANSPORT", "stdio"))



# PRD-compatible tool names. Existing generic tools remain available for backwards compatibility.
@mcp.tool()
def listar_baixados(subpasta: str = "", limite: int = 100) -> list[dict]:
    """PRD alias: list supported files inside DOWNLOADS_DIR."""
    return sandbox.list_files(subpasta, limite)


@mcp.tool()
def ler_arquivo_baixado(caminho_relativo: str) -> dict:
    """PRD alias: read and redact a supported local document."""
    return sandbox.read_file(caminho_relativo)


@mcp.tool()
def buscar_nos_baixados(termo: str, subpasta: str = "", limite: int = 50) -> list[dict]:
    """PRD alias: search supported local documents."""
    return sandbox.search_files(termo, subpasta, limite)


@mcp.tool()
def mover_arquivo_baixado(caminho_relativo: str, pasta_destino: str, confirmar: bool = False) -> dict:
    """PRD alias: preview a move; execution requires confirmar=true."""
    return sandbox.organize_file(caminho_relativo, "move",
                                 destination_folder=pasta_destino, confirmar=confirmar)

if __name__ == "__main__":
    main()
