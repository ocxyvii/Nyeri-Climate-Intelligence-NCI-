import { AdminAction } from "@/components/admin/action";
import { Badge, EmptyState, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { loadInsightsAdmin } from "@/lib/admin/console";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

function severityTone(severity: string): "ok" | "info" | "warn" | "stop" | "muted" {
  if (severity === "severe" || severity === "high") return "stop";
  if (severity === "moderate") return "warn";
  if (severity === "low") return "info";
  if (severity === "none") return "ok";
  return "muted";
}

function reviewTone(review: string): "ok" | "warn" | "stop" | "muted" {
  if (review === "approved") return "ok";
  if (review === "rejected") return "stop";
  if (review === "obsolete") return "warn";
  return "muted";
}

export default async function InsightsAdminPage() {
  const insights = await loadInsightsAdmin();
  const publicRows = insights.filter((row) => row.status === "active" && row.review_status === "approved");
  const withheld = insights.filter((row) => row.review_status !== "approved");
  const obsolete = insights.filter((row) => row.review_status === "obsolete");

  return (
    <div>
      <PageHeader
        eyebrow="Climate insight governance"
        title="Insight review and publication"
        intro="An insight is a deterministic statement derived from stored analytical results, not a new measurement. Analytical output and approved public communication are separate states; only active, approved insights reach the public feed."
        badges={
          <>
            <Badge tone="ok">{publicRows.length} public</Badge>
            <Badge tone={withheld.length > 0 ? "warn" : "ok"}>{withheld.length} withheld</Badge>
          </>
        }
      />

      <section aria-label="Insight statistics" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Insights stored" value={String(insights.length)} note="Across every review state" />
        <Stat label="Public now" value={String(publicRows.length)} note="Active and approved" tone="positive" />
        <Stat label="Withheld" value={String(withheld.length)} note="Draft, rejected or obsolete" tone={withheld.length ? "warning" : undefined} />
        <Stat label="Obsolete" value={String(obsolete.length)} note="Retained for history, removed from the public feed" />
      </section>

      <div className="mt-6 space-y-4">
        {insights.length === 0 ? (
          <EmptyState
            title="No insight is stored"
            detail="The insight engine has not written a finding. Nothing is shown in its place."
          />
        ) : (
          insights.map((insight) => (
            <Panel
              key={insight.id}
              title={insight.title}
              note={`${insight.category} · ${insight.rule_id} · ${insight.geographic_scope}`}
              action={
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={severityTone(insight.severity)}>{insight.severity}</Badge>
                  <Badge tone={reviewTone(insight.review_status)}>{insight.review_status}</Badge>
                  <Badge tone="muted">{insight.confidence} confidence</Badge>
                </div>
              }
            >
              <p className="text-[12.5px] leading-relaxed text-ink-soft">{insight.summary}</p>
              <p className="mt-2 text-[11.5px] leading-relaxed text-ink-faint">{insight.explanation}</p>

              <div className="mt-3 grid gap-3 text-[11.5px] text-ink-soft md:grid-cols-2">
                <div>
                  <p className="data-label">Scope and period</p>
                  <p className="mt-1">
                    {insight.area_names?.length ? insight.area_names.join(", ") : insight.site ?? "county"}
                    {insight.period_start || insight.period_end
                      ? ` · ${insight.period_start ?? "?"} → ${insight.period_end ?? "?"}`
                      : ""}
                  </p>
                  <p className="mt-1 font-mono text-[10px] text-ink-faint">
                    generated {formatDateTime(insight.generated_at)} · valid until{" "}
                    {formatDateTime(insight.valid_until)}
                  </p>
                </div>
                <div>
                  <p className="data-label">Method</p>
                  <p className="mt-1">{insight.methodology}</p>
                  <p className="mt-1 font-mono text-[10px] text-ink-faint">
                    ref {insight.method_ref ?? "not recorded"}
                  </p>
                </div>
              </div>

              <details className="mt-3">
                <summary className="cursor-pointer font-mono text-[9.5px] uppercase tracking-[0.08em] text-brand">
                  Supporting evidence
                </summary>
                <pre className="mt-2 max-h-[220px] overflow-auto border border-rule bg-paper p-2 font-mono text-[10px] leading-relaxed text-ink-soft">
                  {JSON.stringify(insight.evidence, null, 2)}
                </pre>
              </details>

              {insight.review_note ? (
                <p className="mt-3 border-l-2 border-rule pl-2 text-[11px] text-ink-soft">
                  Review note: {insight.review_note}
                  {insight.reviewed_by ? ` — ${insight.reviewed_by}` : ""}
                  {insight.reviewed_at ? `, ${formatDateTime(insight.reviewed_at)}` : ""}
                </p>
              ) : null}

              <div className="mt-4 flex flex-wrap items-start gap-3 border-t border-rule pt-3">
                {insight.review_status !== "approved" ? (
                  <AdminAction
                    label="Approve for publication"
                    action="insight.review"
                    payload={{ id: insight.id, reviewStatus: "approved" }}
                    confirmText="Approve this insight for the public feed? Its evidence and method will be shown with it."
                    tone="primary"
                    compact
                  />
                ) : (
                  <span className="font-mono text-[10px] uppercase tracking-[0.06em] text-positive">
                    public and approved
                  </span>
                )}
                {insight.review_status !== "rejected" ? (
                  <AdminAction
                    label="Reject as unsupported"
                    action="insight.review"
                    payload={{ id: insight.id, reviewStatus: "rejected" }}
                    noteLabel="Reason"
                    noteRequired
                    tone="danger"
                    compact
                  />
                ) : null}
                {insight.review_status !== "obsolete" ? (
                  <AdminAction
                    label="Mark obsolete"
                    action="insight.review"
                    payload={{ id: insight.id, reviewStatus: "obsolete" }}
                    noteLabel="Reason"
                    noteRequired
                    compact
                  />
                ) : null}
              </div>
            </Panel>
          ))
        )}
      </div>

      <SourceLine>
        Rejecting an insight retracts it from the public feed but keeps the analytical record for history. Approving an
        old insight does not refresh its evidence; regenerate the insight from current analytical results first. A
        public insight is NCI analysis, never an official warning.
      </SourceLine>
    </div>
  );
}
