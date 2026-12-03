/**
 * Server-side loaders for Stage 12: forecast models, comparison, warning
 * evaluation, alerts and notifications.
 *
 * Everything here reads stored rows. No page computes a threshold or a forecast.
 */

import { fetchAnalytics, type ApiResult } from "@/lib/analytics";

export type ForecastMetric = {
  rain_mm: number;
  rain_probability_max: number | null;
  temperature_max_c: number | null;
  temperature_min_c: number | null;
  wind_gust_max_ms: number | null;
  humidity_mean: number | null;
  hours_with_values: number;
};

export type WeekMetric = {
  rain_mm: number;
  rain_probability_max: number | null;
  temperature_max_c: number | null;
  temperature_min_c: number | null;
  wind_gust_max_ms: number | null;
  days_with_values: number;
};

export type ForecastRunInfo = {
  model_key: string;
  product_slug: string;
  product_name: string;
  model_name: string;
  model_version: string | null;
  resolution: string | null;
  run_label: string;
  run_id: string;
  generated_at: string;
  retrieval_at: string | null;
  run_issue_at: string | null;
  run_issue_time_available: boolean;
  valid_to: string;
  has_values: boolean;
  horizons: Record<string, Record<string, ForecastMetric>>;
  week: Record<string, WeekMetric>;
};

export type ForecastSummary = {
  checked_at: string;
  models: ForecastRunInfo[];
  disagreement_threshold_mm: number;
};

export type ComparisonRow = {
  area: string;
  rain_mm: Record<string, number>;
  reference_model: string;
  difference_from_reference_mm: Record<string, number>;
  spread_mm: number | null;
  agreement: "agree" | "disagree" | null;
};

export type Comparison = {
  checked_at: string;
  horizon_hours: number;
  models: Array<{
    model_key: string;
    model_name: string;
    resolution: string | null;
    run_label: string;
    generated_at: string;
    run_issue_at: string | null;
    run_issue_time_available: boolean;
    valid_to: string;
  }>;
  excluded: Array<{ model_key: string; reason: string }>;
  rows: ComparisonRow[];
  disagreement_threshold_mm: number;
  note: string;
};

export type ModelCatalogue = {
  checked_at: string;
  models: Array<{
    model_key: string;
    product_slug: string;
    model_name: string;
    model_version: string;
    provider: string;
    resolution: string;
    temporal: string;
    licence: string;
    run_cadence: string;
    notes: string;
    run_count: number;
    latest_run: Record<string, unknown> | null;
  }>;
  kmd: { registered: boolean; reason: string };
  note: string;
};

export type WarningSignal = {
  rule_id: string;
  hazard_id: string;
  area_scope: string;
  severity: string;
  confidence: string;
  outcome: "alert_created" | "reaffirmed" | "suppressed";
  reason: string | null;
  alert_id: string | null;
  evidence: Record<string, unknown>;
  valid_from: string;
  valid_to: string;
  detected_at: string;
};

export type WarningEvaluation = {
  latest: {
    evaluation: {
      id: string;
      started_at: string;
      finished_at: string | null;
      status: string;
      rules_evaluated: number;
      candidates: number;
      alerts_created: number;
      alerts_reaffirmed: number;
      signals_suppressed: number;
      details: Record<string, unknown>;
      error: string | null;
    };
    signals: WarningSignal[];
  } | null;
  unavailable_rules: Array<{ rule_id: string; hazard: string; requires: string; reason: string }>;
  note: string;
};

export type AlertRow = {
  id: string;
  alert_key: string;
  revision: number;
  hazard_id: string;
  area_scope: string;
  severity: string;
  status: string;
  title: string;
  summary: string;
  evidence_class: "official_warning" | "nci_analysis" | "nci_experimental_prediction" | "third_party_forecast";
  triggering_indicator: string;
  trigger_threshold: string;
  confidence_note: string;
  issuing_authority: string;
  approved_by: string | null;
  published_at: string | null;
  valid_from: string;
  valid_to: string;
  created_at: string;
};

export type AlertCentre = {
  checked_at: string;
  groups: Record<string, AlertRow[]>;
  drafts: AlertRow[];
  counts: Record<string, number>;
  note: string;
};

export type AlertDetail = {
  alert: AlertRow & {
    evidence: Record<string, unknown>;
    recommended_action: string | null;
    requires_review: boolean;
    created_by: string;
    approved_at: string | null;
    expired_at: string | null;
    cancelled_at: string | null;
    supersedes_id: string | null;
  };
  audit: Array<{
    actor: string;
    actor_role: string;
    action: string;
    from_status: string | null;
    to_status: string | null;
    note: string | null;
    occurred_at: string;
  }>;
  verifications: Array<Record<string, unknown>>;
  deliveries: Array<{ channel: string; status: string; reason: string | null; attempted_at: string }>;
};

export type NotificationSummary = {
  checked_at: string;
  channels: Array<{
    channel: string;
    provider_configured: boolean;
    provider: string | null;
    status: string;
  }>;
  deliveries: Array<{ channel: string; status: string; total: number }>;
  preferences: Array<{ channel: string; total: number; verified: number }>;
  note: string;
};

export type VerificationRow = {
  model_key: string | null;
  product_slug: string;
  location_slug: string;
  variable: string;
  verification_source: string;
  lead_hours: number | null;
  pairs: number;
  status: "computed" | "insufficient_sample";
  mae: number | null;
  rmse: number | null;
  bias: number | null;
  brier: number | null;
  notes: string | null;
  computed_at: string;
};

async function get<T>(
  path: string,
  params: Record<string, string | number | undefined> = {},
  revalidateSeconds = 60,
): Promise<T | null> {
  const result: ApiResult<T> = await fetchAnalytics(path, params, revalidateSeconds);
  return result.ok ? result.data : null;
}

export const loadModelCatalogue = () => get<ModelCatalogue>("/forecast/models");
export const loadForecastSummary = () => get<ForecastSummary>("/forecast/summary");
export const loadComparison = (hours: number) => get<Comparison>("/forecast/compare", { hours });
export const loadWarningEvaluation = () => get<WarningEvaluation>("/warnings/evaluation");
// Alert lifecycle changes are administrative actions: do not serve a cached
// published/expired state after an approval, publication or expiry.
export const loadAlertCentre = () => get<AlertCentre>("/alerts", {}, 0);
export const loadAlert = (id: string) => get<AlertDetail>(`/alerts/${id}`, {}, 0);
export const loadNotificationSummary = () => get<NotificationSummary>("/notifications/summary");
export const loadVerifications = () => get<{ items: VerificationRow[]; computed: number; total: number; note: string }>("/warnings/verifications");
export const loadOfficialWarnings = () =>
  get<{ items: Array<Record<string, unknown>>; total: number; note: string }>("/official-warnings");

export const EVIDENCE_LABELS: Record<string, string> = {
  official_warning: "Official warning (authorised authority)",
  nci_analysis: "NCI analytical alert",
  nci_experimental_prediction: "Experimental NCI predictive signal",
  third_party_forecast: "Third-party forecast notification",
};
