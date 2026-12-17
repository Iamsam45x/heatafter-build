"use client";
import { useEffect, useMemo, useState } from "react";
import { CircleMarker, MapContainer, TileLayer, Tooltip, Polyline } from "react-leaflet";
import type { District, InfraNode, LiveInfraNode } from "@/lib/api-client";
import "leaflet/dist/leaflet.css";
const colors: Record<string, string> = { Power: "#e9b949", Health: "#ef654f", Water: "#46b9aa", Transit: "#8b9aaa" };
export function DistrictMap({ nodes, liveNodes, center, onSelect }: { nodes: InfraNode[]; liveNodes: LiveInfraNode[]; center: District["center"]; onSelect: (node: InfraNode) => void }) {
  const [isReady, setIsReady] = useState(false);

  useEffect(() => {
    setIsReady(true);
  }, []);

  const links = useMemo(() => nodes.flatMap((node) => node.dependencies.map((id) => { const dependency = nodes.find((item) => item.id === id); return dependency ? { from: node, to: dependency } : null; }).filter((edge): edge is { from: InfraNode; to: InfraNode } => Boolean(edge))), [nodes]);

  if (!isReady) {
    return <div className="map-loading" role="status">Preparing map…</div>;
  }

  return <MapContainer center={[center.lat, center.lng]} zoom={13} scrollWheelZoom className="district-map"><TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/>{links.map((edge) => <Polyline key={`${edge.from.id}-${edge.to.id}`} positions={[[edge.from.lat, edge.from.lng], [edge.to.lat, edge.to.lng]]} pathOptions={{ color: edge.from.status === "failed" || edge.to.status === "failed" ? "#db5347" : "#53706f", weight: 1.5, opacity: 0.62, dashArray: "5 5" }} />)}{nodes.map((node) => <CircleMarker key={node.id} center={[node.lat, node.lng]} radius={node.status === "failed" ? 9 : 6} pathOptions={{ color: node.status === "failed" ? "#f26b5d" : colors[node.type], fillColor: node.status === "failed" ? "#f26b5d" : colors[node.type], fillOpacity: 0.95, weight: node.status === "failed" ? 3 : 2 }} eventHandlers={{ click: () => onSelect(node) }}><Tooltip><strong>{node.name}</strong><br/>{node.type} · modeled asset</Tooltip></CircleMarker>)}{liveNodes.map((node) => <CircleMarker key={node.id} center={[node.lat, node.lng]} radius={4} pathOptions={{ color: colors[node.type], fillColor: colors[node.type], fillOpacity: 0.22, weight: 2, dashArray: "2 2" }}><Tooltip><strong>{node.name}</strong><br/>{node.type} · OpenStreetMap mapped feature</Tooltip></CircleMarker>)}</MapContainer>;
}
