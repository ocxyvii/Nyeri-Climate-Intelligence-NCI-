import { NextResponse } from "next/server";
import { analyticsApiBase } from "@/lib/analytics";

/**
 * Read-only proxy to the NCI analytics service.
 *
 * Only the listed read paths are forwarded, with a fixed set of query
 * parameters. No route here can trigger an analysis: expensive work runs from
 * `nci-analytics` on the command line, never in a request.
 */

const ALLOWED_PATHS = new Set([
  "indicators",
  "baselines",
  "sites",
  "series",
  "summary",
  "anomalies",
  "trends",
  "spi",
  "completeness",
  "freshness",
]);

const ALLOWED_PARAMS = new Set([
  "indicator",
  "site",
  "start",
  "end",
  "limit",
  "scale",
  "variable",
  "category",
  "status",
]);

const CACHE_SECONDS = 300;

export async function GET(
  request: Request,
  context: { params: Promise<{ path?: string[] }> },
) {
  const { path } = await context.params;
  const segments = path ?? [];
  const segment = segments.length === 1 ? segments[0] : undefined;
  if (!segment || !ALLOWED_PATHS.has(segment)) {
    return NextResponse.json(
      { error: "unsupported_analytics_path" },
      { status: 404 },
    );
  }

  const base = analyticsApiBase();
  if (!base) {
    return NextResponse.json(
      {
        error: "analytics_service_not_configured",
        detail: "NCI_CLIMATE_API_URL is not a valid http(s) origin.",
      },
      { status: 503 },
    );
  }

  const incoming = new URL(request.url);
  const outgoing = new URL(`/analytics/${segment}`, base);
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
        "cache-control": `public, max-age=60, s-maxage=${CACHE_SECONDS}, stale-while-revalidate=600`,
      },
    });
  } catch {
    return NextResponse.json(
      {
        error: "analytics_service_unreachable",
        detail: "The analytics service did not answer. No stored result can be shown.",
      },
      { status: 503 },
    );
  }
}
