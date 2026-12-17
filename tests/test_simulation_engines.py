import pytest

from backend import DATASET_VERSION
from backend.cascade_engine import propagate_failures
from backend.dependency_graph import build_dependency_graph
from backend.district_data import DISTRICT_CENTER, INFRASTRUCTURE
from backend.district_service import get_district
from backend.heat_risk_engine import calculate_heat_risk
from backend.healthcare_simulation import fails_under_heat as healthcare_heat_failure
from backend.infrastructure_service import list_infrastructure, validate_dataset
from backend.population_exposure import calculate_population_exposure
from backend.power_simulation import fails_under_heat as power_heat_failure
from backend.scenario_comparison import compare_scenarios
from backend.simulation import run_simulation
from backend.transport_simulation import fails_under_heat as transport_heat_failure
from backend.vulnerability_ranking import rank_vulnerability
from backend.water_simulation import fails_under_heat as water_heat_failure
from backend.weather_service import normalize_current, normalize_forecast


def test_district_and_infrastructure_services_share_versioned_synthetic_data():
    district = get_district()
    infrastructure = list_infrastructure(INFRASTRUCTURE)
    assert district["center"] == DISTRICT_CENTER
    assert district["datasetVersion"] == DATASET_VERSION
    assert infrastructure["count"] == len(INFRASTRUCTURE) == 30
    assert len({node["id"] for node in infrastructure["nodes"]}) == 30


def test_infrastructure_service_rejects_missing_dependency_ids():
    with pytest.raises(ValueError, match="missing nodes"):
        validate_dataset([{"id": "P-01", "dependencies": ["MISSING"]}])


def test_heat_risk_engine_is_bounded_and_monotonic_for_temperature():
    mild = calculate_heat_risk(25, 50)
    hot = calculate_heat_risk(35, 50)
    assert 0 <= mild["score"] <= 100
    assert hot["score"] > mild["score"]
    assert hot["apparent"] > mild["apparent"]


def test_weather_services_normalize_provider_payloads_and_reject_empty_forecasts():
    raw_current = {"current": {"temperature_2m": 31, "relative_humidity_2m": 55,
                                "apparent_temperature": 33, "wind_speed_10m": 11, "time": "2026-12-17T12:00"}}
    normalized = normalize_current(raw_current, calculate_heat_risk)
    assert normalized["temperature"] == 31
    assert normalized["risk"]["score"] == calculate_heat_risk(33, 55)["score"]
    raw_forecast = {"hourly": {"time": [f"t{i}" for i in range(9)],
                    "temperature_2m": [30] * 9, "relative_humidity_2m": [50] * 9,
                    "apparent_temperature": [32] * 9}}
    forecast = normalize_forecast(raw_forecast, calculate_heat_risk, temp_delta=4)
    assert len(forecast["hours"]) == 3
    assert all(point["apparent"] == 36 for point in forecast["hours"])
    with pytest.raises(ValueError, match="no forecast points"):
        normalize_forecast({"hourly": {"time": [], "temperature_2m": [],
                          "relative_humidity_2m": [], "apparent_temperature": []}}, calculate_heat_risk)


def test_each_infrastructure_sector_has_a_heat_stress_engine():
    nodes_by_type = {kind: next(node for node in INFRASTRUCTURE if node["type"] == kind)
                     for kind in ("Power", "Health", "Water", "Transit")}
    assert power_heat_failure(nodes_by_type["Power"], 6) is False
    assert healthcare_heat_failure(nodes_by_type["Health"], 6) is False
    assert water_heat_failure(nodes_by_type["Water"], 6) is False
    assert transport_heat_failure(nodes_by_type["Transit"], 6) is False
    low_capacity = {**nodes_by_type["Health"], "capacity": 50}
    assert healthcare_heat_failure(low_capacity, 6) is True


def test_dependency_graph_and_cascade_return_ordered_actual_events():
    graph = build_dependency_graph(INFRASTRUCTURE)
    state, events = propagate_failures(INFRASTRUCTURE, graph, ["P-02"], 0, lambda _node, _delta: False)
    assert state["P-02"]["status"] == "failed"
    assert state["W-02"]["status"] == "failed"
    assert state["H-01"]["status"] == "failed"
    assert events[0]["nodeId"] == "P-02"
    assert [event["step"] for event in events] == list(range(1, len(events) + 1))


def test_population_exposure_and_vulnerability_ranking_use_scenario_inputs():
    nodes = [
        {"id": "A", "type": "Health", "status": "failed", "population": 9000, "dependencies": [],
         "capacity": 50, "recoveryHours": 12},
        {"id": "B", "type": "Transit", "status": "operational", "population": 100, "dependencies": [],
         "capacity": 90, "recoveryHours": 3},
    ]
    assert calculate_population_exposure(nodes) == {
        "failedNodes": 1, "affectedPopulation": 9000, "criticalInfrastructure": 1,
    }
    rankings = rank_vulnerability(nodes, 2)
    assert rankings[0]["id"] == "A"
    assert rankings[0]["risk"] > rankings[1]["risk"]


def test_simulations_and_comparisons_use_one_version_and_unique_run_metadata():
    first = run_simulation(INFRASTRUCTURE, 4, ["P-02"])
    second = run_simulation(INFRASTRUCTURE, 4, ["P-02"])
    assert first["simulationId"] != second["simulationId"]
    assert first["calculatedAt"] != second["calculatedAt"]
    assert first["datasetVersion"] == DATASET_VERSION
    assert first["nodes"] == second["nodes"]
    assert first["timeline"] == second["timeline"]
    compared = compare_scenarios(INFRASTRUCTURE,
        {"tempDelta": 0, "failed": [], "datasetVersion": DATASET_VERSION},
        {"tempDelta": 6, "failed": ["P-02"], "datasetVersion": DATASET_VERSION})
    assert compared["datasetVersion"] == DATASET_VERSION
    assert compared["scenarioA"]["simulationId"] != compared["scenarioB"]["simulationId"]
    assert compared["scenarioA"]["districtRisk"] != compared["scenarioB"]["districtRisk"]
    with pytest.raises(ValueError, match="same dataset version"):
        compare_scenarios(INFRASTRUCTURE,
            {"tempDelta": 0, "failed": [], "datasetVersion": DATASET_VERSION},
            {"tempDelta": 6, "failed": [], "datasetVersion": "unsupported"})
