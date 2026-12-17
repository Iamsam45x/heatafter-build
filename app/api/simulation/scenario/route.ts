import { NextRequest, NextResponse } from "next/server";
import { simulate } from "@/lib/heat-model";
export async function POST(request: NextRequest) { const { tempDelta = 0, failed = [] } = await request.json(); return NextResponse.json(simulate(Number(tempDelta), Array.isArray(failed) ? failed : [])); }
