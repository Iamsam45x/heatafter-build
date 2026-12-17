from __future__ import annotations

import asyncio
import json
import math
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlencode
from urllib.request import urlopen

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError, field_validator

app = FastAPI(
    title="HeatAfter Simulation API",
    version="1.0.0",
    description=(
        "Illustrative heat-risk and infrastructure dependency simulations for a "
        "synthetic Chicago district. Infrastructure and population values are "
        "scenario inputs, not operational predictions. See response schemas and "
        "endpoint descriptions for field meanings and validation behavior."
    ),
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

InfraType = Literal["Power", "Health", "Water", "Transit"]
prefix = {"Power": "P", "Health": "H", "Water": "W", "Transit": "T"}
seeds = [
    ("North Grid Substation", "Power", 41.916, -87.676, 86, .35, []),
    ("West Loop Substation", "Power", 41.883, -87.653, 92, .30, []),
    ("Lakefront Switching Station", "Power", 41.902, -87.626, 78, .40, []),
    ("South Grid Substation", "Power", 41.858, -87.637, 81, .35, []),
    ("River North Feeder", "Power", 41.895, -87.644, 72, .40, ["P-02"]),
    ("Lincoln Park Feeder", "Power", 41.922, -87.652, 68, .40, ["P-01"]),
    ("Mercy General Hospital", "Health", 41.889, -87.635, 91, .30, ["P-02", "W-01"]),
    ("Northside Medical Center", "Health", 41.914, -87.665, 83, .35, ["P-01", "W-02"]),
    ("South Shore Clinic", "Health", 41.866, -87.625, 67, .40, ["P-04", "W-01"]),
    ("Central Cooling Shelter", "Health", 41.900, -87.661, 75, .35, ["P-05"]),
    ("Children's Emergency Campus", "Health", 41.908, -87.640, 88, .30, ["P-03", "W-01"]),
    ("North Water Treatment", "Water", 41.930, -87.690, 90, .30, ["P-01"]),
    ("Central Pump Station", "Water", 41.895, -87.674, 77, .35, ["P-02"]),
    ("Lakefront Intake", "Water", 41.910, -87.615, 94, .25, ["P-03"]),
    ("South Reservoir", "Water", 41.855, -87.660, 82, .35, ["P-04"]),
    ("West Distribution Hub", "Water", 41.878, -87.690, 70, .40, ["W-02"]),
    ("North Pressure Zone", "Water", 41.924, -87.638, 73, .40, ["W-03", "P-06"]),
    ("Union Transit Hub", "Transit", 41.878, -87.640, 89, .35, ["P-02"]),
    ("North Avenue Interchange", "Transit", 41.910, -87.670, 79, .40, ["P-01"]),
    ("Lake Street Station", "Transit", 41.885, -87.630, 84, .35, ["P-03"]),
    ("South Loop Junction", "Transit", 41.869, -87.642, 71, .40, ["P-04"]),
    ("West Market Road", "Transit", 41.890, -87.685, 66, .45, []),
    ("Lakefront Corridor", "Transit", 41.916, -87.621, 76, .40, []),
    ("Civic Center Exchange", "Transit", 41.883, -87.672, 81, .35, ["P-05"]),
    ("Harbor Link", "Transit", 41.860, -87.615, 64, .45, ["P-04"]),
    ("Old Town Junction", "Transit", 41.902, -87.656, 74, .40, ["P-06"]),
    ("Westside Relief Road", "Transit", 41.867, -87.690, 59, .45, []),
    ("Grand Avenue Transfer", "Transit", 41.895, -87.620, 78, .35, ["P-03"]),
    ("Midtown Emergency Route", "Transit", 41.908, -87.684, 63, .40, ["P-01"]),
    ("Canal Street Bridge", "Transit", 41.872, -87.660, 69, .40, ["P-02"]),
]

infrastructure = []
type_counts = {kind: 0 for kind in prefix}
for name, kind, lat, lng, capacity, threshold, dependencies in seeds:
    type_counts[kind] += 1
    population_factor = {"Health": 190, "Water": 680, "Transit": 340, "Power": 110}[kind]
    infrastructure.append({
        "id": f"{prefix[kind]}-{type_counts[kind]:02d}",
        "name": name, "type": kind, "lat": lat, "lng": lng,
        "capacity": capacity, "threshold": threshold,
        "dependencies": dependencies,
        "population": round(capacity * population_factor),
        "recoveryHours": {"Power": 8, "Health": 12, "Water": 18, "Transit": 5}[kind],
        "status": "operational",
    })
center = {"lat": 41.892, "lng": -87.655}
known_ids = {node["id"] for node in infrastructure}
ASSUMPTIONS = "Deterministic illustrative model. Dependency thresholds, capacities and population estimates are synthetic, not operational predictions."
DISTRICT_ASSUMPTIONS = "All infrastructure status, capacity, population served, dependencies and recovery estimates are synthetic scenario inputs."


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    model: str


class InfrastructureNode(BaseModel):
    id: str = Field(description="Stable synthetic infrastructure identifier, such as P-01.")
    name: str
    type: InfraType
    lat: float
    lng: float
    capacity: int = Field(description="Synthetic capacity score from 0 to 100.")
    threshold: float = Field(description="Synthetic dependency or capacity threshold.")
    dependencies: list[str]
    population: int = Field(description="Synthetic population served estimate.")
    recoveryHours: int = Field(description="Illustrative recovery estimate in hours.")
    status: Literal["operational", "failed"]


class InfrastructureResponse(BaseModel):
    source: str
    count: int
    nodes: list[InfrastructureNode]


class DistrictCenter(BaseModel):
    lat: float
    lng: float


class DistrictResponse(BaseModel):
    name: str
    center: DistrictCenter
    source: str
    assumptions: str


class HeatRiskResponse(BaseModel):
    apparent: float
    score: int = Field(ge=0, le=100)
    level: Literal["Critical", "High", "Moderate", "Low"]


class CurrentWeatherResponse(BaseModel):
    temperature: float
    humidity: float
    apparentTemperature: float
    windSpeed: float
    time: str
    source: str = Field(description="Live Open-Meteo attribution or the illustrative fallback notice.")
    risk: HeatRiskResponse


class ForecastHourResponse(BaseModel):
    time: str
    temperature: float
    apparent: float
    risk: int = Field(ge=0, le=100)
    level: Literal["Critical", "High", "Moderate", "Low"]


class ForecastResponse(BaseModel):
    source: str
    hours: list[ForecastHourResponse]


class RiskRanking(InfrastructureNode):
    risk: int = Field(ge=0, le=100)
    priority: Literal["Immediate", "High", "Monitor", "Routine"]


class TimelineEvent(BaseModel):
    step: int
    nodeId: str
    name: str
    reason: str


class SimulationResult(BaseModel):
    nodes: list[InfrastructureNode]
    failedNodes: int
    affectedPopulation: int
    criticalInfrastructure: int
    districtRisk: int = Field(ge=0, le=100)
    riskLevel: Literal["Critical", "High", "Moderate", "Low"]
    rankings: list[RiskRanking]
    timeline: list[TimelineEvent]


class SimulationResponse(SimulationResult):
    tempDelta: int = Field(ge=0, le=6)
    assumptions: str


class ComparisonResponse(BaseModel):
    baseline: SimulationResult
    plusTwo: SimulationResult
    plusFour: SimulationResult
    plusSix: SimulationResult


class ErrorResponse(BaseModel):
    error: str


def heat_level(temp: float, humidity: float) -> dict:
    apparent = temp + max(0, (humidity - 40) * .08) + max(0, temp - 27) * .12
    score = max(0, min(100, round((apparent - 22) * 5 + humidity * .12)))
    return {"apparent": round(apparent, 1), "score": score,
            "level": "Critical" if score >= 75 else "High" if score >= 55 else "Moderate" if score >= 32 else "Low"}


def simulate(temp_delta: int = 0, failed: list[str] | None = None) -> dict:
    failed = failed or []
    node_state = {node["id"]: {**node, "status": "failed" if node["id"] in failed else "operational"} for node in infrastructure}
    timeline = [{"step": i + 1, "nodeId": node_id, "name": node_state[node_id]["name"], "reason": "Manual scenario trigger"}
                for i, node_id in enumerate(failed) if node_id in node_state]
    changed = True
    while changed:
        changed = False
        for node in infrastructure:
            current = node_state[node["id"]]
            if current["status"] == "failed":
                continue
            down_deps = sum(node_state[dep]["status"] == "failed" for dep in node["dependencies"] if dep in node_state)
            heat_stress = max(0, temp_delta) * ({"Health": .035, "Power": .025}.get(node["type"], .012))
            effective_capacity = node["capacity"] / 100 - heat_stress
            if ((node["dependencies"] and down_deps / len(node["dependencies"]) >= node["threshold"]) or effective_capacity <= .35):
                node_state[node["id"]] = {**current, "status": "failed"}
                reason = (f"{down_deps} upstream dependencies unavailable" if down_deps > 1 else "1 upstream dependency unavailable") if down_deps else f"Heat load +{temp_delta}°C exceeds capacity threshold"
                timeline.append({"step": len(timeline) + 1, "nodeId": node["id"], "name": node["name"], "reason": reason})
                changed = True
    nodes = list(node_state.values())
    failed_nodes = [node for node in nodes if node["status"] == "failed"]
    affected_population = sum(node["population"] for node in failed_nodes)
    critical = sum(node["type"] in ("Health", "Power") for node in failed_nodes)
    score = min(100, round(len(failed_nodes) / len(nodes) * 58 + min(30, affected_population / 5000) + temp_delta * 2.2))
    rankings = []
    for node in nodes:
        dep_failures = sum(node_state[dep]["status"] == "failed" for dep in node["dependencies"] if dep in node_state)
        node_score = min(100, round((55 if node["status"] == "failed" else 18) + dep_failures * 16 + temp_delta * 3 + (13 if node["type"] == "Health" else 0)))
        rankings.append({**node, "risk": node_score, "priority": "Immediate" if node_score >= 75 else "High" if node_score >= 52 else "Monitor" if node_score >= 32 else "Routine"})
    rankings.sort(key=lambda item: item["risk"], reverse=True)
    return {"nodes": nodes, "failedNodes": len(failed_nodes), "affectedPopulation": affected_population,
            "criticalInfrastructure": critical, "districtRisk": score,
            "riskLevel": "Critical" if score >= 70 else "High" if score >= 48 else "Moderate" if score >= 25 else "Low",
            "rankings": rankings, "timeline": timeline}


class ScenarioInput(BaseModel):
    model_config = {
        "json_schema_extra": {
            "examples": [
                {"tempDelta": 2, "failed": ["P-02"]},
                {"tempDelta": 4, "failed": []},
            ]
        }
    }

    tempDelta: int = Field(ge=0, le=6, description="Illustrative temperature increase in °C, from 0 to 6.")
    failed: list[str] = Field(max_length=1, description="Zero or one known infrastructure ID to mark failed.")

    @field_validator("failed")
    @classmethod
    def validate_failed_ids(cls, value: list[str]) -> list[str]:
        if any(node_id not in known_ids for node_id in value):
            raise ValueError("Unknown infrastructure id")
        return value


class SimulationRunInput(BaseModel):
    model_config = {
        "json_schema_extra": {
            "examples": [
                {"tempDelta": 2, "failed": ["P-01", "P-02"]},
                {"tempDelta": 0, "failed": []},
            ]
        }
    }

    tempDelta: int = Field(default=0, ge=0, le=6, description="Illustrative temperature increase in °C, from 0 to 6.")
    failed: list[str] = Field(default_factory=list, description="Known infrastructure IDs to mark failed; defaults to an empty list.")

    @field_validator("failed")
    @classmethod
    def validate_failed_ids(cls, value: list[str]) -> list[str]:
        if any(node_id not in known_ids for node_id in value):
            raise ValueError("Unknown infrastructure id")
        return value


async def fetch_weather(hourly: bool = False) -> dict:
    params = {"latitude": center["lat"], "longitude": center["lng"],
              "timezone": "auto"}
    if hourly:
        params.update({"hourly": "temperature_2m,relative_humidity_2m,apparent_temperature", "forecast_days": "2"})
    else:
        params["current"] = "temperature_2m,relative_humidity_2m,apparent_temperature,wind_speed_10m"

    def get_data() -> dict:
        with urlopen(f"https://api.open-meteo.com/v1/forecast?{urlencode(params)}", timeout=6) as response:
            return json.loads(response.read())

    return await asyncio.to_thread(get_data)


def weather_fallback() -> dict:
    temperature, humidity = 34, 58
    return {"temperature": temperature, "humidity": humidity,
            "apparentTemperature": heat_level(temperature, humidity)["apparent"],
            "windSpeed": 12, "time": datetime.now(timezone.utc).isoformat(),
            "source": "Illustrative fallback · live weather unavailable",
            "risk": heat_level(temperature, humidity)}


def documented_response_example(summary: str, value: dict | list) -> dict:
    return {"content": {"application/json": {"examples": {
        "example": {"summary": summary, "value": value}
    }}}}


run_example_input = {"tempDelta": 2, "failed": ["P-01", "P-02"]}
scenario_example_input = {"tempDelta": 2, "failed": ["P-02"]}
API_RESPONSE_EXAMPLES = {
    "health": {"status": "ok", "service": "HeatAfter simulation API", "model": "deterministic illustrative dependency model"},
    "infrastructure": {"source": "Illustrative synthetic infrastructure dataset", "count": len(infrastructure), "nodes": infrastructure},
    "district": {"name": "Central Chicago illustrative district", "center": center, "source": "Prepared illustrative geography; not verified municipal data", "assumptions": DISTRICT_ASSUMPTIONS},
    "currentWeather": {"temperature": 31.0, "humidity": 55, "apparentTemperature": 33.0, "windSpeed": 12.5, "time": "2026-12-17T12:00", "source": "Open-Meteo live", "risk": heat_level(33.0, 55)},
    "forecast": {"source": "Open-Meteo live", "hours": [{"time": "2026-12-17T12:00", "temperature": 31.0, "apparent": 33.0, "risk": heat_level(33.0, 55)["score"], "level": heat_level(33.0, 55)["level"]}]},
    "rankings": simulate(2, run_example_input["failed"])["rankings"],
    "comparisons": {"baseline": simulate(), "plusTwo": simulate(2, ["P-02"]), "plusFour": simulate(4, ["P-02", "W-03"]), "plusSix": simulate(6, ["P-01", "P-04", "W-03"])},
    "run": {**simulate(run_example_input["tempDelta"], run_example_input["failed"]), "tempDelta": run_example_input["tempDelta"], "assumptions": ASSUMPTIONS},
    "scenario": {**simulate(scenario_example_input["tempDelta"], scenario_example_input["failed"]), "tempDelta": scenario_example_input["tempDelta"], "assumptions": ASSUMPTIONS},
}


@app.get("/api/health", response_model=HealthResponse, summary="Health check", description="Returns service identity and model provenance.", responses={200: documented_response_example("Service health and model identity", API_RESPONSE_EXAMPLES["health"])})
def health():
    return {"status": "ok", "service": "HeatAfter simulation API", "model": "deterministic illustrative dependency model"}


@app.get("/api/infrastructure", response_model=InfrastructureResponse, summary="List infrastructure", description="Returns the synthetic infrastructure nodes used by the simulation. Coordinates and capacities are illustrative.", responses={200: documented_response_example("Synthetic infrastructure dataset", API_RESPONSE_EXAMPLES["infrastructure"])})
def get_infrastructure():
    return {"source": "Illustrative synthetic infrastructure dataset", "count": len(infrastructure), "nodes": infrastructure}


@app.get("/api/district", response_model=DistrictResponse, summary="Get district metadata", description="Returns the illustrative district name, map center, and data assumptions.", responses={200: documented_response_example("Illustrative district metadata", API_RESPONSE_EXAMPLES["district"])})
def get_district():
    return {"name": "Central Chicago illustrative district", "center": center,
            "source": "Prepared illustrative geography; not verified municipal data", "assumptions": DISTRICT_ASSUMPTIONS}


@app.get("/api/weather/current", response_model=CurrentWeatherResponse, summary="Get current weather", description="Returns current weather and a derived heat-risk score. Falls back to explicitly labeled illustrative values when live weather is unavailable.", responses={200: documented_response_example("Example live weather response", API_RESPONSE_EXAMPLES["currentWeather"])})
async def current_weather():
    try:
        data = await fetch_weather()
        current = data["current"]
        return {"temperature": current["temperature_2m"], "humidity": current["relative_humidity_2m"],
                "apparentTemperature": current["apparent_temperature"], "windSpeed": current["wind_speed_10m"],
                "time": current["time"], "source": "Open-Meteo live",
                "risk": heat_level(current["apparent_temperature"], current["relative_humidity_2m"])}
    except Exception:
        return weather_fallback()


@app.get("/api/weather/forecast", response_model=ForecastResponse, summary="Get hourly heat forecast", description="Returns up to eight forecast points sampled three hours apart. Source identifies live or illustrative fallback data.", responses={200: documented_response_example("Example three-hour forecast point", API_RESPONSE_EXAMPLES["forecast"])})
async def weather_forecast():
    try:
        hourly = (await fetch_weather(hourly=True))["hourly"]
        selected = [i for i in range(0, len(hourly["time"]), 3)][:8]
        return {"source": "Open-Meteo live", "hours": [
            {"time": hourly["time"][i], "temperature": hourly["temperature_2m"][i],
             "apparent": hourly["apparent_temperature"][i],
             "risk": heat_level(hourly["apparent_temperature"][i], hourly["relative_humidity_2m"][i])["score"],
             "level": heat_level(hourly["apparent_temperature"][i], hourly["relative_humidity_2m"][i])["level"]}
            for i in selected]}
    except Exception:
        return {"source": "Illustrative fallback", "hours": [
            {"time": datetime.fromtimestamp(datetime.now().timestamp() + i * 3 * 3600, timezone.utc).isoformat(),
             "temperature": 31 + math.sin(i / 7 * math.pi) * 5,
             "apparent": 34 + math.sin(i / 7 * math.pi) * 5,
             "risk": 58 + round(math.sin(i / 7 * math.pi) * 20), "level": "High"}
            for i in range(8)]}


@app.get("/api/risk/rankings", response_model=list[RiskRanking], summary="Rank infrastructure risk", description="Returns infrastructure ordered by descending risk. Repeat the failed query parameter to include multiple failed node IDs.", responses={200: documented_response_example("Risk ranking for a two-degree increase and two failed nodes", API_RESPONSE_EXAMPLES["rankings"]), 422: {"description": "Invalid temperature delta or unknown infrastructure ID."}})
def risk_rankings(tempDelta: int = Query(default=0, ge=0, le=6, description="Illustrative temperature increase in °C, from 0 to 6.", openapi_examples={"heatWave": {"summary": "Two-degree heat increase", "value": 2}}), failed: list[str] = Query(default=[], description="Known infrastructure ID to mark failed; may be repeated.", openapi_examples={"multipleFailures": {"summary": "Mark two known nodes failed", "value": ["P-01", "P-02"]}})):
    if any(node_id not in known_ids for node_id in failed):
        raise HTTPException(status_code=422, detail="Invalid scenario inputs")
    return simulate(tempDelta, failed)["rankings"]


@app.get("/api/simulation/results", response_model=ComparisonResponse, summary="Get comparison scenarios", description="Returns baseline and preconfigured plus-two, plus-four, and plus-six illustrative scenarios.", responses={200: documented_response_example("Baseline and preset scenario comparisons", API_RESPONSE_EXAMPLES["comparisons"])})
def simulation_results():
    return {"baseline": simulate(), "plusTwo": simulate(2, ["P-02"]),
            "plusFour": simulate(4, ["P-02", "W-03"]),
            "plusSix": simulate(6, ["P-01", "P-04", "W-03"])}


@app.post("/api/simulation/run", response_model=SimulationResponse, summary="Run simulation", description="Runs a simulation. Both input fields are optional: tempDelta defaults to 0 and failed defaults to an empty list. Multiple known failed IDs are allowed.", responses={200: documented_response_example("Simulation response for the documented request example", API_RESPONSE_EXAMPLES["run"])})
def run_simulation(inputs: SimulationRunInput = SimulationRunInput()):
    return {**simulate(inputs.tempDelta, inputs.failed), "tempDelta": inputs.tempDelta, "assumptions": ASSUMPTIONS}


@app.post("/api/simulation/scenario", response_model=SimulationResponse, summary="Run validated scenario", description="Runs a scenario with required tempDelta (0–6) and failed (zero or one known infrastructure ID). Invalid JSON or scenario input returns HTTP 400 with an error field.", responses={200: documented_response_example("Simulation response for the documented request example", API_RESPONSE_EXAMPLES["scenario"]), 400: {"model": ErrorResponse, "description": "Malformed JSON or invalid scenario input.", "content": {"application/json": {"examples": {"invalidInput": {"summary": "Invalid temperature delta", "value": {"error": "Invalid scenario inputs"}}, "malformedJson": {"summary": "Malformed request JSON", "value": {"error": "Request body must be valid JSON"}}}}}}}, openapi_extra={"requestBody": {"required": True, "content": {"application/json": {"schema": ScenarioInput.model_json_schema(), "examples": {"singleFailure": {"summary": "Heat increase with one failed node", "value": {"tempDelta": 2, "failed": ["P-02"]}}, "heatOnly": {"summary": "Heat increase without a manual failure", "value": {"tempDelta": 4, "failed": []}}}}}}})
async def run_scenario(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"error": "Request body must be valid JSON"}, status_code=400)
    if not isinstance(body, dict):
        return JSONResponse({"error": "Invalid scenario inputs"}, status_code=400)
    try:
        inputs = ScenarioInput.model_validate(body)
    except ValidationError:
        return JSONResponse({"error": "Invalid scenario inputs"}, status_code=400)
    return {**simulate(inputs.tempDelta, inputs.failed), "tempDelta": inputs.tempDelta, "assumptions": ASSUMPTIONS}
