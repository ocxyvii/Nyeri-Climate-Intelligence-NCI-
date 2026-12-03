import { NextResponse } from "next/server";

import { analyticsApiBase } from "@/lib/analytics";
import { attribution } from "@/lib/map-style";
import type { AdministrativeLevel } from "@/lib/geo";

/**
 * GeoJSON export of validated administrative boundaries.
 *
 * Geometry comes from the same service that draws the map, so an export cannot
 * diverge from what is displayed. Public boundaries are CC-licensed; the
 * attribution is embedded in the FeatureCollection.
 */

const LEVELS: AdministrativeLevel[] = ["county", "constituency", "ward"];

type Area = {
  id: string;
  county_code: string;
  parent_id: string | null;
  level: AdministrativeLevel;
  name: string;
  code: string | null;
  external_id: string | null;
  area_km2: string | number | null;
  overlap_share: string | number | null;
  boundary_version_id: string | null;
  geometry: unknown;
};

export async function GET(request: Request) {
  const url = new URL(request.url);
  const level = (url.searchParams.get("level") ?? "ward") as AdministrativeLevel;
  const county = url.searchParams.get("county") ?? "019";

  if (!LEVELS.includes(level)) {
    return NextResponse.json({ error: "invalid_level" }, { status: 422 });
  }
  if (!/^[0-9]{3}$/.test(county)) {
    return NextResponse.json({ error: "invalid_county" }, { status: 422 });
  }

  const base = analyticsApiBase();
  if (!base) {
    return NextResponse.json({ error: "geo_service_not_configured" }, { status: 503 });
  }

  try {
    const target = new URL("/geo/areas", base);
    target.searchParams.set("level", level);
    target.searchParams.set("county", county);
    target.searchParams.set("include_geometry", "true");
    target.searchParams.set("limit", "500");
    const response = await fetch(target, { headers: { accept: "application/json" }, next: { revalidate: 600 } });
    if (!response.ok) throw new Error(`geo_${response.status}`);
    const body = (await response.json()) as { items?: Area[] };

    const collection = {
      type: "FeatureCollection" as const,
      name: `nci-nyeri-${level}`,
      attribution: `${attribution.boundaries}. Generalised for display; area and statistics use the unmodified analytical geometry.`,
      features: (body.items ?? [])
        .filter((area) => area.geometry)
        .map((area) => ({
          type: "Feature" as const,
          id: area.id,
          properties: {
            name: area.name,
            level: area.level,
            county_code: area.county_code,
            parent_id: area.parent_id,
            external_id: area.external_id,
            area_km2: area.area_km2 === null ? null : Number(area.area_km2),
            overlap_share: area.overlap_share === null ? null : Number(area.overlap_share),
            boundary_version_id: area.boundary_version_id,
          },
          geometry: typeof area.geometry === "string" ? JSON.parse(area.geometry) : area.geometry,
        })),
    };

    return new NextResponse(JSON.stringify(collection), {
      headers: {
        "content-type": "application/geo+json; charset=utf-8",
        "content-disposition": `attachment; filename="nci-nyeri-${level}.geojson"`,
        "cache-control": "public, max-age=300, s-maxage=600",
      },
    });
  } catch {
    return NextResponse.json(
      { error: "geography_unavailable", detail: "No validated boundary was returned; no export was generated." },
      { status: 503 },
    );
  }
}
