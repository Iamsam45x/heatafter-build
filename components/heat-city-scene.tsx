"use client";

import { Canvas } from "@react-three/fiber";
import { ContactShadows, OrbitControls } from "@react-three/drei";
import { Component, useMemo } from "react";
import type { CSSProperties, ReactNode } from "react";
import type { InfraNode } from "@/lib/api-client";

const palette: Record<InfraNode["type"], string> = {
  Power: "#e9b949",
  Health: "#ef654f",
  Water: "#46b9aa",
  Transit: "#8b9aaa",
};

type CityAsset = {
  node: InfraNode;
  position: [number, number, number];
  size: [number, number, number];
  color: string;
};

function CityBlock({ asset, heat, onSelect }: { asset: CityAsset; heat: number; onSelect: (node: InfraNode) => void }) {
  const impacted = asset.node.status === "failed";
  const accent = impacted ? "#ef654f" : palette[asset.node.type];
  return (
    <group position={asset.position}>
      <mesh position={[0, 0.025, 0]} receiveShadow onClick={(event) => { event.stopPropagation(); onSelect(asset.node); }}>
        <boxGeometry args={[asset.size[0] + 0.17, 0.05, asset.size[2] + 0.17]} />
        <meshStandardMaterial color="#26383a" roughness={0.86} />
      </mesh>
      <mesh position={[0, asset.size[1] / 2 + 0.05, 0]} castShadow receiveShadow onClick={(event) => { event.stopPropagation(); onSelect(asset.node); }}>
        <boxGeometry args={asset.size} />
        <meshStandardMaterial color={impacted ? "#55342e" : "#344347"} roughness={0.68} metalness={0.12} emissive={accent} emissiveIntensity={impacted ? 0.38 : 0.045 + heat * 0.018} />
      </mesh>
      <mesh position={[0, asset.size[1] + 0.12, 0]}>
        <boxGeometry args={[asset.size[0] * 0.62, 0.055, asset.size[2] * 0.62]} />
        <meshBasicMaterial color={accent} transparent opacity={impacted ? 0.95 : 0.46 + heat * 0.035} />
      </mesh>
      {asset.node.type === "Power" && <mesh position={[0, asset.size[1] + 0.27, 0]}>
        <boxGeometry args={[0.035, 0.3, 0.035]} />
        <meshBasicMaterial color={accent} />
      </mesh>}
    </group>
  );
}

class CanvasErrorBoundary extends Component<{ fallback: ReactNode; children: ReactNode }, { hasError: boolean }> {
  state = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  render() {
    return this.state.hasError ? this.props.fallback : this.props.children;
  }
}

function CityScene({ nodes, tempDelta, onSelect }: { nodes: InfraNode[]; tempDelta: number; onSelect: (node: InfraNode) => void }) {
  const assets = useMemo<CityAsset[]>(() => {
    if (!nodes.length) return [];
    const latitudes = nodes.map((node) => node.lat);
    const longitudes = nodes.map((node) => node.lng);
    const minLat = Math.min(...latitudes); const maxLat = Math.max(...latitudes);
    const minLng = Math.min(...longitudes); const maxLng = Math.max(...longitudes);
    const latRange = maxLat - minLat || 1; const lngRange = maxLng - minLng || 1;
    return nodes.map((node, index) => {
      const x = ((node.lng - minLng) / lngRange - 0.5) * 8.2;
      const z = -((node.lat - minLat) / latRange - 0.5) * 4.4;
      const footprint = node.type === "Health" ? 0.52 : node.type === "Transit" ? 0.38 : 0.44;
      const height = 0.52 + (node.capacity / 100) * 1.15 + (index % 3) * 0.13;
      return { node, position: [x, 0, z], size: [footprint, height, footprint] as [number, number, number], color: palette[node.type] };
    });
  }, [nodes]);
  const failedCount = nodes.filter((node) => node.status === "failed").length;
  const fallbackScene = <div className="city-css-fallback" aria-hidden="true"><div className="city-css-ground">{assets.map((asset) => <div key={asset.node.id} className={`city-css-building ${asset.node.status === "failed" ? "impacted" : ""}`} style={{ left: `${(asset.position[0] + 4.1) * 9}%`, top: `${(asset.position[2] + 2.2) * 17}%`, "--tower-height": `${Math.round(asset.size[1] * 34)}px`, "--tower-color": asset.color } as CSSProperties}><i /><b /><span /></div>)}</div></div>;

  return (
    <div className="heat-city-scene" role="img" aria-label={`Interactive 3D schematic of ${nodes.length} infrastructure assets. ${failedCount} impacted. Drag to orbit and scroll to zoom.`}>
      <CanvasErrorBoundary fallback={fallbackScene}><Canvas shadows dpr={[1, 1.5]} camera={{ position: [9, 8, 10], fov: 38 }} gl={{ alpha: false, antialias: true }}>
        <color attach="background" args={["#10191d"]} />
        <fog attach="fog" args={["#10191d", 14, 27]} />
        <ambientLight intensity={0.8} />
        <directionalLight position={[5, 10, 6]} intensity={2.1} castShadow shadow-mapSize-width={1024} shadow-mapSize-height={1024} />
        <pointLight position={[-5, 3, -2]} color="#46b9aa" intensity={11} distance={16} />
        <pointLight position={[4, 2, 4]} color="#e9b949" intensity={heatIntensity(tempDelta)} distance={11} />
        <group position={[0, -0.12, 0]}>
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.04, 0]} receiveShadow>
            <planeGeometry args={[15, 10]} />
            <meshStandardMaterial color="#182528" roughness={0.92} />
          </mesh>
          <gridHelper args={[15, 30, "#344447", "#263538"]} position={[0, -0.005, 0]} />
          {assets.map((asset) => <CityBlock key={asset.node.id} asset={asset} heat={tempDelta} onSelect={onSelect} />)}
          {assets.length === 0 && <mesh position={[0, 0.6, 0]}><boxGeometry args={[1.2, 1.2, 1.2]} /><meshStandardMaterial color="#344347" /></mesh>}
        </group>
        <ContactShadows position={[0, -0.025, 0]} opacity={0.3} scale={15} blur={2.4} far={5} />
        <OrbitControls enablePan={false} minDistance={7} maxDistance={18} minPolarAngle={0.35} maxPolarAngle={1.4} autoRotate autoRotateSpeed={0.32} />
      </Canvas></CanvasErrorBoundary>
      <div className="city-scene-overlay" aria-hidden="true"><span><i className="city-scene-live" /> LIVE CITY MODEL</span><b>HEAT LOAD <strong>+{tempDelta}°C</strong></b></div>
      <div className="city-scene-footer"><span>{nodes.length} modeled assets</span><span>{failedCount} impacted</span><span>Drag to explore</span></div>
    </div>
  );
}

function heatIntensity(tempDelta: number) {
  return 3 + tempDelta * 1.1;
}

export function HeatCityScene({ nodes, tempDelta, onSelect }: { nodes: InfraNode[]; tempDelta: number; onSelect: (node: InfraNode) => void }) {
  return <CityScene nodes={nodes} tempDelta={tempDelta} onSelect={onSelect} />;
}
