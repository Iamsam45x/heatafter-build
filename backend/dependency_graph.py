from __future__ import annotations


def build_dependency_graph(nodes: list[dict]) -> dict[str, tuple[str, ...]]:
    known = {node["id"] for node in nodes}
    graph = {node["id"]: tuple(node["dependencies"]) for node in nodes}
    missing = sorted({dependency for deps in graph.values() for dependency in deps if dependency not in known})
    if missing:
        raise ValueError(f"Infrastructure dependencies refer to missing nodes: {', '.join(missing)}")
    return graph
