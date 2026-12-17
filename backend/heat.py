"""Model-based temperature grid around Hyderabad (Open-Meteo).
This is weather-MODEL output (global models, ~9-25 km), NOT sensor data and NOT urban heat island data."""
import asyncio
import math
import time
from datetime import datetime, timezone

import httpx

from backend.weather import POINTS as LANDMARKS, _freshness, _local_to_utc, _num

API_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_TTL_S = 1800  # at most one request every 30 min
BBOX = {"lon_min": 78.20, "lat_min": 17.20, "lon_max": 78.70, "lat_max": 17.65}
N = 7  # 7x7 cells, ~7-8 km apart, matched to the models' resolution


def _build_cells():
    dlat = (BBOX["lat_max"] - BBOX["lat_min"]) / N
    dlon = (BBOX["lon_max"] - BBOX["lon_min"]) / N
    cells = []
    for i in range(N):
        for j in range(N):
            lat = BBOX["lat_min"] + (i + 0.5) * dlat
            lon = BBOX["lon_min"] + (j + 0.5) * dlon
            cells.append({
                "id": f"r{i}c{j}",
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "bounds": {
                    "west": round(lon - dlon / 2, 5), "south": round(lat - dlat / 2, 5),
                    "east": round(lon + dlon / 2, 5), "north": round(lat + dlat / 2, 5),
                },
            })
    return cells


CELLS = _build_cells()

_cache = {"data": None, "mono": 0.0, "last_success_utc": None, "last_error": None}
_lock = asyncio.Lock()


def _km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _nearest_landmark(lat, lon):
    best = min(LANDMARKS, key=lambda p: _km(lat, lon, p["lat"], p["lon"]))
    return {"name": best["name"], "distance_km": round(_km(lat, lon, best["lat"], best["lon"]), 1)}


def _plausible(t):
    return t if isinstance(t, (int, float)) and -10 <= t <= 55 else None


async def _fetch_raw():
    params = {
        "latitude": ",".join(str(c["lat"]) for c in CELLS),
        "longitude": ",".join(str(c["lon"]) for c in CELLS),
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m",
        "timezone": "Asia/Kolkata",
    }
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(API_URL, params=params)
        r.raise_for_status()
        raw = r.json()
    raw = raw if isinstance(raw, list) else [raw]
    if len(raw) != len(CELLS):
        raise ValueError(f"Expected {len(CELLS)} locations, got {len(raw)}")
    return raw


def _normalise(raw_list):
    out = []
    for cell, raw in zip(CELLS, raw_list):
        cur = raw.get("current") or {}
        offset = int(raw.get("utc_offset_seconds", 19800))
        obs = _local_to_utc(cur["time"], offset) if cur.get("time") else None
        out.append({
            **cell,
            "temperature_c": _plausible(cur.get("temperature_2m")),
            "feels_like_c": _plausible(cur.get("apparent_temperature")),
            "humidity_pct": _num(cur.get("relative_humidity_2m")),
            "observed_at_utc": obs.isoformat() if obs else None,
            "model_grid": {"lat": raw.get("latitude"), "lon": raw.get("longitude"),
                           "elevation_m": raw.get("elevation")},
            "nearest_landmark": _nearest_landmark(cell["lat"], cell["lon"]),
        })
    return out


def _stats(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    return {"min": round(min(vals), 1), "max": round(max(vals), 1),
            "mean": round(sum(vals) / len(vals), 1), "spread": round(max(vals) - min(vals), 1)}


def _payload(status, error):
    now = datetime.now(timezone.utc)
    cells = [dict(c) for c in (_cache["data"] or [])]
    for c in cells:
        if c["observed_at_utc"]:
            age = (now - datetime.fromisoformat(c["observed_at_utc"])).total_seconds() / 60
            c["age_minutes"], c["freshness"] = round(age, 1), _freshness(age)
        else:
            c["age_minutes"], c["freshness"] = None, "unknown"

    distinct = len({(round(c["model_grid"]["lat"] or 0, 3), round(c["model_grid"]["lon"] or 0, 3))
                    for c in cells if c["model_grid"]["lat"] is not None})
    ranked = sorted([c for c in cells if c["feels_like_c"] is not None],
                    key=lambda c: c["feels_like_c"], reverse=True)
    return {
        "status": status,  # ok | delayed | unavailable
        "error": error,
        "source": {
            "name": "Open-Meteo Forecast API (weather-model output)",
            "url": "https://open-meteo.com/",
            "data_type": "weather-model",
            "note": "Model-based estimate from global weather models (~9-25 km), elevation-adjusted. "
                    "NOT sensor measurements and NOT urban-heat-island data. "
                    "Weather data by Open-Meteo.com (CC BY 4.0).",
        },
        "retrieved_at_utc": _cache["last_success_utc"],
        "served_at_utc": now.isoformat(),
        "grid": {"bbox": BBOX, "rows": N, "cols": N, "cells_requested": len(CELLS),
                 "distinct_model_cells": distinct},
        "summary": {
            "feels_like_c": _stats([c["feels_like_c"] for c in cells]),
            "temperature_c": _stats([c["temperature_c"] for c in cells]),
            "hottest_by_feels_like": [
                {"cell_id": c["id"], "feels_like_c": c["feels_like_c"],
                 "temperature_c": c["temperature_c"], "nearest_landmark": c["nearest_landmark"]}
                for c in ranked[:3]
            ],
        },
        "cells": cells,
    }


async def get_heat_grid():
    async with _lock:
        if _cache["data"] and time.monotonic() - _cache["mono"] < CACHE_TTL_S:
            return _payload("ok", None)
        try:
            raw = await _fetch_raw()
            _cache["data"] = _normalise(raw)
            _cache["mono"] = time.monotonic()
            _cache["last_success_utc"] = datetime.now(timezone.utc).isoformat()
            _cache["last_error"] = None
            return _payload("ok", None)
        except Exception as e:
            _cache["last_error"] = f"{type(e).__name__}: {e}"
            return _payload("delayed" if _cache["data"] else "unavailable", _cache["last_error"])
