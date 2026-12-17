"use client";

import { useMemo, useState } from "react";
import dynamic from "next/dynamic";
import { Activity, ArrowRight, Check, Clock3, Crosshair, Droplets, Flame, HeartPulse, PlugZap, Radio, ShieldCheck, Sparkles, Waypoints } from "lucide-react";
import type { InfraNode } from "@/lib/api-client";

const HeatCityScene = dynamic(() => import("@/components/heat-city-scene").then((module) => module.HeatCityScene), {
  ssr: false,
  loading: () => <div className="heat-city-scene city-scene-loading" role="status">Building the city model…</div>,
});

type MissionId = "blackout" | "water" | "hospital";
type CascadeEvent = { step: number; nodeId: string; name: string; reason: string };
type Mission = { id: MissionId; title: string; summary: string; target: string; type: InfraNode["type"]; icon: typeof PlugZap };

const missions: Mission[] = [
  { id: "blackout", title: "Grid under pressure", summary: "A substation drops during peak heat.", target: "substation", type: "Power", icon: PlugZap },
  { id: "water", title: "Water on reserve", summary: "Pumping capacity is threatened by a heat surge.", target: "pump", type: "Water", icon: Droplets },
  { id: "hospital", title: "Hospital under pressure", summary: "Protect care services through a compound event.", target: "hospital", type: "Health", icon: HeartPulse },
];

const checkpoints = [
  { day: 1, delta: 1, label: "Heat advisory" },
  { day: 2, delta: 2, label: "Peak demand" },
  { day: 3, delta: 4, label: "Grid stress" },
  { day: 4, delta: 6, label: "Critical heat" },
];

const interventions = [
  { id: "backup", name: "Backup power", detail: "Stage portable generation at critical services.", cost: 2 },
  { id: "water", name: "Water reserves", detail: "Prioritize emergency storage and pumping.", cost: 2 },
  { id: "cooling", name: "Cooling access", detail: "Open public cooling sites near exposed areas.", cost: 1 },
  { id: "hospital", name: "Hospital continuity", detail: "Coordinate critical-care continuity plans.", cost: 3 },
];
const budget = 6;

export function MissionShowcase({
  districtName,
  nodes,
  tempDelta,
  events,
  districtRisk,
  affectedPopulation,
  onScenarioChange,
  onJump,
  onReplay,
}: {
  districtName: string;
  nodes: InfraNode[];
  tempDelta: number;
  events: CascadeEvent[];
  districtRisk: number | null;
  affectedPopulation: number | null;
  onScenarioChange: (tempDelta: number, failed: string[]) => void;
  onJump: (section: "map" | "comparison") => void;
  onReplay: () => void;
}) {
  const [missionId, setMissionId] = useState<MissionId>("blackout");
  const [selectedInterventions, setSelectedInterventions] = useState<string[]>([]);
  const [planSaved, setPlanSaved] = useState(false);
  const mission = missions.find((item) => item.id === missionId) ?? missions[0];
  const checkpoint = checkpoints.findIndex((item) => item.delta === tempDelta);
  const trigger = useMemo(
    () => nodes.find((node) => node.name.toLowerCase().includes(mission.target)) ?? nodes.find((node) => node.type === mission.type),
    [mission, nodes],
  );
  const allocated = interventions.filter((item) => selectedInterventions.includes(item.id)).reduce((sum, item) => sum + item.cost, 0);
  const currentCheckpoint = checkpoints[checkpoint];

  function selectMission(nextMission: Mission) {
    setMissionId(nextMission.id);
    setPlanSaved(false);
    const nextTrigger = nodes.find((node) => node.name.toLowerCase().includes(nextMission.target)) ?? nodes.find((node) => node.type === nextMission.type);
    onScenarioChange(2, nextTrigger ? [nextTrigger.id] : []);
  }

  function selectCheckpoint(index: number) {
    onScenarioChange(checkpoints[index].delta, trigger ? [trigger.id] : []);
  }

  function toggleIntervention(id: string) {
    setPlanSaved(false);
    setSelectedInterventions((current) => {
      if (current.includes(id)) return current.filter((item) => item !== id);
      const option = interventions.find((item) => item.id === id);
      if (!option || allocated + option.cost > budget) return current;
      return [...current, id];
    });
  }

  return (
    <section className="mission-showcase" aria-labelledby="mission-title">
      <div className="mission-topline">
        <div className="mission-kicker"><span className="mission-live-dot" /> INTERACTIVE DEMO <span>/</span> MISSION CONTROL</div>
        <span className="mission-location"><Crosshair size={13} /> {districtName || "Illustrative district"}</span>
      </div>
      <div className="mission-heading">
        <div>
          <h2 id="mission-title">Run a city resilience mission</h2>
          <p>Trigger a real model scenario, follow the cascade, then draft a response plan.</p>
        </div>
        <div className="mission-demo-tag"><Sparkles size={14} /> SAMPLE SCENARIO</div>
      </div>

      <HeatCityScene nodes={nodes} tempDelta={tempDelta} onSelect={() => onJump("map")} />

      <div className="mission-layout">
        <div className="mission-left">
          <div className="mission-section-label"><span>01</span> CHOOSE A MISSION</div>
          <div className="mission-options" role="group" aria-label="Choose a sample mission">
            {missions.map((item) => {
              const Icon = item.icon;
              return (
                <button key={item.id} className={`mission-option ${missionId === item.id ? "selected" : ""}`} aria-pressed={missionId === item.id} onClick={() => selectMission(item)}>
                  <span className="mission-option-icon"><Icon size={16} /></span>
                  <span className="mission-option-copy"><b>{item.title}</b><small>{item.summary}</small></span>
                  {missionId === item.id && <Check className="mission-selected-check" size={15} />}
                </button>
              );
            })}
          </div>

          <div className="mission-time-machine">
            <div className="mission-section-label"><span>02</span> HEATWAVE TIME MACHINE <span className="mission-time-note"><Clock3 size={12} />{currentCheckpoint ? `Checkpoint ${currentCheckpoint.day} of 4` : "Custom heat input"}</span></div>
            <div className="checkpoint-track" role="group" aria-label="Heatwave day checkpoint">
              {checkpoints.map((item, index) => (
                <button key={item.day} className={`checkpoint-button ${checkpoint === index ? "active" : ""}`} onClick={() => selectCheckpoint(index)} aria-pressed={checkpoint === index}>
                  <span>DAY {item.day}</span><b>+{item.delta}°</b><small>{item.label}</small>
                </button>
              ))}
            </div>
            <div className="mission-scenario-line"><Flame size={14} /><span>{mission.summary}</span><b>{trigger?.name ?? "Awaiting infrastructure data"}</b></div>
          </div>
        </div>

        <aside className="response-plan">
          <div className="response-plan-head"><div><div className="mission-section-label"><span>03</span> RESPONSE MARKETPLACE</div><h3>Build a 6-point plan</h3></div><span className="budget-counter">{budget - allocated}<small> / {budget} left</small></span></div>
          <div className="intervention-list" role="group" aria-label="Select response interventions">
            {interventions.map((item) => {
              const checked = selectedInterventions.includes(item.id);
              const locked = !checked && allocated + item.cost > budget;
              return (
                <button key={item.id} className={`intervention-option ${checked ? "chosen" : ""}`} aria-pressed={checked} disabled={locked} onClick={() => toggleIntervention(item.id)}>
                  <span className="intervention-check">{checked && <Check size={12} />}</span>
                  <span className="intervention-copy"><b>{item.name}</b><small>{item.detail}</small></span>
                  <span className="intervention-cost">{item.cost} pt</span>
                </button>
              );
            })}
          </div>
          <button className="save-plan-button" disabled={selectedInterventions.length === 0} onClick={() => setPlanSaved(true)}>
            <ShieldCheck size={15} /> {planSaved ? "Plan saved for this demo" : "Save response plan"} <ArrowRight size={14} />
          </button>
          {planSaved && <p className="plan-confirmation" role="status">{selectedInterventions.length} interventions reserved in this sample plan. This planning layer is illustrative and is not an input to the simulation engine.</p>}
        </aside>
      </div>

      <div className="mission-outcomes">
        <div className="mission-outcome cascade-outcome">
          <div className="outcome-label"><Waypoints size={14} /> DOMINO EFFECT</div>
          <div className="cascade-summary">{events.length ? <><b>{events.length} modeled events</b><span>{events.slice(0, 3).map((event) => event.name).join(" → ")}{events.length > 3 ? " → …" : ""}</span></> : <><b>Ready to trace the cascade</b><span>Choose a mission to send its trigger through the deterministic model.</span></>}</div>
          <button onClick={() => onJump("map")}>Inspect city map <ArrowRight size={13} /></button>
        </div>
        <div className="mission-outcome model-outcome">
          <div className="outcome-label"><Activity size={14} /> MODEL BRIEFING</div>
          <div className="model-briefing">{districtRisk == null ? "Select a mission to calculate current district exposure." : `Model reports ${districtRisk}/100 district risk${affectedPopulation == null ? "" : ` and ${affectedPopulation.toLocaleString()} population exposure`} for this scenario.`}</div>
          <div className="briefing-actions"><button onClick={onReplay} disabled={!events.length}><Radio size={13} /> Replay</button><button onClick={() => onJump("comparison")}>Compare runs <ArrowRight size={13} /></button></div>
        </div>
      </div>
      <p className="mission-disclaimer">Demonstration only · Synthetic infrastructure and population inputs · Response plan allocations are not modeled or operational recommendations.</p>
    </section>
  );
}
