from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.infrastructure_service import normalize_live_infrastructure
from main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_health_contract(client: TestClient):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "HeatAfter simulation API",
        "model": "deterministic illustrative dependency model",
    }


def test_infrastructure_and_district_contracts(client: TestClient):
    infrastructure = client.get("/api/infrastructure")
    district = client.get("/api/district")

    assert infrastructure.status_code == 200
    infra_payload = infrastructure.json()
    assert infra_payload["count"] == 30
    assert len(infra_payload["nodes"]) == infra_payload["count"]
    assert {"id", "name", "type", "lat", "lng", "capacity", "threshold", "dependencies", "population", "recoveryHours", "status"} <= infra_payload["nodes"][0].keys()

    assert district.status_code == 200
    district_payload = district.json()
    assert district_payload["center"] == {"lat": 17.3850, "lng": 78.4867}
    assert district_payload["name"] == "Central Hyderabad modeled district"
    assert all(17.34 < node["lat"] < 17.43 and 78.43 < node["lng"] < 78.55 for node in infra_payload["nodes"])
    assert {"name", "source", "assumptions"} <= district_payload.keys()


def test_live_infrastructure_normalizes_nodes_and_way_centers():
    payload = normalize_live_infrastructure({"elements": [
        {"type": "node", "id": 11, "lat": 17.38, "lon": 78.48, "tags": {"amenity": "hospital", "name": "City Hospital"}},
        {"type": "way", "id": 22, "center": {"lat": 17.39, "lon": 78.49}, "tags": {"railway": "station", "name": "Central Station"}},
    ]})

    assert payload["count"] == 2
    assert payload["nodes"][0] == {"id": "osm-node-11", "name": "City Hospital", "type": "Health", "lat": 17.38, "lng": 78.48}
    assert payload["nodes"][1]["type"] == "Transit"
    assert payload["nodes"][1]["lat"] == 17.39


def test_live_infrastructure_uses_overpass_data(client: TestClient):

    live_sites = {
        "source": "OpenStreetMap Overpass API · live mapped features · © OpenStreetMap contributors",
        "count": 1,
        "nodes": [{"id": "osm-node-1", "name": "Osmania General Hospital", "type": "Health", "lat": 17.38, "lng": 78.48}],
    }
    with patch("main.fetch_live_infrastructure", new_callable=AsyncMock, return_value=live_sites):
        response = client.get("/api/infrastructure/live")

    assert response.status_code == 200
    assert response.json() == live_sites


def test_live_infrastructure_reports_provider_outage(client: TestClient):
    with patch("main.fetch_live_infrastructure", new_callable=AsyncMock, side_effect=TimeoutError):
        response = client.get("/api/infrastructure/live")

    assert response.status_code == 503
    assert "OpenStreetMap" in response.json()["detail"]


def test_current_weather_contract(client: TestClient):
    live_weather = {
        "current": {
            "temperature_2m": 31.0,
            "relative_humidity_2m": 55,
            "apparent_temperature": 33.0,
            "wind_speed_10m": 12.5,
            "time": "2026-12-17T12:00",
        }
    }
    with patch("main.fetch_weather", new_callable=AsyncMock, return_value=live_weather):
        response = client.get("/api/weather/current")

    assert response.status_code == 200
    payload = response.json()
    assert {"temperature", "humidity", "apparentTemperature", "windSpeed", "time", "source", "risk"} <= payload.keys()
    assert payload["source"] == "Open-Meteo live"
    assert payload["temperature"] == 31.0
    assert {"apparent", "score", "level"} <= payload["risk"].keys()


def test_current_weather_falls_back_when_provider_unavailable(client: TestClient):
    with patch("main.fetch_weather", new_callable=AsyncMock, side_effect=TimeoutError):
        response = client.get("/api/weather/current")

    assert response.status_code == 200
    assert "Illustrative fallback" in response.json()["source"]
    assert response.json()["risk"]["level"] in {"Low", "Moderate", "High", "Critical"}


def test_forecast_contract(client: TestClient):
    hours = {
        "time": [f"2026-12-17T{hour:02}:00" for hour in range(24)],
        "temperature_2m": [30.0 + hour / 10 for hour in range(24)],
        "relative_humidity_2m": [50] * 24,
        "apparent_temperature": [32.0 + hour / 10 for hour in range(24)],
    }
    with patch("main.fetch_weather", new_callable=AsyncMock, return_value={"hourly": hours}):
        response = client.get("/api/weather/forecast")

    assert response.status_code == 200
    payload = response.json()
    assert payload["source"] == "Open-Meteo live"
    assert len(payload["hours"]) == 8
    assert {"time", "temperature", "apparent", "risk", "level"} <= payload["hours"][0].keys()


def test_forecast_falls_back_when_provider_unavailable(client: TestClient):
    with patch("main.fetch_weather", new_callable=AsyncMock, side_effect=TimeoutError):
        response = client.get("/api/weather/forecast")

    assert response.status_code == 200
    assert response.json()["source"] == "Illustrative fallback"
    assert len(response.json()["hours"]) == 8


def test_rankings_and_comparison_contracts(client: TestClient):
    rankings = client.get("/api/risk/rankings?tempDelta=2&failed=P-01&failed=P-02")
    comparisons = client.get("/api/simulation/results")

    assert rankings.status_code == 200
    assert len(rankings.json()) == 30
    assert {"risk", "priority", "status"} <= rankings.json()[0].keys()
    assert comparisons.status_code == 200
    assert set(comparisons.json()) == {"baseline", "plusTwo", "plusFour", "plusSix"}
    assert {"nodes", "failedNodes", "affectedPopulation", "criticalInfrastructure", "districtRisk", "riskLevel", "rankings", "timeline"} <= comparisons.json()["baseline"].keys()


def test_run_defaults_and_accepts_multiple_failures(client: TestClient):
    default_response = client.post("/api/simulation/run", json={})
    scenario_response = client.post(
        "/api/simulation/run",
        json={"tempDelta": 2, "failed": ["P-01", "P-02"]},
    )

    assert default_response.status_code == 200
    assert default_response.json()["tempDelta"] == 0
    assert default_response.json()["failedNodes"] == 0
    assert scenario_response.status_code == 200
    assert scenario_response.json()["tempDelta"] == 2
    assert scenario_response.json()["failedNodes"] >= 2


def test_simulation_results_are_deterministic(client: TestClient):
    payload = {"tempDelta": 4, "failed": ["P-02"]}

    first = client.post("/api/simulation/run", json=payload)
    second = client.post("/api/simulation/run", json=payload)

    assert first.status_code == second.status_code == 200
    first_result, second_result = first.json(), second.json()
    assert first_result["simulationId"] != second_result["simulationId"]
    assert first_result["calculatedAt"] != second_result["calculatedAt"]
    for result in (first_result, second_result):
        assert result["datasetVersion"] == "hyderabad-synthetic-v1"
        assert result["assumptions"]
        assert [event["step"] for event in result["timeline"]] == list(range(1, len(result["timeline"]) + 1))
    for transient in ("simulationId", "calculatedAt"):
        first_result.pop(transient)
        second_result.pop(transient)
    assert first_result == second_result


def test_simulation_rejects_duplicate_triggers_and_unknown_dataset_versions(client: TestClient):
    duplicate = client.post("/api/simulation/run", json={"tempDelta": 2, "failed": ["P-02", "P-02"]})
    unknown_version = client.post("/api/simulation/run", json={"tempDelta": 2, "failed": [], "datasetVersion": "future-v99"})
    assert duplicate.status_code == 422
    assert unknown_version.status_code == 422


def test_heat_only_scenario_can_surface_capacity_failures(client: TestClient):
    response = client.post("/api/simulation/run", json={"tempDelta": 6, "failed": []})
    assert response.status_code == 200
    assert response.json()["failedNodes"] > 0
    assert all(event["reason"] != "Manual scenario trigger" for event in response.json()["timeline"])


def test_comparison_endpoint_calculates_two_independent_scenarios(client: TestClient):
    response = client.post("/api/simulation/compare", json={
        "scenarioA": {"tempDelta": 0, "failed": []},
        "scenarioB": {"tempDelta": 6, "failed": ["P-02"]},
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["datasetVersion"] == "hyderabad-synthetic-v1"
    assert payload["scenarioA"]["simulationId"] != payload["scenarioB"]["simulationId"]
    assert payload["scenarioA"]["districtRisk"] != payload["scenarioB"]["districtRisk"]
    assert payload["scenarioA"]["timeline"] != payload["scenarioB"]["timeline"]


def test_forecast_risk_responds_to_scenario_uplift(client: TestClient):
    hours = {
        "time": [f"2026-12-17T{hour:02}:00" for hour in range(24)],
        "temperature_2m": [30.0] * 24,
        "relative_humidity_2m": [60] * 24,
        "apparent_temperature": [32.0] * 24,
    }
    with patch("main.fetch_weather", new_callable=AsyncMock, return_value={"hourly": hours}):
        baseline = client.get("/api/weather/forecast?tempDelta=0").json()
        uplift = client.get("/api/weather/forecast?tempDelta=4").json()
    assert uplift["hours"][0]["apparent"] == baseline["hours"][0]["apparent"] + 4
    assert uplift["hours"][0]["risk"] > baseline["hours"][0]["risk"]


def test_openapi_documents_endpoint_response_schemas(client: TestClient):
    document = client.get("/openapi.json").json()
    paths = document["paths"]

    expected_responses = {
        ("/api/health", "get"): "HealthResponse",
        ("/api/infrastructure", "get"): "InfrastructureResponse",
        ("/api/district", "get"): "DistrictResponse",
        ("/api/weather/current", "get"): "CurrentWeatherResponse",
        ("/api/weather/forecast", "get"): "ForecastResponse",
        ("/api/simulation/results", "get"): "ComparisonResponse",
        ("/api/simulation/run", "post"): "SimulationResponse",
        ("/api/simulation/scenario", "post"): "SimulationResponse",
        ("/api/simulation/compare", "post"): "ScenarioComparisonResponse",
    }
    for (path, method), schema_name in expected_responses.items():
        response_content = paths[path][method]["responses"]["200"]["content"]["application/json"]
        assert response_content["schema"]["$ref"] == f"#/components/schemas/{schema_name}"
        assert response_content["examples"]["example"]["value"]

    run_response_example = paths["/api/simulation/run"]["post"]["responses"]["200"]["content"]["application/json"]["examples"]["example"]["value"]
    assert run_response_example["tempDelta"] == 2
    assert run_response_example["failedNodes"] >= 2

    rankings_schema = paths["/api/risk/rankings"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert rankings_schema["items"]["$ref"] == "#/components/schemas/RiskRanking"
    error_content = paths["/api/simulation/scenario"]["post"]["responses"]["400"]["content"]["application/json"]
    assert error_content["schema"]["$ref"] == "#/components/schemas/ErrorResponse"
    assert error_content["examples"]["invalidInput"]["value"] == {"error": "Invalid scenario inputs"}
    schemas = document["components"]["schemas"]
    assert "temperature increase" in schemas["SimulationRunInput"]["properties"]["tempDelta"]["description"]
    assert schemas["SimulationRunInput"]["examples"][0] == {"tempDelta": 2, "failed": ["P-01", "P-02"]}

    scenario_examples = paths["/api/simulation/scenario"]["post"]["requestBody"]["content"]["application/json"]["examples"]
    assert scenario_examples["singleFailure"]["value"] == {"tempDelta": 2, "failed": ["P-02"]}
    ranking_params = {param["name"]: param for param in paths["/api/risk/rankings"]["get"]["parameters"]}
    assert ranking_params["tempDelta"]["examples"]["heatWave"]["value"] == 2
    assert ranking_params["failed"]["examples"]["multipleFailures"]["value"] == ["P-01", "P-02"]


def test_scenario_validation_and_error_contract(client: TestClient):

    valid = client.post("/api/simulation/scenario", json={"tempDelta": 2, "failed": ["P-02"]})
    invalid = client.post("/api/simulation/scenario", json={"tempDelta": 7, "failed": ["P-02"]})
    malformed = client.post(
        "/api/simulation/scenario",
        content=b"{",
        headers={"Content-Type": "application/json"},
    )

    assert valid.status_code == 200
    assert valid.json()["tempDelta"] == 2
    assert "assumptions" in valid.json()
    assert invalid.status_code == 400
    assert invalid.json() == {"error": "Invalid scenario inputs"}
    assert malformed.status_code == 400
    assert malformed.json() == {"error": "Request body must be valid JSON"}
