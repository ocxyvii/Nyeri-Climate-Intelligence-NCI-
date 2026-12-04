/**
 * Server-side access to the NCI analytics API.
 *
 * The browser never talks to the Python service directly and never holds a
 * database credential: the Next.js route handlers proxy bounded reads. If the
 * service is not running, callers get `null` and must render an unavailable
 * state rather than an empty chart with invented values.
 */

const DEFAULT_BASE = "http://127.0.0.1:8787";

export function analyticsApiBase(): string | null {
  // A production deployment must receive the service binding. Falling back to
  // loopback there would turn a missing binding into an unexplained timeout.
  const configured =
    process.env.NCI_CLIMATE_API_URL ??
    (process.env.NODE_ENV === "production" ? "" : DEFAULT_BASE);
  try {
    const url = new URL(configured);
    if (url.protocol !== "http:" && url.protocol !== "https:") return null;
    return url.origin;
  } catch {
    return null;
  }
}

export type ApiResult<T> = { ok: true; data: T } | { ok: false; error: string; status: number };

export async function fetchAnalytics<T>(
  path: string,
  params: Record<string, string | number | undefined> = {},
  revalidateSeconds = 300,
): Promise<ApiResult<T>> {
  const base = analyticsApiBase();
  if (!base) {
    return { ok: false, error: "analytics_service_not_configured", status: 503 };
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
      return { ok: false, error: `analytics_api_${response.status}`, status: response.status };
    }
    return { ok: true, data: (await response.json()) as T };
  } catch {
    return { ok: false, error: "analytics_service_unreachable", status: 503 };
  }
}

// -- response shapes (only the fields the UI reads) --------------------------

export type IndicatorDefinition = {
  id: string;
  name: string;
  category: string;
  description: string;
  definition: string;
  unit: string;
  spatial_resolution: string;
  temporal_resolution: string;
  baseline_required: boolean;
  minimum_completeness_pct: number;
  reference: string;
  limitations: string[];
  status: "implemented" | "implemented_with_limitations" | "experimental" | "planned" | "unavailable";
  version: string;
};

export type IndicatorList = {
  items: IndicatorDefinition[];
  total: number;
  summary: { total: number; by_status: Record<string, number>; categories: string[] };
};

export type SeriesItem = {
  site: string;
  period_label: string;
  period_start: string | null;
  period_end: string | null;
  value: number | null;
  run_id?: string;
  unit: string;
  quality_status: string;
  completeness_pct: number | null;
  detail: Record<string, unknown>;
  baseline_key: string;
  baseline_version: string;
  engine_version: string;
  computed_at: string | null;
};

export type Series = {
  indicator: Pick<
    IndicatorDefinition,
    | "id" | "name" | "unit" | "status" | "spatial_resolution" | "temporal_resolution"
    | "minimum_completeness_pct" | "limitations" | "reference"
  >;
  items: SeriesItem[];
  total: number;
  order: string;
};

export type SiteRow = {
  site: string;
  runs: number;
  last_successful_run: string | null;
  latest_period_end: string | null;
  confidence: string | null;
  baseline: string | null;
};

export type SpiRow = {
  site: string;
  period_label: string;
  spi: number;
  category: string | null;
  accumulated_mm: string | null;
  baseline_key: string;
};

export type SpiResponse = {
  scale: number;
  indicator: string;
  status: string;
  items: SpiRow[];
  total: number;
  note: string;
};

export type TrendRow = {
  site: string;
  indicator_id: string;
  period_label: string;
  value: number;
  unit: string;
  detail: Record<string, unknown>;
  completeness_pct: number | null;
};

export type SummaryRow = {
  site: string;
  indicator_id: string;
  name: string;
  status: string;
  category: string;
  period_label: string;
  period_start: string | null;
  value: number;
  unit: string;
  quality_status: string;
  completeness_pct: number | null;
  detail: Record<string, unknown>;
  baseline_key: string;
  computed_at: string | null;
};

export type CoverageRow = {
  indicator_id: string;
  name: string;
  category: string;
  status: string;
  unit: string;
  result_count: number;
  sites: number;
  first_period_start: string | null;
  last_period_end: string | null;
  last_computed_at: string | null;
  mean_completeness_pct: number | null;
};

export type FreshnessRow = {
  site: string;
  runs: number;
  last_successful_run: string | null;
  latest_period_end: string | null;
  failed_runs: number;
  running_runs: number;
  last_failure: string | null;
};
