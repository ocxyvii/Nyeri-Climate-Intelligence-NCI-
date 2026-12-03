import Link from "next/link";
import { notFound } from "next/navigation";

import { Badge, PageHeader, Panel, SourceLine } from "@/components/ui/kit";
import { formatDateTime } from "@/lib/format";
import { EVIDENCE_LABELS, loadAlert } from "@/lib/forecast";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Params = Promise<{ id: string }>;

function severityTone(severity: string): "ok" | "info" | "warn" | "stop" | "muted" {
  if (severity === "warning" || severity === "emergency") return "stop";
  if (severity === "watch") return "warn";
  if (severity === "advisory") return "info";
  return "muted";
}

export default async function AlertDetailPage({ params }: { params: Params }) {
  const { id } = await params;
  const detail = await loadAlert(id);
  if (!detail) notFound();

  const { alert, audit, deliveries } = detail;

  return (
    <div className="mx-auto max-w-[980px]">
      <div className="no-print">
        <Link href="/alerts" className="font-mono text-[10px] uppercase tracking-[0.1em] text-brand underline underline-offset-2">
          ← Alert centre
        </Link>
      </div>

      <PageHeader
        eyebrow={`${EVIDENCE_LABELS[alert.evidence_class] ?? alert.evidence_class} · ${alert.status}`}
        title={alert.title}
        intro={alert.summary}
        badges={
          <>
            <Badge tone={severityTone(alert.severity)}>{alert.severity}</Badge>
            <Badge tone="muted">Revision {alert.revision}</Badge>
            {alert.evidence_class === "nci_experimental_prediction" ? (
              <Badge tone="warn">Experimental · not an official warning</Badge>
            ) : null}
          </>
        }
      />

      <section className="mt-6 grid gap-5 lg:grid-cols-[1.2fr_1fr]">
        <Panel title="Evidence" note="The stored values the detection rule used.">
          <pre className="overflow-x-auto border border-rule bg-paper p-3 font-mono text-[10.5px] leading-relaxed text-ink-soft">
            {JSON.stringify(alert.evidence, null, 2)}
          </pre>
          <SourceLine>{alert.confidence_note}</SourceLine>
        </Panel>

        <div className="space-y-5">
          <Panel title="Alert record" note="Every field is stored; nothing is derived in the browser.">
            <dl className="space-y-1.5 text-[11.5px]">
              {[
                ["Alert key", alert.alert_key],
                ["Hazard", alert.hazard_id],
                ["Area", alert.area_scope],
                ["Severity", `${alert.severity} (indicator band, not impact)`],
                ["Trigger", alert.triggering_indicator],
                ["Threshold", alert.trigger_threshold],
                ["Issuing authority", alert.issuing_authority],
                ["Created by", alert.created_by],
                ["Valid from", formatDateTime(alert.valid_from)],
                ["Valid to", formatDateTime(alert.valid_to)],
                ["Approved by", alert.approved_by ?? "—"],
                ["Published", alert.published_at ? formatDateTime(alert.published_at) : "—"],
                ["Expired", alert.expired_at ? formatDateTime(alert.expired_at) : "—"],
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between gap-3">
                  <dt className="shrink-0 text-ink-faint">{label}</dt>
                  <dd className="text-right text-ink">{value}</dd>
                </div>
              ))}
            </dl>
          </Panel>

          <Panel title="Notifications" note="Delivery attempts recorded for this alert.">
            {deliveries.length === 0 ? (
              <p className="text-[12px] text-ink-soft">No delivery recorded. Notifications are only created on publication.</p>
            ) : (
              <ul className="space-y-1.5 text-[11.5px]">
                {deliveries.map((delivery, index) => (
                  <li key={`${delivery.channel}-${index}`} className="flex justify-between gap-2">
                    <span className="text-ink">{delivery.channel}</span>
                    <span className="text-right text-ink-soft">
                      {delivery.status}
                      {delivery.reason ? ` · ${delivery.reason}` : ""}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </section>

      <section className="mt-5">
        <Panel title="Lifecycle history" note="Append-only audit. Detection, review, approval and expiry each leave a row.">
          {audit.length === 0 ? (
            <p className="text-[12px] text-ink-soft">No audit rows stored.</p>
          ) : (
            <ol className="space-y-2 text-[11.5px]">
              {audit.map((entry, index) => (
                <li key={index} className="flex flex-wrap items-baseline justify-between gap-2 border-t border-rule pt-2 first:border-0 first:pt-0">
                  <span className="text-ink">
                    {entry.action}
                    {entry.from_status || entry.to_status ? ` · ${entry.from_status ?? "—"} → ${entry.to_status ?? "—"}` : ""}
                  </span>
                  <span className="font-mono text-[9.5px] text-ink-faint">
                    {entry.actor} ({entry.actor_role}) · {formatDateTime(entry.occurred_at)}
                  </span>
                  {entry.note ? <span className="w-full text-ink-soft">{entry.note}</span> : null}
                </li>
              ))}
            </ol>
          )}
        </Panel>
      </section>
    </div>
  );
}
