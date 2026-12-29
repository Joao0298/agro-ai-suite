"""Testes de integração do Gateway unificado (agents + HumanGate + Cenário B + agrochain-mcp)."""

from __future__ import annotations

from pathlib import Path
import shutil
import sys

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gateway.main import create_gateway_app

SAMPLES_DIR = ROOT / "agrolog-copilot" / "samples"


def _copy_samples(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for xml in SAMPLES_DIR.glob("*.xml"):
        shutil.copy2(xml, dest / xml.name)


def _fake_ptax(url: str, timeout_s: float) -> dict:
    return {"value": [{"cotacaoCompra": 5.61, "cotacaoVenda": 5.65, "dataHoraCotacao": "2026-12-28 13:00:00"}]}


def _fake_weather(url: str, timeout_s: float) -> dict:
    return {
        "daily": {
            "time": ["2026-12-28", "2026-12-29", "2026-12-30"],
            "precipitation_sum": [0.0, 5.0, 3.2],
            "temperature_2m_max": [28.0, 25.0, 24.5],
        }
    }


def _make_client(tmp_path: Path) -> TestClient:
    sandbox_dir = tmp_path / "sandbox"
    _copy_samples(sandbox_dir)
    ledger_file = tmp_path / "audit_ledger.jsonl"
    app = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=ledger_file,
        ptax_fetcher=_fake_ptax,
        weather_fetcher=_fake_weather,
    )
    return TestClient(app)


def test_skills_endpoint_lists_five_skills(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    res = client.get("/skills")
    assert res.status_code == 200
    names = {s["name"] for s in res.json()["skills"]}
    assert names == {
        "agro-ingest-romaneio",
        "agro-despacho-vrp",
        "agro-paridade-fob",
        "agro-controle-perdas",
        "agro-rastreabilidade-lote",
        "agro-contrato-romaneio",
        "agro-auditoria-eudr",
        "agro-aprendizado-continuo",
    }


def test_orchestrate_ingest_xml_masks_pii_and_blocks_traversal(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    xml_text = (SAMPLES_DIR / "nfe_soja_toledo.xml").read_text(encoding="utf-8")

    ok = client.post(
        "/orchestrate",
        json={
            "skill_name": "agro-ingest-romaneio",
            "arguments": {"xml_content": xml_text},
            "commit_action": False,
        },
    )
    assert ok.status_code == 200, ok.text
    result = ok.json()["result"]
    assert result["document_type"] == "nfe"
    assert result["numero_nf"] == "12345"
    assert result["emitente"]["cnpj_masked"] == "**.***.***/****-90"
    assert "12.345.678" not in str(result)

    trav = client.post(
        "/orchestrate",
        json={
            "skill_name": "agro-ingest-romaneio",
            "arguments": {"file_path": "../outside.xml"},
            "commit_action": False,
        },
    )
    assert trav.status_code == 403


def test_human_gate_approve_writes_sha256_ledger(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    pending = client.post(
        "/orchestrate",
        json={
            "skill_name": "agro-rastreabilidade-lote",
            "arguments": {"cultura": "Soja", "origem": "Toledo/PR", "peso_toneladas": 40.0},
            "commit_action": True,
        },
    )
    assert pending.status_code == 200
    assert pending.json()["status"] == "AWAITING_APPROVAL"
    approval_id = pending.json()["approval"]["approval_id"]

    queue = client.get("/approvals", params={"status": "PENDING"})
    assert queue.status_code == 200
    assert any(a["approval_id"] == approval_id for a in queue.json()["approvals"])

    approved = client.post(
        f"/approvals/{approval_id}/approve",
        json={"decided_by": "joao.nunes", "note": "Conferido"},
    )
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["status"] == "EXECUTED_AFTER_APPROVAL"
    assert body["result"]["hash_sha256"].startswith("0x")
    assert "audit_block" in body

    verify = client.get("/api/v1/ledger/verify")
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    assert verify.json()["total_blocks"] >= 1


def test_human_gate_reject_flow(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    pending = client.post(
        "/orchestrate",
        json={
            "skill_name": "agro-despacho-vrp",
            "arguments": {"distancia_km": 620, "clima": "chuva"},
            "commit_action": True,
        },
    )
    approval_id = pending.json()["approval"]["approval_id"]

    rejected = client.post(
        f"/approvals/{approval_id}/reject",
        json={"decided_by": "joao.nunes", "note": "Janela fechada"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"


def test_unified_dossier_and_agrochain_mcp_invoke(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    home = client.get("/")
    assert home.status_code == 200
    assert "Agentes &amp; Gate Humano" in home.text

    dossier = client.post(
        "/api/v1/dossier/run",
        json={
            "lote_id": "EXP-GW-001",
            "nfe_relative_path": "nfe_soja_toledo.xml",
            "cte_relative_path": "cte_paranagua.xml",
            "porto_id": "paranagua",
            "fob_usd_tonelada": 435.0,
            "use_live_ptax": True,
            "use_live_weather": True,
            "pedagio_brl": 460.0,
            "registrar_no_ledger": True,
        },
    )
    assert dossier.status_code == 200, dossier.text
    assert dossier.json()["paridade_exportacao"]["live_market_data"] is True

    inv = client.post(
        "/api/v1/mcp/invoke",
        json={
            "server": "agrochain-mcp",
            "tool": "estimar_perdas_pos_colheita",
            "arguments": {"volume_toneladas": 1000, "taxa_perda_pct": 12.5},
        },
    )
    assert inv.status_code == 200, inv.text
    assert inv.json()["result"]["toneladas_recuperadas"] == 50.0
