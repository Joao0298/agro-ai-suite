"""Canal WhatsApp (Meta Cloud API / Evolution API / genérico) com OCR multimodal e HumanGate."""

from __future__ import annotations

from dataclasses import asdict
import hashlib
import hmac
import re
from typing import Any

from agrolog_mcp.contracts import calcular_romaneio_contratual

_DIGITS_RE = re.compile(r"\D+")


def mask_phone(phone: str | None) -> str:
    digits = _DIGITS_RE.sub("", phone or "")
    if len(digits) >= 4:
        return f"***-***-{digits[-4:]}"
    return "[PHONE_REDACTED]"


def verify_meta_signature(raw_body: bytes, signature_header: str | None, app_secret: str) -> bool:
    """Valida header X-Hub-Signature-256 (sha256=<hmac>) da Meta WhatsApp Cloud API."""
    if not app_secret or not signature_header:
        return False
    prefix = "sha256="
    sig = signature_header.strip()
    if not sig.startswith(prefix):
        return False
    received_hex = sig[len(prefix):]
    expected_hex = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(received_hex, expected_hex)


def parse_whatsapp_tenant_map(raw: str | None) -> dict[str, str]:
    """Faz parse de JSON '{"phone_number_id": "tenant_id"}' sanitizando os valores."""
    import json
    from agrolog_copilot.auth import sanitize_tenant_id

    if not raw or not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"AGROLOG_WHATSAPP_TENANT_MAP inválido: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("AGROLOG_WHATSAPP_TENANT_MAP deve ser um objeto JSON")
    result: dict[str, str] = {}
    for phone_id, tenant_raw in data.items():
        pid = str(phone_id).strip()
        if pid:
            result[pid] = sanitize_tenant_id(str(tenant_raw))
    return result


def parse_whatsapp_webhook(payload: dict[str, Any]) -> dict[str, Any]:
    """Normaliza payloads da Meta Cloud API, Evolution API ou formato genérico de campo."""
    if not isinstance(payload, dict):
        raise ValueError("Payload do webhook deve ser um objeto JSON")

    # 1) Meta WhatsApp Cloud API
    entries = payload.get("entry")
    if isinstance(entries, list) and entries:
        changes = (entries[0] or {}).get("changes") or []
        if changes:
            value = (changes[0] or {}).get("value") or {}
            metadata = value.get("metadata") if isinstance(value.get("metadata"), dict) else {}
            phone_number_id = str(metadata.get("phone_number_id") or "").strip() or None
            messages = value.get("messages") or []
            if messages:
                msg = messages[0] or {}
                msg_type = str(msg.get("type") or "text").lower()
                text_body = ""
                media_id = None
                media_mime = None
                if msg_type == "text":
                    text_body = str((msg.get("text") or {}).get("body") or "")
                elif msg_type in {"image", "document"}:
                    media_obj = msg.get(msg_type) or {}
                    text_body = str(media_obj.get("caption") or "")
                    media_id = media_obj.get("id")
                    media_mime = media_obj.get("mime_type")
                return {
                    "provider": "meta_cloud_api",
                    "phone_number_id": phone_number_id,
                    "from_phone": str(msg.get("from") or ""),
                    "text": text_body.strip(),
                    "message_type": msg_type,
                    "media_id": media_id,
                    "media_base64": None,
                    "media_mime_type": media_mime,
                    "filename": str((msg.get("document") or {}).get("filename") or ""),
                    "lote_id": None,
                }

    # 2) Evolution API
    data = payload.get("data")
    if isinstance(data, dict) and isinstance(data.get("key"), dict):
        remote_jid = str(data["key"].get("remoteJid") or "")
        from_phone = remote_jid.split("@", 1)[0]
        message = data.get("message") or {}
        text_body = (
            message.get("conversation")
            or (message.get("extendedTextMessage") or {}).get("text")
            or ""
        )
        return {
            "provider": "evolution_api",
            "phone_number_id": str(payload.get("phone_number_id") or "").strip() or None,
            "from_phone": from_phone,
            "text": str(text_body).strip(),
            "message_type": "text",
            "media_id": None,
            "media_base64": payload.get("media_base64"),
            "media_mime_type": payload.get("media_mime_type"),
            "filename": str(payload.get("filename") or ""),
            "lote_id": payload.get("lote_id"),
        }

    # 3) Formato genérico de campo / teste direto
    return {
        "provider": "generic",
        "phone_number_id": str(payload.get("phone_number_id") or "").strip() or None,
        "from_phone": str(payload.get("from_phone") or payload.get("from") or ""),
        "text": str(payload.get("text") or "").strip(),
        "message_type": "media" if payload.get("media_base64") else "text",
        "media_id": None,
        "media_base64": payload.get("media_base64"),
        "media_mime_type": payload.get("media_mime_type"),
        "filename": str(payload.get("filename") or ""),
        "lote_id": payload.get("lote_id"),
    }


def handle_whatsapp_message(
    normalized: dict[str, Any],
    *,
    ai_service: Any,
    agent_orchestrator: Any,
    store: Any,
    tenant_id: str = "default",
    requested_by: str = "whatsapp-bot",
) -> dict[str, Any]:
    """Processa mensagem/mídia do WhatsApp, aciona OCR/skills e abre HumanGate quando necessário."""
    sender_masked = mask_phone(normalized.get("from_phone"))
    text = str(normalized.get("text") or "").strip()
    media_b64 = normalized.get("media_base64")
    media_mime = normalized.get("media_mime_type")

    # Fluxo 1: Foto/PDF de ticket de balança -> OCR multimodal + cálculo contratual + gate humano
    if media_b64 and media_mime:
        ocr = ai_service.extract_weighbill_from_media(
            media_b64,
            media_mime,
            filename=str(normalized.get("filename") or "ticket_whatsapp"),
        )
        conf = float(ocr.get("confidence_score") or 0.0)
        peso_bruto = float(ocr.get("peso_bruto_kg") or 0.0)
        umidade = float(ocr.get("umidade_percentual") or 0.0)
        impureza = float(ocr.get("impureza_percentual") or 0.0)
        avariados = float(ocr.get("avariados_percentual") or 0.0)

        romaneio = None
        if peso_bruto > 0:
            romaneio = calcular_romaneio_contratual(
                peso_bruto_kg=peso_bruto,
                umidade_percentual=umidade,
                impureza_percentual=impureza,
                avariados_percentual=avariados,
            )

        needs_gate = conf < 0.85 or umidade > 14.0
        approval = None
        if needs_gate:
            reasons = []
            if conf < 0.85:
                reasons.append(f"confiança OCR baixa ({conf:.2f})")
            if umidade > 14.0:
                reasons.append(f"umidade alta ({umidade:.1f}%)")
            req = agent_orchestrator.gate.request_approval(
                agent="whatsapp_ocr_copilot",
                skill="agro-contrato-romaneio",
                mcp_server="agrolog-mcp",
                tool="confirm_ocr_weighbill",
                arguments={
                    "ocr": ocr,
                    "romaneio": romaneio,
                    "sender_masked": sender_masked,
                    "lote_id": normalized.get("lote_id") or ocr.get("numero_ticket") or "OCR-WA",
                },
                reason=f"Ticket recebido via WhatsApp exige revisão humana: {', '.join(reasons)}.",
                requested_by=requested_by,
                tenant_id=tenant_id,
            )
            approval = asdict(req)

        reply = (
            f"Ticket lido ({ocr.get('numero_ticket') or 's/n'}) — Peso bruto: {peso_bruto:.0f} kg, "
            f"Umidade: {umidade:.1f}%, Impureza: {impureza:.1f}% (confiança {conf:.0%})."
        )
        if romaneio:
            reply += f" Peso líquido estimado: {romaneio['peso_liquido_kg']:.0f} kg."
        if needs_gate:
            reply += f" Encaminhado para aprovação humana ({approval['approval_id']})."
        return {
            "channel": "whatsapp",
            "provider": normalized.get("provider"),
            "sender_masked": sender_masked,
            "mode": "ocr_weighbill",
            "ocr": ocr,
            "romaneio": romaneio,
            "human_gate_triggered": needs_gate,
            "approval": approval,
            "reply_text": reply,
        }

    # Fluxo 2: Consulta textual rápida
    lower = text.lower()
    if "silo" in lower or "umidade" in lower:
        readings = store.list_latest_silo_readings(limit=5, tenant_id=tenant_id)
        if readings:
            lines = [f"{r['silo_id']}: {r['umidade_pct']}% ({r['alert_status']})" for r in readings]
            reply = "Silos (leituras reais): " + "; ".join(lines)
        else:
            reply = "Nenhuma leitura IoT real ingerida para este tenant ainda."
        return {
            "channel": "whatsapp",
            "provider": normalized.get("provider"),
            "sender_masked": sender_masked,
            "mode": "silo_status",
            "reply_text": reply,
        }

    if "lote" in lower or "dossie" in lower or "dossiê" in lower:
        dossiers = store.list_dossiers(limit=3, tenant_id=tenant_id)
        if dossiers:
            summary = ", ".join(f"{d['lote_id']} ({d['porto_id'] or 'n/a'})" for d in dossiers)
            reply = f"Últimos dossiês do tenant '{tenant_id}': {summary}."
        else:
            reply = f"Nenhum dossiê registrado para o tenant '{tenant_id}'."
        return {
            "channel": "whatsapp",
            "provider": normalized.get("provider"),
            "sender_masked": sender_masked,
            "mode": "dossier_status",
            "reply_text": reply,
        }

    dispatch = agent_orchestrator.dispatch(
        query=text or "paridade fob",
        arguments={},
        commit_action=False,
        requested_by=requested_by,
        tenant_id=tenant_id,
    )
    return {
        "channel": "whatsapp",
        "provider": normalized.get("provider"),
        "sender_masked": sender_masked,
        "mode": "agent_dispatch",
        "skill": dispatch.get("skill"),
        "reply_text": f"Consulta processada pela skill '{dispatch.get('skill')}' ({dispatch.get('status')}).",
    }
