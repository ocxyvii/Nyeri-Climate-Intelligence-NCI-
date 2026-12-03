/**
 * Server-only access to the Python administration API.
 *
 * The browser never holds NCI_CLIMATE_ADMIN_KEY. The console's route handlers
 * and server components call this module after the Supabase system_admin guard
 * has passed.
 */

const DEFAULT_BASE = "http://127.0.0.1:8787";

export type AdminApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; status: number; error: string };

export function climateApiBase(): string {
  const configured = process.env.NCI_CLIMATE_API_URL ?? DEFAULT_BASE;
  try {
    const url = new URL(configured);
    return url.origin;
  } catch {
    return DEFAULT_BASE;
  }
}

export function adminApiConfigured(): boolean {
  return Boolean(process.env.NCI_CLIMATE_ADMIN_KEY);
}

export async function adminApiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<AdminApiResult<T>> {
  const key = process.env.NCI_CLIMATE_ADMIN_KEY;
  if (!key) {
    return {
      ok: false,
      status: 503,
      error:
        "NCI_CLIMATE_ADMIN_KEY is not configured. Operational actions are unavailable until the web server holds the same key as the Python service.",
    };
  }
  const url = new URL(path, climateApiBase());
  try {
    const response = await fetch(url, {
      ...init,
      headers: {
        accept: "application/json",
        "content-type": "application/json",
        "x-nci-admin-key": key,
        ...(init.headers ?? {}),
      },
      cache: "no-store",
      signal: AbortSignal.timeout(120_000),
    });
    const text = await response.text();
    let body: unknown = null;
    try {
      body = text ? JSON.parse(text) : null;
    } catch {
      body = null;
    }
    if (!response.ok) {
      const detail =
        body && typeof body === "object" && "detail" in body
          ? String((body as { detail: unknown }).detail)
          : `The administration API answered HTTP ${response.status}.`;
      return { ok: false, status: response.status, error: detail };
    }
    return { ok: true, data: body as T };
  } catch {
    return {
      ok: false,
      status: 503,
      error:
        "The climate administration API did not answer. Start the Python service and retry; no action was recorded.",
    };
  }
}
