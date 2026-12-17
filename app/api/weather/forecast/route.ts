import { NextResponse } from "next/server";
import { center, heatLevel } from "@/lib/heat-model";
export async function GET() {
  try {
    const url = new URL("https://api.open-meteo.com/v1/forecast"); url.search = new URLSearchParams({ latitude: String(center.lat), longitude: String(center.lng), hourly: "temperature_2m,relative_humidity_2m,apparent_temperature", forecast_days: "2", timezone: "auto" }).toString();
    const res = await fetch(url, { next: { revalidate: 900 } }); if (!res.ok) throw new Error(); const { hourly } = await res.json();
    return NextResponse.json({ source: "Open-Meteo live", hours: hourly.time.filter((_: string, i: number) => i % 3 === 0).slice(0, 8).map((time: string) => { const i = hourly.time.indexOf(time); const risk = heatLevel(hourly.apparent_temperature[i], hourly.relative_humidity_2m[i]); return { time, temperature: hourly.temperature_2m[i], apparent: hourly.apparent_temperature[i], risk: risk.score, level: risk.level }; }) });
  } catch { return NextResponse.json({ source: "Illustrative fallback", hours: Array.from({ length: 8 }, (_, i) => ({ time: new Date(Date.now() + i * 3 * 3600000).toISOString(), temperature: 31 + Math.sin(i / 7 * Math.PI) * 5, apparent: 34 + Math.sin(i / 7 * Math.PI) * 5, risk: 58 + Math.round(Math.sin(i / 7 * Math.PI) * 20), level: "High" })) }); }
}
