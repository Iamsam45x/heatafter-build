from __future__ import annotations

from . import DATASET_VERSION
from .simulation import calculated_result


def compare_scenarios(nodes: list[dict], scenario_a: dict, scenario_b: dict) -> dict:
    version_a = scenario_a.get("datasetVersion", DATASET_VERSION)
    version_b = scenario_b.get("datasetVersion", DATASET_VERSION)
    if version_a != version_b:
        raise ValueError("Both scenarios must use the same dataset version")
    return {
        "datasetVersion": version_a,
        "scenarioA": calculated_result(nodes, scenario_a["tempDelta"], scenario_a["failed"], version_a),
        "scenarioB": calculated_result(nodes, scenario_b["tempDelta"], scenario_b["failed"], version_b),
    }
