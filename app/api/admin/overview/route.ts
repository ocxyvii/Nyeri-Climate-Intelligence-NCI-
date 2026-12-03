import { NextResponse } from "next/server";

import { adminApiGuard, allowRequest, jsonError } from "@/lib/admin/api";
import { loadAdminOverview } from "@/lib/admin/data";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request: Request) {
  if (!allowRequest(request, "admin-overview", 60)) {
    return jsonError(429, "rate_limited", "Too many administration requests.");
  }
  const guard = await adminApiGuard();
  if (!guard.ok) return guard.response;

  try {
    const overview = await loadAdminOverview();
    return NextResponse.json(overview, { headers: { "cache-control": "no-store" } });
  } catch {
    return jsonError(
      503,
      "overview_unavailable",
      "Operational data could not be read. Check the service-role key and schema.",
    );
  }
}
