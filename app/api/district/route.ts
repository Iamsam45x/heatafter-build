import { NextResponse } from "next/server";
import { center, infrastructure } from "@/lib/heat-model";
export async function GET() { return NextResponse.json({ name: "Central Chicago illustrative district", center, source: "Prepared illustrative geography; not verified municipal data", assumptions: "All infrastructure status, capacity, population served, dependencies and recovery estimates are synthetic scenario inputs." }); }
