"""Testes de regressão para o Bloco 1 (backend Gemini, RBAC status, CSP, weighbill BR, hierarchy e orchestrator)."""

from __future__ import annotations

from pathlib import Path
import shutil
import sys

from fastapi.testclient import TestClient
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.hierarchy import ArchitectAgent, HierarchicalAgentSystem, ResearchAgent, ValidatorCriticAgent
from agents.learning import ContinuousLearningEngine
from agrolog_copilot.adapters import _parse_locale_float, read_weighbill_from_sandbox
from agrolog_copilot.ledger import AuditLedger
from agrolog_copilot.orchestrator import AgroLogCopilotOrchestrator, DossierRequest
from arquivos_baixados_mcp.sandbox import DownloadsSandbox
from gateway.ai_service import AgroLogAIService
from gateway.main import create_gateway_app

SAMPLES_DIR = ROOT / "agrolog-copilot" / "samples"


def _copy_samples(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for item in SAMPLES_DIR.iterdir():
        if item.is_file():
            shutil.copy2(item, dest / item.name)


def test_health_is_minimal_and_status_requires_rbac(tmp_path: Path) -> None:
    sandbox_dir = tmp_path / "sandbox"
    _copy_samples(sandbox_dir)
    app = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
        enforce_auth=True,
        api_keys={
            "vw-key": ("auditor", "viewer"),
            "op-key": ("operador", "operator"),
        },
    )
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert set(body.keys()) == {"status", "version", "storage_backend", "ai_configured"}

    assert client.get("/api/v1/status").status_code == 401
    st = client.get("/api/v1/status", headers={"X-API-Key": "vw-key"})
    assert st.status_code == 200
    assert st.json()["auth_enforced"] is True
    assert st.json()["skills_loaded"] == 8


def test_ai_backend_endpoints_rbac_and_unavailable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sandbox_dir = tmp_path / "sandbox"
    _copy_samples(sandbox_dir)

    # Without key / runner -> 503 for operator, 403 for viewer
    app_no_ai = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger1.jsonl",
        db_path=tmp_path / "state1.db",
        enforce_auth=True,
        api_keys={"vw": ("auditor", "viewer"), "op": ("operador", "operator")},
    )
    c_no_ai = TestClient(app_no_ai)
    assert c_no_ai.get("/health").json()["ai_configured"] is False
    assert (
        c_no_ai.post(
            "/api/v1/ai/extract-order",
            headers={"X-API-Key": "vw"},
            json={"document_text": "Pedido de soja 40t"},
        ).status_code
        == 403
    )
    assert (
        c_no_ai.post(
            "/api/v1/ai/extract-order",
            headers={"X-API-Key": "op"},
            json={"document_text": "Pedido de soja 40t"},
        ).status_code
        == 503
    )

    # With injected runner -> 200 structured JSON
    def _fake_runner(prompt: str, schema: dict) -> dict:
        if "route_id" in schema.get("properties", {}):
            return {"route_id": "R-01", "stops": [], "total_distance_km": 620, "total_time_hours": 9.1, "estimated_cost": 9300, "optimization_score": 0.92, "explanation": {"algorithm": "VRP", "constraints_applied": ["40t"]}}
        if "predictedYield" in schema.get("properties", {}):
            return {"region": "Toledo/PR", "cropType": "Soja", "predictedYield": 3.8, "optimalHarvestWindow": {"start": "2027-02-01", "end": "2027-02-20"}, "riskFactors": []}
        return {"customer_name": "Coop PR", "delivery_address": "Paranaguá", "product_name": "Soja", "product_quantity": 40, "product_unit": "toneladas", "delivery_date": "2027-01-20", "confidence_score": 0.95}

    app_ai = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger2.jsonl",
        db_path=tmp_path / "state2.db",
        ai_service=AgroLogAIService(runner=_fake_runner),
    )
    c_ai = TestClient(app_ai)
    assert c_ai.get("/health").json()["ai_configured"] is True
    assert c_ai.post("/api/v1/ai/extract-order", json={"document_text": "Soja 40t"}).json()["product_name"] == "Soja"
    assert c_ai.post("/api/v1/ai/predict-route", json={"orders": [{"product_name": "Soja"}]}).json()["route_id"] == "R-01"
    assert c_ai.post("/api/v1/ai/crop-prediction", json={"region": "Toledo/PR", "crop_type": "Soja"}).json()["predictedYield"] == 3.8


def test_weighbill_locale_float_parsing_and_finite_validation(tmp_path: Path) -> None:
    assert _parse_locale_float("38.000,5") == 38000.5
    assert _parse_locale_float("38,000.5") == 38000.5
    assert _parse_locale_float("15,2") == 15.2
    assert _parse_locale_float("1.234.567") == 1234567.0
    assert _parse_locale_float("14.500") == 14.5
    with pytest.raises(ValueError):
        _parse_locale_float("NaN")
    with pytest.raises(ValueError):
        _parse_locale_float("inf")
    with pytest.raises(ValueError):
        _parse_locale_float(True)

    sandbox_dir = tmp_path / "sb"
    sandbox_dir.mkdir()
    csv_file = sandbox_dir / "balanca_br.csv"
    csv_file.write_text(
        "peso_bruto_kg,umidade_percentual,impureza_percentual\n"
        '"38.000,5","15,2","1,4"\n',
        encoding="utf-8",
    )
    wb = read_weighbill_from_sandbox(DownloadsSandbox(sandbox_dir), "balanca_br.csv")
    assert wb["peso_bruto_kg"] == 38000.5
    assert wb["umidade_percentual"] == 15.2
    assert wb["impureza_percentual"] == 1.4


def test_orchestrator_preserves_zero_and_warns_ptax_override(tmp_path: Path) -> None:
    sandbox_dir = tmp_path / "sb"
    _copy_samples(sandbox_dir)
    ledger = AuditLedger(tmp_path / "ledger.jsonl")

    def _fake_ptax(url: str, timeout_s: float) -> dict:
        return {"value": [{"cotacaoCompra": 5.80, "cotacaoVenda": 5.85, "dataHoraCotacao": "2026-12-29 13:00:00"}]}

    orch = AgroLogCopilotOrchestrator(
        DownloadsSandbox(sandbox_dir),
        ledger,
        ptax_fetcher=_fake_ptax,
    )
    # 1) peso_bruto_kg=0.0 must NOT be silently replaced by 38000.0
    xml_zero_weight = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"><NFe><infNFe Id="NFe1">'
        "<ide><nNF>1</nNF></ide>"
        "<total><ICMSTot><vNF>0.00</vNF></ICMSTot></total>"
        "<transp><vol><pesoB>0.000</pesoB></vol></transp>"
        "</infNFe></NFe></nfeProc>"
    )
    with pytest.raises(ValueError, match="peso_bruto_kg must be finite and positive"):
        orch.run_dossier(
            DossierRequest(
                lote_id="ZERO-WEIGHT",
                nfe_xml=xml_zero_weight,
                fob_usd_tonelada=435.0,
                cambio_brl_usd=5.50,
                registrar_no_ledger=False,
            )
        )

    # 2) valor_total_brl=0.0 with positive weight is preserved (not replaced by FOB estimate)
    xml_zero_value = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"><NFe><infNFe Id="NFe2">'
        "<ide><nNF>2</nNF></ide>"
        "<total><ICMSTot><vNF>0.00</vNF></ICMSTot></total>"
        "<transp><vol><pesoB>10000.000</pesoB></vol></transp>"
        "</infNFe></NFe></nfeProc>"
    )
    req = DossierRequest(
        lote_id="ZERO-VALUE",
        nfe_xml=xml_zero_value,
        fob_usd_tonelada=435.0,
        cambio_brl_usd=5.50,
        use_live_ptax=True,
        registrar_no_ledger=False,
    )
    res = orch.run_dossier(req)
    assert res["romaneio"]["peso_bruto_kg"] == 10000.0
    assert res["auditoria_tributaria_shadow"]["valor_base_brl"] == 0.0
    assert res["paridade_exportacao"]["caller_fx_overridden"] is True
    assert res["paridade_exportacao"]["caller_fx_brl_usd"] == 5.50
    assert any("substituiu o câmbio manual" in a for a in res["alerts"])


def test_hierarchy_word_boundaries_exception_isolation_and_commit(tmp_path: Path) -> None:
    learning = ContinuousLearningEngine()
    researcher = ResearchAgent(learning)
    architect = ArchitectAgent()

    # "carga" / "quebra" must NOT falsely match "car" / "ue"
    r = researcher.analyze("Auditar carga com quebra de frete", {})
    trend_ids = {t["id"] for t in r["applicable_trends"]}
    assert "eudr_2026" not in trend_ids

    design = architect.design(r, {})
    assert "agro-auditoria-eudr" not in design["specialists_plan"]

    # Standalone "CAR" must match EUDR
    r_eudr = researcher.analyze("Validar CAR da fazenda", {})
    assert "eudr_2026" in {t["id"] for t in r_eudr["applicable_trends"]}

    # Active invariant: no_unverified_live_data
    class _DummyOrch:
        skills = {}

    critic = ValidatorCriticAgent(_DummyOrch())
    v = critic.verify_and_iterate(
        {"agro-paridade-fob": {"live_market_data": True, "ptax": {"status": "offline"}}},
        {},
        ["no_unverified_live_data", "human_review_tracked"],
    )
    assert v["validation_passed"] is False
    assert "unverified_live_data" in v["alert_tags"]

    # Exception isolation + effective commit_hierarchical_plan via Gateway
    sandbox_dir = tmp_path / "sb"
    _copy_samples(sandbox_dir)
    app = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
    )
    client = TestClient(app)

    run = client.post(
        "/api/v1/hierarchy/run",
        json={
            "objective": "Validar frete e romaneio para exportação",
            "payload": {"lote_id": "HIER-01", "peso_bruto_kg": 38000, "umidade_percentual": 14.5},
            "commit_action": True,
        },
    )
    assert run.status_code == 200, run.text
    approval_id = run.json()["approval"]["approval_id"]
    approved = client.post(f"/approvals/{approval_id}/approve", json={"decided_by": "gestor", "note": "OK"})
    assert approved.status_code == 200, approved.text
    result = approved.json()["result"]
    assert result["committed"] is True
    assert result["lote_id"] == "HIER-01"
    assert result["recorded_event"]["outcome"] == "COMMITTED_PLAN"

    # Also ensure direct HierarchicalAgentSystem catches specialist dispatch failure
    class _FailingOrch:
        skills = {"agro-contrato-romaneio": object()}
        gate = app.state.agent_orchestrator.gate

        def dispatch(self, **kwargs):
            raise RuntimeError("falha simulada")

    hs = HierarchicalAgentSystem(_FailingOrch(), ContinuousLearningEngine())
    fail_res = hs.run("Romaneio com falha", {"peso_bruto_kg": 1000})
    assert fail_res["status"] == "COMPLETED_WITH_FINDINGS"
    assert "specialist_error" in fail_res["validation"]["alert_tags"]


def test_csp_nonce_on_index_and_strict_csp_on_dossier_html(tmp_path: Path) -> None:
    sandbox_dir = tmp_path / "sb"
    _copy_samples(sandbox_dir)
    app = create_gateway_app(
        downloads_dir=sandbox_dir,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
    )
    client = TestClient(app)

    home = client.get("/")
    assert home.status_code == 200
    csp = home.headers.get("Content-Security-Policy", "")
    assert "script-src 'nonce-" in csp
    assert "__CSP_NONCE__" not in home.text
    assert "EUDR &amp; Hierarquia" in home.text

    dossier = client.post(
        "/api/v1/dossier/run",
        json={
            "lote_id": "CSP-01",
            "fob_usd_tonelada": 435.0,
            "cambio_brl_usd": 5.65,
        },
    )
    assert dossier.status_code == 200
    html_export = client.get("/api/v1/dossier/CSP-01/export", params={"format": "html"})
    assert html_export.status_code == 200
    export_csp = html_export.headers.get("Content-Security-Policy", "")
    assert "default-src 'none'" in export_csp
    assert "frame-ancestors 'self'" in export_csp
