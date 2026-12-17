from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from . import ASSUMPTIONS, DATASET_VERSION
from .cascade_engine import propagate_failures
from .dependency_graph import build_dependency_graph
from .heat_risk_engine import calculate_heat_risk, heat_stress
from .healthcare_simulation import fails_under_heat as healthcare_fails
from .population_exposure import calculate_population_exposure
from .power_simulation import fails_under_heat as power_fails
from .transport_simulation import fails_under_heat as transport_fails
from .vulnerability_ranking import rank_vulnerability
from .water_simulation import fails_under_heat as water_fails

ENGINE_BY_TYPE = {"Power": power_fails, "Water": water_fails, "Transit": transport_fails, "Health": healthcare_fails}


def run_simulation(nodes: list[dict], temp_delta: int, failed: list[str], dataset_version: str = DATASET_VERSION,
                   baseline_temperature: float = 34, humidity: float = 58) -> dict:
    if dataset_version != DATASET_VERSION:
        raise ValueError(f"Unsupported dataset version: {dataset_version}")
    if not 0 <= temp_delta <= 6:
        raise ValueError("Temperature delta must be between 0 and 6")
    if not -40 <= baseline_temperature <= 60 or not 0 <= humidity <= 100:
        raise ValueError("Weather inputs are outside supported temperature or humidity ranges")
    known_ids = {node["id"] for node in nodes}
    if len(failed) != len(set(failed)) or any(node_id not in known_ids for node_id in failed):
        raise ValueError("Failure triggers must be unique known infrastructure IDs")
    graph = build_dependency_graph(nodes)
    def heat_failure(node: dict, delta: int) -> bool:
        return ENGINE_BY_TYPE[node["type"]](node, delta, baseline_temperature, humidity)
    state, timeline = propagate_failures(nodes, graph, failed, temp_delta, heat_failure)
    result_nodes = list(state.values())
    exposure = calculate_population_exposure(result_nodes)
    failed_ratio = exposure["failedNodes"] / max(1, len(nodes))
    district_risk = min(100, round(failed_ratio * 58 + min(30, exposure["affectedPopulation"] / 5000)
                                    + temp_delta * 2.2 + sum(heat_stress(node, temp_delta, baseline_temperature, humidity) for node in nodes) / max(1, len(nodes)) * 14))
    risk_level = "Critical" if district_risk >= 70 else "High" if district_risk >= 48 else "Moderate" if district_risk >= 25 else "Low"
    calculated_heat_risk = calculate_heat_risk(baseline_temperature + temp_delta, humidity)
    return {
        **exposure,
        "nodes": result_nodes,
        "districtRisk": district_risk,
        "riskLevel": risk_level,
        "rankings": rank_vulnerability(result_nodes, temp_delta, baseline_temperature, humidity),
        "timeline": timeline,
        "heatRisk": calculated_heat_risk,
        "tempDelta": temp_delta,
        "failed": list(failed),
        "baselineTemperature": baseline_temperature,
        "humidity": humidity,
        "datasetVersion": dataset_version,
        "simulationId": str(uuid4()),
        "calculatedAt": datetime.now(timezone.utc).isoformat(),
        "assumptions": ASSUMPTIONS,
    }


def calculated_result(nodes: list[dict], temp_delta: int, failed: list[str], dataset_version: str = DATASET_VERSION,
                      baseline_temperature: float = 34, humidity: float = 58) -> dict:
    result = run_simulation(nodes, temp_delta, failed, dataset_version, baseline_temperature, humidity)
    return {key: result[key] for key in ("nodes", "failedNodes", "affectedPopulation", "criticalInfrastructure",
                                         "districtRisk", "riskLevel", "rankings", "timeline", "simulationId",
                                         "calculatedAt", "datasetVersion", "assumptions", "heatRisk", "tempDelta", "failed",
                                         "baselineTemperature", "humidity")}
