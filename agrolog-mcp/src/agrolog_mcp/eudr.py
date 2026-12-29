"""Validador de conformidade EUDR (Regulação UE 2023/1115): CAR, GeoJSON >4 ha, pré-DDS e consulta WFS INPE TerraBrasilis."""

from __future__ import annotations

from datetime import date
import hashlib
import json
import math
import re
from typing import Any, Callable
import urllib.parse

from .connectors import _default_json_fetcher

CAR_RE = re.compile(r"^[A-Z]{2}-\d{7}-[A-F0-9]{32}$")
EUDR_CUTOFF_DATE = date(2020, 12, 31)
# Bounding box aproximado do território brasileiro em WGS84
BR_LON_MIN, BR_LON_MAX = -74.5, -34.0
BR_LAT_MIN, BR_LAT_MAX = -34.5, 6.0
DEFAULT_TERRABRASILIS_LAYERS = (
    "prodes-legal-amz:yearly_deforestation",
    "prodes-cerrado-nb:yearly_deforestation",
)
_TERRABRASILIS_WFS_URL = "https://terrabrasilis.dpi.inpe.br/geoserver/ows"


def normalize_car_code(code: str) -> str:
    return re.sub(r"\s+", "", code.strip().upper())


def _is_coord_in_brazil(lon: float, lat: float) -> bool:
    return (BR_LON_MIN <= lon <= BR_LON_MAX) and (BR_LAT_MIN <= lat <= BR_LAT_MAX)


def _ring_area_hectares(ring: list[list[float]]) -> float:
    """Estimate polygon ring area in hectares using equirectangular projection in meters."""
    if len(ring) < 4:
        return 0.0
    lat0 = math.radians(sum(p[1] for p in ring[:-1]) / max(1, len(ring) - 1))
    m_per_deg_lat = 111_132.92 - 559.82 * math.cos(2 * lat0) + 1.175 * math.cos(4 * lat0)
    m_per_deg_lon = 111_412.84 * math.cos(lat0) - 93.5 * math.cos(3 * lat0)

    pts = [(p[0] * m_per_deg_lon, p[1] * m_per_deg_lat) for p in ring]
    area_m2 = 0.0
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        area_m2 += (x1 * y2) - (x2 * y1)
    return abs(area_m2) / 2.0 / 10_000.0


def _parse_finite(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _collect_positions(geojson_geometry: dict[str, Any]) -> list[tuple[float, float]]:
    geom_type = str((geojson_geometry or {}).get("type", "")).strip()
    coords = (geojson_geometry or {}).get("coordinates")
    positions: list[tuple[float, float]] = []

    if geom_type == "Point" and isinstance(coords, (list, tuple)) and len(coords) >= 2:
        lon, lat = _parse_finite(coords[0]), _parse_finite(coords[1])
        if lon is not None and lat is not None:
            positions.append((lon, lat))
    elif geom_type == "Polygon" and isinstance(coords, list):
        for ring in coords:
            if isinstance(ring, list):
                for pos in ring:
                    if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                        lon, lat = _parse_finite(pos[0]), _parse_finite(pos[1])
                        if lon is not None and lat is not None:
                            positions.append((lon, lat))
    elif geom_type == "MultiPolygon" and isinstance(coords, list):
        for poly in coords:
            if isinstance(poly, list):
                for ring in poly:
                    if isinstance(ring, list):
                        for pos in ring:
                            if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                                lon, lat = _parse_finite(pos[0]), _parse_finite(pos[1])
                                if lon is not None and lat is not None:
                                    positions.append((lon, lat))
    return positions


def _geometry_bbox(geojson_geometry: dict[str, Any]) -> tuple[float, float, float, float] | None:
    """Retorna (min_lon, min_lat, max_lon, max_lat) em WGS84 com pequeno buffer para Point."""
    positions = _collect_positions(geojson_geometry)
    if not positions:
        return None
    lons = [p[0] for p in positions]
    lats = [p[1] for p in positions]
    min_lon, max_lon = min(lons), max(lons)
    min_lat, max_lat = min(lats), max(lats)
    if min_lon == max_lon and min_lat == max_lat:
        buffer_deg = 0.001
        return (min_lon - buffer_deg, min_lat - buffer_deg, max_lon + buffer_deg, max_lat + buffer_deg)
    return (min_lon, min_lat, max_lon, max_lat)


def _is_post_2020_feature(feature: dict[str, Any]) -> bool:
    props = feature.get("properties") if isinstance(feature, dict) else None
    if not isinstance(props, dict):
        return True
    year_val = props.get("year") or props.get("ano")
    if year_val is not None:
        try:
            return int(str(year_val)[:4]) >= 2021
        except ValueError:
            pass
    for date_key in ("image_date", "view_date", "date", "data"):
        raw = props.get(date_key)
        if raw:
            date_str = str(raw).strip()[:10]
            if date_str >= "2021-01-01":
                return True
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_str):
                return False
    # Sem metadado temporal explícito: trata conservadoramente como alerta a revisar
    return True


def consultar_terrabrasilis_wfs(
    geojson_geometry: dict[str, Any],
    *,
    allow_live: bool = False,
    layers: tuple[str, ...] = DEFAULT_TERRABRASILIS_LAYERS,
    timeout_s: float = 8.0,
    fetcher: Callable[[str, float], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Consulta opcional OGC WFS 2.0 ao INPE TerraBrasilis (PRODES) com política fail-closed."""
    if not allow_live:
        return {
            "status": "live_disabled",
            "official_satellite_verified": False,
            "deforestation_detected": None,
            "source": "inpe_terrabrasilis_wfs",
            "alerts_found": None,
            "layers_checked": list(layers),
        }

    bbox = _geometry_bbox(geojson_geometry)
    if bbox is None:
        return {
            "status": "invalid_geometry_bbox",
            "official_satellite_verified": False,
            "deforestation_detected": None,
            "source": "inpe_terrabrasilis_wfs",
            "alerts_found": None,
            "layers_checked": list(layers),
        }

    http_get = fetcher or _default_json_fetcher
    min_lon, min_lat, max_lon, max_lat = bbox
    bbox_str = f"{min_lon:.6f},{min_lat:.6f},{max_lon:.6f},{max_lat:.6f},EPSG:4326"
    post_2020_alerts: list[dict[str, Any]] = []
    layers_ok: list[str] = []

    try:
        for layer in layers:
            params = urllib.parse.urlencode({
                "service": "WFS",
                "version": "2.0.0",
                "request": "GetFeature",
                "typeName": layer,
                "outputFormat": "application/json",
                "bbox": bbox_str,
                "count": 25,
            })
            url = f"{_TERRABRASILIS_WFS_URL}?{params}"
            data = http_get(url, timeout_s)
            if not isinstance(data, dict):
                raise ValueError(f"Resposta inválida da camada {layer}")
            features = data.get("features")
            if not isinstance(features, list):
                raise ValueError(f"Resposta WFS sem lista 'features' para camada {layer}")
            layers_ok.append(layer)
            for feat in features:
                if isinstance(feat, dict) and _is_post_2020_feature(feat):
                    props = feat.get("properties") if isinstance(feat.get("properties"), dict) else {}
                    post_2020_alerts.append({
                        "layer": layer,
                        "id": feat.get("id"),
                        "year": props.get("year") or props.get("ano"),
                        "image_date": props.get("image_date") or props.get("view_date"),
                    })
    except Exception as exc:
        return {
            "status": "upstream_unavailable",
            "official_satellite_verified": False,
            "deforestation_detected": None,
            "source": "inpe_terrabrasilis_wfs",
            "alerts_found": None,
            "layers_checked": layers_ok,
            "error": str(exc),
        }

    detected = len(post_2020_alerts) > 0
    return {
        "status": "alerta_desmatamento_pos_2020" if detected else "verificado_sem_alerta_terrabrasilis",
        "official_satellite_verified": True,
        "deforestation_detected": detected,
        "source": "inpe_terrabrasilis_wfs",
        "alerts_found": len(post_2020_alerts),
        "alerts": post_2020_alerts[:10],
        "layers_checked": layers_ok,
        "bbox": list(bbox),
    }


def _validate_ring(ring: Any, label: str, errors: list[str]) -> float:
    if not isinstance(ring, list) or len(ring) < 4:
        errors.append(f"{label}: anel precisa ter ao menos 4 posições.")
        return 0.0
    cleaned: list[list[float]] = []
    for idx, pos in enumerate(ring):
        if not isinstance(pos, (list, tuple)) or len(pos) < 2:
            errors.append(f"{label}[{idx}]: coordenada inválida (esperado [lon, lat]).")
            return 0.0
        lon = _parse_finite(pos[0])
        lat = _parse_finite(pos[1])
        if lon is None or lat is None:
            errors.append(f"{label}[{idx}]: coordenada não numérica ou não finita.")
            return 0.0
        if not _is_coord_in_brazil(lon, lat):
            errors.append(f"{label}[{idx}]: coordenada ({lon}, {lat}) fora do bounding box do Brasil.")
        cleaned.append([lon, lat])
    if cleaned[0][0] != cleaned[-1][0] or cleaned[0][1] != cleaned[-1][1]:
        errors.append(f"{label}: anel GeoJSON não está fechado (primeiro ponto != último ponto).")
    return _ring_area_hectares(cleaned)


def validar_conformidade_eudr(
    car_code: str,
    geojson_geometry: dict[str, Any],
    *,
    area_ha_declarada: float | None = None,
    data_producao_iso: str | None = None,
    cultura: str = "soja",
    lote_id: str = "LOTE-EUDR",
    allow_live_satellite: bool = False,
    satellite_fetcher: Callable[[str, float], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Valida formato CAR, geometria GeoJSON (>4 ha), consulta WFS opcional e gera pré-DDS auditável."""
    errors: list[str] = []
    warnings: list[str] = []

    car_norm = normalize_car_code(car_code or "")
    car_valid = bool(CAR_RE.match(car_norm))
    if not car_valid:
        errors.append(
            "Código CAR inválido. Formato esperado: UF-0000000-XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX (32 hex)."
        )

    area_decl_num: float | None = None
    if area_ha_declarada is not None:
        area_decl_num = _parse_finite(area_ha_declarada)
        if area_decl_num is None or area_decl_num < 0:
            errors.append("area_ha_declarada inválida: informe número finito >= 0.")

    geom_type = str((geojson_geometry or {}).get("type", "")).strip()
    coords = (geojson_geometry or {}).get("coordinates")
    area_estimada_ha: float | None = None

    if geom_type == "Point":
        if not isinstance(coords, (list, tuple)) or len(coords) < 2:
            errors.append("Point: coordinates inválido (esperado [lon, lat]).")
        else:
            lon = _parse_finite(coords[0])
            lat = _parse_finite(coords[1])
            if lon is None or lat is None:
                errors.append("Point: coordenada não numérica ou não finita.")
            elif not _is_coord_in_brazil(lon, lat):
                errors.append(f"Point: coordenada ({lon}, {lat}) fora do bounding box do Brasil.")
        if area_decl_num is not None and area_decl_num > 4.0:
            errors.append(
                f"Regra EUDR violada: talhão com {area_decl_num:.2f} ha (> 4 ha) exige Polygon/MultiPolygon, não Point."
            )
        elif area_ha_declarada is None:
            warnings.append("Área declarada ausente; confirme se o talhão é <= 4 ha para aceitar Point na EUDR.")
    elif geom_type == "Polygon":
        if not isinstance(coords, list) or not coords:
            errors.append("Polygon: coordinates vazio ou inválido.")
        else:
            outer_ha = _validate_ring(coords[0], "Polygon.outer", errors)
            holes_ha = sum(_validate_ring(h, f"Polygon.hole{i}", errors) for i, h in enumerate(coords[1:], 1))
            area_estimada_ha = max(0.0, outer_ha - holes_ha)
    elif geom_type == "MultiPolygon":
        if not isinstance(coords, list) or not coords:
            errors.append("MultiPolygon: coordinates vazio ou inválido.")
        else:
            total_ha = 0.0
            for p_idx, poly in enumerate(coords):
                if not isinstance(poly, list) or not poly:
                    errors.append(f"MultiPolygon[{p_idx}]: polígono vazio.")
                    continue
                outer_ha = _validate_ring(poly[0], f"MultiPolygon[{p_idx}].outer", errors)
                holes_ha = sum(
                    _validate_ring(h, f"MultiPolygon[{p_idx}].hole{i}", errors)
                    for i, h in enumerate(poly[1:], 1)
                )
                total_ha += max(0.0, outer_ha - holes_ha)
            area_estimada_ha = total_ha
    else:
        errors.append(f"Tipo de geometria GeoJSON não suportado: '{geom_type}'. Use Point, Polygon ou MultiPolygon.")

    # Verificação de data de corte 2020-12-31
    cutoff_ok = True
    if data_producao_iso:
        try:
            prod_date = date.fromisoformat(data_producao_iso.strip()[:10])
            if prod_date < EUDR_CUTOFF_DATE:
                warnings.append(
                    f"Data de produção ({prod_date.isoformat()}) anterior ao corte EUDR ({EUDR_CUTOFF_DATE.isoformat()}); valide aplicabilidade."
                )
        except ValueError:
            cutoff_ok = False
            errors.append("data_producao_iso inválida (use YYYY-MM-DD).")

    compliant_geometry = len(errors) == 0
    status = "pronto_para_verificacao_satelital" if compliant_geometry else "nao_conforme_dados"
    official_verified = False
    satellite_check: dict[str, Any] | None = None

    if allow_live_satellite and compliant_geometry:
        satellite_check = consultar_terrabrasilis_wfs(
            geojson_geometry,
            allow_live=True,
            fetcher=satellite_fetcher,
        )
        official_verified = bool(satellite_check.get("official_satellite_verified"))
        if satellite_check.get("deforestation_detected") is True:
            status = "alerta_desmatamento_pos_2020"
            errors.append(
                f"INPE TerraBrasilis detectou {satellite_check.get('alerts_found', 1)} alerta(s) pós-2020 no bbox informado."
            )
        elif official_verified:
            status = "verificado_sem_alerta_terrabrasilis"
        else:
            warnings.append(
                f"Consulta satelital INPE indisponível ({satellite_check.get('status')}); validação segue em pré-DDS."
            )

    dds_payload = {
        "lote_id": lote_id,
        "cultura": cultura,
        "car_code": car_norm,
        "geometry_type": geom_type,
        "area_ha_estimada": round(area_estimada_ha, 2) if area_estimada_ha is not None else None,
        "area_ha_declarada": area_ha_declarada,
        "eudr_cutoff_date": EUDR_CUTOFF_DATE.isoformat(),
        "data_producao_iso": data_producao_iso,
        "status": status,
    }
    dds_hash = hashlib.sha256(
        json.dumps(dds_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    result: dict[str, Any] = {
        **dds_payload,
        "car_valid": car_valid,
        "compliant_geometry": compliant_geometry,
        "cutoff_date_valid": cutoff_ok,
        "errors": errors,
        "warnings": warnings,
        "dds_hash_sha256": dds_hash,
        "official_satellite_verified": official_verified,
        "requires_prodes_deter_check": not official_verified,
        "requires_human_review": True,
    }
    if satellite_check is not None:
        result["satellite_check"] = satellite_check
    return result
