from __future__ import annotations

import asyncio
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen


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


def normalize_live_infrastructure(raw: dict) -> dict:
    kinds = (
        ("Power", "power", {"substation", "plant", "transformer", "generator"}),
        ("Health", "amenity", {"hospital", "clinic"}),
        ("Water", "man_made", {"water_works", "pumping_station", "reservoir"}),
        ("Transit", "railway", {"station", "halt"}),
    )
    nodes = []
    for element in raw.get("elements", []):
        tags = element.get("tags") or {}
        category = next((kind for kind, key, values in kinds if tags.get(key) in values), None)
        if category is None and tags.get("public_transport") == "station":
            category = "Transit"
        if category is None:
            continue
        point = element if "lat" in element and "lon" in element else element.get("center", {})
        if "lat" not in point or "lon" not in point:
            continue
        element_type = element.get("type", "node")
        element_id = element.get("id")
        nodes.append({
            "id": f"osm-{element_type}-{element_id}",
            "name": tags.get("name") or tags.get("name:en") or f"Unnamed {category.lower()} facility",
            "type": category,
            "lat": float(point["lat"]),
            "lng": float(point["lon"]),
        })
    unique_nodes = list({node["id"]: node for node in nodes}.values())
    return {
        "source": "OpenStreetMap Overpass API · live mapped features · © OpenStreetMap contributors",
        "count": len(unique_nodes),
        "nodes": unique_nodes,
    }


async def fetch_live_infrastructure(center: dict[str, float]) -> dict:
    latitude, longitude = center["lat"], center["lng"]
    query = f"""[out:json][timeout:20];
(
  nwr(around:6500,{latitude},{longitude})[power~\"^(substation|plant|transformer|generator)$\"];
  nwr(around:6500,{latitude},{longitude})[amenity~\"^(hospital|clinic)$\"];
  nwr(around:6500,{latitude},{longitude})[man_made~\"^(water_works|pumping_station|reservoir)$\"];
  nwr(around:6500,{latitude},{longitude})[railway~\"^(station|halt)$\"];
  nwr(around:6500,{latitude},{longitude})[public_transport=station];
);
out center tags;"""

    def request_data() -> dict:
        request = Request(
            "https://overpass.kumi.systems/api/interpreter",
            data=urlencode({"data": query}).encode(),
            headers={"User-Agent": "HeatAfter/1.0 (public resilience demonstration)"},
        )
        with urlopen(request, timeout=25) as response:
            return json.loads(response.read())

    return normalize_live_infrastructure(await asyncio.to_thread(request_data))
