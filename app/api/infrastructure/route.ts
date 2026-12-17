import { NextResponse } from "next/server";
import { infrastructure } from "@/lib/heat-model";
export async function GET() { return NextResponse.json({ source: "Illustrative synthetic infrastructure dataset", count: infrastructure.length, nodes: infrastructure }); }
