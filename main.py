from __future__ import annotations

import asyncio
import json
import math
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode
from urllib.request import urlopen

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, ValidationError, field_validator

from backend import ASSUMPTIONS, DATASET_VERSION
from backend.district_data import DISTRICT_ASSUMPTIONS as DATASET_ASSUMPTIONS, DISTRICT_CENTER, INFRASTRUCTURE, KNOWN_IDS
from backend.district_service import get_district as district_data
from backend.heat_risk_engine import calculate_heat_risk
from backend.infrastructure_service import fetch_live_infrastructure, list_infrastructure
from backend.scenario_comparison import compare_scenarios
from backend.simulation import calculated_result
from backend.weather_service import forecast_fallback, normalize_current, normalize_forecast
from backend import aqi_service, heat, openaq_client, weather


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv(Path(__file__).resolve().parent / ".env.development.local")
    task = asyncio.create_task(aqi_service.run_forever())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="HeatAfter Simulation API",
    version="1.0.0",
    description=(
        "Illustrative heat-risk and infrastructure dependency simulations for a "
        "illustrative Hyderabad district. Infrastructure and population values are "
        "scenario inputs, not operational predictions. See response schemas and "
        "endpoint descriptions for field meanings and validation behavior."
    ),
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

InfraType = Literal["Power", "Health", "Water", "Transit"]
infrastructure = INFRASTRUCTURE
center = DISTRICT_CENTER
known_ids = KNOWN_IDS
ASSUMPTIONS = "Deterministic illustrative model. Dependency thresholds, capacity-stress coefficients, service dependencies, population exposure and recovery estimates are synthetic planning assumptions, not operational predictions."
DISTRICT_ASSUMPTIONS = DATASET_ASSUMPTIONS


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
    datasetVersion: str
    nodes: list[InfrastructureNode]


class LiveInfrastructureNode(BaseModel):
    id: str
    name: str
    type: InfraType
    lat: float
    lng: float


class LiveInfrastructureResponse(BaseModel):
    source: str
    count: int
    nodes: list[LiveInfrastructureNode]


class DistrictCenter(BaseModel):
    lat: float
    lng: float


class DistrictResponse(BaseModel):
    name: str
    center: DistrictCenter
    source: str
    assumptions: str
    datasetVersion: str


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
    heatRisk: HeatRiskResponse
    baselineTemperature: float
    humidity: float
    simulationId: str
    calculatedAt: str
    datasetVersion: str
    assumptions: str


class SimulationResponse(SimulationResult):
    tempDelta: int = Field(ge=0, le=6)
    failed: list[str]


class ComparisonResponse(BaseModel):
    baseline: SimulationResult
    plusTwo: SimulationResult
    plusFour: SimulationResult
    plusSix: SimulationResult


class ScenarioDefinition(BaseModel):
    tempDelta: int = Field(ge=0, le=6)
    failed: list[str] = Field(default_factory=list)
    datasetVersion: str = DATASET_VERSION

    @field_validator("failed")
    @classmethod
    def validate_unique_known_failed_ids(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)) or any(node_id not in known_ids for node_id in value):
            raise ValueError("Failure triggers must be unique known infrastructure IDs")
        return value


class ComparisonRunInput(BaseModel):
    scenarioA: ScenarioDefinition
    scenarioB: ScenarioDefinition


class ScenarioComparisonResponse(BaseModel):
    datasetVersion: str
    scenarioA: SimulationResponse
    scenarioB: SimulationResponse


class ErrorResponse(BaseModel):
    error: str


def heat_level(temp: float, humidity: float) -> dict:
    return calculate_heat_risk(temp, humidity)


def simulate(temp_delta: int = 0, failed: list[str] | None = None, dataset_version: str = DATASET_VERSION) -> dict:
    return calculated_result(infrastructure, temp_delta, failed or [], dataset_version)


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
    failed: list[str] = Field(description="Known infrastructure IDs to mark failed.")
    datasetVersion: str = Field(default=DATASET_VERSION, description="Version of the synthetic district dataset used.")

    @field_validator("failed")
    @classmethod
    def validate_failed_ids(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)) or any(node_id not in known_ids for node_id in value):
            raise ValueError("Failure triggers must be unique known infrastructure IDs")
        return value

    @field_validator("datasetVersion")
    @classmethod
    def validate_dataset_version(cls, value: str) -> str:
        if value != DATASET_VERSION:
            raise ValueError("Unsupported dataset version")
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
    datasetVersion: str = Field(default=DATASET_VERSION, description="Version of the synthetic district dataset used.")

    @field_validator("failed")
    @classmethod
    def validate_failed_ids(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)) or any(node_id not in known_ids for node_id in value):
            raise ValueError("Failure triggers must be unique known infrastructure IDs")
        return value

    @field_validator("datasetVersion")
    @classmethod
    def validate_dataset_version(cls, value: str) -> str:
        if value != DATASET_VERSION:
            raise ValueError("Unsupported dataset version")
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
    "district": {"name": "Central Hyderabad modeled district", "center": center, "source": "Hyderabad city-center reference; illustrative district extent, not an official boundary", "assumptions": DISTRICT_ASSUMPTIONS},
    "currentWeather": {"temperature": 31.0, "humidity": 55, "apparentTemperature": 33.0, "windSpeed": 12.5, "time": "2026-12-17T12:00", "source": "Open-Meteo live", "risk": heat_level(33.0, 55)},
    "forecast": {"source": "Open-Meteo live", "hours": [{"time": "2026-12-17T12:00", "temperature": 31.0, "apparent": 33.0, "risk": heat_level(33.0, 55)["score"], "level": heat_level(33.0, 55)["level"]}]},
    "rankings": simulate(2, run_example_input["failed"])["rankings"],
    "comparisons": {"baseline": simulate(), "plusTwo": simulate(2, ["P-02"]), "plusFour": simulate(4, ["P-02", "W-03"]), "plusSix": simulate(6, ["P-01", "P-04", "W-03"])},
    "run": {**simulate(run_example_input["tempDelta"], run_example_input["failed"]), "tempDelta": run_example_input["tempDelta"], "assumptions": ASSUMPTIONS},
    "scenario": {**simulate(scenario_example_input["tempDelta"], scenario_example_input["failed"]), "tempDelta": scenario_example_input["tempDelta"], "assumptions": ASSUMPTIONS},
    "comparisonRun": compare_scenarios(infrastructure,
        {"tempDelta": 0, "failed": [], "datasetVersion": DATASET_VERSION},
        {"tempDelta": 4, "failed": ["P-02"], "datasetVersion": DATASET_VERSION}),
}


@app.get("/api/health", response_model=HealthResponse, summary="Health check", description="Returns service identity and model provenance.", responses={200: documented_response_example("Service health and model identity", API_RESPONSE_EXAMPLES["health"])})
def health():
    return {"status": "ok", "service": "HeatAfter simulation API", "model": "deterministic illustrative dependency model"}


@app.get("/api/infrastructure", response_model=InfrastructureResponse, summary="List infrastructure", description="Returns illustrative infrastructure model nodes centered on Hyderabad. Their locations and capacities are not verified municipal data.", responses={200: documented_response_example("Synthetic infrastructure dataset", API_RESPONSE_EXAMPLES["infrastructure"])})
def get_infrastructure():
    return {**list_infrastructure(infrastructure), "datasetVersion": DATASET_VERSION}


@app.get("/api/infrastructure/live", response_model=LiveInfrastructureResponse, summary="List official mapped infrastructure", description="Returns point facilities from Government of Telangana TGRAC's Telangana Core Urban Region GIS service. Coverage varies by official layer; this is a separate reference overlay and does not replace synthetic simulation inputs.")
async def get_live_infrastructure():
    try:
        return await fetch_live_infrastructure(center)
    except Exception as error:
        raise HTTPException(status_code=503, detail="Official Telangana GIS infrastructure data is temporarily unavailable") from error


@app.get("/api/district", response_model=DistrictResponse, summary="Get district metadata", description="Returns the Hyderabad map center, district label, and model data assumptions.", responses={200: documented_response_example("Illustrative district metadata", API_RESPONSE_EXAMPLES["district"])})
def get_district():
    return {**district_data(), "datasetVersion": DATASET_VERSION}


@app.get("/api/weather/current", response_model=CurrentWeatherResponse, summary="Get current weather", description="Returns current weather and a derived heat-risk score. Falls back to explicitly labeled illustrative values when live weather is unavailable.", responses={200: documented_response_example("Example live weather response", API_RESPONSE_EXAMPLES["currentWeather"])})
async def current_weather():
    try:
        return normalize_current(await fetch_weather(), heat_level)
    except Exception:
        return weather_fallback()


@app.get("/api/weather/forecast", response_model=ForecastResponse, summary="Get hourly heat forecast", description="Returns up to eight forecast points sampled three hours apart. Source identifies live or illustrative fallback data.", responses={200: documented_response_example("Example three-hour forecast point", API_RESPONSE_EXAMPLES["forecast"])})
async def weather_forecast(tempDelta: int = Query(default=0, ge=0, le=6, description="Scenario heat uplift in °C.")):
    try:
        return normalize_forecast(await fetch_weather(hourly=True), heat_level, tempDelta)
    except Exception:
        return forecast_fallback(tempDelta, heat_level)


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


@app.post("/api/simulation/run", response_model=SimulationResponse, summary="Run simulation", description="Runs a deterministic scenario against an explicit dataset version. Inputs default to the baseline scenario when omitted.", responses={200: documented_response_example("Simulation response for the documented request example", API_RESPONSE_EXAMPLES["run"])})
def run_simulation(inputs: SimulationRunInput = SimulationRunInput()):
    return simulate(inputs.tempDelta, inputs.failed, inputs.datasetVersion)


@app.post("/api/simulation/compare", response_model=ScenarioComparisonResponse, summary="Compare two scenarios", description="Calculates two independently requested scenarios against the same dataset version.", responses={200: documented_response_example("Independently calculated comparison scenarios", API_RESPONSE_EXAMPLES["comparisonRun"])})
def compare_simulation_scenarios(inputs: ComparisonRunInput):
    try:
        return compare_scenarios(infrastructure, inputs.scenarioA.model_dump(), inputs.scenarioB.model_dump())
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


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
    try:
        return simulate(inputs.tempDelta, inputs.failed, inputs.datasetVersion)
    except ValueError as error:
        return JSONResponse({"error": str(error)}, status_code=422)


@app.get("/api/weather")
async def neighborhood_weather():
    return await weather.get_weather()


@app.get("/api/heat/grid")
async def heat_grid():
    return await heat.get_heat_grid()


@app.get("/api/air/stations")
async def air_stations():
    return await openaq_client.get_air_stations()


@app.get("/api/air/aqi")
def air_quality_index():
    return aqi_service.snapshot()


@app.get("/api/config/cesium")
def cesium_configuration(response: Response):
    response.headers["Cache-Control"] = "no-store"
    token = os.getenv("CESIUM_ION_TOKEN", "").strip()
    return {"configured": bool(token), "token": token or None}
