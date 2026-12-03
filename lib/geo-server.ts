/**
 * Server-side access to the NCI geographic reference service.
 *
 * Search and hierarchy reads go through the allowlisted Python service; the
 * browser never queries PostGIS. A failure returns an explicit error so the
 * page can state that search is unavailable rather than showing no result as
 * "not found".
 */

import { analyticsApiBase } from "@/lib/analytics";

export type GeoLevel = "county" | "constituency" | "sub_county" | "ward";

export const LEVEL_LABEL: Record<GeoLevel, string> = {
  county: "County",
  constituency: "Constituency",
  sub_county: "Administrative Sub-County",
  ward: "Electoral Ward",
};

export type GeoSearchItem = {
  id: string;
  level: GeoLevel;
  name: string;
  display_name: string;
  official_name: string;
  code: string | null;
  external_id: string | null;
  area_km2: number | null;
  geometry_status: "published" | "withheld" | "missing";
  geometry_note: string | null;
  parent_display_name: string | null;
  constituency_names: string | null;
  subcounty_id: string | null;
  subcounty_name: string | null;
};

export type SubcountySummary = {
  id: string;
  display_name: string;
  official_name: string;
  geometry_status: "published" | "withheld" | "missing";
  geometry_note: string | null;
  constituency_names: string | null;
  wards: Array<{ id: string; name: string }> | null;
};

async function geoFetch<T>(
  path: string,
  params: Record<string, string>,
): Promise<{ ok: true; data: T } | { ok: false; error: string }> {
  const base = analyticsApiBase();
  if (!base) return { ok: false, error: "The geographic service is not configured on this deployment." };
  const url = new URL(path, base);
  for (const [key, value] of Object.entries(params)) url.searchParams.set(key, value);
  try {
    const response = await fetch(url, {
      headers: { accept: "application/json" },
      next: { revalidate: 0 },
    });
    if (!response.ok) {
      return { ok: false, error: `The geographic service answered HTTP ${response.status}.` };
    }
    return { ok: true, data: (await response.json()) as T };
  } catch {
    return { ok: false, error: "The geographic service did not answer." };
  }
}

export async function searchPlaces(
  query: string,
): Promise<{ items: GeoSearchItem[]; total: number; error: string | null }> {
  const text = query.trim();
  if (text.length < 2) return { items: [], total: 0, error: null };
  const result = await geoFetch<{ items: GeoSearchItem[]; total: number }>("/geo/search", {
    q: text,
    county: "019",
    limit: "30",
  });
  if (!result.ok) return { items: [], total: 0, error: result.error };
  return { items: result.data.items, total: result.data.total, error: null };
}

export async function loadSubcounties(): Promise<{
  items: SubcountySummary[];
  error: string | null;
}> {
  const result = await geoFetch<{ items: SubcountySummary[] }>("/geo/subcounties", {
    county: "019",
  });
  if (!result.ok) return { items: [], error: result.error };
  return { items: result.data.items, error: null };
}

/** Live forecast locations are keyed by the stored technical name. */
export function locationSlug(name: string): string {
  return name.toLowerCase().replaceAll(" ", "-");
}
