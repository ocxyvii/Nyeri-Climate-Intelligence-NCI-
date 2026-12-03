import { NextResponse } from "next/server";

import { adminApiGuard, allowRequest, jsonError, readJson, requestId } from "@/lib/admin/api";
import { performAdminOperation } from "@/lib/admin/operations";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

/**
 * Single guarded entry point for Stage 13 administrative actions.
 *
 * Each action validates its own input on the server, calls the service that
 * performs the change and writes an audit row. The browser cannot name a
 * database table or a Python route.
 */
export async function POST(request: Request) {
  if (!allowRequest(request, "admin-operations", 20)) {
    return jsonError(429, "rate_limited", "Too many administrative actions. Wait before retrying.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;

  const body = await readJson(request, 24_576);
  if (!body) return jsonError(400, "invalid_body", "A JSON object smaller than 24 KiB is required.");

  try {
    const result = await performAdminOperation(guard.identity, body, requestId(request));
    return NextResponse.json(result.body, {
      status: result.status,
      headers: { "cache-control": "no-store" },
    });
  } catch {
    return jsonError(
      503,
      "operation_unavailable",
      "The operation could not be completed. No success is reported; check the service and audit log before retrying.",
    );
  }
}
