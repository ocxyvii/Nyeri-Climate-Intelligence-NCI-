import { NextResponse } from "next/server";

import {
  adminApiGuard,
  allowRequest,
  cleanText,
  isHttpUrl,
  jsonError,
  readJson,
  recordAudit,
  requestId,
} from "@/lib/admin/api";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const TYPES = ["rest_api", "webhook", "csv", "geojson", "netcdf", "geotiff", "parquet", "manual_exchange", "other"];
const STATUSES = ["proposed", "awaiting_approval", "approved", "active", "suspended", "retired"];
const AGREEMENTS = ["none", "under_discussion", "signed", "not_required", "unknown"];
const HEALTH = ["unknown", "healthy", "degraded", "down"];

export async function GET(request: Request) {
  if (!allowRequest(request, "admin-integrations", 40)) {
    return jsonError(429, "rate_limited", "Too many integration requests.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;
  try {
    const db = createSupabaseAdminClient();
    const { data, error } = await db
      .from("institutional_integrations")
      .select(
        "id, institution_name, purpose, integration_type, data_involved, access_requirements, agreement_status, status, health, last_checked_at, created_at",
      )
      .order("created_at", { ascending: false });
    if (error) return jsonError(503, "integrations_unavailable", "The integration registry could not be read.");
    return NextResponse.json(
      { integrations: data ?? [], total: (data ?? []).length },
      { headers: { "cache-control": "no-store" } },
    );
  } catch {
    return jsonError(503, "integrations_unavailable", "The integration registry could not be read.");
  }
}

export async function POST(request: Request) {
  if (!allowRequest(request, "admin-integration-create", 10)) {
    return jsonError(429, "rate_limited", "Too many integration changes.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;
  const body = await readJson(request);
  if (!body) return jsonError(400, "invalid_body", "A JSON object smaller than 16 KiB is required.");

  const institution = cleanText(body.institutionName, 200);
  const purpose = cleanText(body.purpose, 1000);
  const type = body.integrationType;
  if (!institution || !purpose) {
    return jsonError(400, "missing_fields", "institutionName and purpose are required.");
  }
  if (typeof type !== "string" || !TYPES.includes(type)) {
    return jsonError(400, "invalid_type", "Unknown integration type.");
  }
  const endpoint = body.endpointUrl;
  if (endpoint !== undefined && endpoint !== null && !isHttpUrl(endpoint)) {
    return jsonError(400, "invalid_endpoint", "endpointUrl must be an https URL (http is accepted only for localhost).");
  }

  try {
    const db = createSupabaseAdminClient();
    const { data, error } = await db
      .from("institutional_integrations")
      .insert({
        institution_name: institution,
        purpose,
        integration_type: type,
        data_involved: cleanText(body.dataInvolved, 1000),
        access_requirements: cleanText(body.accessRequirements, 1000),
        technical_contact: cleanText(body.technicalContact, 300),
        agreement_status: "unknown",
        status: "proposed",
        health: "unknown",
        endpoint_url: typeof endpoint === "string" ? endpoint : null,
        created_by: guard.identity.id,
        notes: cleanText(body.notes, 1000),
      })
      .select("id, institution_name, purpose, status, agreement_status, health")
      .single();
    if (error) return jsonError(400, "integration_rejected", "The registry rejected this entry.");
    const audited = await recordAudit(
      guard.identity,
      "integration.create",
      "institutional_integration",
      data.id,
      null,
      { institution, type, status: "proposed" },
      requestId(request),
    );
    if (!audited) return jsonError(500, "audit_failed", "The entry exists but could not be audited.");
    return NextResponse.json({ integration: data }, { status: 201, headers: { "cache-control": "no-store" } });
  } catch {
    return jsonError(503, "integrations_unavailable", "The integration could not be recorded.");
  }
}

export async function PATCH(request: Request) {
  if (!allowRequest(request, "admin-integration-update", 15)) {
    return jsonError(429, "rate_limited", "Too many integration changes.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;
  const body = await readJson(request);
  if (!body) return jsonError(400, "invalid_body", "A JSON object smaller than 16 KiB is required.");

  const id = cleanText(body.id, 64);
  if (!id) return jsonError(400, "invalid_id", "An integration id is required.");
  const status = body.status;
  const agreement = body.agreementStatus;
  const health = body.health;
  if (status !== undefined && (typeof status !== "string" || !STATUSES.includes(status))) {
    return jsonError(400, "invalid_status", "Unknown integration status.");
  }
  if (agreement !== undefined && (typeof agreement !== "string" || !AGREEMENTS.includes(agreement))) {
    return jsonError(400, "invalid_agreement", "Unknown agreement status.");
  }
  if (health !== undefined && (typeof health !== "string" || !HEALTH.includes(health))) {
    return jsonError(400, "invalid_health", "Unknown health status.");
  }

  try {
    const db = createSupabaseAdminClient();
    const { data: before } = await db
      .from("institutional_integrations")
      .select("status, agreement_status, health")
      .eq("id", id)
      .maybeSingle();
    if (!before) return jsonError(404, "not_found", "Integration not found.");
    const { data, error } = await db
      .from("institutional_integrations")
      .update({
        ...(typeof status === "string" ? { status } : {}),
        ...(typeof agreement === "string" ? { agreement_status: agreement } : {}),
        ...(typeof health === "string" ? { health } : {}),
        ...(cleanText(body.notes, 1000) ? { notes: cleanText(body.notes, 1000) } : {}),
        ...(health && health !== "unknown" ? { last_checked_at: new Date().toISOString() } : {}),
      })
      .eq("id", id)
      .select("id, status, agreement_status, health, last_checked_at")
      .single();
    if (error) {
      return jsonError(
        400,
        "update_rejected",
        "The database rejected this change. An active integration requires a signed agreement or documented no-agreement-required decision.",
      );
    }
    const audited = await recordAudit(
      guard.identity,
      "integration.update",
      "institutional_integration",
      id,
      before,
      { status, agreement, health },
      requestId(request),
    );
    if (!audited) return jsonError(500, "audit_failed", "The change was applied but could not be audited.");
    return NextResponse.json({ integration: data }, { headers: { "cache-control": "no-store" } });
  } catch {
    return jsonError(503, "integrations_unavailable", "The integration could not be updated.");
  }
}
