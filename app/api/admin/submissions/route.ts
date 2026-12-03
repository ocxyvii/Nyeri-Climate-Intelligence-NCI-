import { NextResponse } from "next/server";

import {
  adminApiGuard,
  allowRequest,
  cleanText,
  isHttpUrl,
  isUuid,
  jsonError,
  readJson,
  recordAudit,
  requestId,
} from "@/lib/admin/api";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const STATES = [
  "draft",
  "submitted",
  "under_review",
  "approved",
  "rejected",
  "quarantined",
  "ingestion_pending",
  "processing",
  "published",
  "restricted",
  "archived",
] as const;

const CLASSIFICATIONS = [
  "public",
  "open_licensed",
  "restricted",
  "commercial",
  "institutional",
  "sensitive",
] as const;

export async function GET(request: Request) {
  if (!allowRequest(request, "admin-submissions", 60)) {
    return jsonError(429, "rate_limited", "Too many submission requests.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;

  try {
    const db = createSupabaseAdminClient();
    const { data, error } = await db
      .from("dataset_submissions")
      .select(
        "id, name, slug, provider_name, classification, status, reviewed_by, decision_note, state_changed_at, created_at",
      )
      .order("created_at", { ascending: false })
      .limit(200);
    if (error) return jsonError(503, "submissions_unavailable", "Submissions could not be read.");
    return NextResponse.json(
      { submissions: data ?? [], total: (data ?? []).length },
      { headers: { "cache-control": "no-store" } },
    );
  } catch {
    return jsonError(503, "submissions_unavailable", "Submissions could not be read.");
  }
}

export async function POST(request: Request) {
  if (!allowRequest(request, "admin-submission-create", 20)) {
    return jsonError(429, "rate_limited", "Too many submission requests.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;

  const body = await readJson(request);
  if (!body) return jsonError(400, "invalid_body", "A JSON object smaller than 16 KiB is required.");
  const name = cleanText(body.name, 200);
  const slug = cleanText(body.slug, 64);
  const provider = cleanText(body.provider, 200);
  const classification = body.classification;
  if (!name || !slug || !provider) {
    return jsonError(400, "missing_fields", "name, slug and provider are required.");
  }
  if (!/^[a-z0-9][a-z0-9-]{1,63}$/.test(slug)) {
    return jsonError(400, "invalid_slug", "slug must be lowercase letters, digits and hyphens.");
  }
  if (typeof classification !== "string" || !(CLASSIFICATIONS as readonly string[]).includes(classification)) {
    return jsonError(400, "invalid_classification", "Unknown dataset classification.");
  }
  const sourceUrl = body.sourceUrl;
  if (sourceUrl !== undefined && sourceUrl !== null && !isHttpUrl(sourceUrl)) {
    return jsonError(400, "invalid_source_url", "sourceUrl must be an https URL (http is accepted only for localhost).");
  }

  try {
    const db = createSupabaseAdminClient();
    const { data, error } = await db
      .from("dataset_submissions")
      .insert({
        name,
        slug,
        provider_name: provider,
        description: cleanText(body.description, 2000),
        source_url: typeof sourceUrl === "string" ? sourceUrl : null,
        licence: cleanText(body.licence, 500),
        classification,
        submitted_by: guard.identity.id,
        submitter_organisation: cleanText(body.organisation, 160),
        status: "submitted",
        metadata: { submitted_via: "admin-api" },
      })
      .select("id, name, slug, status, classification")
      .single();
    if (error) return jsonError(400, "submission_rejected", "The submission was rejected by database validation.");
    const audited = await recordAudit(
      guard.identity,
      "dataset_submission.create",
      "dataset_submission",
      data.id,
      null,
      { slug, classification, status: "submitted" },
      requestId(request),
    );
    if (!audited) return jsonError(500, "audit_failed", "The submission exists but could not be audited.");
    return NextResponse.json(
      { submission: data },
      { status: 201, headers: { "cache-control": "no-store" } },
    );
  } catch {
    return jsonError(503, "submissions_unavailable", "The submission could not be stored.");
  }
}

export async function PATCH(request: Request) {
  if (!allowRequest(request, "admin-submission-transition", 20)) {
    return jsonError(429, "rate_limited", "Too many submission changes.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;

  const body = await readJson(request);
  if (!body) return jsonError(400, "invalid_body", "A JSON object smaller than 16 KiB is required.");
  const id = body.id;
  const status = body.status;
  if (!isUuid(id)) return jsonError(400, "invalid_id", "A valid submission id is required.");
  if (typeof status !== "string" || !(STATES as readonly string[]).includes(status)) {
    return jsonError(400, "invalid_status", "Unknown submission status.");
  }
  const datasetId = cleanText(body.datasetId, 64);
  if (datasetId && !isUuid(datasetId)) {
    return jsonError(400, "invalid_dataset", "datasetId must be a UUID.");
  }

  try {
    const db = createSupabaseAdminClient();
    const { data: before } = await db
      .from("dataset_submissions")
      .select("status, name")
      .eq("id", id)
      .maybeSingle();
    if (!before) return jsonError(404, "not_found", "Submission not found.");

    const reviewedStatuses = ["approved", "rejected", "ingestion_pending", "processing", "published", "restricted"];
    const reviewer = reviewedStatuses.includes(status)
      ? guard.identity.email ?? guard.identity.displayName ?? guard.identity.id
      : null;
    const { data, error } = await db
      .from("dataset_submissions")
      .update({
        status,
        reviewed_by: reviewer,
        reviewed_at: reviewer ? new Date().toISOString() : null,
        decision_note: cleanText(body.note, 1000),
        ...(datasetId ? { dataset_id: datasetId } : {}),
      })
      .eq("id", id)
      .select("id, status, reviewed_by, state_changed_at")
      .single();

    if (error) {
      return jsonError(
        400,
        "transition_rejected",
        "The database rejected this transition. Check the permitted state sequence and required review fields.",
      );
    }
    const audited = await recordAudit(
      guard.identity,
      `dataset_submission.${status}`,
      "dataset_submission",
      id,
      before,
      { status, note: cleanText(body.note, 1000) },
      requestId(request),
    );
    if (!audited) return jsonError(500, "audit_failed", "The transition was applied but could not be audited.");
    return NextResponse.json({ submission: data }, { headers: { "cache-control": "no-store" } });
  } catch {
    return jsonError(503, "submissions_unavailable", "The submission could not be updated.");
  }
}
