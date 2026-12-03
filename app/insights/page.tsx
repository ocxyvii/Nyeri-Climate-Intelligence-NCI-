import Link from "next/link";

import { InsightFeed } from "@/components/insight-feed";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { formatDateTime } from "@/lib/format";
import {
  CATEGORY_LABELS,
  loadInsightCoverage,
  loadInsights,
  loadInsightSummary,
} from "@/lib/insights";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{
  category?: string;
  severity?: string;
  area?: string;
  confidence?: string;
  source?: string;
  since?: string;
  status?: string;
}>;

const CATEGORIES = ["rainfall", "temperature", "drought", "agricultural", "environmental", "forecast"];
const SEVERITIES = ["severe", "high", "moderate", "low", "info"];

function chips(
  base: Record<string, string | undefined>,
  options: Array<{ label: string; value?: string }>,
  active?: string,
  key?: string,
) {
  return options.map((option) => {
    const params = new URLSearchParams();
    for (const [name, value] of Object.entries({ ...base, [key ?? "category"]: option.value })) {
      if (value) params.set(name, value);
    }
    const query = params.toString();
    const selected = (option.value ?? undefined) === active;
    return (
      <Link
        key={`${option.value ?? "all"}-${option.label}`}
        href={`/insights${query ? `?${query}` : ""}`}
        className={`rounded-full border px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.08em] ${
          selected ? "border-brand bg-brand/10 text-brand" : "border-rule text-ink-soft hover:border-rule-strong"
        }`}
      >
        {option.label}
      </Link>
    );
  });
}

export default async function InsightsPage({ searchParams }: { searchParams: Search }) {
  const params = await searchParams;
  const filters = {
    category: params.category,
    severity: params.severity,
    area: params.area,
    confidence: params.confidence,
    source: params.source,
    since: params.since,
    status: params.status ?? "active",
    limit: 50,
  };

  const [insights, summary, coverage] = await Promise.all([
    loadInsights(filters),
    loadInsightSummary(),
    loadInsightCoverage(),
  ]);

  const base = {
    category: params.category,
    severity: params.severity,
    area: params.area,
    confidence: params.confidence,
    source: params.source,
    since: params.since,
    status: params.status,
  };

  const totalActive = summary?.by_severity.reduce((sum, row) => sum + row.total, 0) ?? 0;
  const highOrSevere =
    summary?.by_category.reduce((sum, row) => sum + row.high_or_severe, 0) ?? 0;
  const lastRun = summary?.last_run;
  const skipped = lastRun?.notes?.skipped ?? [];

  return (
    <div className="mx-auto max-w-[1180px]">
      <PageHeader
        eyebrow="Climate intelligence · Nyeri County"
        title="What the evidence supports, and what it does not"
        intro="Every insight is a deterministic statement about stored analytical results: the rule that produced it, the evidence it used, its method, confidence and reassessment date are all shown. A rule that cannot run because an input is missing is listed as unavailable rather than filled in."
        badges={
          <>
            <Badge tone="info">{totalActive} active</Badge>
            {highOrSevere > 0 ? <Badge tone="stop">{highOrSevere} high or severe</Badge> : null}
            <Badge tone="muted">
              {lastRun ? `Engine run ${formatDateTime(lastRun.finished_at ?? lastRun.started_at)}` : "Engine not yet run"}
            </Badge>
          </>
        }
      />

      <section aria-label="Insight summary" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Active insights" value={String(totalActive)} note={`Latest period in evidence: ${summary?.latest_period ?? "—"}`} />
        <Stat
          label="High or severe"
          value={String(highOrSevere)}
          note="Severity describes the indicator's departure band, not impact on people or crops"
          tone={highOrSevere > 0 ? "warning" : undefined}
        />
        <Stat
          label="Rules evaluated"
          value={String(lastRun?.rules_evaluated ?? 0)}
          note={lastRun ? `${lastRun.insights_written} written · ${lastRun.rules_skipped} conditions not met` : "No run recorded"}
        />
        <Stat
          label="Rules unavailable"
          value={String(coverage?.unavailable_rules.length ?? 0)}
          note="Missing soil moisture, vegetation, SPEI or hydrological inputs"
        />
      </section>

      <section aria-label="Filters" className="no-print mt-6 space-y-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">Category</span>
          {chips(base, [{ label: "All" }, ...CATEGORIES.map((value) => ({ label: CATEGORY_LABELS[value] ?? value, value }))], params.category, "category")}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">Severity</span>
          {chips(base, [{ label: "All" }, ...SEVERITIES.map((value) => ({ label: value, value }))], params.severity, "severity")}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">Confidence</span>
          {chips(base, [{ label: "All" }, { label: "high", value: "high" }, { label: "medium", value: "medium" }, { label: "low", value: "low" }], params.confidence, "confidence")}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">Status</span>
          {chips(base, [{ label: "Active" }, { label: "Expired", value: "expired" }, { label: "All", value: "all" }], params.status ?? undefined, "status")}
        </div>
        {params.area || params.source || params.since ? (
          <p className="font-mono text-[10px] text-ink-faint">
            Additional filters: {params.area ? `area=${params.area} ` : ""}
            {params.source ? `source=${params.source} ` : ""}
            {params.since ? `since=${params.since}` : ""}
          </p>
        ) : null}
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-[1.5fr_1fr]">
        <Panel
          title={`Insight feed${params.category ? ` · ${CATEGORY_LABELS[params.category] ?? params.category}` : ""}`}
          note="Ordered by severity, then by the period the evidence covers. Confidence is stated per insight."
        >
          <InsightFeed insights={insights} />
          <SourceLine>
            Severity bands are indicator departure categories. NCI holds no exposure, vulnerability or crop data at
            this resolution, so no insight claims harm, loss or an official warning status.
          </SourceLine>
        </Panel>

        <div className="space-y-5">
          <Panel title="Rule register" note="Each rule, its inputs and how many active insights it currently supports.">
            <ul className="divide-y divide-rule text-[11.5px]">
              {(coverage?.rules ?? []).map((rule) => (
                <li key={rule.rule_id} className="py-2 first:pt-0 last:pb-0">
                  <div className="flex items-baseline justify-between gap-2">
                    <p className="text-ink">{rule.name}</p>
                    <span className="font-mono text-[10px] text-ink-faint">{rule.active_insights}</span>
                  </div>
                  <p className="mt-0.5 font-mono text-[9.5px] text-ink-faint">{rule.rule_id} · {rule.category}</p>
                  <p className="mt-0.5 leading-relaxed text-ink-soft">{rule.description}</p>
                  {rule.method_ref ? (
                    <p className="mt-0.5 font-mono text-[9.5px] text-ink-faint">{rule.method_ref}</p>
                  ) : null}
                </li>
              ))}
            </ul>
            <SourceLine>
              The engine runs from the command line (<span className="font-mono">nci-insights generate</span>); no
              request can trigger it.
            </SourceLine>
          </Panel>

          <Panel title="Not generated" note="Rules with no input data. These are not zero results.">
            {coverage && coverage.unavailable_rules.length > 0 ? (
              <ul className="space-y-2 text-[11.5px] leading-relaxed">
                {coverage.unavailable_rules.map((rule) => (
                  <li key={rule.rule_id} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                    <p className="text-ink">{rule.rule_id.replaceAll("_", " ")}</p>
                    <p className="text-ink-soft">{rule.reason}</p>
                    <p className="font-mono text-[9.5px] text-ink-faint">requires: {rule.requires}</p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-[12px] text-ink-soft">Coverage register unavailable.</p>
            )}
          </Panel>
        </div>
      </section>

      <section className="mt-5">
        <Panel
          title="Conditions checked and not met on the last run"
          note="A skipped condition is evidence that the stored values were inside the near-normal band, or that an input was absent — not that nothing was assessed."
        >
          {skipped.length === 0 ? (
            <p className="text-[12px] text-ink-soft">No run recorded yet, or nothing was skipped.</p>
          ) : (
            <ul className="grid gap-1.5 text-[11px] leading-relaxed text-ink-soft sm:grid-cols-2">
              {skipped.map((item, index) => (
                <li key={`${item.rule}-${index}`} className="flex gap-2">
                  <span className="font-mono text-[9.5px] uppercase text-ink-faint">{item.rule}</span>
                  <span>{item.reason}</span>
                </li>
              ))}
            </ul>
          )}
          <SourceLine>
            {lastRun
              ? `Last run ${formatDateTime(lastRun.started_at)} · status ${lastRun.status} · ${lastRun.rules_evaluated} rule conditions evaluated`
              : "No insight run is stored."}
          </SourceLine>
        </Panel>
      </section>

      {!summary && !coverage ? (
        <div className="mt-5">
          <Unavailable
            title="Insight service unreachable"
            detail="The climate API did not answer, so no insight is shown. No statement is generated in the browser."
          />
        </div>
      ) : null}
    </div>
  );
}
