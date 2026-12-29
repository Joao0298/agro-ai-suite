"""Solver CVRPTW determinístico (Nearest Neighbor + 2-opt) sem alucinação matemática."""

from __future__ import annotations

import math
from typing import Any

from .arbitrage import calcular_piso_minimo_antt

_ROAD_FACTOR = 1.28
_SPEED_BY_CLIMA = {
    "bom": 68.0,
    "chuva": 54.0,
    "severo": 40.0,
}


def _haversine_road_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_km = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return r_km * c * _ROAD_FACTOR


def _route_distance_km(depot: dict[str, Any], seq: list[dict[str, Any]]) -> float:
    if not seq:
        return 0.0
    total = _haversine_road_km(depot["lat"], depot["lon"], seq[0]["lat"], seq[0]["lon"])
    for idx in range(len(seq) - 1):
        total += _haversine_road_km(
            seq[idx]["lat"], seq[idx]["lon"], seq[idx + 1]["lat"], seq[idx + 1]["lon"]
        )
    total += _haversine_road_km(seq[-1]["lat"], seq[-1]["lon"], depot["lat"], depot["lon"])
    return total


def _two_opt(depot: dict[str, Any], route: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(route) < 3:
        return list(route)
    best = list(route)
    best_dist = _route_distance_km(depot, best)
    improved = True
    while improved:
        improved = False
        for i in range(len(best) - 1):
            for k in range(i + 1, len(best)):
                candidate = best[:i] + list(reversed(best[i : k + 1])) + best[k + 1 :]
                cand_dist = _route_distance_km(depot, candidate)
                if cand_dist + 1e-6 < best_dist:
                    best = candidate
                    best_dist = cand_dist
                    improved = True
    return best


def _sanitize_point(raw: dict[str, Any], label: str) -> dict[str, Any]:
    try:
        lat = float(raw["lat"])
        lon = float(raw["lon"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{label}: lat/lon numéricos são obrigatórios") from exc
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError(f"{label}: coordenadas inválidas ({lat}, {lon})")
    return {
        "id": str(raw.get("id") or raw.get("order_id") or label),
        "name": str(raw.get("name") or raw.get("address") or raw.get("id") or label),
        "lat": lat,
        "lon": lon,
    }


def _pack_baseline_routes(
    stops: list[dict[str, Any]],
    capacity_ton: float,
) -> list[list[dict[str, Any]]]:
    routes: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    load = 0.0
    for st in stops:
        dem = st["demand_ton"]
        if current and load + dem > capacity_ton + 1e-9:
            routes.append(current)
            current = []
            load = 0.0
        current.append(st)
        load += dem
    if current:
        routes.append(current)
    return routes


def solve_vrp_deterministic(
    depot: dict[str, Any],
    stops: list[dict[str, Any]],
    *,
    vehicle_capacity_ton: float = 37.0,
    clima: str = "bom",
    rain_days: int = 0,
    eixos: int = 9,
    cost_per_km_brl: float = 7.8,
) -> dict[str, Any]:
    """Resolve roteamento capacitado multi-veículo com Nearest Neighbor + melhoria 2-opt."""
    cap = float(vehicle_capacity_ton)
    if not math.isfinite(cap) or cap <= 0:
        raise ValueError("vehicle_capacity_ton must be finite and positive")
    if not stops:
        raise ValueError("stops não pode ser vazio")

    depot_pt = _sanitize_point(depot, "depot")
    parsed_stops: list[dict[str, Any]] = []
    for idx, raw in enumerate(stops, start=1):
        pt = _sanitize_point(raw, f"stop[{idx}]")
        demand = float(raw.get("demand_ton", 0.0))
        if not math.isfinite(demand) or demand <= 0:
            raise ValueError(f"stop[{idx}]: demand_ton deve ser finito e positivo")
        if demand > cap:
            raise ValueError(
                f"stop[{idx}] ({pt['id']}): demanda ({demand}t) excede capacidade do veículo ({cap}t)"
            )
        win_start = float(raw.get("window_start_h", 0.0))
        win_end = float(raw.get("window_end_h", 24.0))
        parsed_stops.append({
            **pt,
            "demand_ton": demand,
            "window_start_h": win_start,
            "window_end_h": win_end,
            "service_h": max(0.0, float(raw.get("service_h", 0.5))),
        })

    clima_key = (clima or "bom").strip().lower()
    speed_kmh = _SPEED_BY_CLIMA.get(clima_key, 65.0)
    rain_delay_days = round(max(0.0, 0.5 * max(0, int(rain_days)) + 0.5), 2) if int(rain_days) > 0 else 0.0

    # Baseline (ordem de chegada empacotada na capacidade)
    baseline_routes = _pack_baseline_routes(parsed_stops, cap)
    baseline_dist_km = round(sum(_route_distance_km(depot_pt, r) for r in baseline_routes), 2)

    # Construção gulosa Nearest Neighbor com penalidade de janela temporal
    remaining = list(parsed_stops)
    raw_routes: list[list[dict[str, Any]]] = []
    while remaining:
        current_route: list[dict[str, Any]] = []
        load = 0.0
        elapsed_h = 0.0
        cur_lat, cur_lon = depot_pt["lat"], depot_pt["lon"]

        while True:
            feasible = [s for s in remaining if load + s["demand_ton"] <= cap + 1e-9]
            if not feasible:
                break

            def _score(
                cand: dict[str, Any],
                _lat: float = cur_lat,
                _lon: float = cur_lon,
                _elapsed: float = elapsed_h,
            ) -> float:
                dist = _haversine_road_km(_lat, _lon, cand["lat"], cand["lon"])
                arr = _elapsed + (dist / speed_kmh)
                late_penalty = max(0.0, arr - cand["window_end_h"]) * 120.0
                early_wait = max(0.0, cand["window_start_h"] - arr) * 10.0
                return dist + late_penalty + early_wait

            chosen = min(feasible, key=_score)
            travel_km = _haversine_road_km(cur_lat, cur_lon, chosen["lat"], chosen["lon"])
            elapsed_h = max(elapsed_h + travel_km / speed_kmh, chosen["window_start_h"]) + chosen["service_h"]
            cur_lat, cur_lon = chosen["lat"], chosen["lon"]
            load += chosen["demand_ton"]
            current_route.append(chosen)
            remaining.remove(chosen)

        raw_routes.append(current_route)

    # Refinamento 2-opt em cada rota
    optimized_routes = [_two_opt(depot_pt, r) for r in raw_routes]

    routes_out: list[dict[str, Any]] = []
    total_dist = 0.0
    total_antt = 0.0
    total_time_h = 0.0

    for v_idx, route in enumerate(optimized_routes, start=1):
        dist = round(_route_distance_km(depot_pt, route), 2)
        load_ton = round(sum(s["demand_ton"] for s in route), 2)
        antt_floor = calcular_piso_minimo_antt(max(1.0, dist), eixos=eixos)["piso_minimo_brl"]

        elapsed_h = 0.0
        cur_lat, cur_lon = depot_pt["lat"], depot_pt["lon"]
        stop_schedule: list[dict[str, Any]] = []
        late_stops = 0
        for seq_num, st in enumerate(route, start=1):
            leg_km = _haversine_road_km(cur_lat, cur_lon, st["lat"], st["lon"])
            arrival_h = elapsed_h + leg_km / speed_kmh
            start_service_h = max(arrival_h, st["window_start_h"])
            depart_h = start_service_h + st["service_h"]
            on_time = arrival_h <= st["window_end_h"] + 1e-6
            if not on_time:
                late_stops += 1
            stop_schedule.append({
                "sequence": seq_num,
                "order_id": st["id"],
                "address": st["name"],
                "demand_ton": st["demand_ton"],
                "leg_km": round(leg_km, 2),
                "arrival_h": round(arrival_h, 2),
                "departure_h": round(depart_h, 2),
                "window": [st["window_start_h"], st["window_end_h"]],
                "on_time": on_time,
            })
            elapsed_h = depart_h
            cur_lat, cur_lon = st["lat"], st["lon"]

        back_km = _haversine_road_km(cur_lat, cur_lon, depot_pt["lat"], depot_pt["lon"])
        route_hours = round(elapsed_h + back_km / speed_kmh, 2)
        total_dist += dist
        total_antt += antt_floor
        total_time_h += route_hours
        routes_out.append({
            "route_id": f"VRP-{v_idx:02d}",
            "vehicle_id": f"VEIC-{v_idx:02d}",
            "load_ton": load_ton,
            "utilization_pct": round((load_ton / cap) * 100.0, 1),
            "distance_km": dist,
            "duration_hours": route_hours,
            "antt_floor_brl": antt_floor,
            "estimated_cost_brl": round(max(dist * cost_per_km_brl, antt_floor), 2),
            "late_stops": late_stops,
            "stops": stop_schedule,
        })

    opt_dist = round(total_dist, 2)
    savings_km = round(max(0.0, baseline_dist_km - opt_dist), 2)
    savings_pct = round((savings_km / baseline_dist_km) * 100.0, 2) if baseline_dist_km > 0 else 0.0
    total_cost = round(sum(r["estimated_cost_brl"] for r in routes_out), 2)
    total_antt_rounded = round(total_antt, 2)

    return {
        "deterministic": True,
        "algorithm": "nearest_neighbor_2opt_cvrptw",
        "depot": depot_pt,
        "clima": clima_key,
        "speed_kmh": speed_kmh,
        "rain_days": max(0, int(rain_days)),
        "rain_delay_days_ols": rain_delay_days,
        "vehicle_capacity_ton": cap,
        "vehicles_used": len(routes_out),
        "baseline_distance_km": baseline_dist_km,
        "optimized_distance_km": opt_dist,
        "savings_km": savings_km,
        "savings_percentage": savings_pct,
        "total_time_hours": round(total_time_h, 2),
        "estimated_cost_brl": total_cost,
        "antt_floor_total_brl": total_antt_rounded,
        "routes": routes_out,
    }
