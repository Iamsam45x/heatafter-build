import { NextRequest, NextResponse } from "next/server";
import { simulate } from "@/lib/heat-model";
export async function GET(request: NextRequest) { const tempDelta = Number(request.nextUrl.searchParams.get("tempDelta") ?? 0); const failed = request.nextUrl.searchParams.getAll("failed"); return NextResponse.json(simulate(tempDelta, failed).rankings); }
