from pathlib import Path
import shutil
import sys

from fastapi.testclient import TestClient
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.human_gate import HumanGate
from agrolog_copilot.adapters import FileDropERPAdapter, ShadowCBSIBSTaxAdapter
from agrolog_mcp.core import TaxAuditRequest
from arquivos_baixados_mcp.sandbox import DownloadsSandbox
from gateway.main import create_gateway_app

SAMPLES_DIR = ROOT / "agrolog-copilot" / "samples"
VALID_CAR = "PR-4127700-0123456789ABCDEF0123456789ABCDEF"


def _copy_samples(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for f in SAMPLES_DIR.iterdir():
        if f.is_file():
            shutil.copy2(f, dest / f.name)


def test_humangate_sqlite_persistence_and_segregation(tmp_path: Path):
    db = tmp_path / "gate.db"
    g1 = HumanGate(db_path=db)
    req = g1.request_approval(
        agent="agente_agrochain_campo",
        skill="agro-rastreabilidade-lote",
        mcp_server="agrochain-mcp",
        tool="commit_agro_rastreabilidade_lote",
        arguments={"cultura": "Soja"},
        reason="Registro definitivo",
        requested_by="operador.a",
    )

    # Reinstantiate simulating server restart
    g2 = HumanGate(db_path=db)
    loaded = g2.get(req.approval_id)
    assert loaded is not None
    assert loaded.status == "PENDING"
    assert loaded.requested_by == "operador.a"

    # Self-approval blocked under segregation of duties
    with pytest.raises(PermissionError, match="Segregação"):
        g2.approve(req.approval_id, decided_by="operador.a", enforce_segregation=True)

    # Different approver succeeds
    approved = g2.approve(req.approval_id, decided_by="gestor.b", enforce_segregation=True)
    assert approved.status == "APPROVED"


def test_rbac_enforcement_and_sod_via_gateway(tmp_path: Path):
    sandbox_dir = tmp_path / "sandbox"
    _copy_samples(sandbox_dir)
    api_keys = {
        "op-secret": ("operador.joao", "operator"),
        "ap-secret": ("gestor.maria", "approver"),
        "vw-secret": ("auditor.ana", "viewer"),
    }
    app = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
        enforce_auth=True,
        api_keys=api_keys,
    )
    client = TestClient(app)

    # Missing key -> 401
    assert client.get("/skills").status_code == 401

    # Viewer cannot run /orchestrate -> 403
    assert (
        client.post(
            "/orchestrate",
            headers={"X-API-Key": "vw-secret"},
            json={"skill_name": "agro-paridade-fob", "arguments": {"preco_saca_brl": 130}},
        ).status_code
        == 403
    )

    # Operator creates pending approval
    pending = client.post(
        "/orchestrate",
        headers={"X-API-Key": "op-secret"},
        json={
            "skill_name": "agro-rastreabilidade-lote",
            "arguments": {"cultura": "Soja", "origem": "Toledo/PR", "peso_toneladas": 38.0},
            "commit_action": True,
        },
    )
    assert pending.status_code == 200
    approval_id = pending.json()["approval"]["approval_id"]

    # Operator cannot approve -> 403
    assert (
        client.post(
            f"/approvals/{approval_id}/approve",
            headers={"X-API-Key": "op-secret"},
            json={},
        ).status_code
        == 403
    )

    # Approver approves -> 200
    approved = client.post(
        f"/approvals/{approval_id}/approve",
        headers={"X-API-Key": "ap-secret"},
        json={"note": "Aprovado com RBAC"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "EXECUTED_AFTER_APPROVAL"


def test_weighbill_csv_dossier_export_adapters_and_shadow_tax(tmp_path: Path):
    sandbox_dir = tmp_path / "sandbox"
    _copy_samples(sandbox_dir)
    app = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
    )
    client = TestClient(app)

    # Adapters status
    adapters = client.get("/api/v1/adapters/status").json()
    assert adapters["erp"]["active"] == "file_drop_erp"
    assert adapters["erp"]["totvs_siagri"]["connected"] is False
    assert adapters["silo_telemetry"]["mqtt_lora"]["connected"] is False

    # Run dossier using weighbill CSV + EUDR input
    dossier = client.post(
        "/api/v1/dossier/run",
        json={
            "lote_id": "EXP-CSV-001",
            "nfe_relative_path": "nfe_soja_toledo.xml",
            "cte_relative_path": "cte_paranagua.xml",
            "weighbill_relative_path": "romaneio_balanca.csv",
            "contrato_perfil": "soja_premium_eudr",
            "fob_usd_tonelada": 435.0,
            "cambio_brl_usd": 5.65,
            "eudr_input": {
                "car_code": VALID_CAR,
                "geojson_geometry": {"type": "Point", "coordinates": [-53.74, -24.71]},
                "area_ha_declarada": 3.5,
            },
        },
    )
    assert dossier.status_code == 200, dossier.text
    body = dossier.json()
    assert body["romaneio"]["perfil_aplicado"] == "soja_premium_eudr"
    assert body["auditoria_tributaria_shadow"]["source"] == "shadow_cbs_ibs_adapter"
    assert body["auditoria_tributaria_shadow"]["blocking"] is False
    assert body["eudr"]["compliant_geometry"] is True

    # Export HTML & JSON
    html_res = client.get("/api/v1/dossier/EXP-CSV-001/export", params={"format": "html"})
    assert html_res.status_code == 200
    assert "SELO DE INTEGRIDADE SHA-256" in html_res.text

    json_res = client.get("/api/v1/dossier/EXP-CSV-001/export", params={"format": "json"})
    assert json_res.status_code == 200
    assert json_res.json()["lote_id"] == "EXP-CSV-001"

    # Direct adapter sanity
    shadow = ShadowCBSIBSTaxAdapter().audit_shadow(
        TaxAuditRequest("L1", "2026-12-28", "cbs_ibs_ativo_revisar_tabela", 100000.0)
    )
    assert shadow["estimativa_shadow_cbs_brl"] == 900.0
    assert shadow["estimativa_shadow_ibs_brl"] == 100.0
    assert FileDropERPAdapter(DownloadsSandbox(sandbox_dir)).fetch_orders()["count"] >= 3


def test_hierarchical_multi_agent_critic_loop_and_learning(tmp_path: Path):
    sandbox_dir = tmp_path / "sandbox"
    _copy_samples(sandbox_dir)
    app = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
    )
    client = TestClient(app)

    nfe_xml = (SAMPLES_DIR / "nfe_soja_toledo.xml").read_text(encoding="utf-8")
    # Pass NF-e with 15.2% moisture without requesting loss specialist directly:
    # ValidatorCriticAgent must detect high moisture and invoke agro-contrato-romaneio + agro-controle-perdas!
    run = client.post(
        "/api/v1/hierarchy/run",
        json={
            "objective": "Analisar NF-e de soja para exportação UE (EUDR)",
            "payload": {"xml_content": nfe_xml, "fob_usd_tonelada": 435.0, "cambio_brl_usd": 5.65},
            "commit_action": False,
        },
    )
    assert run.status_code == 200, run.text
    data = run.json()
    assert data["research"]["agent"] == "research_agent"
    assert data["architecture"]["agent"] == "architect_agent"
    assert data["validation"]["agent"] == "validator_critic_agent"
    assert "agro-contrato-romaneio" in data["specialist_outputs"]
    assert "agro-controle-perdas" in data["specialist_outputs"]
    assert data["validation"]["total_rounds"] >= 1
    assert "umidade_alta" in data["validation"]["alert_tags"]

    # Record explicit feedback and check insights
    fb = client.post(
        "/api/v1/learning/feedback",
        json={
            "skill": "agro-auditoria-eudr",
            "outcome": "FEEDBACK",
            "alert_tags": ["eudr_pendente"],
            "feedback_note": "Solicitar polígono CAR antes do embarque.",
        },
    )
    assert fb.status_code == 200
    insights = client.get("/api/v1/learning/insights").json()
    assert insights["total_events"] >= 2
    assert insights["persisted"] is True
    assert len(insights["recommendations"]) >= 1


def test_qa_security_hardening_regressions(tmp_path: Path):
    sandbox_dir = tmp_path / "sandbox"
    _copy_samples(sandbox_dir)
    app = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
    )
    client = TestClient(app)

    # 1) /api/v1/mcp/invoke blocks direct HumanGate-bypassing mutations
    r_move = client.post(
        "/api/v1/mcp/invoke",
        json={
            "server": "arquivos-baixados-mcp",
            "tool": "organizar_arquivo",
            "arguments": {
                "caminho_relativo": "nfe_soja_toledo.xml",
                "acao": "move",
                "pasta_destino": "AgroLog/Processados",
                "confirmar": True,
            },
        },
    )
    assert r_move.status_code == 403

    r_lot = client.post(
        "/api/v1/mcp/invoke",
        json={
            "server": "agrochain-mcp",
            "tool": "registrar_lote_rastreavel",
            "arguments": {"cultura": "Soja", "origem": "Toledo/PR", "peso_toneladas": 40.0},
        },
    )
    assert r_lot.status_code == 403

    # 2) /api/v1/learning/feedback blocks forged approval outcome
    r_forge = client.post(
        "/api/v1/learning/feedback",
        json={"skill": "agro-paridade-fob", "outcome": "APPROVED", "feedback_note": "forged"},
    )
    assert r_forge.status_code == 400

    # 3) EUDR safely handles malformed/NaN coordinates without HTTP 500
    r_eudr = client.post(
        "/api/v1/eudr/validate",
        json={
            "car_code": VALID_CAR,
            "geojson_geometry": {"type": "Point", "coordinates": ["bad", -24.71]},
        },
    )
    assert r_eudr.status_code == 200
    assert r_eudr.json()["compliant_geometry"] is False

    # 4) HumanGate fails closed when requested_by is missing and enforce_segregation=True
    gate = HumanGate(db_path=tmp_path / "sod.db")
    req = gate.request_approval(
        agent="a", skill="s", mcp_server="m", tool="t", arguments={}, reason="r", requested_by=None
    )
    with pytest.raises(PermissionError):
        gate.approve(req.approval_id, decided_by="approver", enforce_segregation=True)

    # 5) HTML security headers present
    home = client.get("/")
    assert home.headers.get("x-content-type-options") == "nosniff"

