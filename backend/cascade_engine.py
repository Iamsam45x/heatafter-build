from __future__ import annotations

from collections.abc import Callable


def propagate_failures(nodes: list[dict], graph: dict[str, tuple[str, ...]], initial: list[str], temp_delta: int,
                       heat_failure: Callable[[dict, int], bool]) -> tuple[dict[str, dict], list[dict]]:
    by_id = {node["id"]: node for node in nodes}
    state = {node_id: {**node, "status": "operational"} for node_id, node in by_id.items()}
    timeline = []
    for node_id in dict.fromkeys(initial):
        node = by_id[node_id]
        state[node_id]["status"] = "failed"
        timeline.append({"step": len(timeline) + 1, "nodeId": node_id, "name": node["name"], "reason": "Manual scenario trigger"})
    changed = True
    while changed:
        changed = False
        for node in nodes:
            node_id = node["id"]
            current = state[node_id]
            if current["status"] == "failed":
                continue
            dependencies = graph[node_id]
            down = [dependency for dependency in dependencies if state[dependency]["status"] == "failed"]
            failure_reason = None
            if dependencies and len(down) / len(dependencies) >= node["threshold"]:
                failure_reason = f"{len(down)} upstream dependencies unavailable"
            elif heat_failure(node, temp_delta):
                failure_reason = f"Heat load +{temp_delta}°C exceeds illustrative capacity threshold"
            if failure_reason:
                current["status"] = "failed"
                timeline.append({"step": len(timeline) + 1, "nodeId": node_id, "name": node["name"], "reason": failure_reason})
                changed = True
    return state, timeline
