import { NextResponse } from "next/server";
import { center, heatLevel } from "@/lib/heat-model";
export async function GET() {
  try {
    const url = new URL("https://api.open-meteo.com/v1/forecast");
    url.search = new URLSearchParams({ latitude: String(center.lat), longitude: String(center.lng), current: "temperature_2m,relative_humidity_2m,apparent_temperature,wind_speed_10m", timezone: "auto" }).toString();
    const response = await fetch(url, { next: { revalidate: 900 } });
    if (!response.ok) throw new Error("weather unavailable");
    const data = await response.json(); const c = data.current;
    return NextResponse.json({ temperature: c.temperature_2m, humidity: c.relative_humidity_2m, apparentTemperature: c.apparent_temperature, windSpeed: c.wind_speed_10m, time: c.time, source: "Open-Meteo live", risk: heatLevel(c.apparent_temperature, c.relative_humidity_2m) });
  } catch {
    const temperature = 34; const humidity = 58;
    return NextResponse.json({ temperature, humidity, apparentTemperature: heatLevel(temperature, humidity).apparent, windSpeed: 12, time: new Date().toISOString(), source: "Illustrative fallback · live weather unavailable", risk: heatLevel(temperature, humidity) });
  }
}
