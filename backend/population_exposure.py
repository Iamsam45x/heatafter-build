from __future__ import annotations


def calculate_population_exposure(nodes: list[dict]) -> dict:
    failed = [node for node in nodes if node["status"] == "failed"]
    return {
        "failedNodes": len(failed),
        "affectedPopulation": sum(node["population"] for node in failed),
        "criticalInfrastructure": sum(node["type"] in ("Health", "Power") for node in failed),
    }
