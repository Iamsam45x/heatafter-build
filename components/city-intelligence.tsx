import { Activity, CircleHelp, CloudSun, Wind } from "lucide-react";
import type {
  AirAqiResponse,
  AirStationsResponse,
  HeatGrid,
  HeatMetric,
  NeighborhoodWeather,
} from "@/lib/city-intelligence";
import { formatCityTime, shortStationName } from "@/lib/city-intelligence";

const value = (number: number | null | undefined, unit = "") =>
  number == null ? "—" : `${Number(number.toFixed(1))}${unit}`;

const statusText: Record<string, string> = {
  ok: "Live feed",
  delayed: "Cached data",
  unavailable: "Unavailable",
  not_configured: "Not configured",
  starting: "Preparing",
  computing: "Computing",
  error: "Feed error",
};

export function CityIntelligencePanels({
  weather,
  heat,
  stations,
  aqi,
  metric,
  scale,
  onMetricChange,
  onScaleChange,
  showHeat,
  showTemperatureStations,
  showAirStations,
  showWeather,
  onLayerChange,
}: {
  weather?: NeighborhoodWeather;
  heat?: HeatGrid;
  stations?: AirStationsResponse;
  aqi?: AirAqiResponse;
  metric: HeatMetric;
  scale: "relative" | "absolute";
  onMetricChange: (value: HeatMetric) => void;
  onScaleChange: (value: "relative" | "absolute") => void;
  showHeat: boolean;
  showTemperatureStations: boolean;
  showAirStations: boolean;
  showWeather: boolean;
  onLayerChange: (key: "heat" | "temperatureStations" | "airStations" | "weather", value: boolean) => void;
}) {
  const summary = heat?.summary[metric];
  const aqis = new Map((aqi?.stations ?? []).map((station) => [station.id, station]));
  const activeStations = (stations?.stations ?? [])
    .filter((station) => station.age_hours != null && station.age_hours <= 24)
    .sort((left, right) => (aqis.get(right.id)?.aqi ?? -1) - (aqis.get(left.id)?.aqi ?? -1));
  const freshTemps = (stations?.stations ?? []).filter((station) =>
    station.readings.some((reading) => reading.parameter === "temperature" && reading.valid && reading.age_hours != null && reading.age_hours <= 3),
  ).length;

  return (
    <section className="city-intelligence" aria-label="City weather and air intelligence">
      <div className="city-intelligence-heading">
        <div>
          <div className="panel-title">City conditions</div>
          <div className="panel-subtitle">Modelled neighborhood weather, heat exposure, and measured station air quality.</div>
        </div>
        <span className="forecast-badge">HYDERABAD · LIVE SOURCES</span>
      </div>
      <div className="city-panels-grid">
        <article className="panel city-data-panel">
          <div className="city-panel-heading">
            <div className="city-panel-title"><CloudSun size={16} /> Neighborhood weather</div>
            <span className={`city-feed-status ${weather?.status === "ok" ? "is-live" : ""}`}>{statusText[weather?.status ?? "unavailable"]}</span>
          </div>
          <p className="city-source-note">Open-Meteo model output, not direct sensor measurements. Retrieved {formatCityTime(weather?.retrieved_at_utc)}.</p>
          {weather?.error && <p className="city-inline-note" role="status"><CircleHelp size={13} /> Serving last successful values where available.</p>}
          <div className="weather-location-list">
            {(weather?.locations ?? []).map((location) => (
              <div className="weather-location" key={location.id}>
                <div className="weather-location-top"><strong>{location.name}</strong><span>{location.current.condition ?? "Conditions unavailable"}</span></div>
                <div className="weather-reading-row">
                  <span><b>{value(location.current.temperature_c, "°")}</b> air</span>
                  <span><b>{value(location.current.feels_like_c, "°")}</b> feels like</span>
                  <span><b>{value(location.current.humidity_pct, "%")}</b> RH</span>
                  <span><b>{value(location.current.wind_speed_kmh, " km/h")}</b> wind</span>
                </div>
                <div className="weather-forecast-line">Next: {(location.forecast_daily ?? []).slice(0, 2).map((day) => `${day.date} ${value(day.temp_min_c)}–${value(day.temp_max_c, "°C")} · rain ${value(day.precip_prob_max_pct, "%")}`).join("  /  ") || "Forecast unavailable"}</div>
              </div>
            ))}
            {!weather?.locations?.length && <div className="city-empty-state">Neighborhood conditions are loading or temporarily unavailable.</div>}
          </div>
        </article>

        <article className="panel city-data-panel">
          <div className="city-panel-heading">
            <div className="city-panel-title"><Activity size={16} /> Model heat grid</div>
            <span className={`city-feed-status ${heat?.status === "ok" ? "is-live" : ""}`}>{statusText[heat?.status ?? "unavailable"]}</span>
          </div>
          <p className="city-source-note">Open-Meteo weather-model estimates (~9–25 km resolution), not building-scale heat-island or sensor data.</p>
          <div className="heat-summary-grid">
            <div><span>GRID MEAN</span><b>{value(summary?.mean, "°C")}</b></div>
            <div><span>AREA SPREAD</span><b>{value(summary?.spread, "°C")}</b></div>
            <div><span>HIGHEST FEELS-LIKE</span><b>{value(heat?.summary.feels_like_c?.max, "°C")}</b></div>
          </div>
          <div className="city-controls-row">
            <label>Heat measure<select value={metric} onChange={(event) => onMetricChange(event.target.value as HeatMetric)}><option value="feels_like_c">Feels-like</option><option value="temperature_c">Air temperature</option></select></label>
            <label>Colour scale<select value={scale} onChange={(event) => onScaleChange(event.target.value as "relative" | "absolute")}><option value="relative">Relative to this grid</option><option value="absolute">Fixed 20–42°C</option></select></label>
          </div>
          <div className="heat-ramp" aria-label="Heat grid legend, cooler to hotter" />
          <div className="heat-ramp-labels"><span>{scale === "absolute" ? "20°C" : value(summary?.min, "°C")}</span><span>{scale === "absolute" ? "42°C" : value(summary?.max, "°C")}</span></div>
          <div className="city-layer-toggles" aria-label="Map data layers">
            <label><input type="checkbox" checked={showHeat} onChange={(event) => onLayerChange("heat", event.target.checked)} />Heat grid</label>
            <label><input type="checkbox" checked={showTemperatureStations} onChange={(event) => onLayerChange("temperatureStations", event.target.checked)} />Fresh sensor temperatures ({freshTemps})</label>
            <label><input type="checkbox" checked={showAirStations} onChange={(event) => onLayerChange("airStations", event.target.checked)} />Air quality stations ({activeStations.length})</label>
            <label><input type="checkbox" checked={showWeather} onChange={(event) => onLayerChange("weather", event.target.checked)} />Weather locations</label>
          </div>
          <p className="city-source-note">Grid points requested: {heat?.grid.cells_requested ?? "—"}; distinct model cells: {heat?.grid.distinct_model_cells ?? "—"}. Weather data by Open-Meteo (CC BY 4.0).</p>
        </article>

        <article className="panel city-data-panel air-quality-panel">
          <div className="city-panel-heading">
            <div className="city-panel-title"><Wind size={16} /> Monitoring station air quality</div>
            <span className={`city-feed-status ${stations?.status === "ok" ? "is-live" : ""}`}>{statusText[stations?.status ?? "unavailable"]}</span>
          </div>
          <p className="city-source-note">OpenAQ station readings. AQI is computed per station using the Indian CPCB method; it is not the CPCB-published value or a city-wide average.</p>
          {stations?.error && <p className="city-inline-note" role="status"><CircleHelp size={13} />{stations.status === "not_configured" ? "Add the OpenAQ API key in project environment variables to enable the station feed." : "Using cached data if available; live station refresh may take a little while."}</p>}
          <div className="air-quality-summary">
            <strong>{aqi?.summary.stations_with_aqi ?? 0}<span> stations with valid AQI</span></strong>
            <span>Job: {statusText[aqi?.status ?? "starting"]} {aqi?.status === "computing" ? `(${aqi.progress.done}/${aqi.progress.total})` : ""}</span>
            {aqi?.summary.highest && <span>Highest: {shortStationName(aqi.summary.highest.name)} · {aqi.summary.highest.aqi}</span>}
          </div>
          <div className="city-table-wrap"><table className="city-data-table"><thead><tr><th>Station</th><th>Indian AQI</th><th>PM2.5</th><th>PM10</th><th>Freshness</th></tr></thead><tbody>
            {activeStations.map((station) => {
              const stationAqi = aqis.get(station.id);
              const pm25 = station.readings.find((reading) => reading.parameter === "pm25" && reading.valid);
              const pm10 = station.readings.find((reading) => reading.parameter === "pm10" && reading.valid);
              return <tr key={station.id}><td>{shortStationName(station.name)}<details className="air-station-details"><summary>Station details</summary><div className="air-detail-meta">{station.lat?.toFixed(4)}, {station.lon?.toFixed(4)} · {station.owner ?? "Operator unavailable"} · {station.provider ?? "OpenAQ"}</div><strong>AQI sub-indices</strong>{Object.entries(stationAqi?.sub_indices ?? {}).map(([pollutant, index]) => <div className="air-detail-reading" key={pollutant}><span>{pollutant.toUpperCase()} · {index.average ?? "n/a"} {index.unit ?? ""} · {index.hours_available ?? 0}/{index.window_hours ?? 0}h</span><b>{index.sub_index ?? "n/a"}</b></div>)}<strong>Latest measurements</strong>{station.readings.filter((reading) => reading.valid).map((reading) => <div className="air-detail-reading" key={`${reading.parameter}-${reading.measured_at_utc}`}><span>{reading.display ?? reading.parameter} · {reading.freshness} · {formatCityTime(reading.measured_at_utc)}</span><b>{reading.value} {reading.unit}</b></div>)}</details></td><td><span className="aqi-value" style={{ "--aqi-color": stationAqi?.color ?? "var(--slate)" } as React.CSSProperties}>{stationAqi?.aqi ?? "n/a"}</span>{stationAqi?.category && <small>{stationAqi.category}</small>}</td><td>{pm25 ? `${pm25.value} ${pm25.unit ?? ""}` : "—"}</td><td>{pm10 ? `${pm10.value} ${pm10.unit ?? ""}` : "—"}</td><td>{station.freshness}</td></tr>;
            })}
            {!activeStations.length && <tr><td className="city-table-empty" colSpan={5}>No recently active monitoring stations are available yet.</td></tr>}
          </tbody></table></div>
          <p className="city-source-note">CPCB calculation uses hourly pollutant averages. Requirements and assumptions may differ from the official CPCB feed; location coverage and instrument siting are not independently validated.</p>
        </article>
      </div>
    </section>
  );
}
