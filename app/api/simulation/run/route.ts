import { NextRequest, NextResponse } from "next/server";
import { infrastructure, simulate } from "@/lib/heat-model";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    if (!body || typeof body !== "object" || Array.isArray(body)) {
      return NextResponse.json({ error: "Invalid scenario inputs" }, { status: 400 });
    }
    const tempDelta = body.tempDelta;
    const failed = body.failed;
    const knownIds = new Set(infrastructure.map((node) => node.id));
    if (
      typeof tempDelta !== "number" || !Number.isInteger(tempDelta) || tempDelta < 0 || tempDelta > 6 ||
      !Array.isArray(failed) || failed.length > 1 ||
      failed.some((id: unknown) => typeof id !== "string" || !knownIds.has(id))
    ) {
      return NextResponse.json({ error: "Invalid scenario inputs" }, { status: 400 });
    }
    return NextResponse.json({
      ...simulate(tempDelta, failed as string[]),
      tempDelta,
      assumptions: "Deterministic illustrative model. Dependency thresholds, capacities and population estimates are synthetic, not operational predictions.",
    });
  } catch {
    return NextResponse.json({ error: "Request body must be valid JSON" }, { status: 400 });
  }
}
