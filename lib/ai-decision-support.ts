export type AiInfrastructureSnapshot = {
  id: string;
  name: string;
  type: "Power" | "Health" | "Water" | "Transit";
  capacity: number;
  threshold: number;
  dependencies: string[];
  population: number;
  recoveryHours: number;
  status: "operational" | "failed";
};

export type AiDecisionContext = {
  districtName: string;
  tempDelta: number;
  failedNodeIds: string[];
  weather: {
    temperatureC: number;
    apparentTemperatureC: number;
    humidityPct: number;
    windSpeedKmh: number;
    source: string;
  } | null;
  nodes: AiInfrastructureSnapshot[];
  simulation: {
    districtRisk: number;
    riskLevel: "Critical" | "High" | "Moderate" | "Low";
    failedNodes: number;
    affectedPopulation: number;
    criticalInfrastructure: number;
    baselineTemperature: number;
    humidity: number;
    heatRisk: { apparent: number; score: number; level: "Critical" | "High" | "Moderate" | "Low" };
    timeline: Array<{ step: number; nodeId: string; name: string; reason: string }>;
    rankings: Array<{
      id: string;
      name: string;
      type: "Power" | "Health" | "Water" | "Transit";
      risk: number;
      priority: "Immediate" | "High" | "Monitor" | "Routine";
      population: number;
      recoveryHours: number;
    }>;
    assumptions: string;
  } | null;
};

export type AiIncidentInterpretation = {
  tempDelta: number;
  failedNodeIds: string[];
  rationale: string;
  assumptions: string[];
};

export type AiDecisionRequest =
  | { action: "interpret"; incident: string; context: AiDecisionContext }
  | { action: "explain" | "brief"; context: AiDecisionContext }
  | { action: "answer"; question: string; context: AiDecisionContext };
