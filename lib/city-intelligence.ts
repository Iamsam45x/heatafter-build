export type HeatMetric = "feels_like_c" | "temperature_c";

export type HeatCell = {
  id: string;
  lat: number;
  lon: number;
  bounds: { west: number; south: number; east: number; north: number };
  temperature_c: number | null;
  feels_like_c: number | null;
  humidity_pct: number | null;
  observed_at_utc: string | null;
  freshness?: string;
  nearest_landmark: { name: string; distance_km: number };
};

export type HeatGrid = {
  status: "ok" | "delayed" | "unavailable";
  error: string | null;
  retrieved_at_utc: string | null;
  grid: { cells_requested: number; distinct_model_cells: number };
  summary: {
    feels_like_c: { min: number; max: number; mean: number; spread: number } | null;
    temperature_c: { min: number; max: number; mean: number; spread: number } | null;
    hottest_by_feels_like: Array<{
      cell_id: string;
      feels_like_c: number;
      temperature_c: number | null;
      nearest_landmark: { name: string; distance_km: number };
    }>;
  };
  cells: HeatCell[];
};

export type CityWeatherLocation = {
  id: string;
  name: string;
  lat: number;
  lon: number;
  observed_at_utc: string | null;
  freshness: string;
  current: {
    temperature_c: number | null;
    feels_like_c: number | null;
    humidity_pct: number | null;
    precipitation_mm: number | null;
    rain_mm: number | null;
    cloud_cover_pct: number | null;
    wind_speed_kmh: number | null;
    wind_direction_deg: number | null;
    condition: string | null;
  };
  forecast_daily: Array<{
    date: string;
    condition: string | null;
    temp_max_c: number | null;
    temp_min_c: number | null;
    precip_sum_mm: number | null;
    precip_prob_max_pct: number | null;
  }>;
};

export type NeighborhoodWeather = {
  status: "ok" | "delayed" | "unavailable";
  error: string | null;
  retrieved_at_utc: string | null;
  locations: CityWeatherLocation[];
};

export type AirReading = {
  parameter: string | null;
  display: string | null;
  unit: string | null;
  value: number | null;
  valid: boolean;
  measured_at_utc: string | null;
  age_hours: number | null;
  freshness: "fresh" | "delayed" | "stale" | "unknown";
};

export type AirStation = {
  id: number;
  name: string;
  lat: number | null;
  lon: number | null;
  owner: string | null;
  provider: string | null;
  last_data_utc: string | null;
  age_hours: number | null;
  freshness: string;
  readings: AirReading[];
};

export type AirStationsResponse = {
  status: "ok" | "delayed" | "unavailable" | "not_configured";
  error: string | null;
  retrieved_at_utc: string | null;
  summary: { stations_total: number; fresh: number; delayed: number; stale: number; unknown: number };
  stations: AirStation[];
};

export type StationAqi = {
  id: number;
  name: string;
  lat: number | null;
  lon: number | null;
  aqi: number | null;
  status: string;
  category: string | null;
  color: string | null;
  dominant_pollutant: string | null;
  reason: string | null;
  sub_indices: Record<string, { average?: number; unit?: string; sub_index?: number | null; hours_available?: number; window_hours?: number }>;
};

export type AirAqiResponse = {
  status: "starting" | "computing" | "ok" | "error" | "not_configured";
  progress: { done: number; total: number };
  computed_at_utc: string | null;
  last_error: string | null;
  stations: StationAqi[];
  summary: {
    stations_with_aqi: number;
    stations_checked: number;
    by_category: Record<string, number>;
    highest: { name: string; aqi: number } | null;
    lowest: { name: string; aqi: number } | null;
  };
};

export async function getCityData<T>(url: string): Promise<T> {
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) throw new Error(`Could not load ${url} (${response.status})`);
  return response.json() as Promise<T>;
}

export function formatCityTime(value: string | null | undefined) {
  if (!value) return "n/a";
  return new Date(value).toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }) + " IST";
}

export function shortStationName(value: string | null | undefined) {
  return (value ?? "").replace(", Hyderabad - TSPCB", "").replace(" - TSPCB", "");
}
