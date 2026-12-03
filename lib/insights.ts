/**
 * Server-side access to the NCI insight feed.
 *
 * Insights are stored statements derived from analytical results. The browser
 * never evaluates a rule; it reads what the engine wrote, including the
 * evidence, method and confidence.
 */

import { fetchAnalytics, type ApiResult } from "@/lib/analytics";

export type InsightSeverity = "none" | "info" | "low" | "moderate" | "high" | "severe";
export type InsightConfidence = "low" | "medium" | "high";

export type Insight = {
  id: string;
  insight_key: string;
  rule_id: string;
  category: "rainfall" | "temperature" | "drought" | "agricultural" | "environmental" | "forecast";
  hazard: string | null;
  title: string;
  summary: string;
  explanation: string;
  geographic_scope: "county" | "constituency" | "site";
  area_names: string[];
  site: string | null;
  period_start: string | null;
  period_end: string | null;
  severity: InsightSeverity;
  confidence: InsightConfidence;
  confidence_note: string | null;
  evidence: Record<string, unknown>;
  sources: string[];
  methodology: string;
  method_ref: string | null;
  status: "active" | "expired" | "retracted";
  generated_at: string;
  valid_until: string | null;
};

export type InsightSummary = {
  checked_at: string;
  by_category: Array<{ category: string; total: number; high_or_severe: number }>;
  by_severity: Array<{ severity: string; total: number }>;
  latest_period: string | null;
  last_run: {
    id: string;
    started_at: string;
    finished_at: string | null;
    status: string;
    rules_evaluated: number;
    insights_written: number;
    rules_skipped: number;
    notes: { skipped?: Array<{ rule: string; reason: string }> };
  } | null;
};

export type InsightRule = {
  rule_id: string;
  name: string;
  category: string;
  inputs: string[];
  description: string;
  method_ref: string;
  active_insights: number;
};

export type InsightCoverage = {
  rules: InsightRule[];
  unavailable_rules: Array<{ rule_id: string; category: string; requires: string; reason: string }>;
  last_run: InsightSummary["last_run"];
};

export type InsightFilters = {
  category?: string;
  severity?: string;
  area?: string;
  source?: string;
  confidence?: string;
  status?: string;
  since?: string;
  limit?: number;
};

export async function loadInsights(filters: InsightFilters = {}): Promise<Insight[]> {
  const result: ApiResult<{ items: Insight[] }> = await fetchAnalytics("/insights", filters, 60);
  return result.ok ? result.data.items : [];
}

export async function loadInsightSummary(): Promise<InsightSummary | null> {
  const result = await fetchAnalytics<InsightSummary>("/insights/summary", {}, 60);
  return result.ok ? result.data : null;
}

export async function loadInsightCoverage(): Promise<InsightCoverage | null> {
  const result = await fetchAnalytics<InsightCoverage>("/insights/coverage", {}, 60);
  return result.ok ? result.data : null;
}

export function severityTone(severity: InsightSeverity): "ok" | "info" | "warn" | "stop" | "muted" {
  if (severity === "severe" || severity === "high") return "stop";
  if (severity === "moderate") return "warn";
  if (severity === "low") return "info";
  if (severity === "none") return "ok";
  return "muted";
}

export const CATEGORY_LABELS: Record<string, string> = {
  rainfall: "Rainfall",
  temperature: "Temperature",
  drought: "Drought",
  agricultural: "Agriculture",
  environmental: "Environment",
  forecast: "Forecast",
};
