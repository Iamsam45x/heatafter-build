"""OpenAQ v3 ingestion for Hyderabad.
Raw station measurements only. No AQI is computed here, and nothing is invented."""
import asyncio
import os
import time
from datetime import datetime, timezone

import httpx

BASE = "https://api.openaq.org/v3"
# minLon,minLat,maxLon,maxLat: an approximate box around Hyderabad
BBOX = "78.20,17.20,78.70,17.65"

STATIONS_TTL_S = 24 * 3600   # station list rarely changes
LATEST_TTL_S = 15 * 60       # re-fetch a station's latest values at most every 15 min
FETCH_IF_NEWER_THAN_H = 168  # don't spend requests on stations silent for > 7 days
PAUSE_S = 0.4                # pause between requests to respect rate limits
BACKOFF_S = 60               # after any error, wait before trying again

_state = {
    "locations": None,
    "locations_mono": 0.0,
    "latest": {},  # location id -> {"mono": float, "readings": [...]}
    "last_success_utc": None,
    "last_error": None,
    "rate_limit": {},
    "retry_after_mono": 0.0,
}
_lock = asyncio.Lock()


def _parse(iso):
    if not iso:
        return None
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None


def _age_h(iso):
    t = _parse(iso)
    return None if t is None else round((datetime.now(timezone.utc) - t).total_seconds() / 3600, 2)


def _freshness(age):
    # Thresholds are our own choice, not OpenAQ's or CPCB's.
    if age is None:
        return "unknown"
    if age <= 3:
        return "fresh"
    if age <= 24:
        return "delayed"
    return "stale"


_throttle_lock = asyncio.Lock()
_last_call = 0.0
MIN_INTERVAL_S = 1.1  # the API reported a 60 requests/min limit; stay just under it


async def _get(client, key, path, params=None):
    global _last_call
    async with _throttle_lock:
        wait = MIN_INTERVAL_S - (time.monotonic() - _last_call)
        if wait > 0:
            await asyncio.sleep(wait)
        _last_call = time.monotonic()
    r = await client.get(BASE + path, headers={"X-API-Key": key}, params=params)
    rl = {k.lower(): v for k, v in r.headers.items() if k.lower().startswith("x-ratelimit")}
    if rl:
        _state["rate_limit"] = rl
    if r.status_code == 401:
        raise RuntimeError("OpenAQ rejected the API key (HTTP 401)")
    if r.status_code == 429:
        raise RuntimeError("OpenAQ rate limit reached (HTTP 429)")
    r.raise_for_status()
    return r.json()


def _sensor_map(loc):
    out = {}
    for s in loc.get("sensors") or []:
        p = s.get("parameter") or {}
        out[s.get("id")] = {
            "parameter": p.get("name"),
            "display": p.get("displayName"),
            "unit": p.get("units"),
        }
    return out


async def _refresh(key):
    async with httpx.AsyncClient(timeout=20) as client:
        if not _state["locations"] or time.monotonic() - _state["locations_mono"] > STATIONS_TTL_S:
            data = await _get(client, key, "/locations", {"bbox": BBOX, "limit": 1000})
            _state["locations"] = data.get("results", [])
            _state["locations_mono"] = time.monotonic()

        for loc in _state["locations"]:
            last = (loc.get("datetimeLast") or {}).get("utc")
            age = _age_h(last)
            if age is None or age > FETCH_IF_NEWER_THAN_H:
                continue
            cached = _state["latest"].get(loc["id"])
            if cached and time.monotonic() - cached["mono"] < LATEST_TTL_S:
                continue

            await asyncio.sleep(PAUSE_S)
            data = await _get(client, key, f"/locations/{loc['id']}/latest")
            smap = _sensor_map(loc)
            readings = []
            for m in data.get("results", []):
                s = smap.get(m.get("sensorsId"), {})
                when = (m.get("datetime") or {}).get("utc")
                value = m.get("value")
                readings.append({
                    "parameter": s.get("parameter"),
                    "display": s.get("display"),
                    "unit": s.get("unit"),
                    "value": value,
                    "valid": isinstance(value, (int, float)) and value >= 0,
                    "measured_at_utc": when,
                })
            _state["latest"][loc["id"]] = {"mono": time.monotonic(), "readings": readings}


def _payload(status, error):
    stations = []
    for loc in _state["locations"] or []:
        coords = loc.get("coordinates") or {}
        last = (loc.get("datetimeLast") or {}).get("utc")
        age = _age_h(last)
        readings = []
        for rd in (_state["latest"].get(loc["id"]) or {}).get("readings", []):
            ra = _age_h(rd["measured_at_utc"])
            readings.append({**rd, "age_hours": ra, "freshness": _freshness(ra)})
        stations.append({
            "id": loc.get("id"),
            "name": loc.get("name"),
            "lat": coords.get("latitude"),
            "lon": coords.get("longitude"),
            "provider": (loc.get("provider") or {}).get("name"),
            "owner": (loc.get("owner") or {}).get("name"),
            "is_monitor": loc.get("isMonitor"),
            "is_mobile": loc.get("isMobile"),
            "parameters_available": sorted(
                {v["parameter"] for v in _sensor_map(loc).values() if v["parameter"]}
            ),
            "last_data_utc": last,
            "age_hours": age,
            "freshness": _freshness(age),
            "readings": readings,
        })
    stations.sort(key=lambda s: s["name"] or "")

    summary = {"stations_total": len(stations), "fresh": 0, "delayed": 0, "stale": 0, "unknown": 0}
    for s in stations:
        summary[s["freshness"]] += 1

    return {
        "status": status,  # ok | delayed | unavailable | not_configured
        "error": error,
        "source": {
            "name": "OpenAQ API v3",
            "url": "https://docs.openaq.org/",
            "data_type": "station measurements as published by OpenAQ (see each station's provider)",
            "note": "Raw concentrations only. No AQI has been computed. "
                    "Freshness thresholds (fresh <=3 h, delayed <=24 h, stale >24 h) are our own.",
        },
        "retrieved_at_utc": _state["last_success_utc"],
        "served_at_utc": datetime.now(timezone.utc).isoformat(),
        "rate_limit_headers": _state["rate_limit"],
        "summary": summary,
        "stations": stations,
    }


async def get_air_stations():
    key = os.getenv("OPENAQ_API_KEY", "").strip()
    if not key or key == "paste_your_key_here":
        return _payload("not_configured", "OPENAQ_API_KEY is missing in backend/.env")

    async with _lock:
        if time.monotonic() < _state["retry_after_mono"]:
            status = "delayed" if _state["locations"] else "unavailable"
            return _payload(status, _state["last_error"])
        try:
            await _refresh(key)
            _state["last_success_utc"] = datetime.now(timezone.utc).isoformat()
            _state["last_error"] = None
            return _payload("ok", None)
        except Exception as e:
            _state["last_error"] = f"{type(e).__name__}: {e}"
            _state["retry_after_mono"] = time.monotonic() + BACKOFF_S
            status = "delayed" if _state["locations"] else "unavailable"
            return _payload(status, _state["last_error"])
