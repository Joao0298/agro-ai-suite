"""Serviço backend seguro para chamadas Gemini via Interactions API (sem expor chave no frontend)."""

from __future__ import annotations

import json
import os
from typing import Any, Callable


class AIServiceUnavailableError(RuntimeError):
    """Levantada quando o backend de IA não está configurado ou o SDK não está disponível."""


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
    """Wrapper server-side da Gemini Interactions API com structured output JSON."""

    def __init__(
        self,
        *,
        model: str | None = None,
        runner: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self.model = model or os.getenv("AGROLOG_GEMINI_MODEL", "gemini-helium")
        self._runner = runner

    def is_configured(self) -> bool:
        return bool(self._runner is not None or os.getenv("GEMINI_API_KEY"))

    def _run_structured(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if self._runner is not None:
            result = self._runner(prompt, schema)
            if not isinstance(result, dict):
                raise ValueError("AI runner returned non-dict payload")
            return result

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
            input=prompt,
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
