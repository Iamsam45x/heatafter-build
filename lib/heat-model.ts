export type InfraType = "Power" | "Health" | "Water" | "Transit";
export type InfraNode = { id: string; name: string; type: InfraType; lat: number; lng: number; capacity: number; threshold: number; dependencies: string[]; population: number; recoveryHours: number; status: "operational" | "failed" };

const seeds: Array<[string, InfraType, number, number, number, number, string[]]> = [
  ["North Grid Substation", "Power", 41.916, -87.676, 86, 0.35, []], ["West Loop Substation", "Power", 41.883, -87.653, 92, 0.3, []], ["Lakefront Switching Station", "Power", 41.902, -87.626, 78, 0.4, []], ["South Grid Substation", "Power", 41.858, -87.637, 81, 0.35, []], ["River North Feeder", "Power", 41.895, -87.644, 72, 0.4, ["P-02"]], ["Lincoln Park Feeder", "Power", 41.922, -87.652, 68, 0.4, ["P-01"]],
  ["Mercy General Hospital", "Health", 41.889, -87.635, 91, 0.3, ["P-02", "W-01"]], ["Northside Medical Center", "Health", 41.914, -87.665, 83, 0.35, ["P-01", "W-02"]], ["South Shore Clinic", "Health", 41.866, -87.625, 67, 0.4, ["P-04", "W-01"]], ["Central Cooling Shelter", "Health", 41.9, -87.661, 75, 0.35, ["P-05"]], ["Children's Emergency Campus", "Health", 41.908, -87.64, 88, 0.3, ["P-03", "W-01"]],
  ["North Water Treatment", "Water", 41.93, -87.69, 90, 0.3, ["P-01"]], ["Central Pump Station", "Water", 41.895, -87.674, 77, 0.35, ["P-02"]], ["Lakefront Intake", "Water", 41.91, -87.615, 94, 0.25, ["P-03"]], ["South Reservoir", "Water", 41.855, -87.66, 82, 0.35, ["P-04"]], ["West Distribution Hub", "Water", 41.878, -87.69, 70, 0.4, ["W-02"]], ["North Pressure Zone", "Water", 41.924, -87.638, 73, 0.4, ["W-03", "P-06"]],
  ["Union Transit Hub", "Transit", 41.878, -87.64, 89, 0.35, ["P-02"]], ["North Avenue Interchange", "Transit", 41.91, -87.67, 79, 0.4, ["P-01"]], ["Lake Street Station", "Transit", 41.885, -87.63, 84, 0.35, ["P-03"]], ["South Loop Junction", "Transit", 41.869, -87.642, 71, 0.4, ["P-04"]], ["West Market Road", "Transit", 41.89, -87.685, 66, 0.45, []], ["Lakefront Corridor", "Transit", 41.916, -87.621, 76, 0.4, []], ["Civic Center Exchange", "Transit", 41.883, -87.672, 81, 0.35, ["P-05"]], ["Harbor Link", "Transit", 41.86, -87.615, 64, 0.45, ["P-04"]], ["Old Town Junction", "Transit", 41.902, -87.656, 74, 0.4, ["P-06"]], ["Westside Relief Road", "Transit", 41.867, -87.69, 59, 0.45, []], ["Grand Avenue Transfer", "Transit", 41.895, -87.62, 78, 0.35, ["P-03"]], ["Midtown Emergency Route", "Transit", 41.908, -87.684, 63, 0.4, ["P-01"]], ["Canal Street Bridge", "Transit", 41.872, -87.66, 69, 0.4, ["P-02"]],
];
const prefix: Record<InfraType, string> = { Power: "P", Health: "H", Water: "W", Transit: "T" };
export const infrastructure: InfraNode[] = seeds.map(([name, type, lat, lng, capacity, threshold, dependencies], i) => ({ id: `${prefix[type]}-${String(seeds.slice(0, i).filter((s) => s[1] === type).length + 1).padStart(2, "0")}`, name, type, lat, lng, capacity, threshold, dependencies, population: Math.round(capacity * (type === "Health" ? 190 : type === "Water" ? 680 : type === "Transit" ? 340 : 110)), recoveryHours: type === "Power" ? 8 : type === "Health" ? 12 : type === "Water" ? 18 : 5, status: "operational" }));
export const center = { lat: 41.892, lng: -87.655 };
export type Weather = { temperature: number; humidity: number; apparentTemperature: number; windSpeed: number; source: string; time: string };
export function heatLevel(temp: number, humidity: number) {
  const apparent = temp + Math.max(0, (humidity - 40) * 0.08) + Math.max(0, temp - 27) * 0.12;
  const score = Math.max(0, Math.min(100, Math.round((apparent - 22) * 5 + humidity * 0.12)));
  return { apparent: Math.round(apparent * 10) / 10, score, level: score >= 75 ? "Critical" : score >= 55 ? "High" : score >= 32 ? "Moderate" : "Low" };
}
export function simulate(tempDelta = 0, failed: string[] = []) {
  const nodeState = new Map(infrastructure.map((n) => [n.id, { ...n, status: failed.includes(n.id) ? "failed" as const : "operational" as const }]));
  const timeline: Array<{ step: number; nodeId: string; name: string; reason: string }> = [];
  failed.forEach((id) => { const n = nodeState.get(id); if (n) timeline.push({ step: timeline.length + 1, nodeId: id, name: n.name, reason: "Manual scenario trigger" }); });
  let changed = true;
  while (changed) {
    changed = false;
    for (const n of infrastructure) {
      const current = nodeState.get(n.id)!;
      if (current.status === "failed") continue;
      const downDeps = n.dependencies.filter((id) => nodeState.get(id)?.status === "failed").length;
      const heatStress = Math.max(0, tempDelta) * (n.type === "Health" ? 0.035 : n.type === "Power" ? 0.025 : 0.012);
      const effectiveCapacity = n.capacity / 100 - heatStress;
      if ((n.dependencies.length > 0 && downDeps / n.dependencies.length >= n.threshold) || effectiveCapacity <= 0.35) {
        nodeState.set(n.id, { ...current, status: "failed" });
        timeline.push({ step: timeline.length + 1, nodeId: n.id, name: n.name, reason: downDeps ? downDeps > 1 ? `${downDeps} upstream dependencies unavailable` : "1 upstream dependency unavailable" : `Heat load +${tempDelta}°C exceeds capacity threshold` });
        changed = true;
      }
    }
  }
  const nodes = [...nodeState.values()];
  const failedNodes = nodes.filter((n) => n.status === "failed");
  const affectedPopulation = failedNodes.reduce((sum, n) => sum + n.population, 0);
  const critical = failedNodes.filter((n) => n.type === "Health" || n.type === "Power").length;
  const score = Math.min(100, Math.round((failedNodes.length / nodes.length) * 58 + Math.min(30, affectedPopulation / 5000) + tempDelta * 2.2));
  const rankings = nodes.map((n) => {
    const depFailures = n.dependencies.filter((id) => nodeState.get(id)?.status === "failed").length;
    const nodeScore = Math.min(100, Math.round((n.status === "failed" ? 55 : 18) + depFailures * 16 + tempDelta * 3 + (n.type === "Health" ? 13 : 0)));
    return { ...n, risk: nodeScore, priority: nodeScore >= 75 ? "Immediate" : nodeScore >= 52 ? "High" : nodeScore >= 32 ? "Monitor" : "Routine" };
  }).sort((a, b) => b.risk - a.risk);
  return { nodes, failedNodes: failedNodes.length, affectedPopulation, criticalInfrastructure: critical, districtRisk: score, riskLevel: score >= 70 ? "Critical" : score >= 48 ? "High" : score >= 25 ? "Moderate" : "Low", rankings, timeline };
}
