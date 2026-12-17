"""Indian National AQI (CPCB method) from hourly averages. Pure functions, no network.

Verified (CPCB method): max of pollutant sub-indices; 24 h averages for PM2.5, PM10,
NO2, SO2; 8 h averages for CO and O3; >=16 h of data for a 24 h sub-index; AQI only
if >=3 pollutants including PM2.5 or PM10; PM readings > 1000 ug/m3 excluded.

OUR ASSUMPTIONS (not verified against CPCB):
  - 8 h averages need >= 6 of 8 hourly values.
  - The top band is extrapolated using the previous band's width, capped at 500.
    This never changes the "Severe" category.
"""
from datetime import timedelta

CATEGORIES = [
    (50, "Good", "#00b050"),
    (100, "Satisfactory", "#92d050"),
    (200, "Moderate", "#f2d600"),
    (300, "Poor", "#ff9900"),
    (400, "Very Poor", "#e60000"),
    (500, "Severe", "#7e0023"),
]

# (conc_low, conc_high, index_low, index_high). Units: ug/m3, except CO in mg/m3.
BREAKPOINTS = {
    "pm10": [(0, 50, 0, 50), (50, 100, 51, 100), (100, 250, 101, 200),
             (250, 350, 201, 300), (350, 430, 301, 400), (430, 510, 401, 500)],
    "pm25": [(0, 30, 0, 50), (30, 60, 51, 100), (60, 90, 101, 200),
             (90, 120, 201, 300), (120, 250, 301, 400), (250, 380, 401, 500)],
    "no2": [(0, 40, 0, 50), (40, 80, 51, 100), (80, 180, 101, 200),
            (180, 280, 201, 300), (280, 400, 301, 400), (400, 520, 401, 500)],
    "so2": [(0, 40, 0, 50), (40, 80, 51, 100), (80, 380, 101, 200),
            (380, 800, 201, 300), (800, 1600, 301, 400), (1600, 2400, 401, 500)],
    "o3": [(0, 50, 0, 50), (50, 100, 51, 100), (100, 168, 101, 200),
           (168, 208, 201, 300), (208, 748, 301, 400), (748, 1288, 401, 500)],
    "co": [(0, 1, 0, 50), (1, 2, 51, 100), (2, 10, 101, 200),
           (10, 17, 201, 300), (17, 34, 301, 400), (34, 51, 401, 500)],
}
WINDOW_H = {"pm25": 24, "pm10": 24, "no2": 24, "so2": 24, "o3": 8, "co": 8}
MIN_HOURS = {24: 16, 8: 6}
PARAMS = set(WINDOW_H)
STALE_AFTER_H = 4  # hourly aggregates lag raw readings by ~1 h; our own threshold


def category(aqi):
    for upper, name, color in CATEGORIES:
        if aqi <= upper:
            return name, color
    return CATEGORIES[-1][1], CATEGORIES[-1][2]


def sub_index(param, conc):
    bands = BREAKPOINTS[param]
    for lo, hi, ilo, ihi in bands:
        if conc <= hi:
            return round((ihi - ilo) / (hi - lo) * (conc - lo) + ilo)
    return 500


def _normalise(param, value, unit):
    """Return the value in canonical units (CO in mg/m3, others ug/m3) or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return None
    if param in ("pm25", "pm10") and value > 1000:
        return None
    u = (unit or "").lower().replace("µ", "u").replace("μ", "u").replace("³", "3").replace(" ", "")
    if param == "co":
        if u == "ug/m3":
            return value / 1000.0
        if u == "mg/m3":
            return float(value)
        return None
    return float(value) if u == "ug/m3" else None


def compute_station_aqi(series, now):
    """series: {param: {"unit": str, "hours": [(end_datetime_utc, value), ...]}}"""
    out = {
        "status": "insufficient_data", "reason": None, "aqi": None, "category": None,
        "color": None, "dominant_pollutant": None, "sub_indices": {},
        "reference_time_utc": None, "reference_age_hours": None, "notes": [],
    }
    points = {}
    for p, s in series.items():
        pts = []
        for end, val in s.get("hours", []):
            v = _normalise(p, val, s.get("unit"))
            if v is not None:
                pts.append((end, v))
        if pts:
            points[p] = pts
        elif s.get("hours"):
            out["notes"].append(f"{p}: no usable values (unit '{s.get('unit')}')")
    if not points:
        out["reason"] = "No usable hourly values from the source."
        return out

    ref = max(end for pts in points.values() for end, _ in pts)
    age_h = round((now - ref).total_seconds() / 3600, 2)
    out["reference_time_utc"] = ref.isoformat()
    out["reference_age_hours"] = age_h

    for p, pts in points.items():
        w = WINDOW_H[p]
        need = MIN_HOURS[w]
        win = [v for end, v in pts if ref - timedelta(hours=w) < end <= ref]
        entry = {"window_hours": w, "hours_available": len(win), "hours_required": need,
                 "unit": "mg/m³" if p == "co" else "µg/m³"}
        if len(win) >= need:
            avg = sum(win) / len(win)
            si = sub_index(p, avg)
            entry.update(average=round(avg, 3), sub_index=si, category=category(si)[0])
        else:
            entry.update(sub_index=None, note="not enough hourly data in window")
        out["sub_indices"][p] = entry

    valid = {p: e for p, e in out["sub_indices"].items() if e.get("sub_index") is not None}
    if len(valid) < 3:
        out["reason"] = f"Only {len(valid)} pollutant(s) with enough data; CPCB needs at least 3."
        return out
    if "pm25" not in valid and "pm10" not in valid:
        out["reason"] = "Neither PM2.5 nor PM10 has enough data; CPCB requires one of them."
        return out

    dominant = max(valid, key=lambda p: valid[p]["sub_index"])
    aqi = valid[dominant]["sub_index"]
    name, color = category(aqi)
    out.update(aqi=aqi, category=name, color=color, dominant_pollutant=dominant)
    if age_h > STALE_AFTER_H:
        out["status"] = "stale"
        out["reason"] = f"Latest hourly data is {age_h} h old."
    else:
        out["status"] = "ok"
    return out