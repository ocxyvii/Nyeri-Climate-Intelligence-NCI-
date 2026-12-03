/**
 * Next.js startup validation.
 *
 * Logs configuration problems once at boot, naming variables and never values.
 * It does not throw: a public read-only page can still render while the
 * database is being repaired. `/api/health/database` is the hard readiness
 * probe used by operators.
 */
export async function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;

  const { validateServerEnv } = await import("@/lib/env.server");
  const report = validateServerEnv();

  if (report.errors.length > 0) {
    for (const error of report.errors) console.error(`[nci:config] ${error}`);
  } else {
    console.info(
      `[nci:config] environment=${report.summary.environment} supabase=${report.summary.supabaseHost ?? "unset"} database=${report.summary.databaseHost ?? "unset"}/${report.summary.databaseName ?? "unset"} storage=${report.summary.objectStore}:${report.summary.storageBucket}`,
    );
  }
  for (const warning of report.warnings) console.warn(`[nci:config] ${warning}`);
}
