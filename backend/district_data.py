from __future__ import annotations

import math

from . import DATASET_VERSION
from .infrastructure_service import validate_dataset

DISTRICT_CENTER = {"lat": 17.3850, "lng": 78.4867}

# Synthetic planning inputs for a Hyderabad-centered demo; not verified municipal assets.
_SEEDS = [
    ("North Grid Substation", "Power", 41.916, -87.676, 86, .35, []),
    ("West Loop Substation", "Power", 41.883, -87.653, 92, .30, []),
    ("Lakefront Switching Station", "Power", 41.902, -87.626, 78, .40, []),
    ("South Grid Substation", "Power", 41.858, -87.637, 81, .35, []),
    ("River North Feeder", "Power", 41.895, -87.644, 72, .40, ["P-02"]),
    ("Lincoln Park Feeder", "Power", 41.922, -87.652, 68, .40, ["P-01"]),
    ("Mercy General Hospital", "Health", 41.889, -87.635, 91, .30, ["P-02", "W-01"]),
    ("Northside Medical Center", "Health", 41.914, -87.665, 83, .35, ["P-01", "W-02"]),
    ("South Shore Clinic", "Health", 41.866, -87.625, 67, .40, ["P-04", "W-01"]),
    ("Central Cooling Shelter", "Health", 41.900, -87.661, 75, .35, ["P-05"]),
    ("Children's Emergency Campus", "Health", 41.908, -87.640, 88, .30, ["P-03", "W-01"]),
    ("North Water Treatment", "Water", 41.930, -87.690, 90, .30, ["P-01"]),
    ("Central Pump Station", "Water", 41.895, -87.674, 77, .35, ["P-02"]),
    ("Lakefront Intake", "Water", 41.910, -87.615, 94, .25, ["P-03"]),
    ("South Reservoir", "Water", 41.855, -87.660, 82, .35, ["P-04"]),
    ("West Distribution Hub", "Water", 41.878, -87.690, 70, .40, ["W-02"]),
    ("North Pressure Zone", "Water", 41.924, -87.638, 73, .40, ["W-03", "P-06"]),
    ("Union Transit Hub", "Transit", 41.878, -87.640, 89, .35, ["P-02"]),
    ("North Avenue Interchange", "Transit", 41.910, -87.670, 79, .40, ["P-01"]),
    ("Lake Street Station", "Transit", 41.885, -87.630, 84, .35, ["P-03"]),
    ("South Loop Junction", "Transit", 41.869, -87.642, 71, .40, ["P-04"]),
    ("West Market Road", "Transit", 41.890, -87.685, 66, .45, []),
    ("Lakefront Corridor", "Transit", 41.916, -87.621, 76, .40, []),
    ("Civic Center Exchange", "Transit", 41.883, -87.672, 81, .35, ["P-05"]),
    ("Harbor Link", "Transit", 41.860, -87.615, 64, .45, ["P-04"]),
    ("Old Town Junction", "Transit", 41.902, -87.656, 74, .40, ["P-06"]),
    ("Westside Relief Road", "Transit", 41.867, -87.690, 59, .45, []),
    ("Grand Avenue Transfer", "Transit", 41.895, -87.620, 78, .35, ["P-03"]),
    ("Midtown Emergency Route", "Transit", 41.908, -87.684, 63, .40, ["P-01"]),
    ("Canal Street Bridge", "Transit", 41.872, -87.660, 69, .40, ["P-02"]),
]

_PREFIX = {"Power": "P", "Health": "H", "Water": "W", "Transit": "T"}
_COUNTS = {kind: 0 for kind in _PREFIX}
_POPULATION_FACTOR = {"Health": 190, "Water": 680, "Transit": 340, "Power": 110}
_RECOVERY_HOURS = {"Power": 8, "Health": 12, "Water": 18, "Transit": 5}
INFRASTRUCTURE = []
for name, kind, lat, lng, capacity, threshold, dependencies in _SEEDS:
    lat = DISTRICT_CENTER["lat"] + (lat - 41.892) * 0.75
    lng = DISTRICT_CENTER["lng"] + (lng + 87.655) * math.cos(math.radians(41.892)) / math.cos(math.radians(DISTRICT_CENTER["lat"]))
    _COUNTS[kind] += 1
    INFRASTRUCTURE.append({
        "id": f"{_PREFIX[kind]}-{_COUNTS[kind]:02d}", "name": name, "type": kind,
        "lat": lat, "lng": lng, "capacity": capacity, "threshold": threshold,
        "dependencies": dependencies, "population": round(capacity * _POPULATION_FACTOR[kind]),
        "recoveryHours": _RECOVERY_HOURS[kind], "status": "operational",
    })
validate_dataset(INFRASTRUCTURE)
KNOWN_IDS = {node["id"] for node in INFRASTRUCTURE}
DISTRICT_ASSUMPTIONS = (
    f"The OpenStreetMap basemap and Open-Meteo weather/forecast are live public API data. "
    f"All infrastructure status, capacity, population served, dependencies and recovery estimates "
    f"are synthetic scenario inputs ({DATASET_VERSION}); population served values can overlap and "
    "must not be interpreted as a deduplicated resident count."
)
