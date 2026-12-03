/**
 * Shared geographic types and data access for the map.
 *
 * The browser never talks to PostGIS directly and never holds a boundary
 * dataset of its own: geometry comes from the server route, which reads the
 * validated `map_admin_areas` view through the anon key and RLS.
 */

export type AdministrativeLevel = "county" | "constituency" | "sub_county" | "ward";

export type AdminAreaProperties = {
  id: string;
  county_code: string;
  parent_id: string | null;
  level: AdministrativeLevel;
  name: string;
  official_name?: string | null;
  display_name?: string | null;
  code: string | null;
  external_id: string | null;
  area_km2: number | null;
  overlap_share: number | null;
  subcounty_id?: string | null;
  subcounty_name?: string | null;
  geometry_status?: "published" | "withheld" | "missing" | null;
};

export type GeoJsonGeometry = {
  type: "Polygon" | "MultiPolygon";
  coordinates: number[][][] | number[][][][];
};

export type AdminAreaFeature = {
  type: "Feature";
  id: string;
  properties: AdminAreaProperties;
  geometry: GeoJsonGeometry;
};

export type AdminAreaCollection = {
  type: "FeatureCollection";
  features: AdminAreaFeature[];
  meta: {
    countyCode: string;
    level: AdministrativeLevel;
    count: number;
    boundaryVersion: string | null;
    attribution: string;
  };
};

export type MapLayerSummary = {
  slug: string;
  title: string;
  unit: string | null;
  attribution: string;
  resolution_note: string | null;
  period_start: string | null;
  period_end: string | null;
  ramp_type: "sequential" | "diverging" | "categorical";
  legend: Record<string, unknown>;
  limitations: string | null;
};

export class GeoApiError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(message: string, code: string, status: number) {
    super(message);
    this.name = "GeoApiError";
    this.code = code;
    this.status = status;
  }
}

async function readError(response: Response): Promise<GeoApiError> {
  let code = "geo_request_failed";
  let message = `Geographic request failed (${response.status}).`;
  try {
    const body = (await response.json()) as { error?: string; detail?: string };
    if (body.error) code = body.error;
    if (body.detail) message = body.detail;
  } catch {
    // Non-JSON error body: keep the generic message.
  }
  return new GeoApiError(message, code, response.status);
}

export async function fetchAdminAreas(
  level: AdministrativeLevel,
  countyCode = "019",
  signal?: AbortSignal,
): Promise<AdminAreaCollection> {
  const response = await fetch(
    `/api/geo/areas?level=${encodeURIComponent(level)}&county=${encodeURIComponent(countyCode)}`,
    { signal, headers: { accept: "application/json" } },
  );
  if (!response.ok) throw await readError(response);
  return (await response.json()) as AdminAreaCollection;
}

export async function fetchMapLayers(signal?: AbortSignal): Promise<MapLayerSummary[]> {
  const response = await fetch("/api/geo/layers", {
    signal,
    headers: { accept: "application/json" },
  });
  if (!response.ok) throw await readError(response);
  return (await response.json()) as MapLayerSummary[];
}

export function boundsOf(collection: AdminAreaCollection): [[number, number], [number, number]] | null {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;

  const visit = (coordinates: unknown): void => {
    if (!Array.isArray(coordinates)) return;
    if (typeof coordinates[0] === "number" && typeof coordinates[1] === "number") {
      const [x, y] = coordinates as [number, number];
      if (x < minX) minX = x;
      if (y < minY) minY = y;
      if (x > maxX) maxX = x;
      if (y > maxY) maxY = y;
      return;
    }
    for (const item of coordinates) visit(item);
  };

  for (const feature of collection.features) visit(feature.geometry.coordinates);
  if (!Number.isFinite(minX)) return null;
  return [
    [minX, minY],
    [maxX, maxY],
  ];
}
