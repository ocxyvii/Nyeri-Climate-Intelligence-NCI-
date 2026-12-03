import { NextResponse } from "next/server";

import { analyticsApiBase } from "@/lib/analytics";

/**
 * Read-only proxy to the NCI live data service.
 *
 * Only read paths are forwarded, with a fixed parameter allowlist. No route
 * here can start a synchronisation: acquisition runs in the Python worker, on
 * its own schedule, never from a browser request.
 */

const ALLOWED_PATHS = new Set(["providers", "locations", "forecast", "observations"]);

const ALLOWED_PARAMS = new Set([
  "location",
  "product",
  "provider",
  "variable",
  "limit",
  "county",
]);

const CACHE_SECONDS = 60;

export async function GET(
  request: Request,
  context: { params: Promise<{ path?: string[] }> },
) {
  const { path } = await context.params;
  const segments = path ?? [];
  const segment = segments.length === 1 ? segments[0] : undefined;
  if (!segment || !ALLOWED_PATHS.has(segment)) {
    return NextResponse.json({ error: "unsupported_live_path" }, { status: 404 });
  }

  const base = analyticsApiBase();
  if (!base) {
    return NextResponse.json(
      {
        error: "live_service_not_configured",
        detail: "NCI_CLIMATE_API_URL is not a valid http(s) origin.",
      },
      { status: 503 },
    );
  }

  const incoming = new URL(request.url);
  const outgoing = new URL(`/live/${segment}`, base);
  for (const [key, value] of incoming.searchParams.entries()) {
    if (ALLOWED_PARAMS.has(key)) outgoing.searchParams.set(key, value);
  }

  try {
    const response = await fetch(outgoing, {
      headers: { accept: "application/json" },
      next: { revalidate: CACHE_SECONDS },
    });
    const body = await response.text();
    return new NextResponse(body, {
      status: response.status,
      headers: {
        "content-type": "application/json",
        "cache-control": `public, max-age=30, s-maxage=${CACHE_SECONDS}, stale-while-revalidate=120`,
      },
    });
  } catch {
    return NextResponse.json(
      {
        error: "live_service_unreachable",
        detail:
          "The live data service did not answer. No provider value can be shown; the stored historical record is unaffected.",
      },
      { status: 503 },
    );
  }
}
