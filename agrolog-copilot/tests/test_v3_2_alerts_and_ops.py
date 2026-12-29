"""Testes AgroLog OS v3.2: motor de alertas outbound (anti-SSRF + HMAC), disparos automáticos, isolamento multi-tenant e RBAC."""

from __future__ import annotations

import base64
import hashlib
import hmac
from pathlib import Path
import shutil
import sys

from fastapi.testclient import TestClient
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gateway.ai_service import AgroLogAIService
from gateway.main import create_gateway_app
from gateway.notifications import NotificationDispatcher, validate_webhook_url

SAMPLES_DIR = ROOT / "agrolog-copilot" / "samples"


def _copy_samples(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for item in SAMPLES_DIR.iterdir():
        if item.is_file():
            shutil.copy2(item, dest / item.name)


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://alerts.example.com/hook",
        "file:///etc/passwd",
        "https://localhost/hook",
        "https://sub.localhost/hook",
        "https://printer.local/hook",
        "https://metadata.internal/hook",
        "https://127.0.0.1/hook",
        "https://169.254.169.254/latest/meta-data/",
        "https://10.0.0.1/hook",
        "https://192.168.1.50/hook",
        "https://[::1]/hook",
    ],
)
def test_v32_anti_ssrf_blocks_unsafe_webhook_urls(bad_url: str) -> None:
    with pytest.raises(ValueError):
        validate_webhook_url(bad_url, allow_http=False)


def test_v32_webhook_hmac_signature_and_failure_safety() -> None:
    sent: list[tuple[str, bytes, dict[str, str]]] = []

    def _ok_sender(url: str, body: bytes, headers: dict[str, str]) -> int:
        sent.append((url, body, headers))
        return 202

    secret = "outbound-hmac-secret"
    dispatcher = NotificationDispatcher(
        "https://hooks.agrolog-external.example/events",
        secret,
        sender=_ok_sender,
    )
    ev = dispatcher.emit(
        "iot_silo_alert",
        "Umidade alta",
        "Silo S001 em 16.2%",
        severity="high",
        tenant_id="coop-a",
    )
    assert ev["delivery_status"] == "delivered"
    assert ev["http_status"] == 202
    assert len(sent) == 1
    _, raw_body, headers = sent[0]
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    assert headers["X-AgroLog-Signature-256"] == expected

    # Falha do endpoint remoto não pode quebrar o fluxo chamador
    def _boom_sender(url: str, body: bytes, headers: dict[str, str]) -> int:
        raise RuntimeError("connection reset")

    failing = NotificationDispatcher(
        "https://hooks.agrolog-external.example/events",
        secret,
        sender=_boom_sender,
    )
    ev_fail = failing.emit("iot_silo_alert", "Teste falha", "Sem exceção", tenant_id="coop-a")
    assert ev_fail["delivery_status"] == "failed"
    assert ev_fail["delivery_error"] == "RuntimeError"


def test_v32_gateway_automatic_alerts_tenant_isolation_and_rbac(tmp_path: Path) -> None:
    sb = tmp_path / "sb"
    _copy_samples(sb)
    deliveries: list[tuple[str, bytes, dict[str, str]]] = []

    def _sender(url: str, body: bytes, headers: dict[str, str]) -> int:
        deliveries.append((url, body, headers))
        return 200

    ai_svc = AgroLogAIService(
        multimodal_runner=lambda contents, schema: {
            "numero_ticket": "TK-555",
            "peso_bruto_kg": 38000.0,
            "umidade_percentual": 15.8,
            "impureza_percentual": 1.1,
            "confidence_score": 0.72,
        }
    )

    app = create_gateway_app(
        downloads_dir=sb,
        ledger_path=tmp_path / "ledger.jsonl",
        db_path=tmp_path / "state.db",
        enforce_auth=True,
        api_keys={
            "op-a": ("alice", "operator", "tenant-a"),
            "apr-a": ("bob", "approver", "tenant-a"),
            "view-b": ("carol", "viewer", "tenant-b"),
        },
        alert_webhook_url="https://hooks.agrolog-external.example/v32",
        alert_webhook_secret="wh-secret-v32",
        alert_sender=_sender,
        ai_service=ai_svc,
    )
    client = TestClient(app)

    # 1) IoT telemetry > 14% triggers iot_silo_alert
    r_iot = client.post(
        "/api/v1/iot/telemetry",
        headers={"X-API-Key": "op-a"},
        json={"silo_id": "S001", "volume_t": 5000, "umidade_pct": 15.9, "temperatura_c": 26.0},
    )
    assert r_iot.status_code == 200

    # 2) OCR low confidence/high moisture triggers ocr_humangate_required
    fake_img = base64.b64encode(b"\xff\xd8\xff\xe0jpg").decode("ascii")
    r_ocr = client.post(
        "/api/v1/ai/ocr-weighbill",
        headers={"X-API-Key": "op-a"},
        json={"content_base64": fake_img, "mime_type": "image/jpeg", "lote_id": "L-OCR-32"},
    )
    assert r_ocr.status_code == 200
    assert r_ocr.json()["human_gate_triggered"] is True

    # 3) Dossier with high moisture triggers dossier_alert
    r_dos = client.post(
        "/api/v1/dossier/run",
        headers={"X-API-Key": "op-a"},
        json={
            "lote_id": "L-DOS-32",
            "umidade_percentual": 15.5,
            "fob_usd_tonelada": 435.0,
            "cambio_brl_usd": 5.65,
        },
    )
    assert r_dos.status_code == 200

    # RBAC on POST /api/v1/alerts/test
    assert client.post("/api/v1/alerts/test", headers={"X-API-Key": "op-a"}, json={}).status_code == 403
    r_test = client.post("/api/v1/alerts/test", headers={"X-API-Key": "apr-a"}, json={"severity": "low"})
    assert r_test.status_code == 200
    assert r_test.json()["delivery_status"] == "delivered"

    # Multi-tenant isolation on GET /api/v1/alerts
    alerts_a = client.get("/api/v1/alerts", headers={"X-API-Key": "op-a"}).json()
    alerts_b = client.get("/api/v1/alerts", headers={"X-API-Key": "view-b"}).json()
    event_types_a = {a["event_type"] for a in alerts_a["alerts"]}
    assert alerts_a["webhook_configured"] is True
    assert {"iot_silo_alert", "ocr_humangate_required", "dossier_alert", "manual_test_alert"}.issubset(event_types_a)
    assert alerts_b["count"] == 0
    assert len(deliveries) == 4
