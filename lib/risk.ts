/**
 * Server-side access to the NCI risk API.
 *
 * The browser never holds a database credential and never talks to the Python
 * service directly. Every read is proxied by an allowlisted Next.js route. If the
 * service is not running, callers get `ok: false` and must render an explicit
 * unavailable state; no page may substitute sample hazards or predictions.
 */

const DEFAULT_BASE = "http://127.0.0.1:8787";

export function riskApiBase(): string | null {
  // Production must use the Vercel service binding, never loopback.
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

export type RiskResult<T> = { ok: true; data: T } | { ok: false; error: string; status: number };

export async function fetchRisk<T>(
  path: string,
  params: Record<string, string | number | undefined> = {},
  revalidateSeconds = 300,
): Promise<RiskResult<T>> {
  const base = riskApiBase();
  if (!base) return { ok: false, error: "risk_service_not_configured", status: 503 };
  const url = new URL(path, base);
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") url.searchParams.set(key, String(value));
  }
  try {
    const response = await fetch(url, {
      headers: { accept: "application/json" },
      next: { revalidate: revalidateSeconds },
    });
    if (!response.ok) return { ok: false, error: `risk_api_${response.status}`, status: response.status };
    return { ok: true, data: (await response.json()) as T };
  } catch {
    return { ok: false, error: "risk_service_unreachable", status: 503 };
  }
}

// -- response shapes (only the fields the interface reads) --------------------

export type Hazard = {
  id: string;
  name: string;
  group: "meteorological" | "agricultural" | "hydrological" | "environmental";
  description: string;
  definition: string;
  required_data: string[];
  detection: string;
  temporal_scale: string;
  spatial_resolution: string;
  threshold_method: string;
  thresholds: { level: string; rule: string; source: string }[];
  validation: string[];
  limitations: string[];
  indicator_ids: string[];
  status: "monitoring" | "experimental" | "planned" | "unavailable";
  version: string;
};

export type HazardList = {
  items: Hazard[];
  total: number;
  summary: {
    total: number;
    by_status: Record<string, number>;
    by_group: Record<string, number>;
    operational: number;
    note: string;
  };
};

export type ExposureDataset = {
  id: string;
  asset_class: string;
  name: string;
  provider: string;
  product: string;
  product_version: string;
  coverage: string;
  reference_period: string | null;
  spatial_resolution: string | null;
  licence: string | null;
  quality_note: string | null;
  limitations: string[];
  status: "acquired" | "access_requested" | "not_acquired" | "not_requested";
};

export type ExposureResponse = {
  items: ExposureDataset[];
  total: number;
  status: {
    available: boolean;
    quantified_asset_classes: string[];
    acquired_datasets: string[];
    missing_asset_classes: string[];
    reason: string | null;
  };
};

export type VulnerabilityResponse = {
  items: {
    id: string;
    name: string;
    dimension: string;
    reference_source: string;
    reference_year: number | null;
    required_for_composite: boolean;
    status: string;
    limitations: string[];
  }[];
  total: number;
  status: {
    available: boolean;
    indicators_total: number;
    indicators_acquired: number;
    required_for_composite: number;
    missing_required: string[];
    reason: string | null;
  };
  composite: { available: boolean; score: number | null; reason: string };
};

export type Assessment = {
  site: string;
  hazard_id: string;
  period_label: string;
  level: "none" | "minor" | "moderate" | "severe" | "extreme" | "unknown";
  basis: string;
  exposure_status: string;
  vulnerability_status: string;
  evidence: {
    risk_status: string;
    reason: string;
    detail: Record<string, unknown>;
  };
  completeness_pct: number | null;
  created_at: string;
};

export type DroughtRow = {
  site: string;
  period_label: string;
  spi_3: number | null;
  spi_6: number | null;
  spi_12: number | null;
  drought_class: string;
  persistence_months: number;
  severity_spi_3: number | null;
  change_3m: number | null;
  meteorological_only: boolean;
  agricultural_status: string;
  hydrological_status: string;
  review_required: boolean;
  evidence: { reasons?: string[]; classes?: Record<string, string>; confidence?: string };
};

export type AgricultureRow = {
  site: string;
  season: "MAM" | "OND";
  year: number;
  total_mm: number;
  baseline_mean_mm: number;
  departure_pct: number;
  percentile_rank: number;
  comparison: string;
  longest_dry_spell_days: number;
  wet_days: number;
  mean_tmax_c: number | null;
  crop_specific: boolean;
};

export type PredictionRow = {
  site: string;
  target: string;
  valid_at: string;
  horizon_months: number;
  value: number;
  lower_bound: number | null;
  upper_bound: number | null;
  baseline_value: number | null;
  baseline_name: string;
  features_asof: string;
  evidence_class: string;
  detail: Record<string, unknown>;
  model_key: string;
  version: string;
  model_status: string;
};

export type ModelDefinition = {
  key: string;
  version: string;
  name: string;
  model_type: string;
  purpose: string;
  target: string;
  horizon_months: number;
  features: string[];
  baselines: string[];
  metrics: string[];
  hyperparameters: Record<string, number | string | boolean>;
  limitations: string[];
  status: string;
  framework: string;
};

export type AlertRow = {
  id: string;
  alert_key: string;
  revision: number;
  hazard_id: string;
  area_scope: string;
  severity: "information" | "advisory" | "watch" | "warning" | "emergency";
  status: string;
  title: string;
  summary: string;
  evidence_class: string;
  triggering_indicator: string;
  trigger_threshold: string;
  confidence_note: string;
  issuing_authority: string;
  requires_review: boolean;
  approved_by: string | null;
  valid_from: string;
  valid_to: string;
};

export type ForecastCycle = {
  source_id: string;
  run_time: string;
  forecast_hour: number;
  valid_time: string;
  variables: string[];
  grid_shape: string;
  sha256: string;
};

export type ForecastResponse = {
  sources: {
    id: string;
    provider: string;
    product: string;
    model_name: string;
    access_method: string;
    licence: string | null;
    spatial_resolution: string | null;
    max_horizon_hours: number | null;
    status: string;
    limitations: string[];
  }[];
  cycles: ForecastCycle[];
  capability: {
    forecast_horizon_available: boolean;
    official_warnings_integrated: boolean;
    sources_held: string[];
    reason: string;
    required_for_operational_forecasting: string[];
  };
  classification: Record<string, string>;
};

export type Coverage = {
  sites: {
    site: string;
    last_run: string;
    latest_period: string | null;
    hazard_assessments: number;
    extreme_events: number;
  }[];
  latest_run: {
    id: string;
    finished_at: string;
    summary: {
      alert_gate?: Record<
        string,
        { open: boolean; latest_observation: string; data_age_days: number; stale_after_days?: number; reason: string | null }
      >;
      latest_period?: string;
      distinct_series?: number;
    };
  } | null;
  hazard_registry: HazardList["summary"];
  exposure: ExposureResponse["status"];
  vulnerability: VulnerabilityResponse["status"];
  forecast: ForecastResponse["capability"];
  projections: { available: boolean; reason: string; sources_held: string[] };
  risk_classification_available: boolean;
  reason: string;
};
