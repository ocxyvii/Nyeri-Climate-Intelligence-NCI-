/**
 * Server-side access to the NCI live data service.
 *
 * A live value exists only if a provider returned it. When the service or a
 * provider is unavailable the caller receives `null` and must render a named
 * unavailable state, never a placeholder number.
 */

import { analyticsApiBase, type ApiResult } from "@/lib/analytics";

export type FreshnessState =
  | "fresh"
  | "recently_updated"
  | "delayed"
  | "stale"
  | "failed"
  | "processing"
  | "not_configured"
  | "restricted";

export type ProviderHealth = {
  provider: string;
  product: string;
  name: string;
  website: string | null;
  interval_minutes: number;
  enabled: boolean;
  health: string;
  running: boolean;
  last_attempt_at: string | null;
  last_success_at: string | null;
  latest_data_at: string | null;
  next_sync_at: string | null;
  failure_count: number;
  last_error: string | null;
  licence: string | null;
  attribution: string | null;
  access_class: string;
  observation_count: number;
  age_minutes: number | null;
  freshness: FreshnessState;
  freshness_label: string;
};

export type ForecastResponse = {
  product: string;
  product_name: string;
  provider: string;
  provider_site: string | null;
  model: string;
  spatial_resolution: string;
  temporal_resolution: string;
  status: string;
  run: {
    label: string;
    generated_at: string;
    valid_from: string;
    valid_to: string;
    horizon_hours: number | null;
    metadata: Record<string, unknown>;
  };
  location: {
    slug: string;
    name: string;
    level: string | null;
    latitude: number | null;
    longitude: number | null;
  };
  hourly: {
    times: string[];
    variables: Record<string, { unit: string; values: Array<number | null> }>;
  };
  daily: {
    days: Array<Record<string, number | string | null>>;
    units: Record<string, string>;
  };
  freshness: {
    state: FreshnessState;
    label: string;
    latest_data_at: string | null;
    age_minutes: number | null;
    checked_at: string;
  };
  attribution: string | null;
  licence: string | null;
};

export type ObservationPoint = {
  location: string;
  unit: string;
  observed_at: string;
  value: number;
  value_kind: string;
  quality: string;
  retrieved_at: string;
};

export type ObservationsResponse = {
  provider: string;
  variable: string;
  unit: string;
  count: number;
  items: ObservationPoint[];
};

export type LiveLocation = {
  slug: string;
  name: string;
  display_name?: string | null;
  level: string;
  admin_area_id: string;
  latitude: number;
  longitude: number;
  area_km2: number | null;
};

export async function fetchLive<T>(
  path: string,
  params: Record<string, string | number | undefined> = {},
  revalidateSeconds = 60,
): Promise<ApiResult<T>> {
  const base = analyticsApiBase();
  if (!base) {
    return { ok: false, error: "live_service_not_configured", status: 503 };
  }
  const url = new URL(path, base);
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") url.searchParams.set(key, String(value));
  }
  try {
    const response = await fetch(url, {
      headers: { accept: "application/json" },
      next: { revalidate: revalidateSeconds },
    });
    if (!response.ok) {
      return { ok: false, error: `live_api_${response.status}`, status: response.status };
    }
    return { ok: true, data: (await response.json()) as T };
  } catch {
    return { ok: false, error: "live_service_unreachable", status: 503 };
  }
}

export async function loadProviders(): Promise<ProviderHealth[]> {
  const result = await fetchLive<{ providers: ProviderHealth[] }>("/live/providers");
  return result.ok ? result.data.providers : [];
}

export async function loadLocations(): Promise<LiveLocation[]> {
  const result = await fetchLive<{ items: LiveLocation[] }>("/live/locations");
  return result.ok ? result.data.items : [];
}

export async function loadForecast(
  location: string,
): Promise<ForecastResponse | null> {
  const result = await fetchLive<ForecastResponse>("/live/forecast", { location });
  return result.ok ? result.data : null;
}

export async function loadObservations(
  variable: string,
  location?: string,
  limit = 14,
): Promise<ObservationsResponse | null> {
  const result = await fetchLive<ObservationsResponse>("/live/observations", {
    provider: "nasa-power",
    variable,
    location,
    limit,
  });
  return result.ok ? result.data : null;
}

/** WMO weather interpretation codes as used by Open-Meteo. */
export function weatherCodeLabel(code: number | null | undefined): string {
  if (code === null || code === undefined) return "—";
  if (code === 0) return "Clear sky";
  if (code === 1) return "Mainly clear";
  if (code === 2) return "Partly cloudy";
  if (code === 3) return "Overcast";
  if (code === 45 || code === 48) return "Fog";
  if (code === 51 || code === 53 || code === 55) return "Drizzle";
  if (code === 56 || code === 57) return "Freezing drizzle";
  if (code === 61 || code === 63 || code === 65) return "Rain";
  if (code === 66 || code === 67) return "Freezing rain";
  if (code === 71 || code === 73 || code === 75) return "Snowfall";
  if (code === 77) return "Snow grains";
  if (code === 80 || code === 81 || code === 82) return "Rain showers";
  if (code === 85 || code === 86) return "Snow showers";
  if (code === 95) return "Thunderstorm";
  if (code === 96 || code === 99) return "Thunderstorm with hail";
  return `WMO ${code}`;
}

export function freshnessTone(state: FreshnessState): "ok" | "info" | "warn" | "stop" | "muted" {
  if (state === "fresh") return "ok";
  if (state === "recently_updated") return "info";
  if (state === "delayed") return "warn";
  if (state === "stale" || state === "failed") return "stop";
  return "muted";
}
