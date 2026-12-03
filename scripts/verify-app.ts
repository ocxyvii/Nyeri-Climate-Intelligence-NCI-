#!/usr/bin/env bun
/**
 * Stage 07 application verification.
 *
 * Checks that every workspace answers, that empty/unavailable states are
 * present where data is absent, that exports are generated from stored data,
 * and that a value rendered in the UI matches the upstream service value.
 * It does not test visual layout or screen-reader behaviour.
 */

const BASE = process.env.NCI_APP_URL ?? "http://127.0.0.1:49310";
const API = process.env.NCI_CLIMATE_API_URL ?? "http://127.0.0.1:8787";

type Check = { name: string; ok: boolean; detail?: string };
const checks: Check[] = [];

function record(name: string, ok: boolean, detail?: string) {
  checks.push({ name, ok, detail });
  console.log(`${ok ? "ok  " : "FAIL"}  ${name}${detail ? ` — ${detail}` : ""}`);
}

async function get(path: string, base = BASE) {
  const response = await fetch(new URL(path, base));
  const body = await response.text();
  return { response, body };
}

const PAGES: Array<[string, string]> = [
  ["/", "What the stored record shows"],
  ["/map", "Layer register"],
  ["/rainfall", "Rainfall across the stored record"],
  ["/temperature", "Temperature and its extremes"],
  ["/drought", "Meteorological drought, stated precisely"],
  ["/agriculture", "Rainfall seasons, dry spells"],
  ["/environment", "Environmental indicators and their actual coverage"],
  ["/warnings", "No approved NCI alert is stored"],
  ["/predictions", "Model evaluation record"],
  ["/risk", "Climate risk and early warning"],
  ["/institutional", "Cross-site comparison and trend evidence"],
  ["/reports", "Briefs generated from stored results"],
  ["/reports/climate-overview", "Method and provenance"],
  ["/reports/rainfall", "Seasonal totals"],
  ["/reports/drought", "Meteorological only"],
  ["/reports/data-quality", "Dataset acquisition state"],
  ["/data", "The evidence register behind every screen"],
  ["/about", "What this platform is"],
  ["/admin", "Administration is a restricted workspace"],
];

const FORBIDDEN = ["Lorem ipsum", "sample data", "Sample data", "placeholder value", "fake alert"];

async function main() {
  for (const [path, marker] of PAGES) {
    try {
      const { response, body } = await get(path);
      const hasMarker = body.includes(marker);
      const forbidden = FORBIDDEN.find((token) => body.includes(token));
      record(
        `page ${path}`,
        response.status === 200 && hasMarker && !forbidden,
        response.status !== 200
          ? `status ${response.status}`
          : !hasMarker
            ? `missing marker: ${marker}`
            : forbidden
              ? `forbidden content: ${forbidden}`
              : undefined,
      );
    } catch (error) {
      record(`page ${path}`, false, String(error));
    }
  }

  // -- upstream data parity -------------------------------------------------
  try {
    const upstream = await fetch(new URL("/analytics/series?indicator=rainfall_monthly_total&site=Kieni&limit=1", API));
    const payload = (await upstream.json()) as { items: Array<{ value: number }> };
    const value = payload.items[0]?.value;
    const formatted = Number(value).toLocaleString("en-GB", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    const { body } = await get("/rainfall?site=Kieni");
    record("rainfall page value matches stored result", body.includes(formatted), `expected ${formatted} mm`);
  } catch (error) {
    record("rainfall page value matches stored result", false, String(error));
  }

  try {
    const { body } = await get("/");
    record("overview shows the alert gate as closed", body.includes("333 days since last observation"));
    record(
      "overview does not present live weather",
      body.includes("No live weather feed") && body.includes("not a station observation"),
    );
  } catch (error) {
    record("overview states", false, String(error));
  }

  // -- exports --------------------------------------------------------------
  try {
    const { response, body } = await get("/api/export/series?indicator=rainfall_monthly_total&site=Kieni&limit=3");
    const type = response.headers.get("content-type") ?? "";
    record(
      "CSV export has metadata and rows",
      response.status === 200 && type.includes("text/csv") && body.startsWith("# NCI series export") && body.includes("# site,Kieni") && body.split("\n").length > 18,
      `${body.split("\n").length} lines`,
    );
  } catch (error) {
    record("CSV export", false, String(error));
  }

  try {
    const { response, body } = await get("/api/export/areas?level=ward");
    const parsed = JSON.parse(body) as { type: string; features: unknown[]; attribution?: string };
    record(
      "GeoJSON export has validated ward features",
      response.status === 200 && parsed.type === "FeatureCollection" && parsed.features.length === 30 && Boolean(parsed.attribution),
      `${parsed.features.length} features`,
    );
  } catch (error) {
    record("GeoJSON export", false, String(error));
  }

  try {
    const { response, body } = await get("/api/export/series?indicator=does_not_exist&site=Kieni");
    record("invalid export is rejected", response.status === 404, `status ${response.status} body ${body.slice(0, 40)}`);
  } catch (error) {
    record("invalid export is rejected", false, String(error));
  }

  // -- route boundary -------------------------------------------------------
  try {
    const { response } = await get("/api/risk/alerts/performance");
    record("operator-only performance route is not proxied", response.status === 404, `status ${response.status}`);
  } catch (error) {
    record("operator-only performance route is not proxied", false, String(error));
  }

  // -- administration gate --------------------------------------------------
  try {
    const { response, body } = await get("/api/admin/overview");
    const isGate = [401, 403, 503].includes(response.status);
    record(
      "administration API rejects unauthenticated requests",
      isGate && !body.includes("storedBytes") && !body.includes("recentAudit"),
      `status ${response.status}`,
    );
  } catch (error) {
    record("administration API rejects unauthenticated requests", false, String(error));
  }

  // -- security headers -----------------------------------------------------
  try {
    const response = await fetch(new URL("/", BASE));
    const required = ["x-content-type-options", "x-frame-options", "content-security-policy-report-only"];
    const missing = required.filter((header) => !response.headers.get(header));
    record("security headers are present", missing.length === 0, missing.join(", ") || "baseline headers set");
  } catch (error) {
    record("security headers are present", false, String(error));
  }

  // -- database readiness ---------------------------------------------------
  try {
    const { response, body } = await get("/api/health/database");
    const payload = JSON.parse(body) as {
      configured?: boolean;
      status?: string;
      schema?: string;
      storage?: string;
    };
    const serviceKey = process.env.SUPABASE_SERVICE_ROLE_KEY ?? process.env.NCI_SUPABASE_SERVICE_ROLE_KEY ?? "";
    const leaked = serviceKey.length > 20 && body.includes(serviceKey);
    record(
      "database health probe reports configuration without secrets",
      (response.status === 200 || response.status === 503) &&
        payload.configured === true &&
        typeof payload.schema === "string" &&
        typeof payload.storage === "string" &&
        !leaked,
      `status ${response.status}, schema ${payload.schema ?? "unknown"}, storage ${payload.storage ?? "unknown"}`,
    );
  } catch (error) {
    record("database health probe reports configuration without secrets", false, String(error));
  }

  // -- privileged key isolation --------------------------------------------
  try {
    const serviceKey = process.env.SUPABASE_SERVICE_ROLE_KEY ?? process.env.NCI_SUPABASE_SERVICE_ROLE_KEY ?? "";
    if (serviceKey.length <= 20) {
      record("service-role key absent from browser bundles", true, "key not configured; scan skipped");
    } else {
      const { existsSync, readdirSync, readFileSync, statSync } = await import("node:fs");
      const { join } = await import("node:path");
      const root = ".next/static";
      const files: string[] = [];
      const walk = (dir: string) => {
        for (const entry of readdirSync(dir)) {
          const path = join(dir, entry);
          if (statSync(path).isDirectory()) walk(path);
          else files.push(path);
        }
      };
      if (existsSync(root)) walk(root);
      const hit = files.find((file) => readFileSync(file, "utf8").includes(serviceKey));
      record(
        "service-role key absent from browser bundles",
        files.length > 0 && !hit,
        hit ? `found in ${hit}` : `${files.length} client files scanned`,
      );
    }
  } catch (error) {
    record("service-role key absent from browser bundles", false, String(error));
  }

  const failed = checks.filter((check) => !check.ok);
  console.log(`\n${checks.length - failed.length}/${checks.length} checks passed`);
  if (failed.length > 0) {
    console.error("Failures:", failed.map((check) => check.name).join(", "));
    process.exit(1);
  }
}

await main();

export {};
