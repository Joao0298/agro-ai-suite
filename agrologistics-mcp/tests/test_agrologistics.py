"""Testes unitários para o servidor MCP agrologistics-mcp."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

_SERVER_PATH = Path(__file__).resolve().parents[1] / "agro_logistics_server.py"
_SPEC = importlib.util.spec_from_file_location("agrologistics_server_testmod", _SERVER_PATH)
assert _SPEC is not None and _SPEC.loader is not None
agrologistics = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(agrologistics)


def test_estoque_graos_returns_valid_json() -> None:
    data = json.loads(agrologistics.estoque_graos())
    assert len(data) == 2
    ids = {item["id_silo"] for item in data}
    assert ids == {"S001", "S002"}


def test_listar_silos_flags_high_moisture() -> None:
    silos = {s["id_silo"]: s for s in agrologistics.listar_silos()}
    assert silos["S001"]["alerta"] == "OK"
    assert "ALERTA" in silos["S002"]["alerta"]


def test_status_entrega_found_and_not_found() -> None:
    msg = agrologistics.status_entrega("E001")
    assert "5 dias" in msg
    assert "chuva: 2 dias" in msg

    with pytest.raises(ValueError, match="não encontrada"):
        agrologistics.status_entrega("E999")


def test_prever_prazo_known_and_fallback_routes() -> None:
    known = agrologistics.prever_prazo("Toledo", "Santos", 2)
    assert "base 4d" in known
    assert "atraso chuva 1.5d" in known
    assert "5.5 dias totais" in known

    fallback = agrologistics.prever_prazo("Maringá", "Itaqui", 0)
    assert "base 3d" in fallback
    assert "atraso chuva 0.5d" in fallback
    assert "3.5 dias totais" in fallback
