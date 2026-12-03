import { isSupabaseConfigured } from "@/lib/env";
import { release } from "@/lib/platform-status";

export const dynamic = "force-dynamic";

/**
 * Liveness/readiness probe. Reports configuration state, never secrets.
 * `supabase.configured` only means public environment variables are present; it
 * does not assert that a database connection succeeded.
 */
export function GET() {
  return Response.json(
    {
      status: "ok",
      application: "nci-web",
      stage: release.stage,
      version: release.version,
      supabase: { configured: isSupabaseConfigured() },
      timestamp: new Date().toISOString(),
    },
    { headers: { "cache-control": "no-store" } },
  );
}
