/**
 * Live system-health probes for the administration console.
 *
 * Each check performs a real request now. A failed check carries a safe reason;
 * no credential, DSN or raw provider payload is returned.
 */

import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import { adminApiFetch, adminApiConfigured, climateApiBase } from "@/lib/admin/backend";

export type HealthCheck = {
  id: string;
  label: string;
  status: "ok" | "degraded" | "down" | "unknown";
  detail: string;
  latencyMs?: number | null;
};

async function timed<T>(work: () => Promise<T>): Promise<{ value: T | null; ms: number; error: string | null }> {
  const started = Date.now();
  try {
    const value = await work();
    return { value, ms: Date.now() - started, error: null };
  } catch (error) {
    return {
      value: null,
      ms: Date.now() - started,
      error: error instanceof Error ? error.message : "request failed",
    };
  }
}

async function probe(path: string): Promise<{ ok: boolean; status: number; body: unknown; ms: number; error: string | null }> {
  const started = Date.now();
  try {
    const response = await fetch(new URL(path, climateApiBase()), {
      headers: { accept: "application/json" },
      cache: "no-store",
      signal: AbortSignal.timeout(4_000),
    });
    const text = await response.text();
    let body: unknown = null;
    try {
      body = text ? JSON.parse(text) : null;
    } catch {
      body = null;
    }
    return { ok: response.ok, status: response.status, body, ms: Date.now() - started, error: null };
  } catch (error) {
    return {
      ok: false,
      status: 0,
      body: null,
      ms: Date.now() - started,
      error: error instanceof Error ? error.name : "request failed",
    };
  }
}

export async function loadSystemHealth() {
  const db = createSupabaseAdminClient();
  const checks: HealthCheck[] = [];

  checks.push({
    id: "frontend",
    label: "Frontend availability",
    status: "ok",
    detail: "This page was rendered by the running Next.js server. A rendered page is not an uptime measurement.",
    latencyMs: null,
  });

  const database = await timed(async () => {
    const { error } = await db.from("datasets").select("id", { head: true, count: "exact" }).limit(1);
    if (error) throw new Error(`${error.code ?? "database_error"}: ${error.message}`);
    return true;
  });
  checks.push({
    id: "database",
    label: "Database connectivity",
    status: database.error ? "down" : "ok",
    detail: database.error ?? "PostgREST answered a bounded count query on public.datasets.",
    latencyMs: database.ms,
  });

  const storage = await timed(async () => {
    const { data, error } = await db.storage.listBuckets();
    if (error) throw new Error(error.message);
    const bucket = (data ?? []).find((item) => item.name === "nci-datasets");
    if (!bucket) throw new Error("nci-datasets bucket is missing.");
    if (bucket.public) throw new Error("nci-datasets is PUBLIC and must be private.");
    return { buckets: data?.length ?? 0, bucket: bucket.name };
  });
  checks.push({
    id: "storage",
    label: "Supabase Storage",
    status: storage.error ? "down" : "ok",
    detail: storage.error ?? `nci-datasets is present and private; ${String((storage.value as { buckets?: number } | null)?.buckets ?? 0)} bucket(s) visible.`,
    latencyMs: storage.ms,
  });

  const api = await probe("/health");
  checks.push({
    id: "python_api",
    label: "Python climate API",
    status: api.ok ? "ok" : api.status ? "degraded" : "down",
    detail: api.ok
      ? `HTTP ${api.status} from ${new URL(climateApiBase()).host}; service reports its implemented capabilities.`
      : `HTTP ${api.status || "no response"}${api.error ? ` (${api.error})` : ""}.`,
    latencyMs: api.ms,
  });

  const apiDatabase = await probe("/health/database");
  const apiDatabaseBody = apiDatabase.body as { status?: string; error?: string; target?: { database?: string } } | null;
  checks.push({
    id: "python_database",
    label: "Climate API database connection",
    status: apiDatabase.ok ? "ok" : apiDatabase.status ? "degraded" : "down",
    detail: apiDatabase.ok
      ? `Pooled PostgreSQL connection succeeded${apiDatabaseBody?.target?.database ? ` to ${apiDatabaseBody.target.database}` : ""}.`
      : apiDatabaseBody?.error ?? `HTTP ${apiDatabase.status || "no response"}.`,
    latencyMs: apiDatabase.ms,
  });

  if (adminApiConfigured()) {
    const admin = await adminApiFetch<{ status: string }>("/admin/ping");
    checks.push({
      id: "admin_api",
      label: "Administration operations API",
      status: admin.ok ? "ok" : admin.status === 503 ? "down" : "degraded",
      detail: admin.ok
        ? "The console holds a recognised administration credential."
        : admin.error,
      latencyMs: null,
    });
  } else {
    checks.push({
      id: "admin_api",
      label: "Administration operations API",
      status: "down",
      detail:
        "NCI_CLIMATE_ADMIN_KEY is not set. Manual synchronisation, retention and provider toggles cannot run.",
      latencyMs: null,
    });
  }

  const [providerRows, lastJobs, failedJobs, ingestionFailures, analyticsFailures] = await Promise.all([
    db.from("source_health").select("provider_slug, product_slug, health, enabled, next_sync_at, last_error").limit(200),
    db
      .from("data_sync_jobs")
      .select("id, provider_slug, product_slug, status, started_at, finished_at, error")
      .order("started_at", { ascending: false })
      .limit(20),
    db
      .from("data_sync_jobs")
      .select("id", { count: "exact", head: true })
      .eq("status", "failed")
      .gte("started_at", new Date(Date.now() - 86_400_000).toISOString()),
    db
      .from("ingestion_jobs")
      .select("id, job_type, status, started_at, error_summary")
      .eq("status", "failed")
      .order("created_at", { ascending: false })
      .limit(5),
    db
      .from("analytics_runs")
      .select("id, site, status, started_at, finished_at")
      .eq("status", "failed")
      .order("started_at", { ascending: false })
      .limit(5),
  ]);

  const providers = providerRows.data ?? [];
  const providerSummary: Record<string, number> = {};
  for (const row of providers) {
    const key = row.health ?? "unknown";
    providerSummary[key] = (providerSummary[key] ?? 0) + 1;
  }
  const now = Date.now();
  const overdue = providers.filter(
    (row) => row.enabled && row.next_sync_at && new Date(row.next_sync_at).getTime() < now,
  );
  checks.push({
    id: "providers",
    label: "External provider status",
    status:
      (providerSummary.failing ?? 0) > 0
        ? "degraded"
        : providers.length === 0
          ? "unknown"
          : "ok",
    detail:
      providers.length === 0
        ? "No provider health row is stored; no provider has reported an attempt."
        : Object.entries(providerSummary).map(([key, value]) => `${key} ${value}`).join(" · "),
    latencyMs: null,
  });

  const lastSuccess = (lastJobs.data ?? []).find((row) => row.status === "succeeded") ?? null;
  checks.push({
    id: "worker",
    label: "Background data worker",
    status: overdue.length > 0 ? "degraded" : lastSuccess ? "ok" : "unknown",
    detail:
      providers.length === 0
        ? "No schedule is stored, so the worker has nothing to run."
        : `${overdue.length} enabled product(s) are past their next recorded run.${
            lastSuccess ? ` Last success: ${lastSuccess.provider_slug} / ${lastSuccess.product_slug}.` : " No successful job is stored."
          }`,
    latencyMs: null,
  });

  const failures = failedJobs.count ?? 0;
  const failureRate = (lastJobs.data?.length ?? 0) === 0 ? null : failures / (lastJobs.data?.length ?? 1);
  checks.push({
    id: "errors",
    label: "Synchronisation error rate",
    status: failures > 0 ? "degraded" : "ok",
    detail:
      failureRate === null
        ? "No synchronisation job is stored in the recent window."
        : `${failures} failed job(s) in the last 24 hours; ${(failureRate * 100).toFixed(1)}% of the ${lastJobs.data?.length ?? 0} most recent jobs.`,
    latencyMs: null,
  });

  const recentFailures = [
    ...(ingestionFailures.data ?? []).map((row) => ({
      source: "ingestion",
      label: `${row.job_type} job`,
      at: row.started_at,
      detail: row.error_summary ?? "No error summary stored.",
    })),
    ...(analyticsFailures.data ?? []).map((row) => ({
      source: "analytics",
      label: `${row.site} analytics run`,
      at: row.started_at,
      detail: "The run failed; no result was published from it.",
    })),
    ...(lastJobs.data ?? [])
      .filter((row) => row.status === "failed")
      .map((row) => ({
        source: "provider",
        label: `${row.provider_slug} / ${row.product_slug}`,
        at: row.started_at,
        detail: row.error ?? "No error text stored.",
      })),
  ]
    .filter((item) => Boolean(item.at))
    .sort((a, b) => String(b.at).localeCompare(String(a.at)))
    .slice(0, 10);

  return {
    checkedAt: new Date().toISOString(),
    checks,
    providerSummary,
    providers,
    lastSync: lastSuccess,
    recentFailures,
    overdueProducts: overdue,
  };
}
