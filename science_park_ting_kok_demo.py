from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List

from route_planning_prototype import (
    ChargingStationIndex,
    Drone,
    NoFlyZone,
    Node,
    Task,
    build_flight_graph,
    plan_mission,
)


def load_scenario(path: str | Path) -> Dict[str, Any]:
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def load_rfz_zones(path: str | Path) -> List[NoFlyZone]:
    with Path(path).open(encoding="utf-8") as handle:
        data = json.load(handle)

    zones: List[NoFlyZone] = []
    for feature_index, feature in enumerate(data.get("features", [])):
        geometry = feature.get("geometry", {})
        if geometry.get("type") != "Polygon":
            continue

        rings = geometry.get("coordinates", [])
        if not rings:
            continue

        properties = feature.get("properties", {})
        zone_id = str(properties.get("index", feature_index))
        name = properties.get("name")
        if name:
            zone_id = f"{zone_id}:{name}"

        polygon = [(float(point[0]), float(point[1])) for point in rings[0]]
        zones.append(NoFlyZone(zone_id=zone_id, polygon=polygon))

    return zones


def run_scenario(
    scenario_path: str | Path = "data/scenarios/science_park_ting_kok_scenario.json",
    rfz_path: str | Path = "data/geospatial/rfz.geojson",
) -> Dict[str, Any]:
    scenario = load_scenario(scenario_path)
    zones = load_rfz_zones(rfz_path)
    planning_zones = filter_authorized_rfz_zones(
        zones,
        scenario["graph"].get("authorized_rfz_name_keywords", []),
    )
    nodes = [_scenario_node_to_node(node) for node in scenario["nodes"]]
    node_lookup = {node.node_id: node for node in nodes}

    graph = build_flight_graph(
        nodes,
        planning_zones,
        max_edge_distance=float(scenario["graph"]["max_edge_distance_degrees"]),
    )
    task_data = scenario["task"]
    drone_data = scenario["drone"]
    task = Task(
        task_id=task_data["task_id"],
        start=task_data["start"],
        destination=task_data["destination"],
        urgency_level=int(task_data["urgency_level"]),
        payload_weight_kg=float(task_data["payload_weight_kg"]),
    )
    drone = Drone(
        drone_id=drone_data["drone_id"],
        current_node=drone_data["current_node"],
        battery_percent=float(drone_data["battery_percent"]),
        energy_capacity=float(drone_data["energy_capacity"]),
    )

    plan = plan_mission(graph, task, drone, ChargingStationIndex(nodes))
    path = [_path_node_record(node_lookup[node_id], scenario) for node_id in plan.path]
    distance_km = path_distance_km(path)
    metrics = dict(plan.metrics)
    metrics["distance_km_estimate"] = distance_km

    return {
        "scenario_id": scenario["scenario_id"],
        "name": scenario["name"],
        "status": plan.status,
        "service_windows": scenario["service_windows"],
        "path": path,
        "metrics": metrics,
        "charging_station": plan.charging_station,
        "rfz_summary": {
            "source": str(rfz_path),
            "loaded_zone_count": len(zones),
            "planning_zone_count": len(planning_zones),
            "authorized_zone_count": len(zones) - len(planning_zones),
            "authorized_keywords": scenario["graph"].get("authorized_rfz_name_keywords", []),
        },
        "data_limitations": scenario["data_limitations"],
    }


def filter_authorized_rfz_zones(
    zones: List[NoFlyZone],
    authorized_keywords: List[str],
) -> List[NoFlyZone]:
    if not authorized_keywords:
        return zones
    return [
        zone
        for zone in zones
        if not any(keyword in zone.zone_id for keyword in authorized_keywords)
    ]


def _scenario_node_to_node(node: Dict[str, Any]) -> Node:
    return Node(
        node_id=node["node_id"],
        lon=float(node["lon"]),
        lat=float(node["lat"]),
        kind=node["kind"],
    )


def _path_node_record(node: Node, scenario: Dict[str, Any]) -> Dict[str, Any]:
    source_node = next(item for item in scenario["nodes"] if item["node_id"] == node.node_id)
    return {
        "node_id": node.node_id,
        "name": source_node["name"],
        "lon": node.lon,
        "lat": node.lat,
        "kind": node.kind,
        "source": source_node["source"],
    }


def path_distance_km(path: List[Dict[str, Any]]) -> float:
    total = 0.0
    for index in range(len(path) - 1):
        total += haversine_km(
            path[index]["lon"],
            path[index]["lat"],
            path[index + 1]["lon"],
            path[index + 1]["lat"],
        )
    return total


def haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    return radius_km * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def write_outputs(result: Dict[str, Any], output_dir: str | Path = "outputs") -> Dict[str, str]:
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)

    json_path = directory / "science_park_ting_kok_route_result.json"
    geojson_path = directory / "science_park_ting_kok_route_result.geojson"

    json_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    geojson_path.write_text(
        json.dumps(result_to_geojson(result), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return {"json": str(json_path), "geojson": str(geojson_path)}


def result_to_geojson(result: Dict[str, Any]) -> Dict[str, Any]:
    path = result["path"]
    features: List[Dict[str, Any]] = [
        {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[node["lon"], node["lat"]] for node in path],
            },
            "properties": {
                "feature_type": "planned_route",
                "scenario_id": result["scenario_id"],
                "status": result["status"],
                "distance_km_estimate": result["metrics"]["distance_km_estimate"],
                "charging_station": result["charging_station"],
            },
        }
    ]

    for order, node in enumerate(path):
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [node["lon"], node["lat"]],
                },
                "properties": {
                    "feature_type": "route_node",
                    "order": order,
                    "node_id": node["node_id"],
                    "name": node["name"],
                    "kind": node["kind"],
                    "source": node["source"],
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "features": features,
        "properties": {
            "scenario_id": result["scenario_id"],
            "name": result["name"],
            "rfz_summary": result["rfz_summary"],
            "data_limitations": result["data_limitations"],
        },
    }


def main() -> None:
    result = run_scenario()
    output_paths = write_outputs(result)
    public_paths = write_outputs(result, "public/assets/routes")
    endpoint_path = " -> ".join(node["node_id"] for node in result["path"])

    print(f"status: {result['status']}")
    print(f"path: {endpoint_path}")
    print(f"distance_km_estimate: {result['metrics']['distance_km_estimate']:.2f}")
    print(f"json: {output_paths['json']}")
    print(f"geojson: {output_paths['geojson']}")
    print(f"public_json: {public_paths['json']}")
    print(f"public_geojson: {public_paths['geojson']}")


if __name__ == "__main__":
    main()
