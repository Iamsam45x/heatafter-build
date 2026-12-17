import { NextResponse } from "next/server";
export async function GET() { return NextResponse.json({ status: "ok", service: "HeatAfter simulation API", model: "deterministic illustrative dependency model" }); }
