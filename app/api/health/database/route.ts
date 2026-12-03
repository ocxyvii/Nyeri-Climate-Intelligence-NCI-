import { NextResponse } from "next/server";
import { getServerSupabaseConfig } from "@/lib/env.server";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const REQUIRED_BUCKET = "nci-datasets";
const PROBE_TIMEOUT_MS = 6_000;

type Probe = { ok: boolean; detail: string };

/**
 * Live Supabase readiness probe.
 *
 * It proves the project is reachable with the configured keys, whether the NCI
 * schema is exposed through PostgREST, and whether the private storage bucket
 * exists. It never returns a key, and the service-role client stays on the
 * server. A missing schema is a 503: the site may render, but database-backed
 * routes cannot work.
 */
export async function GET() {
  const timestamp = new Date().toISOString();
  let config: ReturnType<typeof getServerSupabaseConfig>;
  try {
    config = getServerSupabaseConfig();
  } catch (error) {
    return NextResponse.json(
      {
        status: "not_configured",
        configured: false,
        error: error instanceof Error ? error.message : "Supabase is not configured.",
        timestamp,
      },
      { status: 503, headers: { "cache-control": "no-store" } },
    );
  }

  const checks: Record<string, Probe> = {};
  let projectReachable = false;

  try {
    const response = await fetch(`${config.url}/auth/v1/health`, {
      headers: { apikey: config.anonKey },
      cache: "no-store",
      signal: AbortSignal.timeout(PROBE_TIMEOUT_MS),
    });
    projectReachable = response.ok;
    checks.auth = { ok: response.ok, detail: `HTTP ${response.status}` };
  } catch (error) {
    checks.auth = {
      ok: false,
      detail: error instanceof Error ? error.name : "request failed",
    };
  }

  let schema: "applied" | "missing" | "restricted" | "unknown" = "unknown";
  let storage: "private" | "public" | "missing" | "unknown" = "unknown";

  if (config.serviceRoleKey) {
    try {
      const admin = createSupabaseAdminClient();

      const { error } = await admin.from("datasets").select("id").limit(1);
      if (!error) {
        schema = "applied";
      } else if (
        error.code === "42P01" ||
        error.code === "PGRST205" ||
        /does not exist|could not find the table|schema cache/i.test(error.message)
      ) {
        schema = "missing";
      } else if (error.code === "42501" || /permission denied/i.test(error.message)) {
        schema = "restricted";
      }
      checks.schema = {
        ok: schema === "applied",
        detail: error ? `code ${error.code ?? "unknown"}` : "public.datasets is readable",
      };

      const { data: buckets, error: bucketError } = await admin.storage.listBuckets();
      const bucket = buckets?.find((item) => item.name === REQUIRED_BUCKET);
      if (bucketError) {
        checks.storage = { ok: false, detail: `code ${bucketError.name || "storage_error"}` };
      } else if (!bucket) {
        storage = "missing";
        checks.storage = {
          ok: false,
          detail: `${REQUIRED_BUCKET} bucket is missing; apply migration 0005.`,
        };
      } else {
        storage = bucket.public ? "public" : "private";
        checks.storage = {
          ok: !bucket.public,
          detail: bucket.public
            ? `${REQUIRED_BUCKET} is PUBLIC and must be made private.`
            : `${REQUIRED_BUCKET} is private.`,
        };
      }
    } catch (error) {
      checks.privileged = {
        ok: false,
        detail: error instanceof Error ? error.name : "service-role probe failed",
      };
    }
  } else {
    checks.privileged = {
      ok: false,
      detail: "service-role key not configured; schema and storage not probed.",
    };
  }

  const status =
    projectReachable && schema === "applied" && storage === "private"
      ? "ok"
      : projectReachable
        ? "degraded"
        : "unavailable";

  return NextResponse.json(
    {
      status,
      configured: true,
      project: new URL(config.url).hostname,
      schema,
      storage,
      checks,
      missing_schema_migration:
        schema === "missing"
          ? "The NCI migrations have not been applied to this project. Apply supabase/migrations in filename order (see NCI_DATABASE_SETUP.md)."
          : null,
      timestamp,
    },
    { status: status === "ok" ? 200 : 503, headers: { "cache-control": "no-store" } },
  );
}
