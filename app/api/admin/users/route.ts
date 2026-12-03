import { NextResponse } from "next/server";

import {
  adminApiGuard,
  allowRequest,
  cleanText,
  isRole,
  jsonError,
  readJson,
  recordAudit,
  requestId,
} from "@/lib/admin/api";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request: Request) {
  if (!allowRequest(request, "admin-users", 30)) {
    return jsonError(429, "rate_limited", "Too many user-management requests.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;

  try {
    const db = createSupabaseAdminClient();
    const [{ data: authData, error: authError }, { data: profiles, error: profileError }] =
      await Promise.all([
        db.auth.admin.listUsers({ page: 1, perPage: 200 }),
        db
          .from("profiles")
          .select(
            "id, display_name, organisation, role, is_active, suspended_at, suspended_by, suspension_reason, created_at",
          ),
      ]);
    if (authError || profileError) {
      return jsonError(503, "users_unavailable", "User records could not be read.");
    }
    const byId = new Map((profiles ?? []).map((profile) => [profile.id, profile]));
    const users = (authData?.users ?? []).map((user) => {
      const profile = byId.get(user.id);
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
    return NextResponse.json(
      { users, total: users.length },
      { headers: { "cache-control": "no-store" } },
    );
  } catch {
    return jsonError(503, "users_unavailable", "User records could not be read.");
  }
}

export async function POST(request: Request) {
  if (!allowRequest(request, "admin-user-mutation", 10)) {
    return jsonError(429, "rate_limited", "Too many account changes.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;

  const body = await readJson(request);
  if (!body) return jsonError(400, "invalid_body", "A JSON object smaller than 16 KiB is required.");
  const action = body.action;
  const role = body.role;
  if (!isRole(role)) return jsonError(400, "invalid_role", "Unknown NCI role.");

  const db = createSupabaseAdminClient();
  const id = requestId(request);

  try {
    if (action === "invite") {
      const email = cleanText(body.email, 254);
      if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        return jsonError(400, "invalid_email", "A valid email address is required.");
      }
      const origin = process.env.APP_ORIGIN ?? new URL(request.url).origin;
      const { data, error } = await db.auth.admin.inviteUserByEmail(email, {
        redirectTo: `${origin}/auth/callback?next=/admin`,
      });
      if (error || !data.user) {
        return jsonError(502, "invite_failed", "Supabase Auth did not create the invitation.");
      }
      const { error: profileError } = await db.from("profiles").upsert({
        id: data.user.id,
        display_name: cleanText(body.displayName, 120),
        organisation: cleanText(body.organisation, 160),
        role,
        is_active: true,
      });
      if (profileError) {
        return jsonError(502, "profile_failed", "The invitation exists but its NCI profile could not be created.");
      }
      const audited = await recordAudit(
        guard.identity,
        "user.invite",
        "profile",
        data.user.id,
        null,
        { email, role },
        id,
      );
      if (!audited) return jsonError(500, "audit_failed", "The invitation was created but could not be audited.");
      return NextResponse.json(
        { ok: true, user_id: data.user.id, email, role },
        { status: 201, headers: { "cache-control": "no-store" } },
      );
    }

    if (action === "update") {
      const userId = cleanText(body.userId, 64);
      if (!userId) return jsonError(400, "invalid_user", "A user id is required.");
      if (userId === guard.identity.id) {
        return jsonError(400, "self_change", "Administrators cannot change their own role or active state.");
      }
      if (typeof body.isActive !== "boolean") {
        return jsonError(400, "invalid_active_state", "isActive must be true or false.");
      }
      const reason = cleanText(body.reason, 500);
      if (body.isActive === false && (!reason || reason.length < 3)) {
        return jsonError(400, "reason_required", "A suspension reason of at least 3 characters is required.");
      }
      const { data: before } = await db
        .from("profiles")
        .select("role, is_active")
        .eq("id", userId)
        .maybeSingle();
      if (!before) return jsonError(404, "profile_not_found", "No NCI profile exists for this user.");

      // Removing the last active administrator would lock the platform out of
      // its own administration workspace. Refuse rather than discover it later.
      if (before.role === "system_admin" && (role !== "system_admin" || body.isActive === false)) {
        const { count } = await db
          .from("profiles")
          .select("id", { count: "exact", head: true })
          .eq("role", "system_admin")
          .eq("is_active", true);
        if ((count ?? 0) <= 1) {
          return jsonError(
            409,
            "last_administrator",
            "This is the last active system administrator. Assign another administrator before changing this account.",
          );
        }
      }

      const { error } = await db
        .from("profiles")
        .update({
          role,
          is_active: body.isActive,
          suspended_at: body.isActive ? null : new Date().toISOString(),
          suspended_by: body.isActive ? null : guard.identity.id,
          suspension_reason: body.isActive ? null : reason,
        })
        .eq("id", userId);
      if (error) return jsonError(502, "update_failed", "The profile could not be updated.");
      const audited = await recordAudit(
        guard.identity,
        body.isActive ? "user.reactivate" : "user.suspend",
        "profile",
        userId,
        before,
        { role, is_active: body.isActive, reason: body.isActive ? null : reason },
        id,
      );
      if (!audited) return jsonError(500, "audit_failed", "The change was applied but could not be audited.");
      return NextResponse.json(
        { ok: true, user_id: userId, role, is_active: body.isActive },
        { headers: { "cache-control": "no-store" } },
      );
    }

    return jsonError(400, "unknown_action", "action must be invite or update.");
  } catch {
    return jsonError(503, "admin_unavailable", "The identity administration service is unavailable.");
  }
}
