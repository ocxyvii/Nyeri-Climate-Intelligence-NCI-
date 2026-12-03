import { NextResponse } from "next/server";

import { adminApiGuard, allowRequest, cleanText, isUuid, jsonError, readJson } from "@/lib/admin/api";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request: Request) {
  if (!allowRequest(request, "admin-models", 40)) {
    return jsonError(429, "rate_limited", "Too many model requests.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;
  try {
    const db = createSupabaseAdminClient();
    const [{ data: models, error }, { data: promotions }] = await Promise.all([
      db
        .from("model_versions")
        .select(
          "id, model_key, version, name, status, framework, approved_at, deployed_at, retired_at, limitations, uncertainty_note, validation_summary",
        )
        .order("created_at", { ascending: false }),
      db
        .from("model_promotions")
        .select("id, model_version_id, from_status, to_status, actor, rationale, occurred_at")
        .order("occurred_at", { ascending: false })
        .limit(100),
    ]);
    if (error) return jsonError(503, "models_unavailable", "Model registry could not be read.");
    return NextResponse.json(
      { models: models ?? [], promotions: promotions ?? [] },
      { headers: { "cache-control": "no-store" } },
    );
  } catch {
    return jsonError(503, "models_unavailable", "Model registry could not be read.");
  }
}

export async function POST(request: Request) {
  if (!allowRequest(request, "admin-model-promote", 10)) {
    return jsonError(429, "rate_limited", "Too many model changes.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;
  const body = await readJson(request);
  if (!body) return jsonError(400, "invalid_body", "A JSON object smaller than 16 KiB is required.");

  const modelVersionId = body.modelVersionId;
  const toStatus = cleanText(body.toStatus, 32);
  const rationale = cleanText(body.rationale, 2000);
  if (!isUuid(modelVersionId)) {
    return jsonError(400, "invalid_model", "A valid modelVersionId is required.");
  }
  if (!toStatus || !["approved", "deployed", "retired", "rejected"].includes(toStatus)) {
    return jsonError(400, "invalid_status", "Unknown model promotion target.");
  }
  if (!rationale || rationale.length < 10) {
    return jsonError(400, "invalid_rationale", "A written rationale of at least 10 characters is required.");
  }

  try {
    const db = createSupabaseAdminClient();
    const { data, error } = await db.rpc("promote_model_version", {
      p_model_version_id: modelVersionId,
      p_to_status: toStatus,
      p_actor_id: guard.identity.id,
      p_actor_label: guard.identity.email ?? guard.identity.displayName ?? guard.identity.id,
      p_rationale: rationale,
      p_retire_current: body.retireCurrent === true,
    });
    if (error) {
      return jsonError(
        400,
        "promotion_rejected",
        "The database rejected this promotion. Check the lifecycle transition, stored evaluations and approval evidence.",
      );
    }
    return NextResponse.json({ promotion: data }, { headers: { "cache-control": "no-store" } });
  } catch {
    return jsonError(503, "models_unavailable", "The model promotion service is unavailable.");
  }
}
