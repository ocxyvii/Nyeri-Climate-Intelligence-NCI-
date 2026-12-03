/**
 * Server-only environment access.
 *
 * Import this from route handlers, instrumentation and other server modules
 * only. It reads `SUPABASE_SERVICE_ROLE_KEY`, `NCI_SUPABASE_SERVICE_ROLE_KEY`
 * and `NCI_DATABASE_URL`; none of those names may ever be exported through the
 * browser client. Errors and summaries name variables, never values.
 */

export type ServerEnvSummary = {
  environment: string;
  supabaseHost: string | null;
  databaseHost: string | null;
  databaseName: string | null;
  objectStore: string;
  storageBucket: string;
};

export type ServerEnvReport = {
  ok: boolean;
  errors: string[];
  warnings: string[];
  summary: ServerEnvSummary;
};

function value(name: string): string {
  return (process.env[name] ?? "").trim();
}

function isHttpUrl(input: string): boolean {
  try {
    const url = new URL(input);
    return url.protocol === "https:" || url.hostname === "localhost" || url.hostname === "127.0.0.1";
  } catch {
    return false;
  }
}

function hostOf(input: string): string | null {
  try {
    return new URL(input).hostname;
  } catch {
    return null;
  }
}

/** Supabase project endpoint and the keys used by server-side clients. */
export function getServerSupabaseConfig(): {
  url: string;
  anonKey: string;
  serviceRoleKey: string | null;
} {
  const url = value("NEXT_PUBLIC_SUPABASE_URL");
  const anonKey = value("NEXT_PUBLIC_SUPABASE_ANON_KEY");
  const serviceRoleKey =
    value("SUPABASE_SERVICE_ROLE_KEY") || value("NCI_SUPABASE_SERVICE_ROLE_KEY") || null;

  if (!isHttpUrl(url)) {
    throw new Error(
      "NEXT_PUBLIC_SUPABASE_URL is missing or is not an https URL. Copy the Project URL from Supabase Project Settings -> API.",
    );
  }
  if (anonKey.length <= 20) {
    throw new Error("NEXT_PUBLIC_SUPABASE_ANON_KEY is missing. Copy the anon/public key from Supabase Project Settings -> API.");
  }
  if (serviceRoleKey !== null && serviceRoleKey.length <= 20) {
    throw new Error(
      "SUPABASE_SERVICE_ROLE_KEY is present but too short to be a key. Remove it or copy the service_role key from Supabase Project Settings -> API.",
    );
  }

  return { url, anonKey, serviceRoleKey };
}

/**
 * Validate server configuration at startup. This cannot prove the database is
 * reachable; `/api/health/database` does that with a live probe.
 */
export function validateServerEnv(): ServerEnvReport {
  const errors: string[] = [];
  const warnings: string[] = [];

  const environment = value("NCI_ENVIRONMENT") || process.env.NODE_ENV || "development";
  const supabaseUrl = value("NEXT_PUBLIC_SUPABASE_URL");
  const anonKey = value("NEXT_PUBLIC_SUPABASE_ANON_KEY");
  const serviceRoleKey =
    value("SUPABASE_SERVICE_ROLE_KEY") || value("NCI_SUPABASE_SERVICE_ROLE_KEY");
  const databaseUrl = value("NCI_DATABASE_URL") || value("DATABASE_URL");
  const objectStore = value("NCI_OBJECT_STORE") || "local";
  const storageBucket = value("NCI_STORAGE_BUCKET") || "nci-datasets";

  if (!isHttpUrl(supabaseUrl)) {
    errors.push("NEXT_PUBLIC_SUPABASE_URL is missing or invalid (expected an https project URL).");
  }
  if (anonKey.length <= 20) {
    errors.push("NEXT_PUBLIC_SUPABASE_ANON_KEY is missing or invalid.");
  }
  if (serviceRoleKey.length <= 20) {
    warnings.push(
      "SUPABASE_SERVICE_ROLE_KEY is not set; privileged server health and storage checks are limited to the anon role.",
    );
    if (objectStore === "supabase") {
      errors.push(
        "NCI_OBJECT_STORE=supabase requires SUPABASE_SERVICE_ROLE_KEY (or NCI_SUPABASE_SERVICE_ROLE_KEY).",
      );
    }
  }

  let databaseHost: string | null = null;
  let databaseName: string | null = null;
  if (!databaseUrl) {
    errors.push(
      "NCI_DATABASE_URL is not set. Use the Supabase Session pooler URI; the Next.js data layer and Python service cannot read the schema without it.",
    );
  } else {
    try {
      const parsed = new URL(databaseUrl);
      if (parsed.protocol !== "postgres:" && parsed.protocol !== "postgresql:") {
        errors.push(
          "NCI_DATABASE_URL must be a postgresql:// connection string, not a project URL.",
        );
      }
      databaseHost = parsed.hostname || null;
      databaseName = parsed.pathname.replace(/^\//, "") || null;
      if (!parsed.port && !parsed.hostname.endsWith(".supabase.co") && !parsed.hostname.includes("pooler.supabase.com")) {
        warnings.push("NCI_DATABASE_URL has no explicit port; PostgreSQL will use 5432.");
      }
    } catch {
      errors.push("NCI_DATABASE_URL is not a valid connection URL.");
    }
  }

  if (!["local", "supabase"].includes(objectStore)) {
    errors.push("NCI_OBJECT_STORE must be 'local' or 'supabase'.");
  }
  if (environment === "production" && objectStore === "local") {
    warnings.push(
      "NCI_OBJECT_STORE=local in production; downloaded products will live on the container filesystem unless a Supabase bucket is configured.",
    );
  }

  return {
    ok: errors.length === 0,
    errors,
    warnings,
    summary: {
      environment,
      supabaseHost: hostOf(supabaseUrl),
      databaseHost,
      databaseName,
      objectStore,
      storageBucket,
    },
  };
}
