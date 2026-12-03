import { NextResponse } from "next/server";
import { analyticsApiBase } from "@/lib/analytics";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import { attribution } from "@/lib/map-style";
import type { AdministrativeLevel } from "@/lib/geo";

/**
 * Validated administrative boundaries.
 *
 * Preferred source is the NCI geographic service, which reads the project
 * database that has the boundaries loaded. The Supabase view remains a fallback
 * for a hosted deployment. If neither answers, the response is a 503 and the
 * map shows an error rather than placeholder geography.
 */

const LEVELS: AdministrativeLevel[] = ["county", "constituency", "ward"];
const CACHE_SECONDS = 600;

type GeoArea = {
  id: string;
  county_code: string;
  parent_id: string | null;
  level: AdministrativeLevel;
  name: string;
  official_name?: string | null;
  display_name?: string | null;
  subcounty_name?: string | null;
  geometry_status?: string | null;
  code: string | null;
  external_id: string | null;
  area_km2: string | number | null;
  overlap_share: string | number | null;
  boundary_version_id: string | null;
  geometry: unknown;
};

function toCollection(items: GeoArea[], level: AdministrativeLevel, countyCode: string) {
  const features = items
    .filter((row) => row.geometry)
    .map((row) => {
      const geometry =
        typeof row.geometry === "string" ? (JSON.parse(row.geometry) as unknown) : row.geometry;
      return {
        type: "Feature" as const,
        id: row.id,
        properties: {
          id: row.id,
          county_code: row.county_code,
          parent_id: row.parent_id,
          level: row.level,
          name: row.name,
          official_name: row.official_name ?? null,
          display_name: row.display_name ?? row.name,
          subcounty_name: row.subcounty_name ?? null,
          geometry_status: (row.geometry_status as "published" | "withheld" | "missing" | null) ?? null,
          code: row.code,
          external_id: row.external_id,
          area_km2: row.area_km2 === null ? null : Number(row.area_km2),
          overlap_share: row.overlap_share === null ? null : Number(row.overlap_share),
        },
        geometry,
      };
    });

  return {
    type: "FeatureCollection" as const,
    features,
    meta: {
      countyCode,
      level,
      count: features.length,
      boundaryVersion: items[0]?.boundary_version_id ?? null,
      attribution: attribution.boundaries,
    },
  };
}

export async function GET(request: Request) {
  const url = new URL(request.url);
  const level = (url.searchParams.get("level") ?? "ward") as AdministrativeLevel;
  const countyCode = url.searchParams.get("county") ?? "019";

  if (!LEVELS.includes(level)) {
    return NextResponse.json(
      { error: "invalid_level", detail: `level must be one of ${LEVELS.join(", ")}` },
      { status: 422 },
    );
  }
  if (!/^[0-9]{3}$/.test(countyCode)) {
    return NextResponse.json(
      { error: "invalid_county", detail: "county must be a three-digit county code" },
      { status: 422 },
    );
  }

  const base = analyticsApiBase();
  if (base) {
    try {
      const target = new URL("/geo/areas", base);
      target.searchParams.set("level", level);
      target.searchParams.set("county", countyCode);
      target.searchParams.set("include_geometry", "true");
      target.searchParams.set("limit", "500");
      const response = await fetch(target, {
        headers: { accept: "application/json" },
        next: { revalidate: CACHE_SECONDS },
      });
      if (response.ok) {
        const body = (await response.json()) as { items?: GeoArea[] };
        return NextResponse.json(toCollection(body.items ?? [], level, countyCode), {
          headers: { "cache-control": "public, max-age=120, s-maxage=600, stale-while-revalidate=3600" },
        });
      }
    } catch {
      // Fall through to the hosted datastore.
    }
  }

  let supabase;
  try {
    supabase = await createSupabaseServerClient();
  } catch {
    return NextResponse.json(
      {
        error: "geography_not_available",
        detail:
          "No geographic service answered and Supabase is not configured, so no boundary can be shown.",
      },
      { status: 503 },
    );
  }

  const { data, error } = await supabase
    .from("map_admin_areas")
    .select(
      "id, county_id, county_code, parent_id, level, name, official_name, display_name, subcounty_name, geometry_status, code, external_id, area_km2, overlap_share, boundary_version_id, geometry",
    )
    .eq("level", level)
    .eq("county_code", countyCode)
    .order("name", { ascending: true })
    .limit(500);

  if (error) {
    const notMigrated =
      error.code === "PGRST205" ||
      error.code === "42P01" ||
      /schema cache|does not exist/i.test(error.message);
    return NextResponse.json(
      {
        error: notMigrated ? "geography_not_loaded" : "geography_query_failed",
        detail: notMigrated
          ? "The geospatial migrations have not been applied to this database, so no boundary is available."
          : "The geographic datastore could not be queried.",
      },
      { status: 503 },
    );
  }

  return NextResponse.json(toCollection((data ?? []) as GeoArea[], level, countyCode));
}
