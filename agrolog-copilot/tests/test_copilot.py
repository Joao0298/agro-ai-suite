import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from agrolog_copilot.api import create_app
from agrolog_copilot.ledger import AuditLedger

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


def _copy_samples(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for xml in SAMPLES_DIR.glob("*.xml"):
        shutil.copy2(xml, dest / xml.name)


def _fake_ptax(url: str, timeout_s: float) -> dict:
    return {"value": [{"cotacaoCompra": 5.60, "cotacaoVenda": 5.65, "dataHoraCotacao": "2026-12-28 13:00:00"}]}


def _fake_weather(url: str, timeout_s: float) -> dict:
    return {
        "daily": {
            "time": ["2026-12-28", "2026-12-29", "2026-12-30"],
            "precipitation_sum": [0.0, 6.5, 4.0],
            "temperature_2m_max": [29.0, 26.0, 25.0],
        }
    }


def test_ledger_chain_and_tamper_detection(tmp_path):
    ledger_file = tmp_path / "ledger.jsonl"
    ledger = AuditLedger(ledger_file)
    b1 = ledger.append("L1", "dossier_generated", {"porto_id": "paranagua", "peso_liquido_kg": 37392.0})
    b2 = ledger.append("L2", "dossier_generated", {"porto_id": "santos", "peso_liquido_kg": 35000.0})
    assert b2["prev_hash"] == b1["hash"]
    assert ledger.verify() == {"valid": True, "total_blocks": 2, "broken_at_index": None}

    # Tamper with block 1 payload summary
    lines = ledger_file.read_text(encoding="utf-8").splitlines()
    tampered = json.loads(lines[0])
    tampered["payload_summary"]["peso_liquido_kg"] = 99999.0
    lines[0] = json.dumps(tampered)
    ledger_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    check = ledger.verify()
    assert check["valid"] is False
    assert check["broken_at_index"] == 1


def test_api_end_to_end_with_samples(tmp_path):
    sandbox_dir = tmp_path / "sandbox"
    _copy_samples(sandbox_dir)
    ledger_file = tmp_path / "audit.jsonl"

    app = create_app(
        downloads_dir=sandbox_dir,
        ledger_path=ledger_file,
        ptax_fetcher=_fake_ptax,
        weather_fetcher=_fake_weather,
    )
    client = TestClient(app)

    # UI & health
    home = client.get("/")
    assert home.status_code == 200
    assert "AgroLog Copilot" in home.text

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["sandbox_files"] == 2

    files = client.get("/api/v1/sandbox/files")
    assert files.status_code == 200
    names = {f["name"] for f in files.json()["files"]}
    assert {"nfe_soja_toledo.xml", "cte_paranagua.xml"} <= names

    # Run full dossier from sandbox XMLs
    resp = client.post(
        "/api/v1/dossier/run",
        json={
            "lote_id": "EXP-2026-PR01",
            "nfe_relative_path": "nfe_soja_toledo.xml",
            "cte_relative_path": "cte_paranagua.xml",
            "porto_id": "paranagua",
            "fob_usd_tonelada": 435.0,
            "use_live_ptax": True,
            "use_live_weather": True,
            "pedagio_brl": 460.0,
            "booking_confirmado": True,
            "registrar_no_ledger": True,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["romaneio"]["peso_liquido_kg"] == 37392.0
    assert data["frete"]["custo_total_brl"] == 9770.0
    assert data["paridade_exportacao"]["live_market_data"] is True
    assert data["paridade_exportacao"]["paridade_liquida_brl_saca"] is not None
    assert data["clima_e_prazo"]["previsao_prazo"]["dias_chuva_previstos"] == 2
    assert data["auditoria_tributaria_shadow"]["mode"] == "shadow"
    assert data["auditoria_tributaria_shadow"]["blocking"] is False
    assert data["human_approval_required"] is True
    assert data["ledger_block"]["index"] == 1
    assert len(data["steps"]) == 9

    # Verify ledger via API
    verify = client.get("/api/v1/ledger/verify")
    assert verify.status_code == 200
    assert verify.json() == {"valid": True, "total_blocks": 1, "broken_at_index": None}

    # Direct MCP invoke
    inv = client.post(
        "/api/v1/mcp/invoke",
        json={
            "server": "agrolob-mcp",
            "tool": "converter_unidade_agro",
            "arguments": {"valor": 60, "unidade_origem": "saca_60kg", "unidade_destino": "t"},
        },
    )
    assert inv.status_code == 200
    assert inv.json()["result"]["valor_convertido"] == 3.6

    # Reject path traversal
    trav = client.post(
        "/api/v1/dossier/run",
        json={
            "lote_id": "BAD",
            "nfe_relative_path": "../secret.xml",
            "fob_usd_tonelada": 400.0,
        },
    )
    assert trav.status_code == 403

    # Reject un-allowlisted tool
    bad_tool = client.post(
        "/api/v1/mcp/invoke",
        json={"server": "agrolog-mcp", "tool": "exec_shell", "arguments": {}},
    )
    assert bad_tool.status_code == 400
