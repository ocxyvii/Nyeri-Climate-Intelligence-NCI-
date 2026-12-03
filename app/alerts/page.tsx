import Link from "next/link";

import { Badge, EmptyState, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { formatDateTime } from "@/lib/format";
import {
  EVIDENCE_LABELS,
  loadAlertCentre,
  loadOfficialWarnings,
  loadWarningEvaluation,
  type AlertRow,
} from "@/lib/forecast";

export const dynamic = "force-dynamic";
export const revalidate = 0;

function severityTone(severity: string): "ok" | "info" | "warn" | "stop" | "muted" {
  if (severity === "warning" || severity === "emergency") return "stop";
  if (severity === "watch") return "warn";
  if (severity === "advisory") return "info";
  return "muted";
}

function AlertCard({ alert }: { alert: AlertRow }) {
  return (
    <li className="border-t border-rule pt-3 first:border-0 first:pt-0">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={severityTone(alert.severity)}>{alert.severity}</Badge>
        <Badge tone="muted">{alert.status}</Badge>
        <span className="font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
          {EVIDENCE_LABELS[alert.evidence_class] ?? alert.evidence_class}
        </span>
      </div>
      <Link href={`/alerts/${alert.id}`} className="mt-1 block text-[13.5px] font-medium text-ink hover:text-brand">
        {alert.title}
      </Link>
      <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{alert.summary}</p>
      <p className="mt-1 font-mono text-[9.5px] text-ink-faint">
        {alert.area_scope} · revision {alert.revision} · valid {formatDateTime(alert.valid_from)} →{" "}
        {formatDateTime(alert.valid_to)} · {alert.issuing_authority}
      </p>
    </li>
  );
}

export default async function AlertCentrePage() {
  const [centre, official, evaluation] = await Promise.all([
    loadAlertCentre(),
    loadOfficialWarnings(),
    loadWarningEvaluation(),
  ]);

  const groups = centre?.groups ?? {};
  const experimental = groups.nci_experimental_prediction ?? [];
  const analysis = groups.nci_analysis ?? [];
  const officialRows = official?.items ?? [];
  const signals = evaluation?.latest?.signals ?? [];
  const latest = evaluation?.latest?.evaluation ?? null;

  return (
    <div className="mx-auto max-w-[1180px]">
      <PageHeader
        eyebrow="Alert centre · Nyeri County"
        title="Four kinds of alert, never mixed"
        intro="Official warnings come from an authorised issuer. NCI analytical alerts come from stored indicators, experimental predictive signals from numerical forecasts, and third-party notifications from another provider. Each carries its own label; an NCI signal is never presented as a government warning."
        badges={
          <>
            <Badge tone="muted">Official warnings: {officialRows.length}</Badge>
            <Badge tone="info">NCI signals live: {experimental.length + analysis.length}</Badge>
            <Badge tone={latest?.status === "succeeded" ? "ok" : "warn"}>
              Detection {latest ? latest.status : "not run"}
            </Badge>
          </>
        }
      />

      <section aria-label="Alert counts" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Official warnings" value={String(officialRows.length)} note="No authorised feed is integrated" />
        <Stat label="NCI experimental signals" value={String(experimental.length)} note="Forecast-derived, review required" />
        <Stat label="NCI analytical alerts" value={String(analysis.length)} note="From stored indicators" />
        <Stat
          label="Last detection"
          value={latest ? String(latest.candidates) : "—"}
          note={latest ? `${latest.alerts_created} drafted · ${latest.alerts_reaffirmed} reaffirmed` : "No evaluation stored"}
        />
      </section>

      <section className="mt-6 grid gap-5 lg:grid-cols-[1.35fr_1fr]">
        <div className="space-y-5">
          <Panel title="A · Official warnings" note="Preserved with source reference; never reproduced as an NCI statement.">
            {officialRows.length === 0 ? (
              <EmptyState
                title="No official warning is stored"
                detail={
                  official?.note ??
                  "NCI holds no KMD feed, API credential or formal agreement, so no official warning is reproduced. For official warnings consult KMD directly."
                }
              />
            ) : (
              <ul className="space-y-3 text-[12px]">
                {officialRows.map((row) => (
                  <li key={String(row.id)} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                    <p className="text-ink">{String(row.title)}</p>
                    <p className="text-ink-soft">{String(row.summary)}</p>
                    <p className="mt-1 font-mono text-[9.5px] text-ink-faint">
                      {String(row.issuer)} · issued {formatDateTime(String(row.issued_at))}
                    </p>
                  </li>
                ))}
              </ul>
            )}
            <SourceLine>
              An NCI alert can never carry the `official_warning` class: the database reserves `emergency`
              severity for official evidence, and the review workflow refuses to publish an NCI alert without
              recorded approval.
            </SourceLine>
          </Panel>

          <Panel title="B · NCI analytical alerts" note="Derived from stored indicator results, reviewed before publication.">
            {analysis.length === 0 ? (
              <EmptyState
                title="No published NCI analytical alert"
                detail="An empty list means no indicator crossed a documented threshold and passed review — not that conditions are safe."
              />
            ) : (
              <ul className="space-y-4">
                {analysis.map((alert) => (
                  <AlertCard key={alert.id} alert={alert} />
                ))}
              </ul>
            )}
          </Panel>

          <Panel title="C · Experimental predictive signals" note="Forecast-derived drafts and published signals. Not official forecasts.">
            {experimental.length === 0 ? (
              <EmptyState
                title="No published predictive signal"
                detail="Drafts stay out of the public feed until a reviewer approves and an approver publishes them."
              />
            ) : (
              <ul className="space-y-4">
                {experimental.map((alert) => (
                  <AlertCard key={alert.id} alert={alert} />
                ))}
              </ul>
            )}
          </Panel>
        </div>

        <div className="space-y-5">
          <Panel title="Detection ledger" note="What the last run evaluated, drafted and reaffirmed.">
            {latest === null ? (
              <p className="text-[12px] text-ink-soft">No detection run is stored. Run `nci-forecast detect`.</p>
            ) : (
              <dl className="space-y-1.5 text-[11.5px]">
                <div className="flex justify-between gap-2"><dt className="text-ink-faint">Status</dt><dd className="text-ink">{latest.status}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-ink-faint">Rules evaluated</dt><dd className="font-mono">{latest.rules_evaluated}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-ink-faint">Detections</dt><dd className="font-mono">{latest.candidates}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-ink-faint">Drafted</dt><dd className="font-mono">{latest.alerts_created}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-ink-faint">Reaffirmed</dt><dd className="font-mono">{latest.alerts_reaffirmed}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-ink-faint">Started</dt><dd className="font-mono text-[10px]">{formatDateTime(latest.started_at)}</dd></div>
              </dl>
            )}
            <SourceLine>
              A detection run only creates drafts. Publication is a separate, authenticated reviewer action.
            </SourceLine>
          </Panel>

          <Panel title="Recent signals" note="Including signals that were reaffirmed rather than drafted again.">
            {signals.length === 0 ? (
              <p className="text-[12px] text-ink-soft">No signal stored.</p>
            ) : (
              <ul className="space-y-2 text-[11.5px]">
                {signals.slice(0, 8).map((signal, index) => (
                  <li key={`${signal.rule_id}-${index}`} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={severityTone(signal.severity)}>{signal.severity}</Badge>
                      <span className="font-mono text-[9.5px] uppercase text-ink-faint">{signal.outcome}</span>
                    </div>
                    <p className="mt-1 text-ink">
                      {signal.rule_id.replaceAll("_", " ")} · {signal.area_scope}
                    </p>
                    <p className="text-ink-soft">{signal.reason ?? `${signal.confidence} confidence`}</p>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel title="Rules that cannot run" note="Missing inputs, not zero results.">
            <ul className="space-y-2 text-[11.5px] leading-relaxed">
              {(evaluation?.unavailable_rules ?? []).map((rule) => (
                <li key={rule.rule_id} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                  <p className="text-ink">{rule.rule_id.replaceAll("_", " ")}</p>
                  <p className="text-ink-soft">{rule.reason}</p>
                  <p className="font-mono text-[9.5px] text-ink-faint">requires: {rule.requires}</p>
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </section>

      <SourceLine>
        Alert lifecycle: detect → evidence → geographic assessment → draft → human review → approval → publication →
        notification → monitoring → expiry or cancellation → post-event verification. NCI never publishes an
        unreviewed signal to the public as an emergency warning.
      </SourceLine>
    </div>
  );
}
