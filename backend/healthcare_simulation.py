from .heat_risk_engine import heat_stress


def fails_under_heat(node: dict, temp_delta: int, baseline_temperature: float = 34, humidity: float = 58) -> bool:
    return node["capacity"] / 100 - heat_stress(node, temp_delta, baseline_temperature, humidity) * 1.08 <= .35
