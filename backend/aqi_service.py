"""Hourly background job: fetch hourly history from OpenAQ, compute CPCB-method AQI."""
import asyncio
import os
from datetime import datetime, timedelta, timezone

import httpx

from backend import openaq_client as oq
from backend.aqi import CATEGORIES, PARAMS, compute_station_aqi

REFRESH_S = 3600
RETRY_S = 300
ACTIVE_MAX_AGE_H = 24

STATE = {
    "status": "starting",  # starting | computing | ok | error | not_configured
    "progress": {"done": 0, "total": 0},
    "computed_at_utc": None,
    "last_error": None,
    "stations": [],
}


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


async def _fetch_sensor_hours(client, key, sensor_id, frm, to):
    for attempt in (1, 2):
        try:
            return await oq._get(
                client, key, f"/sensors/{sensor_id}/hours",
                {"datetime_from": frm, "datetime_to": to, "limit": 100},
            )
        except RuntimeError as e:
            if "429" in str(e) and attempt == 1:
                await asyncio.sleep(60)
                continue
            raise
        except httpx.HTTPStatusError as e:
            if e.response.status_code >= 500 and attempt == 1:
                await asyncio.sleep(5)  # OpenAQ server error: retry once
                continue
            raise

async def refresh_once():
    key = os.getenv("OPENAQ_API_KEY", "").strip()
    if not key or key == "paste_your_key_here":
        STATE.update(status="not_configured", last_error="OPENAQ_API_KEY missing in backend/.env")
        return

    await oq.get_air_stations()  # makes sure the station list is loaded
    active = []
    for loc in oq._state.get("locations") or []:
        age = oq._age_h((loc.get("datetimeLast") or {}).get("utc"))
        if age is not None and age <= ACTIVE_MAX_AGE_H:
            active.append(loc)

    STATE.update(status="computing", progress={"done": 0, "total": len(active)}, last_error=None)
    now = datetime.now(timezone.utc)
    frm, to = _iso(now - timedelta(hours=26)), _iso(now)
    results = []

    async with httpx.AsyncClient(timeout=30) as client:
        for loc in active:
            series, errors = {}, []
            for s in loc.get("sensors") or []:
                p = (s.get("parameter") or {}).get("name")
                if p not in PARAMS or p in series:
                    continue
                try:
                    data = await _fetch_sensor_hours(client, key, s["id"], frm, to)
                except Exception as e:
                    errors.append(f"{p}: {type(e).__name__}: {e}")
                    continue
                unit = (s.get("parameter") or {}).get("units")
                hours = {}
                for r in data.get("results", []):
                    end = oq._parse(((r.get("period") or {}).get("datetimeTo") or {}).get("utc"))
                    if end is None:
                        continue
                    hours[end] = r.get("value")
                    unit = (r.get("parameter") or {}).get("units") or unit
                series[p] = {"unit": unit, "hours": sorted(hours.items())}

            calc = compute_station_aqi(series, datetime.now(timezone.utc))
            if errors:
                calc["partial"] = True
                calc["notes"] = calc["notes"] + [
                    "Some pollutant data could not be fetched: " + m.split("\n")[0][:140]
                    for m in errors
                ]
            coords = loc.get("coordinates") or {}
            results.append({
                **calc,
                "id": loc.get("id"),
                "name": loc.get("name"),
                "lat": coords.get("latitude"),
                "lon": coords.get("longitude"),
                "provider": (loc.get("provider") or {}).get("name"),
                "fetch_errors": errors,
            })
            STATE["stations"] = list(results)
            STATE["progress"]["done"] = len(results)

    if results and all(r["fetch_errors"] for r in results):
        STATE.update(status="error", last_error=results[0]["fetch_errors"][0])
    else:
        STATE.update(status="ok", computed_at_utc=datetime.now(timezone.utc).isoformat())


async def run_forever():
    while True:
        try:
            await refresh_once()
            delay = REFRESH_S
        except Exception as e:
            STATE.update(status="error", last_error=f"{type(e).__name__}: {e}")
            delay = RETRY_S
        await asyncio.sleep(delay)


def snapshot():
    stations = STATE["stations"]
    ok = [s for s in stations if s["status"] == "ok"]
    counts = {name: 0 for _, name, _ in CATEGORIES}
    for s in ok:
        counts[s["category"]] += 1
    summary = {
        "stations_with_aqi": len(ok),
        "stations_checked": len(stations),
        "by_category": counts,
        "highest": max(ok, key=lambda s: s["aqi"], default=None) and
                   {"name": max(ok, key=lambda s: s["aqi"])["name"], "aqi": max(s["aqi"] for s in ok)},
        "lowest": min(ok, key=lambda s: s["aqi"], default=None) and
                  {"name": min(ok, key=lambda s: s["aqi"])["name"], "aqi": min(s["aqi"] for s in ok)},
    }
    return {
        **STATE,
        "served_at_utc": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "method": {
            "name": "Indian National AQI (CPCB method), computed by this app",
            "note": "Computed from hourly data relayed by OpenAQ using the CPCB method "
                    "(24 h averages; 8 h for CO and O3; highest sub-index wins). "
                    "This is NOT the value CPCB publishes and may differ slightly. "
                    "8 h completeness (6 of 8 h) is our own assumption.",
            "not_us_or_european_aqi": True,
        },
        "source": {"name": "OpenAQ API v3 hourly aggregates", "url": "https://docs.openaq.org/"},
    }
