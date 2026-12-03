import { fetchAnalytics } from "@/lib/analytics";
import type {
  ApiResult,
  CoverageRow,
  FreshnessRow,
  IndicatorList,
  Series,
  SpiResponse,
  SummaryRow,
  TrendRow,
} from "@/lib/analytics";
import { fetchRisk } from "@/lib/risk";

/** Server-only loaders. Pages read stored results; they never compute climate values. */

export type SiteInfo = {
  site: string;
  latest_period_end: string | null;
  last_successful_run: string | null;
  confidence: string | null;
  baseline: string | null;
};

export async function loadSites(): Promise<string[]> {
  const result = await fetchAnalytics<{ items: SiteInfo[] }>("/analytics/sites");
  if (!result.ok) return [];
  return result.data.items.map((item) => item.site);
}

export async function loadSiteInfo(): Promise<SiteInfo[]> {
  const result = await fetchAnalytics<{ items: SiteInfo[] }>("/analytics/sites");
  return result.ok ? result.data.items : [];
}

export async function loadSummary(site: string): Promise<SummaryRow[]> {
  const result = await fetchAnalytics<{ items: SummaryRow[] }>("/analytics/summary", { site });
  return result.ok ? result.data.items : [];
}

export async function loadSummaryByName(site: string): Promise<Map<string, SummaryRow>> {
  const rows = await loadSummary(site);
  return new Map(rows.map((row) => [row.indicator_id, row]));
}

export async function loadSeries(
  indicator: string,
  site: string,
  limit = 36,
): Promise<Series | null> {
  const result = await fetchAnalytics<Series>("/analytics/series", { indicator, site, limit });
  return result.ok ? result.data : null;
}

export async function loadSpi(scale: 3 | 6 | 12, site: string, limit = 24): Promise<SpiResponse | null> {
  const result = await fetchAnalytics<SpiResponse>("/analytics/spi", { scale, site, limit });
  return result.ok ? result.data : null;
}

export async function loadTrends(site: string): Promise<TrendRow[]> {
  const result = await fetchAnalytics<{ items: TrendRow[] }>("/analytics/trends", { site });
  return result.ok ? result.data.items : [];
}

export async function loadIndicators(): Promise<IndicatorList | null> {
  const result = await fetchAnalytics<IndicatorList>("/analytics/indicators");
  return result.ok ? result.data : null;
}

export async function loadCoverage(): Promise<CoverageRow[]> {
  const result = await fetchAnalytics<{ items: CoverageRow[] }>("/analytics/completeness");
  return result.ok ? result.data.items : [];
}

export async function loadFreshness(): Promise<FreshnessRow[]> {
  const result = await fetchAnalytics<{ items: FreshnessRow[] }>("/analytics/freshness");
  return result.ok ? result.data.items : [];
}

export async function loadRisk<T>(
  path: string,
  params: Record<string, string | undefined> = {},
): Promise<T | null> {
  const result: ApiResult<T> = await fetchRisk<T>(path, params);
  return result.ok ? result.data : null;
}

export type GeoArea = {
  id: string;
  level: "county" | "constituency" | "ward";
  name: string;
  area_km2: string | number | null;
  overlap_share: string | number | null;
  external_id: string | null;
  boundary_version_id: string | null;
  geometry?: unknown;
};

export async function loadCountyGeometry(): Promise<GeoArea | null> {
  const result = await fetchRisk<GeoArea>("/geo/counties/019");
  return result.ok ? result.data : null;
}
