import { createClient } from "@supabase/supabase-js";
import { getServerSupabaseConfig } from "@/lib/env.server";

/**
 * Privileged Supabase client. It uses the service-role key, bypasses Row Level
 * Security and must only be constructed inside a server route handler, server
 * action or worker. Never import this module from a Client Component.
 *
 * Prefer the anon-key server client (`createSupabaseServerClient`) for anything
 * that acts on behalf of a signed-in user; RLS then remains in force.
 */
export function createSupabaseAdminClient() {
  if (typeof window !== "undefined") {
    throw new Error("The Supabase service-role client is server-only.");
  }

  const { url, serviceRoleKey } = getServerSupabaseConfig();
  if (!serviceRoleKey) {
    throw new Error(
      "SUPABASE_SERVICE_ROLE_KEY is not configured; privileged server operations are unavailable.",
    );
  }

  return createClient(url, serviceRoleKey, {
    auth: { autoRefreshToken: false, persistSession: false, detectSessionInUrl: false },
    global: { headers: { "x-application-name": "nci-web-admin" } },
  });
}
