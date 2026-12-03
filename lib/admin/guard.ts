import { isSupabaseConfigured } from "@/lib/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

export type AdminIdentity = {
  id: string;
  email: string | null;
  displayName: string | null;
  organisation: string | null;
};

export type AdminGuardResult =
  | { ok: true; identity: AdminIdentity }
  | {
      ok: false;
      reason: "unconfigured" | "unauthenticated" | "forbidden" | "error";
      message: string;
    };

/**
 * Server-side administrator gate.
 *
 * Authentication is established by Supabase Auth; authorisation is read from
 * the profiles table, never from a client-supplied role or a hidden button.
 * The service-role client is not used until this check passes.
 */
export async function getAdminIdentity(): Promise<AdminGuardResult> {
  if (!isSupabaseConfigured()) {
    return {
      ok: false,
      reason: "unconfigured",
      message:
        "Supabase Auth is not configured. Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY.",
    };
  }

  try {
    const supabase = await createSupabaseServerClient();
    const {
      data: { user },
      error: userError,
    } = await supabase.auth.getUser();

    if (userError || !user) {
      return {
        ok: false,
        reason: "unauthenticated",
        message: "Sign in with an authorised administrator account to open this workspace.",
      };
    }

    const { data: profile, error: profileError } = await supabase
      .from("profiles")
      .select("role, display_name, organisation, is_active")
      .eq("id", user.id)
      .maybeSingle();

    if (profileError) {
      return {
        ok: false,
        reason: "error",
        message:
          "The administrator profile could not be read. The database schema may not be applied or RLS denied the request.",
      };
    }
    if (!profile || profile.is_active !== true) {
      return {
        ok: false,
        reason: "forbidden",
        message: "This account is inactive or has no NCI profile.",
      };
    }
    if (profile.role !== "system_admin") {
      return {
        ok: false,
        reason: "forbidden",
        message: "Platform administration requires the system_admin role.",
      };
    }

    return {
      ok: true,
      identity: {
        id: user.id,
        email: user.email ?? null,
        displayName: profile.display_name ?? null,
        organisation: profile.organisation ?? null,
      },
    };
  } catch {
    return {
      ok: false,
      reason: "error",
      message: "The administrator session could not be verified.",
    };
  }
}
