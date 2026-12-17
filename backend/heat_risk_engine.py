from __future__ import annotations


def calculate_heat_risk(temperature: float, humidity: float) -> dict:
    apparent = temperature + max(0, (humidity - 40) * .08) + max(0, temperature - 27) * .12
    score = max(0, min(100, round((apparent - 22) * 5 + humidity * .12)))
    level = "Critical" if score >= 75 else "High" if score >= 55 else "Moderate" if score >= 32 else "Low"
    return {"apparent": round(apparent, 1), "score": score, "level": level}


def heat_stress(node: dict, temp_delta: int, baseline_temperature: float = 34, humidity: float = 58) -> float:
    baseline_score = calculate_heat_risk(baseline_temperature, humidity)["score"]
    scenario_score = calculate_heat_risk(baseline_temperature + temp_delta, humidity)["score"]
    return max(0, scenario_score - baseline_score) / 100 * 1.4
