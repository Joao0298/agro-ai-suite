"""Adaptadores corporativos plugáveis (ERP, Silos IoT, Tributação CBS/IBS em shadow mode)."""

from __future__ import annotations

import csv
import math
import re
from typing import Any, Protocol

from agrolog_mcp.core import TaxAuditRequest, TaxWorkbenchAdapter
from arquivos_baixados_mcp.sandbox import DownloadsSandbox


class ERPAdapter(Protocol):
    def fetch_orders(self, limit: int = 20) -> dict[str, Any]: ...


class FileDropERPAdapter:
    """Adaptador ERP funcional via pasta monitorada (sandbox DOWNLOADS_DIR)."""

    def __init__(self, sandbox: DownloadsSandbox) -> None:
        self.sandbox = sandbox

    def fetch_orders(self, limit: int = 20) -> dict[str, Any]:
        files = [
            f for f in self.sandbox.list_files(limit=limit)
            if f["format"] in {"xml", "csv", "json"}
        ]
        orders: list[dict[str, Any]] = []
        for f in files[:limit]:
            orders.append({
                "relative_path": f["relative_path"],
                "format": f["format"],
                "size_bytes": f["size_bytes"],
                "source": "sandbox_file_drop",
            })
        return {
            "adapter": "file_drop_erp",
            "connected": True,
            "orders": orders,
            "count": len(orders),
        }


class TotvsSiagriERPStub:
    """Stub explícito para futura integração ERP TOTVS/Siagri."""

    def fetch_orders(self, limit: int = 20) -> dict[str, Any]:
        return {
            "adapter": "totvs_siagri_stub",
            "status": "stub_not_connected",
            "connected": False,
            "orders": [],
            "message": "ERP TOTVS/Siagri não configurado; utilize FileDropERPAdapter ou forneça credenciais em produção.",
        }


class SiloTelemetryAdapter(Protocol):
    def list_silos(self) -> dict[str, Any]: ...


class LocalSiloTelemetryAdapter:
    """Leitura local dos silos de referência com alerta de umidade (>14%)."""

    def __init__(self, silos: list[dict[str, Any]] | None = None) -> None:
        self._silos = silos or [
            {"id_silo": "S001", "volume_t": 5000, "umidade_pct": 12.5, "local": "Toledo/PR"},
            {"id_silo": "S002", "volume_t": 3000, "umidade_pct": 15.2, "local": "Cascavel/PR"},
        ]

    def list_silos(self) -> dict[str, Any]:
        items = [
            {
                **s,
                "alerta": "OK" if float(s["umidade_pct"]) <= 14.0 else "ALERTA: Umidade alta!",
            }
            for s in self._silos
        ]
        return {
            "adapter": "local_silo_telemetry",
            "connected": True,
            "simulated": True,
            "silos": items,
        }


class MQTTSiloTelemetryStub:
    """Stub explícito para futura integração MQTT/LoRa (ex.: Procer/Kepler Weber)."""

    def list_silos(self) -> dict[str, Any]:
        return {
            "adapter": "mqtt_silo_stub",
            "status": "stub_not_connected",
            "connected": False,
            "silos": [],
            "message": "Broker MQTT/LoRa não configurado.",
        }


class ShadowCBSIBSTaxAdapter(TaxWorkbenchAdapter):
    """Adapter tributário CBS/IBS estritamente shadow e não bloqueante (estimativa indicativa)."""

    def audit_shadow(self, request: TaxAuditRequest) -> dict[str, Any]:
        if request.regime == "cbs_ibs_ativo_revisar_tabela":
            # Alíquotas indicativas de transição apenas para simulação shadow (não fiscal)
            cbs_rate = 0.009
            ibs_rate = 0.001
        else:
            cbs_rate = 0.0
            ibs_rate = 0.0
        estimativa_cbs = round(request.valor_brl * cbs_rate, 2)
        estimativa_ibs = round(request.valor_brl * ibs_rate, 2)
        return {
            "lote_id": request.lote_id,
            "status": "shadow_estimated",
            "mode": "shadow",
            "blocking": False,
            "tax_calculated": False,
            "indicative_estimate_only": True,
            "legal_tax_filing": False,
            "regime": request.regime,
            "valor_base_brl": round(request.valor_brl, 2),
            "estimativa_shadow_cbs_brl": estimativa_cbs,
            "estimativa_shadow_ibs_brl": estimativa_ibs,
            "source": "shadow_cbs_ibs_adapter",
            "note": "Estimativa não vinculante em modo shadow para revisão contábil/fiscal humana.",
        }


def parse_mqtt_silo_payload(raw_payload: str | bytes | dict[str, Any]) -> dict[str, Any]:
    """Normaliza payload IoT MQTT/webhook (Procer / Kepler Weber / genérico) e calcula alertas."""
    import json

    if isinstance(raw_payload, (bytes, bytearray)):
        data = json.loads(raw_payload.decode("utf-8"))
    elif isinstance(raw_payload, str):
        data = json.loads(raw_payload)
    elif isinstance(raw_payload, dict):
        data = raw_payload
    else:
        raise ValueError("Payload IoT inválido: esperado JSON ou dict")

    if not isinstance(data, dict):
        raise ValueError("Payload IoT deve ser um objeto JSON")

    silo_id = str(data.get("silo_id") or data.get("id_silo") or "").strip()
    if not silo_id:
        raise ValueError("Campo obrigatório ausente: silo_id / id_silo")

    vol_raw = data.get("volume_t") if data.get("volume_t") is not None else data.get("volume")
    umid_raw = (
        data.get("umidade_pct")
        if data.get("umidade_pct") is not None
        else (data.get("umidade") if data.get("umidade") is not None else data.get("moisture"))
    )
    temp_raw = (
        data.get("temperatura_c")
        if data.get("temperatura_c") is not None
        else (data.get("temperatura") if data.get("temperatura") is not None else data.get("temperature"))
    )
    if vol_raw is None or umid_raw is None:
        raise ValueError("Campos obrigatórios ausentes: volume_t e umidade_pct")

    volume_t = _parse_locale_float(vol_raw)
    umidade_pct = _parse_locale_float(umid_raw)
    if volume_t < 0:
        raise ValueError("volume_t não pode ser negativo")
    if not (0.0 <= umidade_pct <= 100.0):
        raise ValueError("umidade_pct deve estar entre 0 e 100")

    temperatura_c: float | None = None
    if temp_raw is not None and temp_raw != "":
        temperatura_c = _parse_locale_float(temp_raw)
        if not (-20.0 <= temperatura_c <= 90.0):
            raise ValueError("temperatura_c fora da faixa válida (-20..90 °C)")

    alerts: list[str] = []
    if umidade_pct > 14.0:
        alerts.append("ALERTA: Umidade alta!")
    if temperatura_c is not None and temperatura_c > 30.0:
        alerts.append("ALERTA: Temperatura crítica!")

    return {
        "silo_id": silo_id,
        "volume_t": volume_t,
        "umidade_pct": umidade_pct,
        "temperatura_c": temperatura_c,
        "local": str(data.get("local") or data.get("location") or "").strip(),
        "source": str(data.get("source") or "mqtt_webhook").strip(),
        "alert_status": " | ".join(alerts) if alerts else "OK",
    }


def get_adapters_status(
    sandbox: DownloadsSandbox,
    store: Any = None,
    *,
    tenant_id: str = "default",
) -> dict[str, Any]:
    erp_local = FileDropERPAdapter(sandbox)
    silo_local = LocalSiloTelemetryAdapter()
    ingested_readings = (
        len(store.list_latest_silo_readings(limit=500, tenant_id=tenant_id)) if store is not None else 0
    )
    ingested_orders = (
        len(store.list_erp_orders(limit=500, tenant_id=tenant_id)) if store is not None else 0
    )
    return {
        "tenant_id": tenant_id,
        "erp": {
            "active": "erp_webhook" if ingested_orders > 0 else "file_drop_erp",
            "file_drop_orders_count": erp_local.fetch_orders()["count"],
            "ingested_orders_count": ingested_orders,
            "totvs_siagri": TotvsSiagriERPStub().fetch_orders(),
        },
        "silo_telemetry": {
            "active": "iot_webhook" if ingested_readings > 0 else "local_silo_telemetry",
            "ingested_readings_count": ingested_readings,
            "silos": silo_local.list_silos()["silos"],
            "mqtt_lora": MQTTSiloTelemetryStub().list_silos(),
        },
        "tax_workbench": {
            "active": "shadow_cbs_ibs_adapter",
            "mode": "shadow",
            "blocking": False,
            "legal_tax_filing": False,
        },
        "eudr_satellite": {
            "active": "geometry_car_validator + inpe_terrabrasilis_wfs_optional",
            "official_satellite_verified": False,
            "prodes_deter_stub": False,
        },
    }


def _parse_locale_float(raw: Any) -> float:
    """Converte string numérica BR/US/ISO em float finito, rejeitando bool/NaN/Inf."""
    if isinstance(raw, bool):
        raise ValueError(f"Valor booleano inválido para campo numérico: {raw!r}")
    if isinstance(raw, (int, float)):
        val = float(raw)
    else:
        s = str(raw).strip().replace("\u00a0", "").replace(" ", "")
        if not s:
            raise ValueError("Valor numérico vazio")
        if "," in s and "." in s:
            # Padrão BR: 38.000,5 vs padrão US: 38,000.5
            if s.rfind(",") > s.rfind("."):
                s = s.replace(".", "").replace(",", ".")
            else:
                s = s.replace(",", "")
        elif "," in s:
            if s.count(",") == 1 and not re.fullmatch(r"[+-]?\d{1,3},\d{3}", s):
                s = s.replace(",", ".")
            else:
                s = s.replace(",", "")
        elif s.count(".") > 1:
            s = s.replace(".", "")
        val = float(s)
    if not math.isfinite(val):
        raise ValueError(f"Valor numérico não finito: {raw!r}")
    return val


def read_weighbill_from_sandbox(sandbox: DownloadsSandbox, relative_path: str) -> dict[str, Any]:
    """Lê primeira linha de dados de um arquivo CSV ou XLSX de balança dentro da sandbox."""
    resolved = sandbox.resolve(relative_path, must_exist=True)
    sandbox.validate_file(resolved)
    suffix = resolved.suffix.lower()
    row_dict: dict[str, Any] = {}
    if suffix == ".csv":
        with resolved.open("r", encoding="utf-8-sig", errors="replace", newline="") as handle:
            reader = csv.DictReader(handle)
            row_dict = next(reader, {}) or {}
    elif suffix == ".xlsx":
        from openpyxl import load_workbook

        wb = load_workbook(resolved, read_only=True, data_only=True)
        try:
            ws = wb.worksheets[0]
            rows = list(ws.iter_rows(min_row=1, max_row=2, values_only=True))
            if len(rows) >= 2:
                headers = [str(h or "").strip() for h in rows[0]]
                row_dict = dict(zip(headers, rows[1], strict=False))
        finally:
            wb.close()
    else:
        raise ValueError(f"Unsupported weighbill format: {suffix}. Use .csv or .xlsx")

    def _f(*keys: str) -> float | None:
        for k in keys:
            for rk, rv in row_dict.items():
                if rk and rk.strip().lower() == k.lower() and rv not in (None, ""):
                    return _parse_locale_float(rv)
        return None

    return {
        "source_file": relative_path,
        "peso_bruto_kg": _f("peso_bruto_kg", "peso_bruto", "peso_kg"),
        "umidade_percentual": _f("umidade_percentual", "umidade_pct", "umidade"),
        "impureza_percentual": _f("impureza_percentual", "impureza_pct", "impureza"),
        "avariados_percentual": _f("avariados_percentual", "avariados_pct", "avariados"),
        "raw_keys": list(row_dict.keys()),
    }
