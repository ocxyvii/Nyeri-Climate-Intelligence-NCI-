import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export type AdminOverview = {
  generatedAt: string;
  database: { reachable: boolean };
  users: {
    total: number;
    active: number;
    recentlyActive: number;
    withoutProfile: number;
    byRole: Record<string, number>;
  };
  providers: {
    total: number;
    enabled: number;
    byHealth: Record<string, number>;
    lastSuccessAt: string | null;
  };
  sync: {
    byStatus: Record<string, number>;
    failures: number;
    failures24h: number;
    lastSuccessAt: string | null;
    lastAttemptAt: string | null;
  };
  datasets: {
    total: number;
    byStatus: Record<string, number>;
    byClassification: Record<string, number>;
    restricted: number;
    unreviewedLicences: number;
    published: number;
    awaitingApproval: number;
    assets: number;
    storedBytes: number;
  };
  submissions: { total: number; byStatus: Record<string, number> };
  ingestion: {
    byStatus: Record<string, number>;
    failures: number;
    lastJobs: Array<{
      id: string;
      job_type: string;
      status: string;
      started_at: string | null;
      finished_at: string | null;
      error_summary: string | null;
    }>;
  };
  processing: {
    failedQualityChecks: number;
    latestDataEnd: string | null;
    latestAnalyticsRun: { id: string; status: string; finished_at: string | null } | null;
  };
  insights: {
    active: number;
    pendingReview: number;
    byReview: Record<string, number>;
  };
  forecasts: {
    runs: number;
    latestRunAt: string | null;
    computedVerifications: number;
    insufficientVerifications: number;
    latestEvaluation: { id: string; status: string; started_at: string; alerts_created: number } | null;
  };
  models: Array<{
    id: string;
    model_key: string;
    version: string;
    status: string;
    approved_at: string | null;
    deployed_at: string | null;
    evaluations: number;
  }>;
  alerts: {
    byStatus: Record<string, number>;
    published: number;
    pendingReview: number;
    officialWarnings: number;
  };
  integrations: { total: number; byStatus: Record<string, number> };
  storage: {
    buckets: Array<{ name: string; public: boolean }>;
    privateBuckets: number;
  };
  accessReviews: { total: number; completed: number; latestReviewer: string | null };
  recentAudit: Array<{
    id: number;
    occurred_at: string;
    action: string;
    entity_type: string;
    entity_id: string | null;
  }>;
  settings: Array<{ key: string; value: unknown; is_public: boolean }>;
};

function tally(values: Array<string | null | undefined>): Record<string, number> {
  const result: Record<string, number> = {};
  for (const value of values) {
    const key = value ?? "unknown";
    result[key] = (result[key] ?? 0) + 1;
  }
  return result;
}

function latest(values: Array<string | null | undefined>): string | null {
  let result: string | null = null;
  for (const value of values) {
    if (value && (!result || value > result)) result = value;
  }
  return result;
}

/**
 * Read-only aggregation for the administration centre.
 * Only call after getAdminIdentity() returns system_admin. The service-role
 * client is used so platform counts are not narrowed by the admin's own RLS
 * visibility; the guard, not this module, decides access.
 */
export async function loadAdminOverview(): Promise<AdminOverview> {
  const db = createSupabaseAdminClient();
  const now = new Date().toISOString();
  const dayAgo = new Date(Date.now() - 86_400_000).toISOString();
  const monthAgo = new Date(Date.now() - 30 * 86_400_000).toISOString();

  const [
    datasets,
    assets,
    submissions,
    jobs,
    syncJobs,
    quality,
    models,
    alerts,
    official,
    integrations,
    reviews,
    audit,
    settings,
    versions,
    buckets,
    profiles,
    authUsers,
    providerHealth,
    insights,
    forecastRuns,
    verifications,
    evaluations,
    analyticsRuns,
  ] = await Promise.all([
    db.from("datasets").select("id, status, classification, license_review_status").limit(5000),
    db.from("dataset_assets").select("id, byte_size").limit(5000),
    db.from("dataset_submissions").select("id, status").limit(5000),
    db
      .from("ingestion_jobs")
      .select("id, job_type, status, started_at, finished_at, error_summary")
      .order("created_at", { ascending: false })
      .limit(200),
    db
      .from("data_sync_jobs")
      .select("id, status, started_at, finished_at")
      .order("started_at", { ascending: false })
      .limit(500),
    db.from("quality_reports").select("id, status").limit(5000),
    db
      .from("model_versions")
      .select("id, model_key, version, status, approved_at, deployed_at")
      .order("created_at", { ascending: false })
      .limit(200),
    db.from("alerts").select("id, status").limit(5000),
    db.from("official_warnings").select("id", { count: "exact", head: true }),
    db.from("institutional_integrations").select("id, status").limit(1000),
    db
      .from("access_reviews")
      .select("id, status, reviewer, completed_at")
      .order("created_at", { ascending: false })
      .limit(100),
    db
      .from("audit_logs")
      .select("id, occurred_at, action, entity_type, entity_id")
      .order("occurred_at", { ascending: false })
      .limit(12),
    db.from("platform_settings").select("key, value, is_public").order("key"),
    db
      .from("dataset_versions")
      .select("id, temporal_end")
      .order("temporal_end", { ascending: false })
      .limit(1),
    db.storage.listBuckets(),
    db.from("profiles").select("id, role, is_active").limit(5000),
    db.auth.admin.listUsers({ page: 1, perPage: 200 }),
    db.from("source_health").select("provider_slug, health, enabled, last_success_at").limit(200),
    db.from("climate_insights").select("id, status, review_status").limit(5000),
    db.from("forecast_runs").select("id, generated_at").order("generated_at", { ascending: false }).limit(2000),
    db.from("forecast_verifications").select("id, status").limit(5000),
    db
      .from("warning_evaluations")
      .select("id, status, started_at, alerts_created")
      .order("started_at", { ascending: false })
      .limit(1),
    db
      .from("analytics_runs")
      .select("id, status, finished_at")
      .order("finished_at", { ascending: false })
      .limit(1),
  ]);

  const firstError = [
    datasets.error,
    assets.error,
    submissions.error,
    jobs.error,
    syncJobs.error,
    quality.error,
    models.error,
    alerts.error,
    integrations.error,
    reviews.error,
    audit.error,
    settings.error,
    versions.error,
    buckets.error,
    profiles.error,
    providerHealth.error,
    insights.error,
    forecastRuns.error,
    verifications.error,
    evaluations.error,
    analyticsRuns.error,
  ].find(Boolean);

  const datasetRows = datasets.data ?? [];
  const assetRows = assets.data ?? [];
  const modelRows = models.data ?? [];
  const evaluationCounts = await Promise.all(
    modelRows.map(async (model) => {
      const { count } = await db
        .from("model_evaluations")
        .select("id", { count: "exact", head: true })
        .eq("model_version_id", model.id);
      return count ?? 0;
    }),
  );

  const syncRows = syncJobs.data ?? [];
  const profileRows = profiles.data ?? [];
  const authRows = authUsers.data?.users ?? [];
  const profileIds = new Set(profileRows.map((row) => row.id));
  const insightRows = insights.data ?? [];
  const providerRows = providerHealth.data ?? [];
  const verificationRows = verifications.data ?? [];

  return {
    generatedAt: now,
    database: { reachable: !firstError },
    users: {
      total: authRows.length || profileRows.length,
      active: profileRows.filter((row) => row.is_active).length,
      recentlyActive: authRows.filter(
        (user) => user.last_sign_in_at && user.last_sign_in_at >= monthAgo && profileIds.has(user.id),
      ).length,
      withoutProfile: authRows.filter((user) => !profileIds.has(user.id)).length,
      byRole: tally(profileRows.map((row) => row.role)),
    },
    providers: {
      total: providerRows.length,
      enabled: providerRows.filter((row) => row.enabled).length,
      byHealth: tally(providerRows.map((row) => row.health)),
      lastSuccessAt: latest(providerRows.map((row) => row.last_success_at)),
    },
    sync: {
      byStatus: tally(syncRows.map((row) => row.status)),
      failures: syncRows.filter((row) => row.status === "failed").length,
      failures24h: syncRows.filter((row) => row.status === "failed" && row.started_at >= dayAgo).length,
      lastSuccessAt: latest(
        syncRows.filter((row) => row.status === "succeeded").map((row) => row.finished_at),
      ),
      lastAttemptAt: latest(syncRows.map((row) => row.started_at)),
    },
    datasets: {
      total: datasetRows.length,
      byStatus: tally(datasetRows.map((row) => row.status)),
      byClassification: tally(datasetRows.map((row) => row.classification)),
      restricted: datasetRows.filter((row) =>
        ["restricted", "commercial", "institutional", "sensitive"].includes(row.classification),
      ).length,
      unreviewedLicences: datasetRows.filter(
        (row) => row.license_review_status !== "confirmed",
      ).length,
      published: datasetRows.filter((row) => row.status === "published").length,
      awaitingApproval: (submissions.data ?? []).filter((row) =>
        ["submitted", "under_review"].includes(row.status),
      ).length,
      assets: assetRows.length,
      storedBytes: assetRows.reduce((sum, row) => sum + Number(row.byte_size ?? 0), 0),
    },
    submissions: {
      total: (submissions.data ?? []).length,
      byStatus: tally((submissions.data ?? []).map((row) => row.status)),
    },
    ingestion: {
      byStatus: tally((jobs.data ?? []).map((row) => row.status)),
      failures: (jobs.data ?? []).filter((row) => row.status === "failed").length,
      lastJobs: (jobs.data ?? []).slice(0, 6),
    },
    processing: {
      failedQualityChecks: (quality.data ?? []).filter((row) => row.status === "failed").length,
      latestDataEnd: versions.data?.[0]?.temporal_end ?? null,
      latestAnalyticsRun: analyticsRuns.data?.[0] ?? null,
    },
    insights: {
      active: insightRows.filter((row) => row.status === "active" && row.review_status === "approved").length,
      pendingReview: insightRows.filter((row) =>
        ["draft", "rejected", "obsolete"].includes(row.review_status),
      ).length,
      byReview: tally(insightRows.map((row) => row.review_status)),
    },
    forecasts: {
      runs: (forecastRuns.data ?? []).length,
      latestRunAt: forecastRuns.data?.[0]?.generated_at ?? null,
      computedVerifications: verificationRows.filter((row) => row.status === "computed").length,
      insufficientVerifications: verificationRows.filter((row) => row.status === "insufficient_sample").length,
      latestEvaluation: evaluations.data?.[0] ?? null,
    },
    models: modelRows.map((row, index) => ({ ...row, evaluations: evaluationCounts[index] ?? 0 })),
    alerts: {
      byStatus: tally((alerts.data ?? []).map((row) => row.status)),
      published: (alerts.data ?? []).filter((row) => row.status === "published").length,
      pendingReview: (alerts.data ?? []).filter((row) =>
        ["draft", "under_review"].includes(row.status),
      ).length,
      officialWarnings: official.count ?? 0,
    },
    integrations: {
      total: (integrations.data ?? []).length,
      byStatus: tally((integrations.data ?? []).map((row) => row.status)),
    },
    storage: {
      buckets: (buckets.data ?? []).map((bucket) => ({
        name: bucket.name,
        public: bucket.public,
      })),
      privateBuckets: (buckets.data ?? []).filter((bucket) => !bucket.public).length,
    },
    accessReviews: {
      total: (reviews.data ?? []).length,
      completed: (reviews.data ?? []).filter((row) => row.status === "completed").length,
      latestReviewer: (reviews.data ?? [])[0]?.reviewer ?? null,
    },
    recentAudit: audit.data ?? [],
    settings: settings.data ?? [],
  };
}
