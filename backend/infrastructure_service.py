from __future__ import annotations


def validate_dataset(nodes: list[dict]) -> None:
    ids = [node["id"] for node in nodes]
    if len(ids) != len(set(ids)):
        raise ValueError("Infrastructure dataset contains duplicate IDs")
    known = set(ids)
    missing = sorted({dependency for node in nodes for dependency in node["dependencies"] if dependency not in known})
    if missing:
        raise ValueError(f"Infrastructure dependencies refer to missing nodes: {', '.join(missing)}")


def list_infrastructure(nodes: list[dict]) -> dict:
    validate_dataset(nodes)
    return {"source": "Illustrative synthetic infrastructure dataset", "count": len(nodes), "nodes": nodes}
