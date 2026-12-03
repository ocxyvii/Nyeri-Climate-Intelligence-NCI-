import { NextResponse } from "next/server";

import { getAdminIdentity, type AdminIdentity } from "@/lib/admin/guard";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export const ROLES = [
  "member",
  "institutional_analyst",
  "institutional_manager",
  "system_admin",
] as const;

export type Role = (typeof ROLES)[number];

export type AdminApiGuard =
  | { ok: true; identity: AdminIdentity }
  | { ok: false; response: NextResponse };

export function jsonError(status: number, code: string, message: string) {
  return NextResponse.json(
    { error: code, message },
    { status, headers: { "cache-control": "no-store" } },
  );
}

export async function adminApiGuard(): Promise<AdminApiGuard> {
  const guard = await getAdminIdentity();
  if (guard.ok) return guard;
  const status =
    guard.reason === "unauthenticated" ? 401 : guard.reason === "forbidden" ? 403 : 503;
  return { ok: false, response: jsonError(status, guard.reason, guard.message) };
}

/**
 * Per-process fixed-window throttle for privileged API routes.
 *
 * This is a defence-in-depth control, not a distributed rate limiter. A
 * multi-instance deployment must put a shared limiter at the edge.
 */
const windows = new Map<string, { count: number; reset: number }>();

export function allowRequest(request: Request, bucket: string, limit = 30, windowMs = 60_000) {
  const forwarded = request.headers.get("x-forwarded-for") ?? "";
  const key = `${bucket}:${forwarded.split(",")[0]?.trim() || "local"}`;
  const now = Date.now();
  const entry = windows.get(key);
  if (!entry || entry.reset <= now) {
    windows.set(key, { count: 1, reset: now + windowMs });
    return true;
  }
  entry.count += 1;
  return entry.count <= limit;
}

export async function readJson(request: Request, maxBytes = 16_384): Promise<Record<string, unknown> | null> {
  const declared = Number(request.headers.get("content-length") ?? "0");
  if (declared > maxBytes) return null;
  try {
    const text = await request.text();
    if (Buffer.byteLength(text, "utf8") > maxBytes) return null;
    const parsed = JSON.parse(text) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return null;
    return parsed as Record<string, unknown>;
  } catch {
    return null;
  }
}

export function isRole(value: unknown): value is Role {
  return typeof value === "string" && (ROLES as readonly string[]).includes(value);
}

export function cleanText(value: unknown, max = 500): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  if (!trimmed || trimmed.length > max) return null;
  return trimmed;
}

export function isHttpUrl(value: unknown): value is string {
  if (typeof value !== "string" || value.length > 2048) return false;
  try {
    const url = new URL(value);
    return (
      url.protocol === "https:" ||
      (url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname))
    );
  } catch {
    return false;
  }
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export function isUuid(value: unknown): value is string {
  return typeof value === "string" && UUID.test(value);
}

export async function recordAudit(
  identity: AdminIdentity,
  action: string,
  entityType: string,
  entityId: string | null,
  before: unknown,
  after: unknown,
  requestId: string,
): Promise<boolean> {
  try {
    const db = createSupabaseAdminClient();
    const { error } = await db.from("audit_logs").insert({
      actor_id: identity.id,
      actor_role: "system_admin",
      action,
      entity_type: entityType,
      entity_id: entityId,
      before: before ?? null,
      after: after ?? null,
      request_id: requestId,
    });
    return !error;
  } catch {
    return false;
  }
}

export function requestId(request: Request): string {
  const supplied = request.headers.get("x-request-id");
  if (supplied && /^[a-zA-Z0-9_-]{8,80}$/.test(supplied)) return supplied;
  return crypto.randomUUID();
}
