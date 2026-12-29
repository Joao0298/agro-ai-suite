"""Servidor MCP do AgroChain: telemetria IoT, perdas pós-colheita e ledger de lotes."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from typing import Any, Dict

_LEDGER: Dict[str, Dict[str, Any]] = {}


def simular_telemetria_iot(talhao: str = "Talhão Norte - Toledo/PR") -> Dict[str, Any]:
    """Retorna leitura simulada de sensores de campo."""
    return {
        "talhao": talhao,
        "umidade_solo_pct": 64.0,
        "temperatura_c": 24.8,
        "economia_agua_ref_pct": "15-25%",
        "acuracia_ml_ref_pct": 94.2,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "simulated": True,
    }


def estimar_perdas_pos_colheita(
    volume_toneladas: float,
    taxa_perda_pct: float,
    preco_tonelada_brl: float = 2200.0,
) -> Dict[str, Any]:
    """Compara perda prevista com baseline de 17,5% (faixa 15-20% de referência)."""
    baseline_pct = 17.5
    delta_pct = round(baseline_pct - taxa_perda_pct, 2)
    delta_ton = round(volume_toneladas * (delta_pct / 100.0), 2)
    retorno_brl = round(delta_ton * preco_tonelada_brl, 2)
    return {
        "volume_toneladas": volume_toneladas,
        "baseline_ref_pct": baseline_pct,
        "taxa_perda_pct": taxa_perda_pct,
        "delta_pct": delta_pct,
        "toneladas_recuperadas": delta_ton,
        "retorno_estimado_brl": retorno_brl,
        "simulated": True,
    }


def registrar_lote_rastreavel(
    cultura: str,
    origem: str,
    peso_toneladas: float,
    *,
    ledger: Any = None,
    tenant_id: str = "default",
) -> Dict[str, Any]:
    """Registra um lote em memória com hash SHA-256 determinístico e ledger persistente opcional."""
    lote_id = f"LOT-2026-{len(_LEDGER) + 1:03d}"
    ts = datetime.now(timezone.utc).isoformat()
    payload = f"{lote_id}|{cultura}|{origem}|{peso_toneladas}|{ts}"
    digest = "0x" + hashlib.sha256(payload.encode("utf-8")).hexdigest()
    record: Dict[str, Any] = {
        "lote_id": lote_id,
        "cultura": cultura,
        "origem": origem,
        "peso_toneladas": peso_toneladas,
        "timestamp_utc": ts,
        "hash_sha256": digest,
        "tenant_id": tenant_id,
        "simulated": True,
    }
    _LEDGER[lote_id] = record
    if ledger is not None:
        try:
            audit_block = ledger.append(
                lote_id,
                "agrochain_lot_registered",
                dict(record),
                tenant_id=tenant_id,
            )
        except TypeError:
            audit_block = ledger.append(lote_id, "agrochain_lot_registered", dict(record))
        return {**record, "audit_block": audit_block}
    return record


def verificar_lote(lote_id: str) -> Dict[str, Any]:
    """Verifica existência e integridade de um lote registrado."""
    rec = _LEDGER.get(lote_id)
    if rec is None:
        return {"lote_id": lote_id, "encontrado": False}
    payload = (
        f"{rec['lote_id']}|{rec['cultura']}|{rec['origem']}|"
        f"{rec['peso_toneladas']}|{rec['timestamp_utc']}"
    )
    expected = "0x" + hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return {
        "lote_id": lote_id,
        "encontrado": True,
        "integro": expected == rec["hash_sha256"],
        "record": rec,
    }


def build_mcp_server():
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError:
        from fastmcp import FastMCP  # type: ignore

    mcp = FastMCP("agrochain-mcp")
    mcp.tool()(simular_telemetria_iot)
    mcp.tool()(estimar_perdas_pos_colheita)
    mcp.tool()(registrar_lote_rastreavel)
    mcp.tool()(verificar_lote)
    return mcp


if __name__ == "__main__":
    build_mcp_server().run()
