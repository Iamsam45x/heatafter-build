"use client";
import { useEffect, useMemo, useState } from "react";
import { CircleMarker, MapContainer, TileLayer, Tooltip, Polyline, Popup, Rectangle } from "react-leaflet";
import type { District, InfraNode, LiveInfraNode } from "@/lib/api-client";
import type { AirAqiResponse, AirStation, CityWeatherLocation, HeatCell, HeatMetric } from "@/lib/city-intelligence";
import "leaflet/dist/leaflet.css";
const colors: Record<string, string> = { Power: "#e9b949", Health: "#ef654f", Water: "#46b9aa", Transit: "#8b9aaa" };
const heatStops = ["#2b83ba", "#abdda4", "#ffffbf", "#fdae61", "#d7191c"];
function heatColor(value: number, min: number, max: number) {
  const ratio = Math.max(0, Math.min(0.999, (value - min) / Math.max(0.01, max - min)));
  return heatStops[Math.floor(ratio * heatStops.length)];
}
function shortName(name: string) { return name.replace(", Hyderabad - TSPCB", "").replace(" - TSPCB", ""); }

export function DistrictMap({ nodes, liveNodes, center, onSelect, heatCells = [], heatMetric = "feels_like_c", heatScale = "relative", showHeat = true, showTemperatureStations = false, showAirStations = false, showWeather = false, stations = [], aqiStations = [], weatherLocations = [] }: {
  nodes: InfraNode[];
  liveNodes: LiveInfraNode[];
  center: District["center"];
  onSelect: (node: InfraNode) => void;
  heatCells?: HeatCell[];
  heatMetric?: HeatMetric;
  heatScale?: "relative" | "absolute";
  showHeat?: boolean;
  showTemperatureStations?: boolean;
  showAirStations?: boolean;
  showWeather?: boolean;
  stations?: AirStation[];
  aqiStations?: AirAqiResponse["stations"];
  weatherLocations?: CityWeatherLocation[];
}) {
  const [isReady, setIsReady] = useState(false);
  useEffect(() => { setIsReady(true); }, []);
  const links = useMemo(() => nodes.flatMap((node) => node.dependencies.map((id) => {
    const dependency = nodes.find((item) => item.id === id);
    return dependency ? { from: node, to: dependency } : null;
  }).filter((edge): edge is { from: InfraNode; to: InfraNode } => Boolean(edge))), [nodes]);
  const aqiById = useMemo(() => new Map(aqiStations.map((station) => [station.id, station])), [aqiStations]);
  const heatValues = heatCells.map((cell) => cell[heatMetric]).filter((value): value is number => typeof value === "number");
  const heatMin = heatScale === "absolute" ? 20 : Math.min(...heatValues, 20);
  const heatMax = heatScale === "absolute" ? 42 : Math.max(...heatValues, 42);
  if (!isReady) return <div className="map-loading" role="status">Preparing map…</div>;

  return <MapContainer center={[center.lat, center.lng]} zoom={13} scrollWheelZoom className="district-map">
    <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
    {showHeat && heatCells.map((cell) => {
      const value = cell[heatMetric];
      if (value == null) return null;
      return <Rectangle key={`heat-${cell.id}`} bounds={[[cell.bounds.south, cell.bounds.west], [cell.bounds.north, cell.bounds.east]]} pathOptions={{ color: heatColor(value, heatMin, heatMax), fillColor: heatColor(value, heatMin, heatMax), weight: 0.5, opacity: 0.7, fillOpacity: 0.38 }}><Tooltip>{cell[heatMetric]?.toFixed(1)}°C {heatMetric === "feels_like_c" ? "feels-like" : "air temperature"}<br/>Model grid near {cell.nearest_landmark.name}</Tooltip></Rectangle>;
    })}
    {links.map((edge) => <Polyline key={`${edge.from.id}-${edge.to.id}`} positions={[[edge.from.lat, edge.from.lng], [edge.to.lat, edge.to.lng]]} pathOptions={{ color: edge.from.status === "failed" || edge.to.status === "failed" ? "#db5347" : "#53706f", weight: 1.5, opacity: 0.62, dashArray: "5 5" }} />)}
    {showWeather && weatherLocations.map((location) => <CircleMarker key={`weather-${location.id}`} center={[location.lat, location.lon]} radius={7} pathOptions={{ color: "#f5f1e8", fillColor: "#46b9aa", fillOpacity: 0.9, weight: 2 }}><Tooltip><strong>{location.name}</strong><br/>Model: {location.current.temperature_c ?? "n/a"}°C · feels like {location.current.feels_like_c ?? "n/a"}°C<br/>{location.current.condition ?? "Weather model"}</Tooltip></CircleMarker>)}
    {showTemperatureStations && stations.filter((station) => station.lat != null && station.lon != null).map((station) => {
      const reading = station.readings.find((item) => item.parameter === "temperature" && item.valid && item.age_hours != null && item.age_hours <= 3);
      if (!reading) return null;
      return <CircleMarker key={`temp-${station.id}`} center={[station.lat!, station.lon!]} radius={6} pathOptions={{ color: "#fff", fillColor: "#e9b949", fillOpacity: 1, weight: 2 }}><Tooltip><strong>{shortName(station.name)}</strong><br/>{reading.value}°C measured · {reading.age_hours}h old</Tooltip></CircleMarker>;
    })}
    {showAirStations && stations.filter((station) => station.lat != null && station.lon != null && station.age_hours != null && station.age_hours <= 24).map((station) => {
      const aqi = aqiById.get(station.id);
      return <CircleMarker key={`aqi-${station.id}`} center={[station.lat!, station.lon!]} radius={9} pathOptions={{ color: "#f4f1e8", fillColor: aqi?.color ?? "#8b9aaa", fillOpacity: 0.95, weight: 2 }}><Tooltip><strong>{shortName(station.name)}</strong><br/>Indian AQI: {aqi?.aqi ?? "not computed"} · {aqi?.category ?? "pending"}<br/>Measured station, not an area average</Tooltip><Popup><strong>{shortName(station.name)}</strong><br/>Indian AQI: {aqi?.aqi ?? "n/a"} {aqi?.category ?? ""}<br/>Dominant pollutant: {aqi?.dominant_pollutant ?? "n/a"}<br/>Provider: {station.provider ?? "n/a"}<br/>Operator: {station.owner ?? "n/a"}</Popup></CircleMarker>;
    })}
    {nodes.map((node) => <CircleMarker key={node.id} center={[node.lat, node.lng]} radius={node.status === "failed" ? 9 : 6} pathOptions={{ color: node.status === "failed" ? "#f26b5d" : colors[node.type], fillColor: node.status === "failed" ? "#f26b5d" : colors[node.type], fillOpacity: 0.95, weight: node.status === "failed" ? 3 : 2 }} eventHandlers={{ click: () => onSelect(node) }}><Tooltip><strong>{node.name}</strong><br/>{node.type} · modeled asset</Tooltip></CircleMarker>)}
    {liveNodes.map((node) => <CircleMarker key={node.id} center={[node.lat, node.lng]} radius={4} pathOptions={{ color: colors[node.type], fillColor: colors[node.type], fillOpacity: 0.22, weight: 2, dashArray: "2 2" }}><Tooltip><strong>{node.name}</strong><br/>{node.type} · official GIS feature</Tooltip></CircleMarker>)}
  </MapContainer>;
}
