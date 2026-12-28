"""Cliente MCP para AgroLogistics integrado com Claude (ou modo local sem chave)."""

import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

load_dotenv()

SERVER_SCRIPT = str(Path(__file__).resolve().parent / "agro_logistics_server.py")


async def run_client() -> None:
    server = StdioServerParameters(
        command=sys.executable,
        args=[SERVER_SCRIPT],
        env=None,
    )
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            silos_result = await session.call_tool("listar_silos", {})
            silos = json.loads(silos_result.content[0].text)

            status_result = await session.call_tool("status_entrega", {"id_entrega": "E001"})
            status_e001 = status_result.content[0].text

            prazo_result = await session.call_tool(
                "prever_prazo",
                {"origem": "Toledo", "destino": "Santos", "chuva_prevista": 1},
            )
            prazo_to_santos = prazo_result.content[0].text

            api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
            if not api_key:
                print("=== Modo local (ANTHROPIC_API_KEY não configurada) ===")
                print("Silos:", json.dumps(silos, ensure_ascii=False, indent=2))
                print("Entrega E001:", status_e001)
                print("Previsão Toledo -> Santos:", prazo_to_santos)
                return

            from anthropic import Anthropic

            model_name = os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20240620")
            client = Anthropic(api_key=api_key)
            prompt = f"""
Você é um consultor de logística no agronegócio. Baseado nesses dados reais:
- Silos: {json.dumps(silos, ensure_ascii=False)}
- Status entrega E001: {status_e001}
- Previsão prazo Toledo-Santos (1 dia chuva): {prazo_to_santos}

Gere um alerta curto em português: foque em riscos (umidade, atrasos) e sugestões de ação para otimizar (ex.: realocar estoque).
Mantenha conciso, como um dashboard.
"""
            resp = client.messages.create(
                model=model_name,
                max_tokens=300,
                messages=[{"role": "user", "content": prompt}],
            )
            print(resp.content[0].text)


if __name__ == "__main__":
    asyncio.run(run_client())
