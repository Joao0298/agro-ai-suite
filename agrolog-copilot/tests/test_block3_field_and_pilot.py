"""Testes do Bloco 3 (v2.3): EUDR WFS INPE fail-closed, webhooks IoT/ERP, upload piloto, MCP stdio real e CLI."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import anyio
from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agrolog_copilot.adapters import parse_mqtt_silo_payload
from agrolog_mcp.eudr import consultar_terrabrasilis_wfs, validar_conformidade_eudr
from gateway.main import create_gateway_app

SAMPLES_DIR = ROOT / "agrolog-copilot" / "samples"
VALID_CAR = "PR-4127700-0123456789ABCDEF0123456789ABCDEF"
VALID_POLYGON = {
    "type": "Polygon",
    "coordinates": [[
        [-53.75, -24.72],
        [-53.74, -24.72],
        [-53.74, -24.71],
        [-53.75, -24.71],
        [-53.75, -24.72],
    ]],
}


def _copy_samples(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for item in SAMPLES_DIR.iterdir():
        if item.is_file():
            shutil.copy2(item, dest / item.name)


def test_eudr_terrabrasilis_wfs_live_and_fail_closed() -> None:
    # 1) Disabled -> fail-closed
    off = consultar_terrabrasilis_wfs(VALID_POLYGON, allow_live=False)
    assert off["status"] == "live_disabled"
    assert off["official_satellite_verified"] is False
    assert off["deforestation_detected"] is None

    # 2) Clean WFS response (only pre-2021 feature) -> verified without post-2020 alert
    def _clean_fetcher(url: str, timeout_s: float) -> dict:
        assert "terrabrasilis.dpi.inpe.br" in url
        return {"type": "FeatureCollection", "features": [{"id": "old-1", "properties": {"year": 2019}}]}

    clean = validar_conformidade_eudr(
        VALID_CAR,
        VALID_POLYGON,
        area_ha_declarada=25.0,
        allow_live_satellite=True,
        satellite_fetcher=_clean_fetcher,
    )
    assert clean["official_satellite_verified"] is True
    assert clean["status"] == "verificado_sem_alerta_terrabrasilis"
    assert clean["satellite_check"]["deforestation_detected"] is False
    assert clean["requires_prodes_deter_check"] is False

    # 3) Post-2020 alert detected
    def _alert_fetcher(url: str, timeout_s: float) -> dict:
        return {"type": "FeatureCollection", "features": [{"id": "def-2023", "properties": {"year": 2023}}]}

    alerted = validar_conformidade_eudr(
        VALID_CAR,
        VALID_POLYGON,
        area_ha_declarada=25.0,
        allow_live_satellite=True,
        satellite_fetcher=_alert_fetcher,
    )
    assert alerted["official_satellite_verified"] is True
    assert alerted["status"] == "alerta_desmatamento_pos_2020"
    assert alerted["satellite_check"]["deforestation_detected"] is True
    assert alerted["satellite_check"]["alerts_found"] >= 1
    assert any("INPE TerraBrasilis" in err for err in alerted["errors"])

    # 4) Network failure -> fail-closed
    def _fail_fetcher(url: str, timeout_s: float) -> dict:
        raise TimeoutError("INPE timeout")

    failed = validar_conformidade_eudr(
        VALID_CAR,
        VALID_POLYGON,
        area_ha_declarada=25.0,
        allow_live_satellite=True,
        satellite_fetcher=_fail_fetcher,
    )
    assert failed["official_satellite_verified"] is False
    assert failed["satellite_check"]["status"] == "upstream_unavailable"
    assert failed["requires_prodes_deter_check"] is True


def test_iot_telemetry_and_erp_order_webhooks(tmp_path: Path) -> None:
    # MQTT payload parser compatibility (Procer/Kepler Weber aliases + Brazilian decimal)
    parsed = parse_mqtt_silo_payload(
        json.dumps({
            "id_silo": "PROCER-07",
            "volume": "4.250,5",
            "moisture": "15,8",
            "temperature": "31,2",
            "location": "Toledo/PR",
            "source": "procer_mqtt",
        })
    )
    assert parsed["silo_id"] == "PROCER-07"
    assert parsed["volume_t"] == 4250.5
    assert parsed["umidade_pct"] == 15.8
    assert parsed["temperatura_c"] == 31.2
    assert "Umidade alta" in parsed["alert_status"]
    assert "Temperatura crítica" in parsed["alert_status"]

    with pytest.raises(ValueError, match="silo_id"):
        parse_mqtt_silo_payload({"volume_t": 100, "umidade_pct": 12})

    sandbox_dir = tmp_path / "sb"
    _copy_samples(sandbox_dir)
    app = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
    )
    client = TestClient(app)

    # Before any telemetry -> simulated fallback
    initial_silos = client.get("/api/v1/iot/silos").json()
    assert initial_silos["simulated_fallback"] is True

    # Ingest high-moisture reading -> persisted + triggers learning alert
    tel = client.post(
        "/api/v1/iot/telemetry",
        json={
            "silo_id": "KW-01",
            "volume_t": 3100.0,
            "umidade_pct": 15.8,
            "temperatura_c": 26.5,
            "local": "Cascavel/PR",
            "source": "kepler_weber_mqtt",
        },
    )
    assert tel.status_code == 200, tel.text
    assert "Umidade alta" in tel.json()["alert_status"]

    real_silos = client.get("/api/v1/iot/silos").json()
    assert real_silos["simulated_fallback"] is False
    assert real_silos["count"] == 1
    assert real_silos["readings"][0]["silo_id"] == "KW-01"

    # ERP order ingest is idempotent upsert
    o1 = client.post(
        "/api/v1/erp/orders/ingest",
        json={
            "external_order_id": "TOTVS-2026-900",
            "source_system": "totvs_agro",
            "customer_name": "Coop Oeste PR",
            "product_name": "Soja",
            "quantity_ton": 40.0,
            "destino": "Paranaguá/PR",
            "status": "RECEIVED",
        },
    )
    assert o1.status_code == 200
    o2 = client.post(
        "/api/v1/erp/orders/ingest",
        json={
            "external_order_id": "TOTVS-2026-900",
            "source_system": "totvs_agro",
            "customer_name": "Coop Oeste PR",
            "product_name": "Soja",
            "quantity_ton": 42.5,
            "destino": "Paranaguá/PR",
            "status": "CONFIRMED",
        },
    )
    assert o2.status_code == 200
    orders = client.get("/api/v1/erp/orders").json()
    assert orders["count"] == 1
    assert orders["orders"][0]["quantity_ton"] == 42.5
    assert orders["orders"][0]["status"] == "CONFIRMED"

    adapters = client.get("/api/v1/adapters/status").json()
    assert adapters["erp"]["active"] == "erp_webhook"
    assert adapters["silo_telemetry"]["active"] == "iot_webhook"


def test_sandbox_upload_xml_csv_and_security_guards(tmp_path: Path) -> None:
    sandbox_dir = tmp_path / "sb"
    sandbox_dir.mkdir(parents=True)
    app = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
        enforce_auth=True,
        api_keys={"vw": ("auditor", "viewer"), "op": ("operador", "operator")},
    )
    client = TestClient(app)

    nfe_xml = (SAMPLES_DIR / "nfe_soja_toledo.xml").read_text(encoding="utf-8")
    nfe_b64 = base64.b64encode(nfe_xml.encode("utf-8")).decode("ascii")

    # Viewer denied -> 403
    assert (
        client.post(
            "/api/v1/sandbox/upload",
            headers={"X-API-Key": "vw"},
            json={"filename": "nfe_upload.xml", "content_base64": nfe_b64},
        ).status_code
        == 403
    )

    # Valid XML upload -> 200
    ok = client.post(
        "/api/v1/sandbox/upload",
        headers={"X-API-Key": "op"},
        json={"filename": "nfe_upload.xml", "content_base64": nfe_b64},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["uploaded"] is True
    assert ok.json()["xml_preview"]["document_type"] == "nfe"
    assert (sandbox_dir / "nfe_upload.xml").exists()

    # XXE DOCTYPE upload -> rejected before writing to disk
    xxe_xml = '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><nfe>&xxe;</nfe>'
    bad_xml = client.post(
        "/api/v1/sandbox/upload",
        headers={"X-API-Key": "op"},
        json={"filename": "evil.xml", "content_text": xxe_xml},
    )
    assert bad_xml.status_code == 400
    assert not (sandbox_dir / "evil.xml").exists()

    # Traversal and unsupported extensions -> 400
    assert (
        client.post(
            "/api/v1/sandbox/upload",
            headers={"X-API-Key": "op"},
            json={"filename": "../escape.xml", "content_text": nfe_xml},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/sandbox/upload",
            headers={"X-API-Key": "op"},
            json={"filename": "malware.exe", "content_text": "nope"},
        ).status_code
        == 400
    )


def test_real_mcp_stdio_protocol_agrolog_and_agrologistics() -> None:
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join([
            str(ROOT / "agrolog-mcp" / "src"),
            str(ROOT / "agrolob-mcp" / "src"),
            str(ROOT / "arquivos-baixados-mcp" / "src"),
        ]),
    }

    async def _exercise() -> None:
        # 1) agrolog-mcp via real stdio JSON-RPC
        params_agrolog = StdioServerParameters(
            command=sys.executable,
            args=["-m", "agrolog_mcp.server"],
            env=env,
        )
        async with stdio_client(params_agrolog) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools_resp = await session.list_tools()
                tool_names = {t.name for t in tools_resp.tools}
                assert "paridade_exportacao" in tool_names
                assert "validar_conformidade_eudr" in tool_names
                call = await session.call_tool(
                    "paridade_exportacao",
                    {
                        "lote_id": "STDIO-1",
                        "fob_usd_tonelada": 250.0,
                        "cambio_brl_usd": 5.0,
                        "custos_origem_brl_tonelada": 100.0,
                    },
                )
                assert not call.isError
                text = call.content[0].text
                parsed = json.loads(text)
                assert parsed["paridade_liquida_brl_saca"] == 69.0

        # 2) agrologistics-mcp via real stdio JSON-RPC
        params_logistics = StdioServerParameters(
            command=sys.executable,
            args=[str(ROOT / "agrologistics-mcp" / "agro_logistics_server.py")],
            env=env,
        )
        async with stdio_client(params_logistics) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools_resp = await session.list_tools()
                assert "listar_silos" in {t.name for t in tools_resp.tools}
                call = await session.call_tool("listar_silos", {})
                assert not call.isError
                assert "S001" in call.content[0].text

    anyio.run(_exercise)


def test_pilot_check_cli_runs_on_samples(tmp_path: Path) -> None:
    out_dir = tmp_path / "pilot_out"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run_pilot_check.py"),
            "--input-dir",
            str(SAMPLES_DIR),
            "--output-dir",
            str(out_dir),
            "--lote-prefix",
            "CLI",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    summary = json.loads(proc.stdout)
    assert summary["status"] == "ok"
    assert summary["ledger_verify"]["valid"] is True
    assert summary["detected_inputs"]["nfe"] is not None
    assert (out_dir / "CLI-001.html").exists()
    assert (out_dir / "CLI-001.json").exists()
