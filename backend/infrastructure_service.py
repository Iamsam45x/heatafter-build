from __future__ import annotations

import asyncio
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen


TGRAC_MAPSERVER = (
    "https://tgrac.telangana.gov.in/arcgis/rest/services/"
    "TCUR_Folder/TCUR_Telangana_Core_Urban_Region_V2/MapServer"
)
TGRAC_SOURCE = (
    "Government of Telangana · TGRAC TCUR GIS · official mapped facilities "
    "(coverage varies by layer)"
)

# Public point-feature layers in the state geospatial service. Avoid lines and
# polygons here: the dashboard's live overlay intentionally renders point assets.
OFFICIAL_LAYERS = (
    (2, "Health Facilities", "Health"),
    (7, "STP Locations", "Water"),
    (11, "Electric Transmission Towers", "Power"),
    (13, "Electric Sub Stations", "Power"),
    (33, "Water Pumphouses", "Water"),
    (34, "Water Reservoirs", "Water"),
)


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


def _facility_name(attributes: dict, fallback: str) -> str:
    for key, value in attributes.items():
        normalized = key.casefold().replace("_", "")
        if normalized in {"name", "facilityname", "assetname", "infrastructure"} and value:
            return str(value).strip()
    return fallback


def normalize_official_layer(raw: dict, layer_id: int, layer_name: str, category: str) -> list[dict]:
    nodes = []
    for feature in raw.get("features", []):
        geometry = feature.get("geometry") or {}
        attributes = feature.get("attributes") or {}
        latitude, longitude = geometry.get("y"), geometry.get("x")
        if latitude is None or longitude is None:
            continue
        object_id = attributes.get("OBJECTID", attributes.get("objectid", attributes.get("FID")))
        if object_id is None:
            object_id = f"{float(latitude):.6f}-{float(longitude):.6f}"
        nodes.append({
            "id": f"tgrac-{layer_id}-{object_id}",
            "name": _facility_name(attributes, layer_name),
            "type": category,
            "lat": float(latitude),
            "lng": float(longitude),
        })
    return nodes


async def fetch_live_infrastructure(center: dict[str, float]) -> dict:
    latitude, longitude = center["lat"], center["lng"]
    # A roughly 12 km square around the dashboard center, in WGS84.
    lat_delta, lon_delta = 0.055, 0.057
    geometry = {
        "xmin": longitude - lon_delta,
        "ymin": latitude - lat_delta,
        "xmax": longitude + lon_delta,
        "ymax": latitude + lat_delta,
        "spatialReference": {"wkid": 4326},
    }

    def fetch_layer(layer_id: int, layer_name: str, category: str) -> list[dict]:
        params = urlencode({
            "where": "1=1",
            "geometry": json.dumps(geometry, separators=(",", ":")),
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "*",
            "returnGeometry": "true",
            "outSR": 4326,
            "f": "json",
        })
        request = Request(
            f"{TGRAC_MAPSERVER}/{layer_id}/query?{params}",
            headers={"User-Agent": "HeatAfter/1.0 (public resilience demonstration)"},
        )
        with urlopen(request, timeout=12) as response:
            payload = json.loads(response.read())
        if payload.get("error"):
            raise RuntimeError(f"Official GIS layer {layer_id} returned an error")
        return normalize_official_layer(payload, layer_id, layer_name, category)

    batches = await asyncio.gather(*(
        asyncio.to_thread(fetch_layer, layer_id, name, category)
        for layer_id, name, category in OFFICIAL_LAYERS
    ))
    nodes_by_id = {node["id"]: node for batch in batches for node in batch}
    nodes = list(nodes_by_id.values())
    return {"source": TGRAC_SOURCE, "count": len(nodes), "nodes": nodes}
