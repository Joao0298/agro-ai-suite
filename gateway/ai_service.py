"""Serviço backend seguro para chamadas Gemini via Interactions API (texto + OCR multimodal de balança)."""

from __future__ import annotations

import base64
import json
import os
from typing import Any, Callable


class AIServiceUnavailableError(RuntimeError):
    """Levantada quando o backend de IA não está configurado ou o SDK não está disponível."""


_ALLOWED_OCR_IMAGE_MIMES = frozenset({"image/jpeg", "image/png", "image/webp"})
_ALLOWED_OCR_DOC_MIMES = frozenset({"application/pdf"})

ORDER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "customer_name": {"type": "string"},
        "customer_phone": {"type": "string"},
        "delivery_address": {"type": "string"},
        "delivery_city": {"type": "string"},
        "delivery_state": {"type": "string"},
        "delivery_zipcode": {"type": "string"},
        "product_name": {"type": "string"},
        "product_quantity": {"type": "number"},
        "product_unit": {"type": "string"},
        "delivery_date": {"type": "string", "description": "YYYY-MM-DD"},
        "delivery_time_window": {"type": "string", "description": "HH:MM-HH:MM"},
        "special_instructions": {"type": "string"},
        "reference_number": {"type": "string"},
        "confidence_score": {"type": "number", "description": "0-1 confidence score."},
    },
    "required": [
        "customer_name",
        "delivery_address",
        "product_name",
        "product_quantity",
        "product_unit",
        "delivery_date",
        "confidence_score",
    ],
}

WEIGHBILL_OCR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "numero_ticket": {"type": "string"},
        "placa_veiculo": {"type": "string"},
        "cultura": {"type": "string"},
        "peso_bruto_kg": {"type": "number"},
        "tara_kg": {"type": "number"},
        "peso_liquido_kg": {"type": "number"},
        "umidade_percentual": {"type": "number"},
        "impureza_percentual": {"type": "number"},
        "avariados_percentual": {"type": "number"},
        "data_emissao": {"type": "string", "description": "YYYY-MM-DD"},
        "confidence_score": {"type": "number", "description": "0-1 confidence score."},
    },
    "required": [
        "peso_bruto_kg",
        "umidade_percentual",
        "impureza_percentual",
        "confidence_score",
    ],
}

ROUTE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "route_id": {"type": "string"},
        "vehicle_id": {"type": "string"},
        "stops": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "sequence": {"type": "integer"},
                    "order_id": {"type": "string"},
                    "address": {"type": "string"},
                    "arrival_time": {"type": "string"},
                    "departure_time": {"type": "string"},
                },
                "required": [
                    "sequence",
                    "order_id",
                    "address",
                    "arrival_time",
                    "departure_time",
                ],
            },
        },
        "total_distance_km": {"type": "number"},
        "total_time_hours": {"type": "number"},
        "estimated_cost": {"type": "number"},
        "cost_savings": {"type": "number"},
        "savings_percentage": {"type": "number"},
        "optimization_score": {"type": "number"},
        "explanation": {
            "type": "object",
            "properties": {
                "algorithm": {"type": "string"},
                "constraints_applied": {"type": "array", "items": {"type": "string"}},
                "key_decisions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["algorithm", "constraints_applied"],
        },
    },
    "required": [
        "route_id",
        "stops",
        "total_distance_km",
        "total_time_hours",
        "estimated_cost",
        "optimization_score",
        "explanation",
    ],
}

CROP_PREDICTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "region": {"type": "string"},
        "cropType": {"type": "string"},
        "predictedYield": {"type": "number", "description": "in tons per hectare"},
        "optimalHarvestWindow": {
            "type": "object",
            "properties": {
                "start": {"type": "string", "description": "YYYY-MM-DD"},
                "end": {"type": "string", "description": "YYYY-MM-DD"},
            },
            "required": ["start", "end"],
        },
        "riskFactors": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {
                        "type": "string",
                        "description": "'Drought' | 'Pest' | 'Frost' | 'Heatwave'",
                    },
                    "probability": {"type": "number", "description": "0-1 probability score"},
                    "mitigation": {"type": "string", "description": "Suggested mitigation strategy."},
                },
                "required": ["type", "probability"],
            },
        },
    },
    "required": ["region", "cropType", "predictedYield", "optimalHarvestWindow", "riskFactors"],
}


class AgroLogAIService:
    """Wrapper server-side da Gemini Interactions API com structured output JSON e OCR multimodal."""

    def __init__(
        self,
        *,
        model: str | None = None,
        runner: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
        multimodal_runner: Callable[[list[dict[str, Any]], dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self.model = model or os.getenv("AGROLOG_GEMINI_MODEL", "gemini-helium")
        self._runner = runner
        self._multimodal_runner = multimodal_runner

    def is_configured(self) -> bool:
        return bool(
            self._runner is not None
            or self._multimodal_runner is not None
            or os.getenv("GEMINI_API_KEY")
        )

    def _run_structured(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if self._runner is not None:
            result = self._runner(prompt, schema)
            if not isinstance(result, dict):
                raise ValueError("AI runner returned non-dict payload")
            return result
        return self._invoke_interactions(prompt, schema)

    def _run_multimodal_structured(
        self,
        contents: list[dict[str, Any]],
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        if self._multimodal_runner is not None:
            result = self._multimodal_runner(contents, schema)
            if not isinstance(result, dict):
                raise ValueError("Multimodal AI runner returned non-dict payload")
            return result
        return self._invoke_interactions(contents, schema)

    def _invoke_interactions(self, input_payload: Any, schema: dict[str, Any]) -> dict[str, Any]:
        if not os.getenv("GEMINI_API_KEY"):
            raise AIServiceUnavailableError(
                "GEMINI_API_KEY não configurada no backend. Defina a variável de ambiente no servidor."
            )
        try:
            from google import genai
        except ImportError as exc:
            raise AIServiceUnavailableError(
                "SDK google-genai não instalado no ambiente do Gateway."
            ) from exc

        client = genai.Client()
        interaction = client.interactions.create(
            model=self.model,
            input=input_payload,
            store=False,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": schema,
            },
        )
        raw_text = (interaction.output_text or "").strip()
        if not raw_text:
            raise ValueError("Resposta vazia do modelo Gemini")
        parsed = json.loads(raw_text)
        if not isinstance(parsed, dict):
            raise ValueError("Resposta JSON do modelo não é um objeto")
        return parsed

    def extract_order(self, document_text: str) -> dict[str, Any]:
        text = document_text.strip()
        if not text:
            raise ValueError("document_text não pode ser vazio")
        prompt = (
            "You are an expert agricultural logistics data analyst. Analyze the provided document "
            "and extract logistics data matching the JSON schema. Standardize units "
            '(e.g., "50 ton" -> quantity: 50, unit: "toneladas"). If a field is unclear, lower '
            "'confidence_score'. Respond ONLY with valid JSON. "
            f"Document: --- {text} ---"
        )
        return self._run_structured(prompt, ORDER_SCHEMA)

    def extract_weighbill_from_media(
        self,
        content_base64: str,
        mime_type: str,
        filename: str = "",
    ) -> dict[str, Any]:
        """Extrai peso bruto, tara, umidade, impureza e placa de foto/PDF de ticket de balança."""
        clean_mime = (mime_type or "").strip().lower()
        if clean_mime in _ALLOWED_OCR_IMAGE_MIMES:
            block_type = "image"
        elif clean_mime in _ALLOWED_OCR_DOC_MIMES:
            block_type = "document"
        else:
            allowed = sorted(_ALLOWED_OCR_IMAGE_MIMES | _ALLOWED_OCR_DOC_MIMES)
            raise ValueError(f"MIME type não suportado para OCR ({clean_mime}). Use {allowed}")

        clean_b64 = (content_base64 or "").strip()
        try:
            raw_bytes = base64.b64decode(clean_b64, validate=True)
        except Exception as exc:
            raise ValueError(f"content_base64 inválido: {exc}") from exc
        if not raw_bytes:
            raise ValueError("Mídia vazia para OCR")
        if len(raw_bytes) > 8_000_000:
            raise ValueError("Mídia excede limite de 8 MB para OCR")

        prompt = (
            "Você é um classificador agrícola especialista em tickets de balança rodoviária do Brasil. "
            "Extraia rigorosamente os campos do JSON schema (peso_bruto_kg, tara_kg, peso_liquido_kg, "
            "umidade_percentual, impureza_percentual, avariados_percentual, placa_veiculo, numero_ticket, "
            "cultura, data_emissao e confidence_score de 0 a 1). Converta toneladas para kg se necessário. "
            "Se algum número estiver borrado ou ilegível, reduza confidence_score abaixo de 0.80."
            + (f" Arquivo: {filename}" if filename else "")
        )
        contents = [
            {"type": block_type, "data": clean_b64, "mime_type": clean_mime},
            {"type": "text", "text": prompt},
        ]
        return self._run_multimodal_structured(contents, WEIGHBILL_OCR_SCHEMA)

    def predict_route(self, orders: list[dict[str, Any]]) -> dict[str, Any]:
        if not orders:
            raise ValueError("orders não pode ser vazio")
        prompt = (
            "You are a logistics optimization AI based on the Vehicle Routing Problem (VRP). "
            "Given a list of orders, vehicle capacity (assume 40 tons), and real-time constraints, "
            "generate the most efficient route. Provide a detailed explanation for your decisions. "
            f"Orders: --- {json.dumps(orders, ensure_ascii=False, indent=2)} ---"
        )
        return self._run_structured(prompt, ROUTE_SCHEMA)

    def explain_vrp_plan(self, plan: dict[str, Any]) -> str:
        """Gera explicação executiva concisa sobre o plano VRP determinístico (com fallback seguro)."""
        baseline = plan.get("baseline_distance_km", 0)
        opt = plan.get("optimized_distance_km", 0)
        savings_pct = plan.get("savings_percentage", 0)
        vehicles = plan.get("vehicles_used", 0)
        antt = plan.get("antt_floor_total_brl", 0)
        fallback = (
            f"Plano determinístico ({plan.get('algorithm', '2-opt')}) utilizou {vehicles} veículo(s), "
            f"reduzindo a distância de {baseline} km para {opt} km ({savings_pct}% de economia). "
            f"Piso mínimo ANTT referencial total: R$ {antt}."
        )
        if not self.is_configured():
            return fallback
        try:
            res = self._run_structured(
                "Explique de forma executiva (máximo 3 frases em português) o plano logístico determinístico abaixo:\n"
                + json.dumps(plan, ensure_ascii=False)[:4000],
                {"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]},
            )
            text = str(res.get("summary") or "").strip()
            return text or fallback
        except Exception:
            return fallback

    def crop_prediction(self, region: str, crop_type: str) -> dict[str, Any]:
        reg = region.strip()
        crop = crop_type.strip()
        if not reg or not crop:
            raise ValueError("region e crop_type são obrigatórios")
        prompt = (
            "You are an agricultural AI specialist. Based on historical agronomic knowledge and "
            "typical regional weather patterns, provide a crop prediction for "
            f"{crop} in the {reg} region. Include yield forecast, optimal harvest window, and "
            "key risk factors."
        )
        return self._run_structured(prompt, CROP_PREDICTION_SCHEMA)
