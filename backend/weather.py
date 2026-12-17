"""Open-Meteo weather ingestion. Weather-MODEL data, not local sensor readings."""
import asyncio
import time
from datetime import datetime, timedelta, timezone

import httpx

API_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_TTL_S = 900  # re-request at most every 15 min

# Real coordinates of well-known places (same as the map's fly-to buttons)
POINTS = [
    {"id": "charminar", "name": "Charminar", "lat": 17.3616, "lon": 78.4747},
    {"id": "secunderabad", "name": "Secunderabad", "lat": 17.4399, "lon": 78.5016},
    {"id": "hitec_city", "name": "HITEC City", "lat": 17.4435, "lon": 78.3772},
    {"id": "financial_district", "name": "Financial District", "lat": 17.4133, "lon": 78.3427},
    {"id": "golconda", "name": "Golconda Fort", "lat": 17.3833, "lon": 78.4011},
]

CURRENT_VARS = [
    "temperature_2m", "apparent_temperature", "relative_humidity_2m",
    "precipitation", "rain", "cloud_cover", "weather_code",
    "wind_speed_10m", "wind_direction_10m",
]
DAILY_VARS = [
    "weather_code", "temperature_2m_max", "temperature_2m_min",
    "apparent_temperature_max", "precipitation_sum", "precipitation_probability_max",
]

WMO = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Rime fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
    56: "Freezing drizzle", 57: "Dense freezing drizzle",
    61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    66: "Freezing rain", 67: "Heavy freezing rain",
    71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Slight rain showers", 81: "Moderate rain showers", 82: "Violent rain showers",
    85: "Slight snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with slight hail", 99: "Thunderstorm with heavy hail",
}

_cache = {"data": None, "mono": 0.0, "last_success_utc": None, "last_error": None}
_lock = asyncio.Lock()


def _local_to_utc(local_str: str, offset_s: int) -> datetime:
    t = datetime.strptime(local_str, "%Y-%m-%dT%H:%M")
    return (t - timedelta(seconds=offset_s)).replace(tzinfo=timezone.utc)


def _freshness(age_min: float) -> str:
    # Thresholds are our own choice, not Open-Meteo's.
    if age_min <= 45:
        return "fresh"
    if age_min <= 180:
        return "delayed"
    return "stale"


def _num(v):
    return v if isinstance(v, (int, float)) else None


async def _fetch_raw():
    params = {
        "latitude": ",".join(str(p["lat"]) for p in POINTS),
        "longitude": ",".join(str(p["lon"]) for p in POINTS),
        "current": ",".join(CURRENT_VARS),
        "daily": ",".join(DAILY_VARS),
        "timezone": "Asia/Kolkata",
        "forecast_days": 3,
    }
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(API_URL, params=params)
        r.raise_for_status()
        raw = r.json()
    return raw if isinstance(raw, list) else [raw]


def _normalise(raw_list):
    locations = []
    for point, raw in zip(POINTS, raw_list):
        cur = raw.get("current") or {}
        offset = int(raw.get("utc_offset_seconds", 19800))
        obs_utc = _local_to_utc(cur["time"], offset) if cur.get("time") else None
        daily = raw.get("daily") or {}
        forecast = []
        for i, day in enumerate(daily.get("time", [])):
            code = (daily.get("weather_code") or [None] * 9)[i]
            forecast.append({
                "date": day,
                "condition": WMO.get(code, "Unknown") if code is not None else None,
                "temp_max_c": _num(daily["temperature_2m_max"][i]),
                "temp_min_c": _num(daily["temperature_2m_min"][i]),
                "feels_max_c": _num(daily["apparent_temperature_max"][i]),
                "precip_sum_mm": _num(daily["precipitation_sum"][i]),
                "precip_prob_max_pct": _num(daily["precipitation_probability_max"][i]),
            })
        code = cur.get("weather_code")
        locations.append({
            **point,
            "model_grid": {"lat": raw.get("latitude"), "lon": raw.get("longitude"),
                           "elevation_m": raw.get("elevation")},
            "observed_at_utc": obs_utc.isoformat() if obs_utc else None,
            "current": {
                "temperature_c": _num(cur.get("temperature_2m")),
                "feels_like_c": _num(cur.get("apparent_temperature")),
                "humidity_pct": _num(cur.get("relative_humidity_2m")),
                "precipitation_mm": _num(cur.get("precipitation")),
                "rain_mm": _num(cur.get("rain")),
                "cloud_cover_pct": _num(cur.get("cloud_cover")),
                "wind_speed_kmh": _num(cur.get("wind_speed_10m")),
                "wind_direction_deg": _num(cur.get("wind_direction_10m")),
                "condition": WMO.get(code, "Unknown") if code is not None else None,
            },
            "forecast_daily": forecast,
        })
    return locations


def _build_payload(status: str, error: str | None):
    now = datetime.now(timezone.utc)
    locations = [dict(l) for l in (_cache["data"] or [])]
    for l in locations:
        if l["observed_at_utc"]:
            age = (now - datetime.fromisoformat(l["observed_at_utc"])).total_seconds() / 60
            l["age_minutes"] = round(age, 1)
            l["freshness"] = _freshness(age)
        else:
            l["age_minutes"], l["freshness"] = None, "unknown"
    return {
        "status": status,  # ok | delayed (serving cache after a failure) | unavailable
        "error": error,
        "source": {
            "name": "Open-Meteo Forecast API",
            "url": "https://open-meteo.com/en/docs",
            "data_type": "weather-model",
            "note": "Model-based current conditions, NOT direct local sensor observations. "
                    "Attribution required; check open-meteo.com/en/license for terms.",
        },
        "retrieved_at_utc": _cache["last_success_utc"],
        "served_at_utc": now.isoformat(),
        "locations": locations,
    }


async def get_weather():
    async with _lock:
        fresh_cache = _cache["data"] and (time.monotonic() - _cache["mono"] < CACHE_TTL_S)
        if fresh_cache:
            return _build_payload("ok", None)
        try:
            raw = await _fetch_raw()
            _cache["data"] = _normalise(raw)
            _cache["mono"] = time.monotonic()
            _cache["last_success_utc"] = datetime.now(timezone.utc).isoformat()
            _cache["last_error"] = None
            return _build_payload("ok", None)
        except Exception as e:  # network, HTTP error, bad JSON
            _cache["last_error"] = f"{type(e).__name__}: {e}"
            if _cache["data"]:
                return _build_payload("delayed", _cache["last_error"])
            return _build_payload("unavailable", _cache["last_error"])