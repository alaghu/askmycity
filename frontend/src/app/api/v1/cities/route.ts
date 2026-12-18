import { NextResponse } from "next/server";
import { listCities } from "@/lib/db";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const cities = listCities();
    return NextResponse.json(cities);
  } catch (err) {
    console.error("Failed to query civic_scorecards:", err);
    return NextResponse.json({ error: "Database error" }, { status: 500 });
  }
}
