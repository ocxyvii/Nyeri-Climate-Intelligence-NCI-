import { NextResponse } from "next/server";

import { analyticsApiBase } from "@/lib/analytics";

/**
 * Lightweight location register for the public selector.
 *
 * Boundaries are deliberately excluded: the selector needs names and parent
 * relationships, not geometry. The map has its own boundary route. The
 * geographic service is the only source; if it is unavailable the selector
 * says so rather than inventing administrative units.
 */

type Area = {
  id: string;
  level: "county" | "constituency" | "sub_county" | "ward";
  name: string;
  display_name?: string | null;
  official_name?: string | null;
  parent_id?: string | null;
  parent_display_name?: string | null;
  subcounty_name?: string | null;
  geometry_status?: string | null;
  code?: string | null;
};

type Subcounty = {
  id: string;
  display_name: string;
  official_name: string;
  constituency_names: string | null;
  geometry_status: string | null;
};

export type PlaceOption = {
  id: string;
  level: Area["level"];
  label: string;
  parent: string | null;
  site: string;
  geometryStatus: string | null;
};

function normaliseSite(name: string | null | undefined, sites: string[]): string {
  if (!name) return sites[0] ?? "Kieni";
  const key = (value: string) => {
    const compact = value.toLowerCase().replaceAll(/[^a-z]/g, "");
    // The source spells the constituency "Mukurweni" and the administrative
    // register spells it "Mukurwe-ini". They are the same monitoring point.
    return compact.startsWith("mukurwe") ? "mukurweni" : compact;
  };
  return sites.find((site) => key(site) === key(name)) ?? sites[0] ?? "Kieni";
}

export async function GET() {
  const base = analyticsApiBase();
  if (!base) {
    return NextResponse.json(
      { error: "geography_not_configured", detail: "The geographic service is not configured." },
      { status: 503 },
    );
  }

  try {
    const [areasResponse, subcountiesResponse] = await Promise.all([
      fetch(new URL("/geo/areas?county=019&limit=500&include_geometry=false", base), {
        headers: { accept: "application/json" },
        next: { revalidate: 600 },
      }),
      fetch(new URL("/geo/subcounties?county=019", base), {
        headers: { accept: "application/json" },
        next: { revalidate: 600 },
      }),
    ]);
    if (!areasResponse.ok) {
      return NextResponse.json(
        { error: "geography_unavailable", detail: `Geographic service answered HTTP ${areasResponse.status}.` },
        { status: 503 },
      );
    }
    const areas = ((await areasResponse.json()) as { items?: Area[] }).items ?? [];
    const subcounties = subcountiesResponse.ok
      ? (((await subcountiesResponse.json()) as { items?: Subcounty[] }).items ?? [])
      : [];
    const sites = areas.filter((area) => area.level === "constituency").map((area) => area.name);
    const fallbackSites = sites.length > 0 ? sites : ["Kieni", "Mathira", "Mukurweni", "Nyeri Town", "Othaya", "Tetu"];
    const subcountyById = new Map(subcounties.map((row) => [row.id, row]));

    const options: PlaceOption[] = [];
    for (const area of areas) {
      if (!["county", "constituency", "sub_county", "ward"].includes(area.level)) continue;
      const label = area.level === "county" ? `${area.display_name || area.name} County` : area.display_name || area.name;
      let parent: string | null = area.parent_display_name ?? null;
      let site: string = fallbackSites[0] ?? "Kieni";
      if (area.level === "constituency") site = normaliseSite(area.name, fallbackSites);
      if (area.level === "ward") site = normaliseSite(area.parent_display_name, fallbackSites);
      if (area.level === "sub_county") {
        const record = subcountyById.get(area.id);
        const constituency = record?.constituency_names?.split(",")[0]?.trim() ?? null;
        parent = constituency;
        site = normaliseSite(constituency, fallbackSites);
      }
      if (area.level === "county") parent = null;
      options.push({
        id: area.id,
        level: area.level,
        label,
        parent,
        site,
        geometryStatus: area.geometry_status ?? null,
      });
    }

    const order = { county: 0, constituency: 1, sub_county: 2, ward: 3 } as const;
    options.sort((a, b) => order[a.level] - order[b.level] || a.label.localeCompare(b.label));

    return NextResponse.json(
      { options, generatedAt: new Date().toISOString() },
      { headers: { "cache-control": "public, max-age=120, s-maxage=600, stale-while-revalidate=3600" } },
    );
  } catch {
    return NextResponse.json(
      { error: "geography_unreachable", detail: "The geographic service did not answer." },
      { status: 503 },
    );
  }
}
