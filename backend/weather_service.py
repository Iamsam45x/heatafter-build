from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
from typing import Any


def normalize_current(raw: dict[str, Any], heat_risk) -> dict[str, Any]:
    current = raw["current"]
    temperature = float(current["temperature_2m"])
    humidity = float(current["relative_humidity_2m"])
    apparent = float(current.get("apparent_temperature", temperature))
    return {
        "temperature": temperature,
        "humidity": humidity,
        "apparentTemperature": apparent,
        "windSpeed": float(current["wind_speed_10m"]),
        "time": str(current["time"]),
        "source": "Open-Meteo live",
        "risk": heat_risk(apparent, humidity),
    }


def normalize_forecast(raw: dict[str, Any], heat_risk, temp_delta: int = 0) -> dict[str, Any]:
    hourly = raw["hourly"]
    times = hourly["time"]
    required = ("temperature_2m", "relative_humidity_2m", "apparent_temperature")
    if any(len(hourly[key]) != len(times) for key in required):
        raise ValueError("Weather provider returned incomplete hourly arrays")
    hours = []
    for index in range(0, len(times), 3):
        if len(hours) == 8:
            break
        temperature = float(hourly["temperature_2m"][index])
        humidity = float(hourly["relative_humidity_2m"][index])
        apparent = float(hourly["apparent_temperature"][index]) + temp_delta
        risk = heat_risk(apparent, humidity)
        hours.append({"time": str(times[index]), "temperature": temperature,
                      "apparent": apparent, "risk": risk["score"], "level": risk["level"]})
    if not hours:
        raise ValueError("Weather provider returned no forecast points")
    return {"source": "Open-Meteo live", "hours": hours}


def forecast_fallback(temp_delta: int, heat_risk) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    hours = []
    for index in range(8):
        base_apparent = 34 + math.sin(index / 7 * math.pi) * 5
        apparent = base_apparent + temp_delta
        risk = heat_risk(apparent, 58)
        hours.append({"time": (now + timedelta(hours=index * 3)).isoformat(),
                      "temperature": 31 + math.sin(index / 7 * math.pi) * 5,
                      "apparent": apparent, "risk": risk["score"], "level": risk["level"]})
    return {"source": "Illustrative fallback", "hours": hours}
