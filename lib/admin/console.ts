/**
 * Server-side loaders for the administration console.
 *
 * Every value is a stored row. An empty array means no row exists; it is never
 * replaced with an example, a target or an estimate.
 */

import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import { adminApiFetch } from "@/lib/admin/backend";

export type ProviderRow = {
  provider_slug: string;
  product_slug: string;
  display_name: string;
  enabled: boolean;
  interval_minutes: number | null;
  health: string;
  last_attempt_at: string | null;
  last_success_at: string | null;
  latest_data_at: string | null;
  next_sync_at: string | null;
  failure_count: number;
  last_error: string | null;
  licence: string | null;
  attribution: string | null;
  access_class: string | null;
  website_url: string | null;
  observation_count: number;
  forecast_run_count: number;
  variables: string[];
  temporal_resolution: string | null;
  spatial_resolution: string | null;
  geographic_coverage: string | null;
  configured: boolean;
};

type PythonProvider = Partial<ProviderRow> & { provider_slug: string };

export async function loadProviders(): Promise<{
  items: ProviderRow[];
  enriched: boolean;
  note: string | null;
}> {
  const db = createSupabaseAdminClient();
  const [schedules, health, websites, products, python] = await Promise.all([
    db.from("live_sync_schedule").select("*").order("provider_slug"),
    db.from("source_health").select("*").order("provider_slug"),
    db.from("data_providers").select("slug, website_url, licence_url, access_notes"),
    db.from("forecast_products").select("id, slug"),
    adminApiFetch<{ items: PythonProvider[] }>("/admin/providers"),
  ]);

  const healthByProduct = new Map((health.data ?? []).map((row) => [row.product_slug, row]));
  const websiteBySlug = new Map((websites.data ?? []).map((row) => [row.slug, row]));
  const scheduleRows = schedules.data ?? [];
  const productIdBySlug = new Map((products.data ?? []).map((row) => [row.slug, row.id]));
  const observationCounts = new Map<string, number>();
  const runCounts = new Map<string, number>();
  await Promise.all(
    scheduleRows.map(async (schedule) => {
      const productId = productIdBySlug.get(schedule.product_slug);
      const [observations, runs] = await Promise.all([
        db
          .from("data_observations")
          .select("id", { count: "exact", head: true })
          .eq("provider_slug", schedule.provider_slug)
          .eq("product_slug", schedule.product_slug),
        productId
          ? db
              .from("forecast_runs")
              .select("id", { count: "exact", head: true })
              .eq("product_id", productId)
          : Promise.resolve({ count: 0, error: null }),
      ]);
      observationCounts.set(
        `${schedule.provider_slug}:${schedule.product_slug}`,
        observations.count ?? 0,
      );
      runCounts.set(schedule.product_slug, runs.count ?? 0);
    }),
  );
  const pythonByProvider = new Map(
    (python.ok ? python.data.items : []).map((row) => [row.provider_slug, row]),
  );

  const items: ProviderRow[] = scheduleRows.map((schedule) => {
    const productHealth = healthByProduct.get(schedule.product_slug);
    const website = websiteBySlug.get(schedule.provider_slug);
    const extra = pythonByProvider.get(schedule.provider_slug);
    return {
      provider_slug: schedule.provider_slug,
      product_slug: schedule.product_slug,
      display_name:
        productHealth?.display_name ??
        extra?.display_name ??
        schedule.description ??
        schedule.product_slug,
      enabled: Boolean(schedule.enabled && (productHealth?.enabled ?? true)),
      interval_minutes: schedule.interval_minutes,
      health: productHealth?.health ?? "never_run",
      last_attempt_at: productHealth?.last_attempt_at ?? null,
      last_success_at: productHealth?.last_success_at ?? null,
      latest_data_at: productHealth?.latest_data_at ?? null,
      next_sync_at: productHealth?.next_sync_at ?? null,
      failure_count: productHealth?.failure_count ?? 0,
      last_error: productHealth?.last_error ?? null,
      licence: productHealth?.licence ?? extra?.licence ?? null,
      attribution: productHealth?.attribution ?? extra?.attribution ?? null,
      access_class: productHealth?.access_class ?? extra?.access_class ?? null,
      website_url: website?.website_url ?? extra?.website_url ?? null,
      observation_count:
        observationCounts.get(`${schedule.provider_slug}:${schedule.product_slug}`) ?? 0,
      forecast_run_count: runCounts.get(schedule.product_slug) ?? 0,
      variables: extra?.variables ?? [],
      temporal_resolution: extra?.temporal_resolution ?? null,
      spatial_resolution: extra?.spatial_resolution ?? null,
      geographic_coverage: extra?.geographic_coverage ?? null,
      configured: extra?.configured ?? false,
    };
  });

  return {
    items,
    enriched: python.ok,
    note: python.ok
      ? null
      : "The Python administration API did not answer, so provider variables and coverage are not shown. Stored health and schedule rows are unaffected.",
  };
}

export type SyncJob = {
  id: string;
  provider_slug: string;
  product_slug: string;
  status: string;
  trigger_source: string;
  requested_by: string | null;
  attempts: number;
  scheduled_for: string | null;
  started_at: string;
  finished_at: string | null;
  request_url: string | null;
  records_received: number | null;
  observations_written: number | null;
  forecast_values_written: number | null;
  error: string | null;
};

export async function loadSyncConsole() {
  const db = createSupabaseAdminClient();
  const [jobs, logs] = await Promise.all([
    db
      .from("data_sync_jobs")
      .select(
        "id, provider_slug, product_slug, status, trigger_source, requested_by, attempts, scheduled_for, started_at, finished_at, request_url, records_received, observations_written, forecast_values_written, error",
      )
      .order("started_at", { ascending: false })
      .limit(150),
    db
      .from("data_sync_logs")
      .select("id, job_id, level, message, detail, created_at")
      .order("created_at", { ascending: false })
      .limit(120),
  ]);
  const items = (jobs.data ?? []) as unknown as SyncJob[];
  const byStatus: Record<string, number> = {};
  for (const job of items) byStatus[job.status] = (byStatus[job.status] ?? 0) + 1;
  const latest = items[0] ?? null;
  return {
    items,
    byStatus,
    latest,
    logs: logs.data ?? [],
    lastSuccess: items.find((job) => job.status === "succeeded") ?? null,
    failures: items.filter((job) => job.status === "failed"),
  };
}

export type DatasetRow = {
  id: string;
  slug: string;
  name: string;
  status: string;
  classification: string;
  license_review_status: string;
  coverage_temporal_start: string | null;
  coverage_temporal_end: string | null;
  geographic_coverage: string | null;
  data_custodian: string | null;
  retention_policy: string | null;
  update_frequency: string | null;
  known_limitations: string | null;
  created_at: string;
  data_providers: { name: string } | null;
  dataset_versions: Array<{
    id: string;
    version_label: string;
    status: string;
    temporal_start: string | null;
    temporal_end: string | null;
    record_count: number | null;
  }>;
};

export type SubmissionRow = {
  id: string;
  name: string;
  slug: string;
  provider_name: string;
  classification: string;
  status: string;
  reviewed_by: string | null;
  decision_note: string | null;
  state_changed_at: string;
  created_at: string;
  source_url: string | null;
  licence: string | null;
  geographic_coverage: string | null;
  temporal_coverage: string | null;
};

export async function loadDatasets() {
  const db = createSupabaseAdminClient();
  const [datasets, submissions, quality] = await Promise.all([
    db
      .from("datasets")
      .select(
        "id, slug, name, status, classification, license_review_status, coverage_temporal_start, coverage_temporal_end, geographic_coverage, data_custodian, retention_policy, update_frequency, known_limitations, created_at, data_providers(name), dataset_versions(id, version_label, status, temporal_start, temporal_end, record_count)",
      )
      .order("created_at", { ascending: false })
      .limit(200),
    db
      .from("dataset_submissions")
      .select(
        "id, name, slug, provider_name, classification, status, reviewed_by, decision_note, state_changed_at, created_at, source_url, licence, geographic_coverage, temporal_coverage",
      )
      .order("created_at", { ascending: false })
      .limit(200),
    db.from("quality_reports").select("id, dataset_version_id, check_name, status, message, created_at").order("created_at", { ascending: false }).limit(100),
  ]);
  return {
    datasets: (datasets.data ?? []) as unknown as DatasetRow[],
    submissions: (submissions.data ?? []) as unknown as SubmissionRow[],
    quality: quality.data ?? [],
  };
}

export type InsightRow = {
  id: string;
  insight_key: string;
  rule_id: string;
  category: string;
  hazard: string | null;
  title: string;
  summary: string;
  explanation: string;
  geographic_scope: string;
  area_names: string[];
  site: string | null;
  period_start: string | null;
  period_end: string | null;
  severity: string;
  confidence: string;
  evidence: Record<string, unknown>;
  methodology: string;
  method_ref: string | null;
  status: string;
  review_status: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_note: string | null;
  generated_at: string;
  valid_until: string | null;
};

export async function loadInsightsAdmin() {
  const db = createSupabaseAdminClient();
  const { data } = await db
    .from("climate_insights")
    .select(
      "id, insight_key, rule_id, category, hazard, title, summary, explanation, geographic_scope, area_names, site, period_start, period_end, severity, confidence, evidence, methodology, method_ref, status, review_status, reviewed_by, reviewed_at, review_note, generated_at, valid_until",
    )
    .order("generated_at", { ascending: false })
    .limit(200);
  return (data ?? []) as unknown as InsightRow[];
}

export async function loadForecastsAdmin() {
  const db = createSupabaseAdminClient();
  const [runs, verifications, evaluations, products] = await Promise.all([
    db
      .from("forecast_runs")
      .select(
        "id, run_label, generated_at, valid_from, valid_to, horizon_hours, status, created_at, metadata, forecast_products(slug, name, model_name, is_experimental)",
      )
      .order("generated_at", { ascending: false })
      .limit(200),
    db
      .from("forecast_verifications")
      .select(
        "id, product_slug, model_key, location_slug, variable, verification_source, lead_hours, pairs, status, mae, rmse, bias, brier, notes, computed_at",
      )
      .order("computed_at", { ascending: false })
      .limit(200),
    db
      .from("warning_evaluations")
      .select(
        "id, started_at, finished_at, status, rules_evaluated, candidates, alerts_created, alerts_reaffirmed, signals_suppressed, details, error",
      )
      .order("started_at", { ascending: false })
      .limit(20),
    db.from("forecast_products").select("id, slug, name, model_name, is_experimental, provider_id"),
  ]);
  return {
    runs: runs.data ?? [],
    verifications: verifications.data ?? [],
    evaluations: evaluations.data ?? [],
    products: products.data ?? [],
  };
}

export async function loadModelsAdmin() {
  const db = createSupabaseAdminClient();
  const [models, evaluations, promotions] = await Promise.all([
    db
      .from("model_versions")
      .select(
        "id, model_key, version, name, status, framework, maintainer, approved_at, deployed_at, retired_at, limitations, uncertainty_note, validation_summary, training_period, validation_period, last_evaluated_at, rollback_of, created_at",
      )
      .order("created_at", { ascending: false })
      .limit(200),
    db
      .from("model_evaluations")
      .select("id, model_version_id, metric, value, baseline_value, sample_size, spatial_scope, notes, computed_at")
      .order("computed_at", { ascending: false })
      .limit(500),
    db
      .from("model_promotions")
      .select("id, model_version_id, from_status, to_status, actor, rationale, occurred_at")
      .order("occurred_at", { ascending: false })
      .limit(200),
  ]);
  return {
    models: models.data ?? [],
    evaluations: evaluations.data ?? [],
    promotions: promotions.data ?? [],
  };
}

export async function loadAlertsAdmin() {
  const db = createSupabaseAdminClient();
  const [alerts, audit, deliveries, official] = await Promise.all([
    db.from("alerts").select("*").order("created_at", { ascending: false }).limit(200),
    db
      .from("alert_audit")
      .select("id, alert_id, actor, actor_role, action, from_status, to_status, note, occurred_at")
      .order("occurred_at", { ascending: false })
      .limit(300),
    db
      .from("notification_deliveries")
      .select("id, alert_id, channel, status, reason, attempted_at")
      .order("attempted_at", { ascending: false })
      .limit(300),
    db
      .from("official_warnings")
      .select("id, issuer, title, summary, source_url, issued_at, severity, verified, verified_by, verified_at")
      .order("issued_at", { ascending: false })
      .limit(50),
  ]);
  return {
    alerts: alerts.data ?? [],
    audit: audit.data ?? [],
    deliveries: deliveries.data ?? [],
    official: official.data ?? [],
  };
}

export async function loadUsersAdmin() {
  const db = createSupabaseAdminClient();
  const [auth, profiles, permissions, rolePermissions, audit, reviews] = await Promise.all([
    db.auth.admin.listUsers({ page: 1, perPage: 200 }),
    db
      .from("profiles")
      .select(
        "id, display_name, organisation, role, is_active, suspended_at, suspended_by, suspension_reason, created_at, updated_at",
      ),
    db.from("permissions").select("code, description, category").order("code"),
    db.from("role_permissions").select("role, permission_code"),
    db
      .from("audit_logs")
      .select("id, occurred_at, actor_id, actor_role, action, entity_type, entity_id, before, after")
      .order("occurred_at", { ascending: false })
      .limit(300),
    db.from("access_reviews").select("*").order("created_at", { ascending: false }).limit(20),
  ]);
  const profileById = new Map((profiles.data ?? []).map((row) => [row.id, row]));
  const users = (auth.data?.users ?? []).map((user) => {
    const profile = profileById.get(user.id);
    return {
      id: user.id,
      email: user.email ?? null,
      created_at: user.created_at,
      last_sign_in_at: user.last_sign_in_at ?? null,
      role: profile?.role ?? null,
      display_name: profile?.display_name ?? null,
      organisation: profile?.organisation ?? null,
      is_active: profile?.is_active ?? false,
      suspended_at: profile?.suspended_at ?? null,
      suspension_reason: profile?.suspension_reason ?? null,
      has_profile: Boolean(profile),
    };
  });
  return {
    users,
    authError: auth.error?.message ?? null,
    permissions: permissions.data ?? [],
    rolePermissions: rolePermissions.data ?? [],
    audit: audit.data ?? [],
    reviews: reviews.data ?? [],
  };
}

export async function loadAuditLog(params: {
  action?: string;
  entityType?: string;
  actor?: string;
  since?: string;
}) {
  const db = createSupabaseAdminClient();
  let query = db
    .from("audit_logs")
    .select("id, occurred_at, actor_id, actor_role, action, entity_type, entity_id, before, after, request_id, ip")
    .order("occurred_at", { ascending: false })
    .limit(200);
  if (params.action) query = query.ilike("action", `%${params.action}%`);
  if (params.entityType) query = query.eq("entity_type", params.entityType);
  if (params.actor) query = query.eq("actor_id", params.actor);
  if (params.since) query = query.gte("occurred_at", params.since);
  const [logs, authEvents] = await Promise.all([
    query,
    db.rpc("admin_auth_events", { p_limit: 200 }),
  ]);
  return {
    logs: logs.data ?? [],
    authEvents: (authEvents.data ?? []) as Array<{
      event_id: string;
      occurred_at: string;
      action: string;
      actor: string;
      ip_address: string | null;
    }>,
    authError: authEvents.error?.message ?? null,
  };
}

export async function loadSettingsAdmin() {
  const db = createSupabaseAdminClient();
  const [settings, schedules] = await Promise.all([
    db
      .from("platform_settings")
      .select("key, value, description, is_public, updated_by, updated_at")
      .order("key"),
    db.from("live_sync_schedule").select("*").order("provider_slug"),
  ]);
  return { settings: settings.data ?? [], schedules: schedules.data ?? [] };
}
