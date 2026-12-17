import { NextResponse } from "next/server";
import { simulate } from "@/lib/heat-model";
export async function GET() { return NextResponse.json({ baseline: simulate(), plusTwo: simulate(2, ["P-02"]), plusFour: simulate(4, ["P-02", "W-03"]), plusSix: simulate(6, ["P-01", "P-04", "W-03"]) }); }
