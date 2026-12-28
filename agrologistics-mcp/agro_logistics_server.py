"""Servidor MCP para AgroLogistics (grãos, silos IoT e previsão de prazos)."""

from datetime import datetime, timedelta
import json
from typing import Dict, List

import numpy as np
import pandas as pd
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel
from sklearn.linear_model import LinearRegression

mcp = FastMCP("AgroLogisticsDemo")


class Silo(BaseModel):
    id_silo: str
    volume: float
    umidade: float
    local: str


class Entrega(BaseModel):
    id: str
    origem: str
    destino: str
    dias_reais: int
    chuva_dias: int


# Dados simulados de sensores IoT e histórico de entregas
ESTOQUE_GRAOS: List[Dict] = [
    {"id_silo": "S001", "volume": 5000, "umidade": 12.5, "local": "Toledo/PR"},
    {"id_silo": "S002", "volume": 3000, "umidade": 15.2, "local": "Cascavel/PR"},
]

HISTORICO_ENTREGAS: List[Dict] = [
    {"id": "E001", "origem": "Toledo", "destino": "Santos", "dias_base": 4, "dias_reais": 5, "chuva_dias": 2},
    {"id": "E002", "origem": "Cascavel", "destino": "Paranaguá", "dias_base": 2, "dias_reais": 3, "chuva_dias": 0},
    {"id": "E003", "origem": "Toledo", "destino": "Santos", "dias_base": 4, "dias_reais": 6, "chuva_dias": 3},
    {"id": "E004", "origem": "Toledo", "destino": "Paranaguá", "dias_base": 3, "dias_reais": 3, "chuva_dias": 0},
    {"id": "E005", "origem": "Cascavel", "destino": "Santos", "dias_base": 4, "dias_reais": 5, "chuva_dias": 1},
    {"id": "E006", "origem": "Cascavel", "destino": "Paranaguá", "dias_base": 2, "dias_reais": 4, "chuva_dias": 2},
]

DISTANCIAS_BASE = {
    "Toledo": {"Santos": 4, "Paranaguá": 3},
    "Cascavel": {"Santos": 4, "Paranaguá": 2},
}


@mcp.resource("agro://estoque_graos")
def estoque_graos() -> str:
    """Retorna o estoque atual dos silos em JSON."""
    return json.dumps(ESTOQUE_GRAOS, ensure_ascii=False)


@mcp.tool()
def listar_silos() -> List[Dict]:
    """Lista silos com alerta de umidade (>14% = risco)."""
    alerts = []
    for silo in ESTOQUE_GRAOS:
        alert = "OK" if silo["umidade"] <= 14 else "ALERTA: Umidade alta!"
        alerts.append({**silo, "alerta": alert})
    return alerts


@mcp.tool()
def status_entrega(id_entrega: str) -> str:
    """Consulta o status de uma entrega pelo ID."""
    for ent in HISTORICO_ENTREGAS:
        if ent["id"] == id_entrega:
            return (
                f"Status: Concluída em {ent['dias_reais']} dias "
                f"(chuva: {ent['chuva_dias']} dias)"
            )
    raise ValueError(f"Entrega '{id_entrega}' não encontrada.")


@mcp.tool()
def prever_prazo(origem: str, destino: str, chuva_prevista: int) -> str:
    """Prevê prazo total (dias base da rota + atraso estimado por chuva)."""
    df = pd.DataFrame(HISTORICO_ENTREGAS)
    df["atraso_chuva"] = df["dias_reais"] - df["dias_base"]

    model = LinearRegression().fit(df[["chuva_dias"]], df["atraso_chuva"])
    atraso_pred = max(0.0, float(model.predict(np.array([[chuva_prevista]]))[0]))

    dist_base = DISTANCIAS_BASE.get(origem, {}).get(destino, 3)
    dias_totais = dist_base + atraso_pred
    prazo = datetime.now() + timedelta(days=int(round(dias_totais)))

    return (
        f"Prazo previsto: {prazo.strftime('%Y-%m-%d')} "
        f"({dias_totais:.1f} dias totais; base {dist_base}d + atraso chuva {atraso_pred:.1f}d)"
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
