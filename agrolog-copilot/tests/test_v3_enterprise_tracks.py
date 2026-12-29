"""Testes integrados AgroLog OS v3.0 — Tracks 1 a 5."""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
from pathlib import Path
import shutil
import sys
import zipfile

from fastapi.testclient import TestClient
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agrolog_copilot.auth import issue_jwt, sanitize_tenant_id
from agrolog_mcp.arbitrage import calcular_piso_minimo_antt, simular_arbitragem_multi_porto
from agrolog_mcp.vrp_solver import solve_vrp_deterministic
from agrolog_mcp.xml_parser import (
    extrair_documento_fiscal_xml,
    validar_chave_acesso_mod11,
    validar_cnpj_dv,
)
from gateway.ai_service import AgroLogAIService
from gateway.channels import mask_phone, parse_whatsapp_webhook, verify_meta_signature
from gateway.main import create_gateway_app

SAMPLES_DIR = ROOT / "agrolog-copilot" / "samples"


def _copy_samples(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for item in SAMPLES_DIR.iterdir():
        if item.is_file():
            shutil.copy2(item, dest / item.name)


def _compute_cnpj_with_dv(base12: str) -> str:
    def _dv(digits: str, weights: list[int]) -> int:
        s = sum(int(d) * w for d, w in zip(digits, weights, strict=True))
        rem = s % 11
        return 0 if rem < 2 else 11 - rem

    d1 = _dv(base12, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    d2 = _dv(base12 + str(d1), [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return f"{base12}{d1}{d2}"


def _compute_chave44(base43: str) -> str:
    assert len(base43) == 43
    total = 0
    weight = 2
    for ch in reversed(base43):
        total += int(ch) * weight
        weight = 2 if weight == 9 else weight + 1
    rem = total % 11
    dv = 0 if rem in (0, 1) else 11 - rem
    return base43 + str(dv)


def _build_fake_ai_service(ocr_payload: dict) -> AgroLogAIService:
    return AgroLogAIService(
        runner=lambda prompt, schema: {"summary": "Plano VRP explicado deterministicamente."},
        multimodal_runner=lambda contents, schema: ocr_payload,
    )


# --- Track 1: WhatsApp & OCR Multimodal ---

def test_track1_whatsapp_webhook_and_ocr_humangate(tmp_path: Path) -> None:
    sandbox = tmp_path / "sb"
    _copy_samples(sandbox)
    wa_secret = "wa-app-secret-123"
    wa_verify = "wa-verify-tok"

    # Helper checks
    assert mask_phone("5545999123456") == "***-***-3456"
    evo_parsed = parse_whatsapp_webhook(
        {
            "data": {
                "key": {"remoteJid": "5545999887766@s.whatsapp.net"},
                "message": {"conversation": "status do silo"},
            }
        }
    )
    assert evo_parsed["provider"] == "evolution_api"
    assert evo_parsed["from_phone"] == "5545999887766"
    assert evo_parsed["text"] == "status do silo"

    fake_img_b64 = base64.b64encode(b"\xff\xd8\xff\xe0fakejpeg").decode("ascii")
    ai_svc = _build_fake_ai_service(
        {
            "numero_ticket": "TK-9001",
            "peso_bruto_kg": 38500.0,
            "tara_kg": 13200.0,
            "peso_liquido_kg": 25300.0,
            "umidade_percentual": 15.6,
            "impureza_percentual": 1.2,
            "avariados_percentual": 0.4,
            "confidence_score": 0.78,
        }
    )

    app = create_gateway_app(
        downloads_dir=sandbox,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
        ai_service=ai_svc,
        whatsapp_verify_token=wa_verify,
        whatsapp_app_secret=wa_secret,
    )
    client = TestClient(app)

    # Meta GET verification (fail-closed)
    bad_v = client.get(
        "/api/v1/channels/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "999"},
    )
    assert bad_v.status_code == 403
    ok_v = client.get(
        "/api/v1/channels/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": wa_verify, "hub.challenge": "abc123"},
    )
    assert ok_v.status_code == 200
    assert ok_v.text == "abc123"

    # OCR API triggers HumanGate due to low confidence & high moisture
    ocr_resp = client.post(
        "/api/v1/ai/ocr-weighbill",
        json={
            "content_base64": fake_img_b64,
            "mime_type": "image/jpeg",
            "filename": "ticket.jpg",
            "lote_id": "LOTE-OCR-1",
        },
    )
    assert ocr_resp.status_code == 200
    ocr_body = ocr_resp.json()
    assert ocr_body["human_gate_triggered"] is True
    assert ocr_body["approval"]["status"] == "PENDING"
    assert ocr_body["romaneio"]["peso_liquido_kg"] > 0

    # Meta POST webhook HMAC signature verification
    raw_payload = json.dumps(
        {
            "from_phone": "5545999112233",
            "text": "status do lote",
            "media_base64": fake_img_b64,
            "media_mime_type": "image/jpeg",
            "filename": "wa_ticket.jpg",
        }
    ).encode("utf-8")
    assert verify_meta_signature(raw_payload, "sha256=deadbeef", wa_secret) is False
    bad_post = client.post(
        "/api/v1/channels/whatsapp/webhook",
        content=raw_payload,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=invalid"},
    )
    assert bad_post.status_code == 403

    sig_hex = hmac.new(wa_secret.encode("utf-8"), raw_payload, hashlib.sha256).hexdigest()
    ok_post = client.post(
        "/api/v1/channels/whatsapp/webhook",
        content=raw_payload,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": f"sha256={sig_hex}",
            "X-Tenant-Id": "coop-oeste",
        },
    )
    assert ok_post.status_code == 200
    wa_body = ok_post.json()
    assert wa_body["sender_masked"] == "***-***-2233"
    assert wa_body["mode"] == "ocr_weighbill"
    assert wa_body["human_gate_triggered"] is True
    assert wa_body["approval"]["tenant_id"] == "coop-oeste"


# --- Track 2: Multi-Port Arbitrage & ANTT Minimum Freight ---

def test_track2_antt_floor_and_multi_port_arbitrage(tmp_path: Path) -> None:
    floor_9 = calcular_piso_minimo_antt(620.0, eixos=9, retorno_vazio=False)
    floor_empty = calcular_piso_minimo_antt(620.0, eixos=9, retorno_vazio=True)
    assert floor_9["live_antt_api"] is False
    assert floor_empty["piso_minimo_brl"] > floor_9["piso_minimo_brl"]

    arb = simular_arbitragem_multi_porto(
        origem="toledo_pr",
        peso_bruto_kg=38000.0,
        umidade_percentual=14.8,
        impureza_percentual=1.2,
        fob_usd_tonelada=435.0,
        cambio_brl_usd=5.65,
        eixos=9,
        frete_override_por_porto={"paranagua": 1000.0},
    )
    assert len(arb["ranking"]) == 5
    assert arb["ranking"][0]["rank"] == 1
    assert len(arb["sensitivity"]["grid_3x3"]) == 9
    paranagua_row = next(r for r in arb["ranking"] if r["porto_id"] == "paranagua")
    assert paranagua_row["abaixo_piso_antt"] is True

    # Endpoint test
    sandbox = tmp_path / "sb"
    _copy_samples(sandbox)
    app = create_gateway_app(downloads_dir=sandbox, ledger_path=tmp_path / "l.jsonl", db_path=tmp_path / "s.db")
    client = TestClient(app)
    resp = client.post(
        "/api/v1/arbitrage/multi-port",
        json={
            "origem": "sorriso_mt",
            "peso_bruto_kg": 40000,
            "umidade_percentual": 13.5,
            "fob_usd_tonelada": 440,
            "cambio_brl_usd": 5.7,
        },
    )
    assert resp.status_code == 200
    assert len(resp.json()["ranking"]) == 5


# --- Track 3: Deterministic VRP Solver ---

def test_track3_deterministic_vrp_solver(tmp_path: Path) -> None:
    depot = {"id": "TOLEDO", "name": "Toledo/PR", "lat": -24.7136, "lon": -53.7431}
    # Deliberately interleaved stops so 2-opt/NN beats arrival order
    stops = [
        {"id": "S1", "name": "Norte", "lat": -24.20, "lon": -53.80, "demand_ton": 10, "window_start_h": 0, "window_end_h": 24},
        {"id": "S2", "name": "Sul", "lat": -25.10, "lon": -53.40, "demand_ton": 10, "window_start_h": 0, "window_end_h": 24},
        {"id": "S3", "name": "Norte-2", "lat": -24.25, "lon": -53.85, "demand_ton": 10, "window_start_h": 0, "window_end_h": 24},
        {"id": "S4", "name": "Sul-2", "lat": -25.05, "lon": -53.45, "demand_ton": 10, "window_start_h": 0, "window_end_h": 24},
    ]
    res = solve_vrp_deterministic(depot, stops, vehicle_capacity_ton=25.0, clima="chuva", rain_days=2, eixos=9)
    assert res["deterministic"] is True
    assert res["vehicles_used"] == 2
    assert res["rain_delay_days_ols"] == 1.5
    assert res["optimized_distance_km"] <= res["baseline_distance_km"]
    for route in res["routes"]:
        assert route["load_ton"] <= 25.0
        assert route["estimated_cost_brl"] >= route["antt_floor_brl"]

    with pytest.raises(ValueError, match="excede capacidade"):
        solve_vrp_deterministic(depot, [{"id": "BIG", "lat": -24.8, "lon": -53.8, "demand_ton": 50}], vehicle_capacity_ton=37)

    # API test with AI explanation
    sandbox = tmp_path / "sb"
    _copy_samples(sandbox)
    app = create_gateway_app(
        downloads_dir=sandbox,
        ledger_path=tmp_path / "l.jsonl",
        db_path=tmp_path / "s.db",
        ai_service=_build_fake_ai_service({}),
    )
    client = TestClient(app)
    r = client.post(
        "/api/v1/vrp/solve",
        json={"depot": depot, "stops": stops, "vehicle_capacity_ton": 25.0, "explain_with_ai": True},
    )
    assert r.status_code == 200
    assert r.json()["explanation"] == "Plano VRP explicado deterministicamente."


# --- Track 4: SEFAZ Mod-11 / CNPJ DV & EUDR TRACES ZIP ---

def test_track4_sefaz_mod11_cnpj_and_eudr_traces_zip(tmp_path: Path) -> None:
    valid_cnpj = _compute_cnpj_with_dv("112223330001")
    invalid_cnpj = valid_cnpj[:-1] + ("0" if valid_cnpj[-1] != "0" else "1")
    assert validar_cnpj_dv(valid_cnpj) is True
    assert validar_cnpj_dv(invalid_cnpj) is False

    base43 = f"412612{valid_cnpj}55001000000123112345678"
    valid_key = _compute_chave44(base43)
    invalid_key = valid_key[:-1] + ("0" if valid_key[-1] != "0" else "1")

    k_ok = validar_chave_acesso_mod11(valid_key)
    k_bad = validar_chave_acesso_mod11(invalid_key)
    assert k_ok["chave_mod11_valid"] is True and k_ok["uf_code_valid"] is True and k_ok["modelo_valid"] is True
    assert k_bad["chave_mod11_valid"] is False

    nfe_xml = f"""<NFe xmlns="http://www.portalfiscal.inf.br/nfe">
      <infNFe Id="NFe{valid_key}">
        <ide><nNF>123</nNF><serie>1</serie><dhEmi>2026-03-01T10:00:00-03:00</dhEmi></ide>
        <emit><CNPJ>{valid_cnpj}</CNPJ><xNome>Fazenda Teste</xNome><enderEmit><xMun>Toledo</xMun><UF>PR</UF></enderEmit></emit>
        <det nItem="1"><prod><xProd>Soja em Grao</xProd><NCM>12019000</NCM><CFOP>5101</CFOP><qCom>38.0</qCom><uCom>TON</uCom><vProd>83600.00</vProd></prod></det>
        <total><ICMSTot><vNF>83600.00</vNF></ICMSTot></total>
        <transp><vol><pesoB>38000.0</pesoB><pesoL>38000.0</pesoL></vol></transp>
      </infNFe>
    </NFe>"""
    parsed = extrair_documento_fiscal_xml(nfe_xml)
    assert parsed["fiscal_validation"]["chave_mod11_valid"] is True
    assert parsed["fiscal_validation"]["emitente_cnpj_valid"] is True
    assert parsed["fiscal_validation"]["ncm_agro_detected"] is True

    # EUDR TRACES NT ZIP export via Gateway
    sandbox = tmp_path / "sb"
    _copy_samples(sandbox)
    app = create_gateway_app(downloads_dir=sandbox, ledger_path=tmp_path / "l.jsonl", db_path=tmp_path / "s.db")
    client = TestClient(app)

    geom = {
        "type": "Polygon",
        "coordinates": [[[-53.75, -24.72], [-53.74, -24.72], [-53.74, -24.71], [-53.75, -24.71], [-53.75, -24.72]]],
    }
    dos = client.post(
        "/api/v1/dossier/run",
        json={
            "lote_id": "LOTE-EUDR-ZIP",
            "nfe_xml": nfe_xml,
            "fob_usd_tonelada": 435.0,
            "cambio_brl_usd": 5.65,
            "eudr_input": {
                "car_code": "PR-4127700-0123456789ABCDEF0123456789ABCDEF",
                "geojson_geometry": geom,
                "area_ha_declarada": 25.0,
                "cultura": "soja",
            },
        },
    )
    assert dos.status_code == 200

    zip_resp = client.get("/api/v1/dossier/LOTE-EUDR-ZIP/eudr-package")
    assert zip_resp.status_code == 200
    assert zip_resp.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(zip_resp.content), "r") as zf:
        names = set(zf.namelist())
        assert {"manifest_traces_nt.json", "geometry.geojson", "dossier.json", "dossier.html", "SHA256SUMS.txt"} == names
        sums_lines = [ln for ln in zf.read("SHA256SUMS.txt").decode("utf-8").splitlines() if ln.strip()]
        assert len(sums_lines) == 4
        for line in sums_lines:
            expected_hash, fname = line.split("  ", 1)
            assert hashlib.sha256(zf.read(fname)).hexdigest() == expected_hash


# --- Track 5: Multi-Tenant SaaS Isolation & ROI Analytics ---

def test_track5_multitenant_isolation_anti_spoofing_and_roi_csv(tmp_path: Path) -> None:
    assert sanitize_tenant_id("../evil/path") == "default"
    assert sanitize_tenant_id("Coop_Oeste-01") == "coop_oeste-01"

    secret = "multitenant-jwt-secret-key-32-bytes!!"
    sandbox = tmp_path / "sb"
    _copy_samples(sandbox)

    app = create_gateway_app(
        downloads_dir=sandbox,
        ledger_path=tmp_path / "l.jsonl",
        db_path=tmp_path / "s.db",
        enforce_auth=True,
        jwt_secret=secret,
        api_keys={
            "key-a-op": ("alice.a", "operator", "tenant-a"),
            "key-a-apr": ("bob.a", "approver", "tenant-a"),
            "key-b-apr": ("carol.b", "approver", "tenant-b"),
        },
    )
    client = TestClient(app)

    jwt_b = issue_jwt("dan.b", "operator", secret, tenant_id="tenant-b")

    # Anti-spoofing: Tenant A key sending X-Tenant-Id: tenant-b stays locked to tenant-a
    me_a = client.get("/api/v1/auth/me", headers={"X-API-Key": "key-a-op", "X-Tenant-Id": "tenant-b"})
    assert me_a.status_code == 200
    assert me_a.json()["tenant_id"] == "tenant-a"

    me_b = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {jwt_b}"})
    assert me_b.status_code == 200
    assert me_b.json()["tenant_id"] == "tenant-b"

    # Tenant A uploads sandbox file, ingests IoT alert, ERP order, dossier & HumanGate request
    up_a = client.post(
        "/api/v1/sandbox/upload",
        headers={"X-API-Key": "key-a-op"},
        json={"filename": "balanca_a.csv", "content_text": "peso_bruto_kg,umidade_pct\n38000,15.5\n"},
    )
    assert up_a.status_code == 200
    assert len(client.get("/api/v1/sandbox/files", headers={"X-API-Key": "key-a-op"}).json()["files"]) == 1
    assert len(client.get("/api/v1/sandbox/files", headers={"Authorization": f"Bearer {jwt_b}"}).json()["files"]) == 0

    client.post(
        "/api/v1/iot/telemetry",
        headers={"X-API-Key": "key-a-op"},
        json={"silo_id": "S-A1", "volume_t": 2000, "umidade_pct": 16.0, "temperatura_c": 25.0},
    )
    assert len(client.get("/api/v1/iot/silos", headers={"X-API-Key": "key-a-op"}).json()["readings"]) == 1
    assert client.get("/api/v1/iot/silos", headers={"Authorization": f"Bearer {jwt_b}"}).json()["simulated_fallback"] is True

    erp_a = client.post(
        "/api/v1/erp/orders/ingest",
        headers={"X-API-Key": "key-a-op"},
        json={
            "external_order_id": "ORD-SHARED-ID",
            "customer_name": "Cliente A",
            "product_name": "Soja",
            "quantity_ton": 100,
        },
    )
    assert erp_a.status_code == 200
    # Cross-tenant overwrite must be blocked with 403
    erp_b_conflict = client.post(
        "/api/v1/erp/orders/ingest",
        headers={"Authorization": f"Bearer {jwt_b}"},
        json={
            "external_order_id": "ORD-SHARED-ID",
            "customer_name": "Atacante B",
            "product_name": "Soja",
            "quantity_ton": 999,
        },
    )
    assert erp_b_conflict.status_code == 403

    # HumanGate cross-tenant isolation
    disp_a = client.post(
        "/orchestrate",
        headers={"X-API-Key": "key-a-op"},
        json={"skill_name": "agro-rastreabilidade-lote", "arguments": {"cultura": "Soja"}, "commit_action": True},
    )
    assert disp_a.status_code == 200
    apr_id = disp_a.json()["approval"]["approval_id"]
    assert len(client.get("/approvals", headers={"X-API-Key": "key-a-apr"}).json()["approvals"]) == 1
    assert len(client.get("/approvals", headers={"X-API-Key": "key-b-apr"}).json()["approvals"]) == 0
    assert (
        client.post(
            f"/approvals/{apr_id}/approve",
            headers={"X-API-Key": "key-b-apr"},
            json={"note": "tentativa cross-tenant"},
        ).status_code
        == 403
    )

    # ROI analytics isolated per tenant + CSV export
    roi_a = client.get("/api/v1/analytics/roi", headers={"X-API-Key": "key-a-op"}).json()
    roi_b = client.get("/api/v1/analytics/roi", headers={"Authorization": f"Bearer {jwt_b}"}).json()
    assert roi_a["tenant_id"] == "tenant-a"
    assert roi_a["iot_readings_ingested"] == 1
    assert roi_a["high_moisture_alerts"] >= 1
    assert roi_a["protected_value_brl"] > 0
    assert roi_a["indicative_estimate"] is True
    assert roi_b["tenant_id"] == "tenant-b"
    assert roi_b["protected_value_brl"] == 0.0

    csv_resp = client.get("/api/v1/analytics/roi/export?format=csv", headers={"X-API-Key": "key-a-op"})
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "tenant-a,protected_value_brl," in csv_resp.text
