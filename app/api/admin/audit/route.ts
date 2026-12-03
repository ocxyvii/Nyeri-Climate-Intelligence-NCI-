import { NextResponse } from "next/server";

import { adminApiGuard, allowRequest, jsonError } from "@/lib/admin/api";
import { loadAuditLog } from "@/lib/admin/console";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request: Request) {
  if (!allowRequest(request, "admin-audit", 40)) {
    return jsonError(429, "rate_limited", "Too many audit requests.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;

  const url = new URL(request.url);
  try {
    const data = await loadAuditLog({
      action: url.searchParams.get("action") ?? undefined,
      entityType: url.searchParams.get("entityType") ?? undefined,
      actor: url.searchParams.get("actor") ?? undefined,
      since: url.searchParams.get("since") ?? undefined,
    });
    return NextResponse.json(data, { headers: { "cache-control": "no-store" } });
  } catch {
    return jsonError(503, "audit_unavailable", "Audit records could not be read.");
  }
}
