/**
 * Server-side administrative operations.
 *
 * Every function here performs a real change or calls the service that does,
 * then writes an audit row. Validation is repeated on the server; the console
 * is not trusted to submit a legal transition.
 */

import { adminApiFetch } from "@/lib/admin/backend";
import { cleanText, isUuid, recordAudit } from "@/lib/admin/api";
import type { AdminIdentity } from "@/lib/admin/guard";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export type OperationResult = {
  status: number;
  body: Record<string, unknown>;
};

const SUBMISSION_TRANSITIONS: Record<string, string[]> = {
  draft: ["submitted", "archived"],
  submitted: ["under_review", "quarantined", "rejected", "archived"],
  under_review: ["approved", "rejected", "quarantined", "archived"],
  quarantined: ["under_review", "rejected", "archived"],
  approved: ["ingestion_pending", "restricted", "archived"],
  ingestion_pending: ["processing", "quarantined", "rejected", "archived"],
  processing: ["published", "restricted", "quarantined", "rejected", "archived"],
  restricted: ["published", "archived"],
  published: ["archived"],
  rejected: ["archived", "draft"],
  archived: [],
};

const REVIEWED_SUBMISSION_STATES = new Set([
  "approved",
  "rejected",
  "quarantined",
  "ingestion_pending",
  "processing",
  "published",
  "restricted",
]);

const CLASSIFICATIONS = new Set([
  "public",
  "open_licensed",
  "restricted",
  "commercial",
  "institutional",
  "sensitive",
]);

const LICENSE_STATES = new Set(["unreviewed", "confirmed", "requires_review", "restricted"]);

function fail(status: number, code: string, message: string): OperationResult {
  return { status, body: { error: code, message } };
}

function ok(body: Record<string, unknown>, status = 200): OperationResult {
  return { status, body: { ok: true, ...body } };
}

function actorLabel(identity: AdminIdentity): string {
  return identity.email ?? identity.displayName ?? identity.id;
}

async function audited(
  identity: AdminIdentity,
  action: string,
  entityType: string,
  entityId: string | null,
  before: unknown,
  after: unknown,
  requestId: string,
): Promise<OperationResult | null> {
  const written = await recordAudit(identity, action, entityType, entityId, before, after, requestId);
  if (!written) {
    return fail(
      500,
      "audit_failed",
      "The change was applied but could not be written to the audit log. Treat this as an incident and review the record.",
    );
  }
  return null;
}

export async function performAdminOperation(
  identity: AdminIdentity,
  payload: Record<string, unknown>,
  requestId: string,
): Promise<OperationResult> {
  const action = cleanText(payload.action, 64);
  if (!action) return fail(400, "invalid_action", "An action name is required.");

  if (action === "provider.toggle") {
    const provider = cleanText(payload.provider, 64);
    if (!provider) return fail(400, "invalid_provider", "A provider slug is required.");
    if (typeof payload.enabled !== "boolean") {
      return fail(400, "invalid_state", "enabled must be true or false.");
    }
    const result = await adminApiFetch<Record<string, unknown>>(
      `/admin/providers/${encodeURIComponent(provider)}`,
      {
        method: "PATCH",
        body: JSON.stringify({
          enabled: payload.enabled,
          note: cleanText(payload.note, 500),
        }),
        headers: { "x-nci-admin-actor": actorLabel(identity) },
      },
    );
    if (!result.ok) return fail(result.status, "provider_update_failed", result.error);
    return ok({ result: result.data });
  }

  if (action === "provider.sync" || action === "sync.retry") {
    const path =
      action === "provider.sync"
        ? `/admin/sync/${encodeURIComponent(String(cleanText(payload.provider, 64) ?? ""))}`
        : `/admin/sync/jobs/${encodeURIComponent(String(cleanText(payload.jobId, 64) ?? ""))}/retry`;
    if (action === "provider.sync" && !cleanText(payload.provider, 64)) {
      return fail(400, "invalid_provider", "A provider slug is required.");
    }
    if (action === "sync.retry" && !cleanText(payload.jobId, 64)) {
      return fail(400, "invalid_job", "A job id is required.");
    }
    const result = await adminApiFetch<Record<string, unknown>>(path, {
      method: "POST",
      headers: {
        "x-nci-admin-actor": actorLabel(identity),
        "x-request-id": requestId,
      },
    });
    if (!result.ok) return fail(result.status, "sync_failed", result.error);
    return ok({ result: result.data });
  }

  if (action === "sync.cancel") {
    const jobId = cleanText(payload.jobId, 64);
    if (!jobId) return fail(400, "invalid_job", "A job id is required.");
    const result = await adminApiFetch<Record<string, unknown>>(
      `/admin/sync/jobs/${encodeURIComponent(jobId)}/cancel`,
      {
        method: "POST",
        headers: {
          "x-nci-admin-actor": actorLabel(identity),
          "x-request-id": requestId,
        },
      },
    );
    if (!result.ok) return fail(result.status, "cancel_failed", result.error);
    return ok({ result: result.data });
  }

  if (action === "submission.review") {
    if (!isUuid(payload.id)) return fail(400, "invalid_id", "A valid submission id is required.");
    const to = cleanText(payload.to, 32);
    if (!to) return fail(400, "invalid_status", "A target status is required.");
    const note = cleanText(payload.note, 1000);

    const db = createSupabaseAdminClient();
    const { data: before } = await db
      .from("dataset_submissions")
      .select("status, name, slug")
      .eq("id", payload.id)
      .maybeSingle();
    if (!before) return fail(404, "not_found", "Submission not found.");
    const allowed = SUBMISSION_TRANSITIONS[before.status] ?? [];
    if (!allowed.includes(to)) {
      return fail(
        409,
        "invalid_transition",
        `A submission cannot move from ${before.status} to ${to}. Allowed: ${allowed.join(", ") || "none"}.`,
      );
    }
    if (["rejected", "quarantined", "archived"].includes(to) && (!note || note.length < 3)) {
      return fail(400, "note_required", "A decision note is required when rejecting, quarantining or archiving.");
    }

    const reviewer = REVIEWED_SUBMISSION_STATES.has(to) ? actorLabel(identity) : null;
    const { data, error } = await db
      .from("dataset_submissions")
      .update({
        status: to,
        reviewed_by: reviewer,
        reviewed_at: reviewer ? new Date().toISOString() : null,
        decision_note: note,
      })
      .eq("id", payload.id)
      .select("id, status, reviewed_by, state_changed_at")
      .single();
    if (error) {
      return fail(400, "transition_rejected", "The database rejected this submission transition.");
    }
    const auditFailure = await audited(
      identity,
      `dataset_submission.${to}`,
      "dataset_submission",
      payload.id,
      before,
      { status: to, note },
      requestId,
    );
    if (auditFailure) return auditFailure;
    return ok({ submission: data });
  }

  if (action === "dataset.license") {
    if (!isUuid(payload.id)) return fail(400, "invalid_id", "A valid dataset id is required.");
    const classification = cleanText(payload.classification, 32);
    const reviewStatus = cleanText(payload.licenseReviewStatus, 32);
    const note = cleanText(payload.note, 1000);
    if (!classification || !CLASSIFICATIONS.has(classification)) {
      return fail(400, "invalid_classification", "Unknown dataset classification.");
    }
    if (!reviewStatus || !LICENSE_STATES.has(reviewStatus)) {
      return fail(400, "invalid_license_review", "Unknown licence-review outcome.");
    }
    if (!note || note.length < 3) {
      return fail(400, "note_required", "A licence-review note is required.");
    }

    const db = createSupabaseAdminClient();
    const { data: before } = await db
      .from("datasets")
      .select("status, classification, license_review_status")
      .eq("id", payload.id)
      .maybeSingle();
    if (!before) return fail(404, "not_found", "Dataset not found.");
    if (
      before.status === "published" &&
      (!["public", "open_licensed"].includes(classification) ||
        !["confirmed", "restricted"].includes(reviewStatus))
    ) {
      return fail(
        409,
        "published_dataset_restriction",
        "A published dataset must remain public/open-licensed with a completed licence review. Archive or withdraw it first.",
      );
    }

    const { data, error } = await db
      .from("datasets")
      .update({
        classification,
        license_review_status: reviewStatus,
        license_review_note: note,
        license_reviewed_by: actorLabel(identity),
        license_reviewed_at: new Date().toISOString(),
      })
      .eq("id", payload.id)
      .select("id, classification, license_review_status, license_reviewed_at")
      .single();
    if (error) {
      return fail(400, "license_update_rejected", "The database rejected this licence review.");
    }
    const auditFailure = await audited(
      identity,
      "dataset.license_review",
      "dataset",
      payload.id,
      before,
      { classification, license_review_status: reviewStatus, note },
      requestId,
    );
    if (auditFailure) return auditFailure;
    return ok({ dataset: data });
  }

  if (action === "insight.review") {
    if (!isUuid(payload.id)) return fail(400, "invalid_id", "A valid insight id is required.");
    const reviewStatus = cleanText(payload.reviewStatus, 32);
    if (!reviewStatus || !["approved", "rejected", "obsolete"].includes(reviewStatus)) {
      return fail(400, "invalid_review", "reviewStatus must be approved, rejected or obsolete.");
    }
    const note = cleanText(payload.note, 1000);
    if (reviewStatus !== "approved" && (!note || note.length < 3)) {
      return fail(400, "note_required", "A note is required when rejecting or retiring an insight.");
    }

    const db = createSupabaseAdminClient();
    const { data: before } = await db
      .from("climate_insights")
      .select("status, review_status, title")
      .eq("id", payload.id)
      .maybeSingle();
    if (!before) return fail(404, "not_found", "Insight not found.");

    const status = reviewStatus === "approved" ? "active" : reviewStatus === "rejected" ? "retracted" : "expired";
    const { data, error } = await db
      .from("climate_insights")
      .update({
        review_status: reviewStatus,
        status,
        reviewed_by: actorLabel(identity),
        reviewed_at: new Date().toISOString(),
        review_note: note,
      })
      .eq("id", payload.id)
      .select("id, status, review_status, reviewed_by, reviewed_at")
      .single();
    if (error) {
      return fail(400, "review_rejected", "The database rejected this review.");
    }
    const auditFailure = await audited(
      identity,
      `insight.${reviewStatus}`,
      "climate_insight",
      payload.id,
      before,
      { status, review_status: reviewStatus, note },
      requestId,
    );
    if (auditFailure) return auditFailure;
    return ok({ insight: data });
  }

  if (action === "alert.transition") {
    if (!isUuid(payload.id)) return fail(400, "invalid_id", "A valid alert id is required.");
    const transition = cleanText(payload.transition, 24);
    const allowed = ["submit", "approve", "reject", "publish", "expire", "cancel", "revise"];
    if (!transition || !allowed.includes(transition)) {
      return fail(400, "invalid_transition", "Unknown alert transition.");
    }
    const needsApprover = ["publish", "expire", "cancel"].includes(transition);
    const key = needsApprover
      ? process.env.NCI_RISK_APPROVER_KEY
      : process.env.NCI_RISK_REVIEWER_KEY;
    if (!key) {
      return fail(
        503,
        "operator_key_missing",
        needsApprover
          ? "NCI_RISK_APPROVER_KEY is not configured in the web environment; publication is refused."
          : "NCI_RISK_REVIEWER_KEY is not configured in the web environment; review is refused.",
      );
    }
    const note = cleanText(payload.note, 500);
    if (["reject", "cancel", "revise"].includes(transition) && (!note || note.length < 3)) {
      return fail(400, "note_required", "A note is required for this alert transition.");
    }
    const result = await adminApiFetch<Record<string, unknown>>(
      `/risk/alerts/${encodeURIComponent(payload.id)}/transition`,
      {
        method: "POST",
        headers: {
          "x-nci-operator-key": key,
          "x-nci-admin-actor": actorLabel(identity),
          "x-request-id": requestId,
        },
        body: JSON.stringify({
          action: transition,
          actor: actorLabel(identity),
          note: note ?? null,
        }),
      },
    );
    if (!result.ok) return fail(result.status, "alert_transition_failed", result.error);
    const auditFailure = await audited(
      identity,
      `alert.${transition}`,
      "alert",
      payload.id,
      null,
      { status: result.data.status, note },
      requestId,
    );
    if (auditFailure) return auditFailure;
    return ok({ result: result.data });
  }

  if (action === "model.promote") {
    if (!isUuid(payload.id)) return fail(400, "invalid_model", "A valid model version id is required.");
    const toStatus = cleanText(payload.toStatus, 32);
    const rationale = cleanText(payload.rationale, 2000);
    if (!toStatus || !["approved", "deployed", "retired", "rejected"].includes(toStatus)) {
      return fail(400, "invalid_status", "Unknown model promotion target.");
    }
    if (!rationale || rationale.length < 10) {
      return fail(400, "invalid_rationale", "A written rationale of at least 10 characters is required.");
    }
    const db = createSupabaseAdminClient();
    const { data, error } = await db.rpc("promote_model_version", {
      p_model_version_id: payload.id,
      p_to_status: toStatus,
      p_actor_id: identity.id,
      p_actor_label: actorLabel(identity),
      p_rationale: rationale,
      p_retire_current: payload.retireCurrent === true,
    });
    if (error) {
      return fail(
        400,
        "promotion_rejected",
        "The database rejected this promotion. Check the lifecycle transition, stored evaluations and approval evidence.",
      );
    }
    return ok({ promotion: data });
  }

  if (action === "verification.run") {
    const kind = cleanText(payload.kind, 24) ?? "full";
    if (!["full", "quality", "crosscheck", "freshness", "coverage", "analytical", "alerts", "models", "forecast"].includes(kind)) {
      return fail(400, "invalid_kind", "Unknown verification run kind.");
    }
    const result = await adminApiFetch<Record<string, unknown>>(
      `/verification/run?kind=${encodeURIComponent(kind)}`,
      {
        method: "POST",
        headers: {
          "x-nci-admin-actor": actorLabel(identity),
          "x-request-id": requestId,
        },
      },
    );
    if (!result.ok) return fail(result.status, "verification_failed", result.error);
    const body = result.data as { run?: { id?: string; status?: string; summary?: unknown } };
    const auditFailure = await audited(
      identity,
      "verification.run",
      "verification_run",
      body.run?.id ?? null,
      null,
      { kind, status: body.run?.status, summary: body.run?.summary },
      requestId,
    );
    if (auditFailure) return auditFailure;
    return ok({ result: result.data });
  }

  if (action === "verification.acknowledge") {
    if (!isUuid(payload.id)) return fail(400, "invalid_id", "A valid notification id is required.");
    const result = await adminApiFetch<Record<string, unknown>>(
      `/verification/notifications/${encodeURIComponent(String(payload.id))}/acknowledge`,
      {
        method: "POST",
        body: JSON.stringify({ note: cleanText(payload.note, 500) }),
        headers: { "x-nci-admin-actor": actorLabel(identity) },
      },
    );
    if (!result.ok) return fail(result.status, "acknowledgement_failed", result.error);
    const auditFailure = await audited(
      identity,
      "verification.notification_acknowledged",
      "monitoring_notification",
      String(payload.id),
      null,
      { note: cleanText(payload.note, 500) },
      requestId,
    );
    if (auditFailure) return auditFailure;
    return ok({ result: result.data });
  }

  if (action === "verification.improvement") {
    if (!isUuid(payload.id)) return fail(400, "invalid_id", "A valid improvement action id is required.");
    const status = cleanText(payload.status, 32);
    const note = cleanText(payload.note, 1000);
    if (!status || !["proposed", "accepted", "in_progress", "done", "rejected"].includes(status)) {
      return fail(400, "invalid_status", "Unknown improvement status.");
    }
    if (["done", "rejected"].includes(status) && (!note || note.length < 5)) {
      return fail(400, "note_required", "A decision note of at least five characters is required to complete or reject an improvement action.");
    }
    const result = await adminApiFetch<Record<string, unknown>>(
      `/verification/improvements/${encodeURIComponent(String(payload.id))}`,
      {
        method: "PATCH",
        body: JSON.stringify({ status, decision_note: note ?? "Status updated from the administration console.", actor: actorLabel(identity) }),
        headers: { "x-nci-admin-actor": actorLabel(identity) },
      },
    );
    if (!result.ok) return fail(result.status, "improvement_update_failed", result.error);
    const auditFailure = await audited(
      identity,
      `verification.improvement_${status}`,
      "improvement_action",
      String(payload.id),
      null,
      { status, note },
      requestId,
    );
    if (auditFailure) return auditFailure;
    return ok({ result: result.data });
  }

  if (action === "schedule.interval") {
    const provider = cleanText(payload.provider, 64);
    const product = cleanText(payload.product, 64);
    const interval = Number(payload.intervalMinutes);
    if (!provider || !product) return fail(400, "invalid_schedule", "provider and product are required.");
    if (!Number.isInteger(interval) || interval < 5 || interval > 10_080) {
      return fail(400, "invalid_interval", "intervalMinutes must be an integer between 5 and 10080.");
    }
    const db = createSupabaseAdminClient();
    const { data: before } = await db
      .from("live_sync_schedule")
      .select("interval_minutes, enabled")
      .eq("provider_slug", provider)
      .eq("product_slug", product)
      .maybeSingle();
    if (!before) return fail(404, "not_found", "No schedule is stored for this provider product.");
    if (!before.enabled && payload.enabled !== true) {
      return fail(409, "provider_disabled", "Enable the provider before changing its schedule.");
    }
    const { data, error } = await db
      .from("live_sync_schedule")
      .update({ interval_minutes: interval, updated_by: actorLabel(identity) })
      .eq("provider_slug", provider)
      .eq("product_slug", product)
      .select("provider_slug, product_slug, interval_minutes, enabled, updated_at")
      .single();
    if (error) return fail(400, "schedule_rejected", "The database rejected this schedule change.");
    const auditFailure = await audited(
      identity,
      "provider.schedule_updated",
      "data_provider",
      null,
      before,
      { provider, product, interval_minutes: interval },
      requestId,
    );
    if (auditFailure) return auditFailure;
    return ok({ schedule: data });
  }

  return fail(400, "unknown_action", "This administration action is not recognised.");
}
