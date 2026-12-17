import createClient from "openapi-fetch";
import type { components, paths } from "./api-schema";

const client = createClient<paths>({ baseUrl: "" });

type Schemas = components["schemas"];

export type InfraNode = Schemas["InfrastructureNode"];
export type LiveInfraNode = Schemas["LiveInfrastructureNode"];
export type CurrentWeather = Schemas["CurrentWeatherResponse"];
export type Forecast = Schemas["ForecastResponse"];
export type SimulationResult = Schemas["SimulationResult"];
export type SimulationResponse = Schemas["SimulationResponse"];
export type ComparisonResponse = Schemas["ComparisonResponse"];
export type RiskRanking = Schemas["RiskRanking"];
export type District = Schemas["DistrictResponse"];
export type ScenarioComparisonInput = Schemas["ComparisonRunInput"];
export type ScenarioComparison = Schemas["ScenarioComparisonResponse"];

export type RiskRankingsParams = NonNullable<
  paths["/api/risk/rankings"]["get"]["parameters"]["query"]
>;

function unwrapData<T>(data: T | undefined, error: unknown, message: string): T {
  if (error || data === undefined) {
    throw new Error(message);
  }

  return data;
}

export async function getCurrentWeather() {
  const { data, error } = await client.GET("/api/weather/current");
  return unwrapData(data, error, "Could not load current weather");
}

export async function getForecast(tempDelta = 0) {
  const { data, error } = await client.GET("/api/weather/forecast", { params: { query: { tempDelta } } });
  return unwrapData(data, error, "Could not load the heat forecast");
}

export async function getInfrastructure() {
  const { data, error } = await client.GET("/api/infrastructure");
  return unwrapData(data, error, "Could not load infrastructure");
}

export async function getLiveInfrastructure() {
  const { data, error } = await client.GET("/api/infrastructure/live");
  return unwrapData(data, error, "Could not load live mapped infrastructure");
}

export async function getDistrict() {
  const { data, error } = await client.GET("/api/district");
  return unwrapData(data, error, "Could not load district metadata");
}

export async function compareScenarios(input: ScenarioComparisonInput) {
  const { data, error } = await client.POST("/api/simulation/compare", { body: input });
  return unwrapData(data, error, "Could not compare these scenarios");
}

export async function getRiskRankings(params: RiskRankingsParams = {}) {
  const { data, error } = await client.GET("/api/risk/rankings", {
    params: { query: params },
  });
  return unwrapData(data, error, "Could not load risk rankings");
}

export async function getComparisons() {
  const { data, error } = await client.GET("/api/simulation/results");
  return unwrapData(data, error, "Could not load comparison scenarios");
}

export async function runSimulation(input: Schemas["SimulationRunInput"]) {
  const { data, error } = await client.POST("/api/simulation/run", { body: input });
  return unwrapData(data, error, "Could not run the simulation");
}
