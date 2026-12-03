/**
 * Server-only loader for the Stage 14 verification console.
 *
 * The page reads stored run evidence from the Python service. A failed request
 * returns a labelled gap; it never substitutes a zero or a passed check.
 */

import { adminApiFetch } from "@/lib/admin/backend";

export type VerificationRun = {
  id: string;
  kind: string;
  status: string;
  engine_version: string;
  started_at: string;
  finished_at: string | null;
  summary: {
    verification_status?: string;
    findings?: number;
    by_status?: Record<string, number>;
    by_severity?: Record<string, number>;
    by_domain?: Record<string, Record<string, number>>;
    improvement_actions_created?: number;
    note?: string;
    steps?: Record<string, Record<string, unknown>>;
  } | null;
  error?: string | null;
};

export type VerificationSummary = {
  available: boolean;
  run?: VerificationRun;
  coverage?: CoverageSummary | null;
  coverage_generated_at?: string | null;
  open_notifications?: number;
  open_improvements?: number;
  methodology_version?: string;
  note?: string;
};

export type CoverageSummary = {
  note?: string;
  cells?: number;
  sources?: string[];
  areas_total?: number;
  areas_observed?: number;
  areas_missing?: string[];
  areas_limited?: string[];
  areas_poor?: string[];
  variables?: Record<string, { areas: number; cells: number; records: number }>;
  forecast_products?: Array<{
    product_slug: string;
    runs: number;
    areas: number;
    first_at: string;
    last_at: string;
  }>;
};

export type Finding = {
  domain: string;
  check_name: string;
  status: "pass" | "warning" | "fail" | "missing" | "not_applicable";
  severity: "info" | "low" | "medium" | "high" | "critical";
  entity_type: string | null;
  entity_id: string | null;
  message: string;
  details: Record<string, unknown>;
  created_at: string;
};

export type CrossValidation = {
  variable: string;
  source_a: string;
  source_b: string;
  overlap_start: string | null;
  overlap_end: string | null;
  pairs: number;
  status: string;
  statistics: Record<string, unknown>;
  explanation: string;
};

export type AnalyticalResult = {
  test_key: string;
  description: string;
  reference: string;
  status: string;
  expected: Record<string, unknown>;
  observed: Record<string, unknown>;
  details: Record<string, unknown>;
};

export type ModelReport = {
  model_key: string;
  status: string;
  summary: Record<string, unknown>;
  drift: Record<string, unknown> | null;
  recommendation: string | null;
  created_at: string;
};

export type Notification = {
  id: string;
  severity: string;
  domain: string;
  title: string;
  detail: string;
  acknowledged_at: string | null;
  acknowledged_by: string | null;
  created_at: string;
};

export type Improvement = {
  id: string;
  title: string;
  description: string;
  source: string;
  priority: string;
  status: string;
  owner: string | null;
  target_date: string | null;
  decision_note: string | null;
  created_at: string;
};

export type VerificationConsole = {
  summary: VerificationSummary;
  findings: Finding[];
  crossValidation: CrossValidation[];
  analytical: AnalyticalResult[];
  models: ModelReport[];
  notifications: Notification[];
  improvements: Improvement[];
  errors: string[];
};

export async function loadVerificationConsole(): Promise<VerificationConsole> {
  const errors: string[] = [];
  const [summary, findings, reports, notifications, improvements] = await Promise.all([
    adminApiFetch<VerificationSummary>("/verification/summary"),
    adminApiFetch<{ items: Finding[] }>("/verification/findings"),
    adminApiFetch<{ cross_validation: CrossValidation[]; analytical: AnalyticalResult[]; models: ModelReport[] }>(
      "/verification/reports",
    ),
    adminApiFetch<{ items: Notification[] }>("/verification/notifications"),
    adminApiFetch<{ items: Improvement[] }>("/verification/improvements"),
  ]);

  if (!summary.ok) errors.push(`Run summary: ${summary.error}`);
  if (!findings.ok) errors.push(`Findings: ${findings.error}`);
  if (!reports.ok) errors.push(`Reports: ${reports.error}`);
  if (!notifications.ok) errors.push(`Notifications: ${notifications.error}`);
  if (!improvements.ok) errors.push(`Improvement register: ${improvements.error}`);

  return {
    summary: summary.ok
      ? summary.data
      : { available: false, note: "The verification API could not be read." },
    findings: findings.ok ? findings.data.items : [],
    crossValidation: reports.ok ? reports.data.cross_validation ?? [] : [],
    analytical: reports.ok ? reports.data.analytical ?? [] : [],
    models: reports.ok ? reports.data.models ?? [] : [],
    notifications: notifications.ok ? notifications.data.items : [],
    improvements: improvements.ok ? improvements.data.items : [],
    errors,
  };
}
