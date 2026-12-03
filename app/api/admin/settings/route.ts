import { NextResponse } from "next/server";

import {
  adminApiGuard,
  allowRequest,
  cleanText,
  jsonError,
  readJson,
  recordAudit,
  requestId,
} from "@/lib/admin/api";
import { validateSetting } from "@/lib/admin/settings";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request: Request) {
  if (!allowRequest(request, "admin-settings", 40)) {
    return jsonError(429, "rate_limited", "Too many settings requests.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;
  try {
    const db = createSupabaseAdminClient();
    const { data, error } = await db
      .from("platform_settings")
      .select("key, value, description, is_public, updated_by, updated_at")
      .order("key");
    if (error) return jsonError(503, "settings_unavailable", "Settings could not be read.");
    return NextResponse.json({ settings: data ?? [] }, { headers: { "cache-control": "no-store" } });
  } catch {
    return jsonError(503, "settings_unavailable", "Settings could not be read.");
  }
}

export async function PATCH(request: Request) {
  if (!allowRequest(request, "admin-settings-update", 10)) {
    return jsonError(429, "rate_limited", "Too many settings changes.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;
  const body = await readJson(request);
  if (!body) return jsonError(400, "invalid_body", "A JSON object smaller than 16 KiB is required.");

  const key = cleanText(body.key, 120);
  if (!key) return jsonError(400, "invalid_setting", "A setting key is required.");
  if (body.value === undefined) return jsonError(400, "missing_value", "value is required.");

  const invalid = validateSetting(key, body.value);
  if (invalid) return jsonError(400, "invalid_value", invalid);

  try {
    const db = createSupabaseAdminClient();
    const { data: before } = await db
      .from("platform_settings")
      .select("value")
      .eq("key", key)
      .maybeSingle();
    if (!before) return jsonError(404, "setting_not_found", "The setting does not exist.");
    const { data, error } = await db
      .from("platform_settings")
      .update({ value: body.value, updated_by: guard.identity.id })
      .eq("key", key)
      .select("key, value, updated_at")
      .single();
    if (error) return jsonError(502, "setting_update_failed", "The setting could not be updated.");
    const audited = await recordAudit(
      guard.identity,
      "platform_setting.update",
      "platform_setting",
      null,
      before,
      { key, value: body.value },
      requestId(request),
    );
    if (!audited) return jsonError(500, "audit_failed", "The setting changed but could not be audited.");
    return NextResponse.json({ setting: data }, { headers: { "cache-control": "no-store" } });
  } catch {
    return jsonError(503, "settings_unavailable", "The setting could not be updated.");
  }
}
