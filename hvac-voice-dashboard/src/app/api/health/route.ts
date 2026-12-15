import { NextResponse } from "next/server";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_PYTHON_API_URL || "http://localhost:8000";

export async function GET() {
  try {
    const res = await fetch(`${API_BASE_URL}/health`, { cache: "no-store" });
    if (!res.ok) {
      return NextResponse.json(
        { status: "degraded", backendUrl: API_BASE_URL },
        { status: 502 }
      );
    }
    const data = await res.json();
    return NextResponse.json({ status: "ok", backendUrl: API_BASE_URL, data });
  } catch {
    return NextResponse.json(
      { status: "offline", backendUrl: API_BASE_URL },
      { status: 503 }
    );
  }
}