"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { Viewer as CesiumViewer } from "cesium";
import { AlertTriangle, Compass, Layers3 } from "lucide-react";
import type { AirAqiResponse, AirStation, CityWeatherLocation, HeatCell, HeatMetric } from "@/lib/city-intelligence";
import type { District, InfraNode, LiveInfraNode } from "@/lib/api-client";
import { createFacadeShader } from "@/lib/facade-shader";
import { shortStationName } from "@/lib/city-intelligence";

const destinations = [
  { name: "Charminar", lat: 17.3616, lon: 78.4747 },
  { name: "Hussain Sagar", lat: 17.4239, lon: 78.4739 },
  { name: "HITEC City", lat: 17.4435, lon: 78.3772 },
  { name: "Financial District", lat: 17.4133, lon: 78.3427 },
  { name: "Golconda Fort", lat: 17.3833, lon: 78.4011 },
];
const heatStops = ["#2b83ba", "#abdda4", "#ffffbf", "#fdae61", "#d7191c"];
const qualitySettings = { Low: 16, Medium: 10, High: 6 } as const;

type Props = {
  center: District["center"];
  nodes: InfraNode[];
  liveNodes: LiveInfraNode[];
  heatCells: HeatCell[];
  heatMetric: HeatMetric;
  heatScale: "relative" | "absolute";
  showHeat: boolean;
  showTemperatureStations: boolean;
  showAirStations: boolean;
  showWeather: boolean;
  stations: AirStation[];
  aqiStations: AirAqiResponse["stations"];
  weatherLocations: CityWeatherLocation[];
  onSelect: (node: InfraNode) => void;
};

function heatColor(value: number, min: number, max: number, Cesium: typeof import("cesium")) {
  const ratio = Math.max(0, Math.min(0.999, (value - min) / Math.max(0.01, max - min)));
  const scaled = ratio * (heatStops.length - 1);
  const lower = Math.floor(scaled);
  const upper = Math.min(heatStops.length - 1, lower + 1);
  return Cesium.Color.lerp(
    Cesium.Color.fromCssColorString(heatStops[lower])!,
    Cesium.Color.fromCssColorString(heatStops[upper])!,
    scaled - lower,
    new Cesium.Color(),
  );
}

export function CesiumCityMap(props: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cesiumRef = useRef<typeof import("cesium") | null>(null);
  const tilesetRef = useRef<import("cesium").Cesium3DTileset | null>(null);
  const [viewer, setViewer] = useState<CesiumViewer | null>(null);
  const [status, setStatus] = useState({ token: "loading", terrain: "loading", buildings: "loading", error: "" });
  const [pickedBuilding, setPickedBuilding] = useState<Record<string, unknown> | null>(null);
  const [pickedStationId, setPickedStationId] = useState<number | null>(null);
  const [facadeOn, setFacadeOn] = useState(false);
  const [strength, setStrength] = useState(0.8);
  const [upAxis, setUpAxis] = useState(2);
  const [debug, setDebug] = useState(false);
  const [quality, setQuality] = useState<keyof typeof qualitySettings>("Medium");
  const aqiById = useMemo(() => new Map(props.aqiStations.map((station) => [station.id, station])), [props.aqiStations]);
  const pickedStation = props.stations.find((station) => station.id === pickedStationId);
  const pickedAqi = pickedStation ? aqiById.get(pickedStation.id) : undefined;
  const values = props.heatCells.map((cell) => cell[props.heatMetric]).filter((value): value is number => typeof value === "number");
  const minimum = props.heatScale === "absolute" ? 20 : Math.min(...values, 20);
  const maximum = props.heatScale === "absolute" ? 42 : Math.max(...values, 42);

  useEffect(() => {
    let cancelled = false;
    let clickHandler: import("cesium").ScreenSpaceEventHandler | null = null;
    let removeGlobeTileListener: (() => void) | null = null;
    let activeViewer: CesiumViewer | null = null;
    async function initialize() {
      if (!containerRef.current) return;
      try {
        const response = await fetch("/api/config/cesium", { cache: "no-store" });
        const config = await response.json() as { configured: boolean; token: string | null };
        if (cancelled) return;
        if (!config.configured || !config.token) {
          setStatus((current) => ({ ...current, token: "missing", error: "Cesium ion token is not configured." }));
          return;
        }
        setStatus((current) => ({ ...current, token: "ready" }));
        (window as Window & { CESIUM_BASE_URL?: string }).CESIUM_BASE_URL = "/cesium/";
        const Cesium = await import("cesium");
        if (cancelled || !containerRef.current) return;
        const probeCanvas = document.createElement("canvas");
        const probeContext = probeCanvas.getContext("webgl2");
        if (!probeContext) {
          setStatus((current) => ({ ...current, error: "This browser could not create a WebGL2 context. Use the 2D map to continue." }));
          return;
        }
        probeContext.getExtension("WEBGL_lose_context")?.loseContext();
        cesiumRef.current = Cesium;
        Cesium.Ion.defaultAccessToken = config.token;
        activeViewer = new Cesium.Viewer(containerRef.current, {
          animation: false,
          timeline: false,
          baseLayerPicker: false,
          geocoder: false,
          homeButton: false,
          sceneModePicker: false,
          navigationHelpButton: false,
          fullscreenButton: false,
          infoBox: false,
          selectionIndicator: false,
          requestRenderMode: false,
          maximumRenderTimeChange: Number.POSITIVE_INFINITY,
        });
        activeViewer.scene.globe.depthTestAgainstTerrain = true;
        removeGlobeTileListener = activeViewer.scene.globe.tileLoadProgressEvent.addEventListener((remaining) => {
          if (remaining === 0 && activeViewer && !activeViewer.isDestroyed()) activeViewer.scene.requestRender();
        });
        activeViewer.imageryLayers.addImageryProvider(new Cesium.UrlTemplateImageryProvider({
          url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
          subdomains: ["a", "b", "c"],
          maximumLevel: 19,
          credit: "© OpenStreetMap contributors",
        }));
        const cityTarget = Cesium.Cartesian3.fromDegrees(props.center.lng, props.center.lat, 0);
        activeViewer.camera.flyToBoundingSphere(new Cesium.BoundingSphere(cityTarget, 100), {
          duration: 0,
          offset: new Cesium.HeadingPitchRange(0, Cesium.Math.toRadians(-38), 6500),
        });
        setViewer(activeViewer);

        Cesium.createWorldTerrainAsync({ requestVertexNormals: true }).then((terrain) => {
          if (cancelled || !activeViewer || activeViewer.isDestroyed()) return;
          activeViewer.terrainProvider = terrain;
          setStatus((current) => ({ ...current, terrain: "ready" }));
          activeViewer.scene.requestRender();
        }).catch((error: unknown) => {
          if (!cancelled) setStatus((current) => ({ ...current, terrain: "error", error: error instanceof Error ? error.message : "Terrain could not load." }));
        });

        Cesium.createOsmBuildingsAsync().then((tileset) => {
          if (cancelled || !activeViewer || activeViewer.isDestroyed()) {
            tileset.destroy();
            return;
          }
          tileset.maximumScreenSpaceError = qualitySettings[quality];
          tileset.dynamicScreenSpaceError = true;
          tileset.style = new Cesium.Cesium3DTileStyle({
            color: {
              conditions: [
                ["${feature['cesium#estimatedHeight']} >= 100", "color('#9cc2ff')"],
                ["${feature['cesium#estimatedHeight']} >= 40", "color('#bfd0ea')"],
                ["${feature['cesium#estimatedHeight']} >= 15", "color('#d8dfea')"],
                ["true", "color('#ece8e0')"],
              ],
            },
          });
          const shader = createFacadeShader(strength, upAxis, debug);
          if (facadeOn) tileset.customShader = shader;
          tilesetRef.current = tileset;
          activeViewer.scene.primitives.add(tileset);
          setStatus((current) => ({ ...current, buildings: "ready" }));
          activeViewer.scene.requestRender();
        }).catch((error: unknown) => {
          if (!cancelled) setStatus((current) => ({ ...current, buildings: "error", error: error instanceof Error ? error.message : "Buildings could not load." }));
        });

        clickHandler = new Cesium.ScreenSpaceEventHandler(activeViewer.scene.canvas);
        clickHandler.setInputAction((event: { position: import("cesium").Cartesian2 }) => {
          const feature = activeViewer?.scene.pick(event.position);
          if (feature instanceof Cesium.Cesium3DTileFeature) {
            const properties: Record<string, unknown> = {};
            feature.getPropertyIds().forEach((id) => { properties[id] = feature.getProperty(id); });
            setPickedBuilding(properties);
          } else {
            setPickedBuilding(null);
          }
        }, Cesium.ScreenSpaceEventType.LEFT_CLICK);
      } catch (error) {
        if (!cancelled) setStatus((current) => ({ ...current, error: error instanceof Error ? error.message : "Cesium could not initialize." }));
      }
    }
    void initialize();
    return () => {
      cancelled = true;
      clickHandler?.destroy();
      removeGlobeTileListener?.();
      if (activeViewer && !activeViewer.isDestroyed()) activeViewer.destroy();
      tilesetRef.current = null;
      cesiumRef.current = null;
      setViewer(null);
    };
  }, [props.center.lat, props.center.lng]);

  useEffect(() => {
    const tileset = tilesetRef.current;
    const Cesium = cesiumRef.current;
    if (!tileset || !Cesium || !viewer || viewer.isDestroyed()) return;
    tileset.maximumScreenSpaceError = qualitySettings[quality];
    tileset.customShader = facadeOn ? createFacadeShader(strength, upAxis, debug) : undefined;
    viewer.scene.requestRender();
  }, [quality, facadeOn, strength, upAxis, debug, viewer]);

  useEffect(() => {
    const Cesium = cesiumRef.current;
    if (!Cesium || !viewer || viewer.isDestroyed()) return;
    const heatSource = new Cesium.CustomDataSource("model-heat-grid");
    const stationSource = new Cesium.CustomDataSource("air-and-temperature-stations");
    const weatherSource = new Cesium.CustomDataSource("neighborhood-weather");
    const infrastructureSource = new Cesium.CustomDataSource("modeled-infrastructure");
    viewer.dataSources.add(heatSource);
    viewer.dataSources.add(stationSource);
    viewer.dataSources.add(weatherSource);
    viewer.dataSources.add(infrastructureSource);

    if (props.showHeat) {
      for (const cell of props.heatCells) {
        const value = cell[props.heatMetric];
        if (value == null) continue;
        heatSource.entities.add({
          id: `heat-${cell.id}`,
          rectangle: {
            coordinates: Cesium.Rectangle.fromDegrees(cell.bounds.west, cell.bounds.south, cell.bounds.east, cell.bounds.north),
            material: heatColor(value, minimum, maximum, Cesium).withAlpha(0.48),
            classificationType: Cesium.ClassificationType.TERRAIN,
          },
        });
      }
    }
    if (props.showTemperatureStations || props.showAirStations) {
      for (const station of props.stations) {
        if (station.lat == null || station.lon == null) continue;
        const temperature = station.readings.find((reading) => reading.parameter === "temperature" && reading.valid && reading.age_hours != null && reading.age_hours <= 3);
        if (props.showTemperatureStations && temperature) {
          stationSource.entities.add({
            id: `temperature-${station.id}`,
            position: Cesium.Cartesian3.fromDegrees(station.lon, station.lat, 25),
            point: { pixelSize: 8, color: Cesium.Color.fromCssColorString("#e9b949")!, outlineColor: Cesium.Color.WHITE, outlineWidth: 2, heightReference: Cesium.HeightReference.RELATIVE_TO_GROUND, disableDepthTestDistance: Number.POSITIVE_INFINITY },
            label: { text: `${temperature.value}°C`, font: "bold 12px sans-serif", fillColor: Cesium.Color.WHITE, outlineColor: Cesium.Color.BLACK, outlineWidth: 3, style: Cesium.LabelStyle.FILL_AND_OUTLINE, pixelOffset: new Cesium.Cartesian2(10, 0), heightReference: Cesium.HeightReference.RELATIVE_TO_GROUND, disableDepthTestDistance: Number.POSITIVE_INFINITY },
          });
        }
        if (props.showAirStations && station.age_hours != null && station.age_hours <= 24) {
          const aqi = aqiById.get(station.id);
          stationSource.entities.add({
            id: `air-${station.id}`,
            name: shortStationName(station.name),
            position: Cesium.Cartesian3.fromDegrees(station.lon, station.lat, 55),
            point: { pixelSize: 14, color: Cesium.Color.fromCssColorString(aqi?.color ?? "#8b9aaa")!, outlineColor: Cesium.Color.WHITE, outlineWidth: 2, heightReference: Cesium.HeightReference.RELATIVE_TO_GROUND, disableDepthTestDistance: Number.POSITIVE_INFINITY },
            label: { text: aqi?.aqi == null ? "n/a" : String(aqi.aqi), font: "bold 12px sans-serif", fillColor: Cesium.Color.WHITE, outlineColor: Cesium.Color.BLACK, outlineWidth: 3, style: Cesium.LabelStyle.FILL_AND_OUTLINE, pixelOffset: new Cesium.Cartesian2(0, -16), heightReference: Cesium.HeightReference.RELATIVE_TO_GROUND, disableDepthTestDistance: Number.POSITIVE_INFINITY },
            description: `Indian AQI: ${aqi?.aqi ?? "not computed"} · ${aqi?.category ?? "pending"}. Measured at a station, not an area average.`,
          });
        }
      }
    }
    if (props.showWeather) {
      for (const location of props.weatherLocations) {
        weatherSource.entities.add({
          id: `weather-${location.id}`,
          name: location.name,
          position: Cesium.Cartesian3.fromDegrees(location.lon, location.lat, 40),
          point: { pixelSize: 9, color: Cesium.Color.fromCssColorString("#46b9aa")!, outlineColor: Cesium.Color.WHITE, outlineWidth: 2, heightReference: Cesium.HeightReference.RELATIVE_TO_GROUND, disableDepthTestDistance: Number.POSITIVE_INFINITY },
          label: { text: `${location.current.feels_like_c ?? "—"}°`, font: "bold 11px sans-serif", fillColor: Cesium.Color.WHITE, outlineColor: Cesium.Color.BLACK, outlineWidth: 3, style: Cesium.LabelStyle.FILL_AND_OUTLINE, pixelOffset: new Cesium.Cartesian2(12, 0), heightReference: Cesium.HeightReference.RELATIVE_TO_GROUND, disableDepthTestDistance: Number.POSITIVE_INFINITY },
          description: `${location.name}: ${location.current.condition ?? "Weather model"}; air ${location.current.temperature_c ?? "n/a"}°C, feels like ${location.current.feels_like_c ?? "n/a"}°C. Model data from Open-Meteo; not a sensor reading.`,
        });
      }
    }
    const nodePositions = new Map(props.nodes.map((node) => [node.id, node]));
    for (const node of props.nodes) {
      const color = node.status === "failed" ? "#ef654f" : node.type === "Power" ? "#e9b949" : node.type === "Water" ? "#46b9aa" : node.type === "Health" ? "#ef654f" : "#8b9aaa";
      infrastructureSource.entities.add({
        id: `infra-${node.id}`,
        name: node.name,
        position: Cesium.Cartesian3.fromDegrees(node.lng, node.lat, 25),
        point: { pixelSize: node.status === "failed" ? 12 : 8, color: Cesium.Color.fromCssColorString(color)!, outlineColor: Cesium.Color.WHITE, outlineWidth: 2, heightReference: Cesium.HeightReference.RELATIVE_TO_GROUND },
        description: `${node.type} · ${node.status} · Model risk ${node.capacity}/100. Synthetic scenario asset, not official facility data.`,
      });
      for (const dependencyId of node.dependencies) {
        const dependency = nodePositions.get(dependencyId);
        if (!dependency) continue;
        infrastructureSource.entities.add({
          polyline: { positions: Cesium.Cartesian3.fromDegreesArray([node.lng, node.lat, dependency.lng, dependency.lat]), width: 1.5, material: Cesium.Color.fromCssColorString(node.status === "failed" || dependency.status === "failed" ? "#ef654f" : "#8b9aaa")!.withAlpha(0.55) },
        });
      }
    }
    for (const node of props.liveNodes) {
      infrastructureSource.entities.add({
        name: node.name,
        position: Cesium.Cartesian3.fromDegrees(node.lng, node.lat, 10),
        point: { pixelSize: 5, color: Cesium.Color.fromCssColorString("#d8dfea")!, outlineColor: Cesium.Color.fromCssColorString("#11191c")!, outlineWidth: 2, heightReference: Cesium.HeightReference.RELATIVE_TO_GROUND },
        description: `${node.type} · Official Telangana GIS point overlay.`,
      });
    }
    const overlayClickHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas);
    overlayClickHandler.setInputAction((event: { position: import("cesium").Cartesian2 }) => {
      const picked = viewer.scene.pick(event.position) as { id?: unknown } | undefined;
      const rawId = picked?.id;
      const entityId = typeof rawId === "string" ? rawId : rawId && typeof rawId === "object" && "id" in rawId ? (rawId as { id?: unknown }).id : null;
      if (typeof entityId !== "string") return;
      if (entityId.startsWith("air-") || entityId.startsWith("temperature-")) {
        setPickedStationId(Number(entityId.replace(/^(air-|temperature-)/, "")));
        setPickedBuilding(null);
      } else if (entityId.startsWith("infra-")) {
        const node = props.nodes.find((item) => item.id === entityId.slice(6));
        if (node) {
          props.onSelect(node);
          setPickedStationId(null);
          setPickedBuilding(null);
        }
      } else {
        setPickedStationId(null);
      }
    }, Cesium.ScreenSpaceEventType.LEFT_CLICK);
    viewer.scene.requestRender();
    return () => {
      overlayClickHandler.destroy();
      if (!viewer.isDestroyed()) {
        viewer.dataSources.remove(heatSource, true);
        viewer.dataSources.remove(stationSource, true);
        viewer.dataSources.remove(weatherSource, true);
        viewer.dataSources.remove(infrastructureSource, true);
      }
    };
  }, [viewer, props.heatCells, props.heatMetric, props.showHeat, props.showTemperatureStations, props.showAirStations, props.showWeather, props.stations, props.weatherLocations, props.nodes, props.liveNodes, aqiById, minimum, maximum]);

  function flyTo(lat: number, lon: number) {
    const Cesium = cesiumRef.current;
    if (Cesium && viewer && !viewer.isDestroyed()) viewer.camera.flyTo({ destination: Cesium.Cartesian3.fromDegrees(lon, lat, 2300), duration: 1.2 });
  }

  return <div className={`cesium-map-shell ${status.error && !viewer ? "has-render-error" : ""}`}>
    <div ref={containerRef} className="cesium-map-canvas" aria-label="Interactive 3D map of Hyderabad" />
    {status.error && !viewer && <div className="cesium-render-fallback" role="alert"><AlertTriangle size={24} /><strong>3D renderer unavailable</strong><span>{status.error.toLowerCase().includes("webgl") ? "This browser could not create a WebGL context. Switch to 2D to keep using the interactive city layers." : "The 3D scene could not initialize. Switch to 2D to continue using the map."}</span></div>}
    <div className="cesium-map-toolbar">
      <div className="cesium-place-list"><span><Compass size={14} /> FLY TO</span>{destinations.map((place) => <button type="button" key={place.name} onClick={() => flyTo(place.lat, place.lon)}>{place.name}</button>)}</div>
      <div className="cesium-style-controls">
        <label><input type="checkbox" checked={facadeOn} onChange={(event) => setFacadeOn(event.target.checked)} /> Procedural facade pattern</label>
        <label>Strength <input aria-label="Facade pattern strength" type="range" min="0" max="1" step="0.05" value={strength} onChange={(event) => setStrength(Number(event.target.value))} /></label>
        <label>Model up-axis <select aria-label="Model up-axis" value={upAxis} onChange={(event) => setUpAxis(Number(event.target.value))}><option value={1}>Y</option><option value={2}>Z</option></select></label>
        <label><input type="checkbox" checked={debug} onChange={(event) => setDebug(event.target.checked)} /> Debug facade walls</label>
        <label>Detail <select value={quality} onChange={(event) => setQuality(event.target.value as keyof typeof qualitySettings)}>{Object.keys(qualitySettings).map((option) => <option key={option}>{option}</option>)}</select></label>
      </div>
    </div>
    <div className="cesium-map-status" role="status">
      <span><Layers3 size={13} /> Terrain: {status.terrain}</span><span>OSM buildings: {status.buildings}</span>
      <small>Terrain and building geometry are streamed by Cesium ion. Facade windows are procedural decoration only, not real building data.</small>
      {status.token === "missing" && <span className="cesium-warning"><AlertTriangle size={13} />Configure CESIUM_ION_TOKEN to enable the 3D scene.</span>}
      {status.error && status.token !== "missing" && <span className="cesium-warning"><AlertTriangle size={13} />{status.error}</span>}
    </div>
    {pickedBuilding && <aside className="cesium-building-info" aria-label="Selected building properties"><button type="button" onClick={() => setPickedBuilding(null)} aria-label="Close building details">×</button><strong>Selected OSM building</strong><p>Properties are from the OpenStreetMap-derived Cesium tileset; estimated fields may not be verified.</p>{Object.entries(pickedBuilding).slice(0, 12).map(([key, value]) => <div key={key}><span>{key}</span><b>{String(value)}</b></div>)}</aside>}
    {pickedStation && <aside className="cesium-building-info" aria-label="Selected monitoring station"><button type="button" onClick={() => setPickedStationId(null)} aria-label="Close station details">×</button><strong>{shortStationName(pickedStation.name)}</strong><p>Hyderabad · {pickedStation.lat?.toFixed(4)}, {pickedStation.lon?.toFixed(4)}<br/>Operator: {pickedStation.owner ?? "n/a"} · Provider: {pickedStation.provider ?? "n/a"}</p><div><span>Indian AQI</span><b>{pickedAqi?.aqi ?? "n/a"} · {pickedAqi?.category ?? "not computed"}</b></div><div><span>Dominant pollutant</span><b>{pickedAqi?.dominant_pollutant ?? "n/a"}</b></div><p>Computed from hourly measurements using the CPCB method; not the published CPCB value.</p><strong>Latest station readings</strong>{pickedStation.readings.filter((reading) => reading.valid).slice(0, 8).map((reading) => <div key={`${reading.parameter}-${reading.measured_at_utc}`}><span>{reading.display ?? reading.parameter}</span><b>{reading.value} {reading.unit}</b></div>)}</aside>}
  </div>;
}
