import Link from "next/link";

import { Badge } from "@/components/ui/kit";
import { formatDate, formatDateTime } from "@/lib/format";
import {
  CATEGORY_LABELS,
  loadInsights,
  severityTone,
  type Insight,
} from "@/lib/insights";

function InsightCard({ insight, compact = false }: { insight: Insight; compact?: boolean }) {
  return (
    <article className="border-t border-rule pt-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={severityTone(insight.severity)}>{insight.severity}</Badge>
        <span className="font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
          {CATEGORY_LABELS[insight.category] ?? insight.category} · {insight.confidence} confidence
        </span>
        {insight.period_end ? (
          <span className="font-mono text-[9.5px] text-ink-faint">· period to {formatDate(insight.period_end)}</span>
        ) : null}
      </div>
      <h3 className="mt-1.5 text-[13.5px] font-medium leading-snug text-ink">{insight.title}</h3>
      <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{insight.summary}</p>

      {compact ? null : (
        <>
          <p className="mt-1.5 text-[11px] leading-relaxed text-ink-faint">
            {insight.geographic_scope} · {insight.area_names.join(", ") || insight.site || "county"}
            {insight.confidence_note ? ` · ${insight.confidence_note}` : ""}
          </p>
          <details className="mt-1.5">
            <summary className="cursor-pointer font-mono text-[10px] uppercase tracking-[0.08em] text-brand">
              Method and evidence
            </summary>
            <div className="mt-1.5 space-y-1 text-[11px] leading-relaxed text-ink-soft">
              <p>{insight.methodology}</p>
              <p className="font-mono text-[10px] text-ink-faint">
                rule {insight.rule_id} · generated {formatDateTime(insight.generated_at)}
                {insight.valid_until ? ` · reassess by ${formatDateTime(insight.valid_until)}` : ""}
              </p>
              <pre className="overflow-x-auto border border-rule bg-paper p-2 font-mono text-[10px] text-ink-soft">
                {JSON.stringify(insight.evidence, null, 2)}
              </pre>
              <p className="text-[10.5px] text-ink-faint">Sources: {insight.sources.join("; ")}</p>
            </div>
          </details>
        </>
      )}
    </article>
  );
}

export async function InsightFeed({ insights }: { insights: Insight[] }) {
  if (insights.length === 0) {
    return (
      <p className="text-[12px] leading-relaxed text-ink-soft">
        No active insight matches these filters. That usually means the latest stored period was within the
        near-normal bands, or the rule could not run because an input dataset is missing — the coverage panel
        below names which.
      </p>
    );
  }
  return (
    <div className="space-y-4">
      {insights.map((insight) => (
        <InsightCard key={insight.id} insight={insight} />
      ))}
    </div>
  );
}

/**
 * Compact strip used on a dashboard page. It shows the latest insights for one
 * category at the selected point; when there are none it says so and links to
 * the coverage explanation instead of leaving a blank section.
 */
export async function InsightStrip({
  category,
  site,
  limit = 3,
}: {
  category: string;
  site?: string;
  limit?: number;
}) {
  const insights = await loadInsights({ category, area: site, limit });
  const href = `/insights?category=${category}${site ? `&area=${encodeURIComponent(site)}` : ""}`;

  return (
    <section aria-label={`${CATEGORY_LABELS[category] ?? category} insights`} className="mt-6 card p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[13px] font-medium text-ink">
          Insights · {CATEGORY_LABELS[category] ?? category}
          {site ? ` · ${site}` : ""}
        </h2>
        <Link href={href} className="font-mono text-[10px] uppercase tracking-[0.08em] text-brand underline underline-offset-2">
          All insights
        </Link>
      </div>
      {insights.length === 0 ? (
        <p className="mt-1.5 text-[11.5px] leading-relaxed text-ink-soft">
          No active insight for this category and area. The latest stored values may be within the near-normal
          bands, or a required input is missing; the insight page lists every rule and why it did not fire.
        </p>
      ) : (
        <div className="mt-3 space-y-3">
          {insights.map((insight) => (
            <InsightCard key={insight.id} insight={insight} compact />
          ))}
        </div>
      )}
    </section>
  );
}
