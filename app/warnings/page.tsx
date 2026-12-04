import Link from "next/link";

import { Badge, EmptyState, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { formatDateTime } from "@/lib/format";
import type { AlertRow, Coverage } from "@/lib/risk";
import { loadRisk } from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

const LIFECYCLE = [
  ["draft", "Created by the rule engine with evidence, threshold and confidence note."],
  ["under review", "A reviewer inspects the evidence and the data age."],
  ["approved", "A reviewer records approval; the creator cannot approve their own alert."],
  ["published", "An approver publishes through the operator-authenticated route."],
  ["expired / cancelled", "Terminal states. A new event needs a new revision, not a silent edit."],
] as const;

export default async function WarningsPage() {
  const [alerts, coverage] = await Promise.all([
    loadRisk<{ items: AlertRow[]; total: number; note: string }>("/risk/alerts"),
    loadRisk<Coverage>("/risk/coverage"),
  ]);

  const rows = alerts?.items ?? [];
  const site = coverage?.sites?.[0]?.site ?? null;
  const gate = site ? coverage?.latest_run?.summary?.alert_gate?.[site] : undefined;

  return (
    <div className="mx-auto max-w-[1180px]">
      <PageHeader
        eyebrow="Early-warning centre"
        title="Warnings, authority and the empty state"
        intro="NCI does not issue official forecasts or warnings. This centre separates any official feed from reviewed NCI alerts, and states when no alert exists. An empty list means no approved alert is stored — not that conditions are safe."
        badges={
          <>
            <Badge tone="muted">Official KMD feed: not integrated</Badge>
            <Badge tone={gate?.open ? "warn" : "muted"}>Alert gate: {gate?.open ? "open" : "closed"}</Badge>
          </>
        }
      />

      <section aria-label="Warning status" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Reviewed NCI alerts" value={String(rows.length)} note="Only alerts that passed review are shown" />
        <Stat
          label="Alert gate"
          value={gate?.open ? "Open" : "Closed"}
          note={gate ? `${gate.data_age_days} days since observation · limit ${gate.stale_after_days}` : "Gate state unavailable"}
          tone={gate?.open ? "warning" : undefined}
        />
        <Stat label="Official warnings" value="0" note="No KMD feed or formal agreement exists" />
        <Stat label="Verified outcomes" value="0" note="No alert has been issued or verified" />
      </section>

      <section className="mt-8">
        <Panel title="Prepare before severe weather" note="General precautions, not a warning. NCI does not know your local safe route, nearest health facility or official evacuation instruction.">
          <div className="grid gap-4 text-[12px] leading-relaxed text-ink-soft md:grid-cols-3">
            <div className="border-t-2 border-rule-strong pt-2">
              <p className="font-medium text-ink">Before rain or strong wind</p>
              <ul className="mt-1.5 space-y-1">
                <li>· Check the forecast for your area and note the valid period.</li>
                <li>· Clear drains and secure loose roofing, tanks and feed stores where it is safe to do so.</li>
                <li>· Move livestock and stored seed or fertilizer away from low-lying ground.</li>
                <li>· Charge a phone and keep drinking water and essential medicines ready.</li>
                <li>· Agree how you will check on neighbours who may need help.</li>
              </ul>
            </div>
            <div className="border-t-2 border-rule-strong pt-2">
              <p className="font-medium text-ink">During heavy rain</p>
              <ul className="mt-1.5 space-y-1">
                <li>· Move to higher ground if water starts rising; do not wait for a warning.</li>
                <li>· Do not walk, cycle or drive through moving water or a flooded road.</li>
                <li>· Keep away from rivers, streams, culverts and steep valley floors.</li>
                <li>· Follow instructions from the county, police, Red Cross or other responding authority.</li>
              </ul>
            </div>
            <div className="border-t-2 border-rule-strong pt-2">
              <p className="font-medium text-ink">After the event</p>
              <ul className="mt-1.5 space-y-1">
                <li>· Treat flood water as contaminated; wash hands and protect drinking-water sources.</li>
                <li>· Check buildings, trees and power lines from a safe distance.</li>
                <li>· Record damage and report it through official county channels.</li>
                <li>· Do not enter a damaged building until it is declared safe.</li>
              </ul>
            </div>
          </div>
          <SourceLine>
            General preparedness guidance only. For official warnings and evacuation instructions, follow KMD and the mandated county or national disaster authorities. Find your area in the <Link href="/search" className="text-brand underline underline-offset-2">place search</Link> or read the <Link href="/forecast" className="text-brand underline underline-offset-2">short-range forecast</Link>.
          </SourceLine>
        </Panel>
      </section>
+
+      <section className="mt-5 grid gap-5 lg:grid-cols-[1.25fr_1fr]">
+        <Panel title="Active warnings" note="Official and NCI-generated information are never merged.">
          <div className="space-y-4">
            <div className="border border-rule px-4 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-[13px] font-medium text-ink">Kenya Meteorological Department</p>
                <Badge tone="muted">Not integrated</Badge>
              </div>
              <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">
                No warning feed, API or formal agreement is held. NCI does not reproduce, paraphrase or
                substitute a KMD warning. For official warnings, consult KMD directly.
              </p>
            </div>

            <div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-[13px] font-medium text-ink">NCI-generated alerts</p>
                <Badge tone="muted">{rows.length} active</Badge>
              </div>
              <div className="mt-2">
                {rows.length === 0 ? (
                  <EmptyState
                    title="No approved NCI alert is stored"
                    detail={
                      gate?.reason ??
                      "No reviewed alert exists. Detected historical events and the current drought status remain available as analysis under Climate risk and Drought."
                    }
                  />
                ) : (
                  <ul className="space-y-3">
                    {rows.map((alert) => (
                      <li key={alert.id} className="border-l-2 border-warning pl-3">
                        <p className="text-[13px] font-medium text-ink">{alert.title}</p>
                        <p className="mt-0.5 font-mono text-[10px] uppercase tracking-[0.08em] text-ink-faint">
                          {alert.severity} · {alert.status} · {alert.area_scope} · valid to{" "}
                          {formatDateTime(alert.valid_to)}
                        </p>
                        <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{alert.summary}</p>
                        <p className="mt-1 text-[11px] text-ink-faint">
                          Trigger: {alert.triggering_indicator} · threshold {alert.trigger_threshold} · approved by{" "}
                          {alert.approved_by ?? "not recorded"}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </div>
          <SourceLine>
            {alerts?.note ??
              "Only reviewed alerts are returned. An empty list is not a statement that no hazard exists."}
          </SourceLine>
        </Panel>

        <div className="space-y-5">
          <Panel title="Authority" note="Who can issue what.">
            <dl className="space-y-3 text-[12px] leading-relaxed">
              <div>
                <dt className="data-label">Official warnings</dt>
                <dd className="mt-0.5 text-ink-soft">KMD and mandated disaster authorities only. NCI never edits their meaning.</dd>
              </div>
              <div>
                <dt className="data-label">NCI alerts</dt>
                <dd className="mt-0.5 text-ink-soft">
                  Analytical, reviewed, explicitly attributed to NCI. Severity is capped below emergency;
                  the database rejects an emergency alert without official evidence.
                </dd>
              </div>
              <div>
                <dt className="data-label">Emergency</dt>
                <dd className="mt-0.5 text-ink-soft">Reserved for an authorised institution and not producible by the rule engine.</dd>
              </div>
            </dl>
          </Panel>

          <Panel title="Experimental signals are not warnings" note="Model output and research signals never enter the public warning list.">
            <p className="text-[12px] leading-relaxed text-ink-soft">
              Predictive model output, SPI classes and detected historical events are analysis. They are not
              reviewed alerts, do not carry warning status and are never labelled as official. Experimental
              material is kept on the predictive and risk workspaces with its evaluation limits attached.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Link href="/predictions" className="btn">Predictive intelligence</Link>
              <Link href="/risk" className="btn">Risk evidence</Link>
            </div>
          </Panel>

          <Panel title="Review and approval" note="No browser control exists for issuance.">
            <p className="text-[12px] leading-relaxed text-ink-soft">
              Alert transitions require an operator credential held only by the service
              (<span className="font-mono text-[11px]">NCI_RISK_REVIEWER_KEY</span> or{" "}
              <span className="font-mono text-[11px]">NCI_RISK_APPROVER_KEY</span>). The web application has no
              proxy for the transition route, so this page can display alerts but cannot approve or publish
              one. Separation of duties is enforced: the creator cannot approve.
            </p>
            <SourceLine>
              Alert audit history and verification outcomes are operator-gated. With no issued alert there is
              no false-alarm rate or lead-time statistic to report, and none is estimated.
            </SourceLine>
          </Panel>
        </div>
      </section>

      <section className="mt-5">
        <Panel title="Alert lifecycle" note="A continuing event keeps one alert key and increments a revision instead of duplicating.">
          <ol className="grid gap-3 text-[12px] leading-relaxed text-ink-soft md:grid-cols-5">
            {LIFECYCLE.map(([state, detail]) => (
              <li key={state} className="border-t border-rule pt-2">
                <p className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink">{state}</p>
                <p className="mt-1">{detail}</p>
              </li>
            ))}
          </ol>
          <SourceLine>
            Full governance, including false-alarm handling and verification, is in{" "}
            <span className="font-mono text-[11px]">docs/EARLY_WARNING_GOVERNANCE.md</span>.
          </SourceLine>
          <div className="mt-4 flex flex-wrap gap-3">
            <Link href="/risk" className="btn">Hazard evidence</Link>
            <Link href="/drought" className="btn">Drought status</Link>
            <Link href="/about" className="btn">How NCI distinguishes authority</Link>
          </div>
        </Panel>
      </section>
    </div>
  );
}
