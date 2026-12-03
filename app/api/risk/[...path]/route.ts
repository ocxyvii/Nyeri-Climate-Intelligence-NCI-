import { NextResponse } from "next/server";
import { riskApiBase } from "@/lib/risk";

/**
 * Read-only proxy for the NCI risk API.
 *
 * Only listed read paths are forwarded, with a fixed parameter allowlist. There
 * is deliberately no proxy for the alert transition route: approval writes must
 * reach the service directly with an operator credential and never inherit a
 * browser session or a public cache.
 */

const ALLOWED_PATHS = new Set([
  "hazards",
  "exposure",
  "vulnerability",
  "methodology",
  "assessments",
  "drought",
  "extremes",
  "agriculture",
  "forecasts",
  "projections",
  "models",
  "predictions",
  "alerts",
  "freshness",
  "coverage",
]);

const ALLOWED_PARAMS = new Set(["site", "hazard", "group", "status", "limit", "model"]);

export async function GET(request: Request, context: { params: Promise<{ path?: string[] }> }) {
  const { path } = await context.params;
  const segments = path ?? [];
  const segment = segments.length === 1 ? segments[0] : undefined;
  if (!segment || !ALLOWED_PATHS.has(segment)) {
    return NextResponse.json({ error: "unsupported_risk_path" }, { status: 404 });
  }

  const base = riskApiBase();
  if (!base) {
    return NextResponse.json(
      { error: "risk_service_not_configured", detail: "NCI_CLIMATE_API_URL is not a valid http(s) origin." },
      { status: 503 },
    );
  }

  const incoming = new URL(request.url);
  const outgoing = new URL(`/risk/${segment}`, base);
  for (const [key, value] of incoming.searchParams.entries()) {
    if (ALLOWED_PARAMS.has(key)) outgoing.searchParams.set(key, value);
  }

  try {
    const response = await fetch(outgoing, {
      headers: { accept: "application/json" },
      next: { revalidate: 300 },
    });
    const body = await response.text();
    return new NextResponse(body, {
      status: response.status,
      headers: {
        "content-type": "application/json",
        "cache-control": "public, max-age=60, s-maxage=300, stale-while-revalidate=600",
      },
    });
  } catch {
    return NextResponse.json(
      { error: "risk_service_unreachable", detail: "The risk service did not answer. No stored result can be shown." },
      { status: 503 },
    );
  }
}
