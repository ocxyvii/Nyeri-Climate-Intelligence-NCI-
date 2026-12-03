import Link from "next/link";

import { Badge, EmptyState, KeyValue, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { loadAdminOverview } from "@/lib/admin/data";
import { formatDateTime, formatNumber } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

export default async function AdminOverviewPage() {
  const data = await loadAdminOverview();

  return (
    <div>
      <PageHeader
        eyebrow="Operate · restricted"
        title="Platform administration overview"
        intro="Counts are read now from the operational database. Provider health, job state and review queues are stored rows, not targets or claims of uptime."
        badges={
          <>
            <Badge tone={data.database.reachable ? "ok" : "stop"}>
              {data.database.reachable ? "Operational queries succeeded" : "Operational queries failed"}
            </Badge>
            <Badge tone="muted">Generated {formatDateTime(data.generatedAt)}</Badge>
          </>
        }
        actions={
          <>
            <Link href="/admin/synchronisation" className="btn btn-primary">
              Data operations
            </Link>
            <Link href="/admin/health" className="btn">
              Live health
            </Link>
            <Link href="/admin/audit" className="btn">
              Audit log
            </Link>
          </>
        }
      />

      <section aria-label="Platform statistics" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="Registered users"
          value={String(data.users.total)}
          note={`${data.users.active} active profiles · ${data.users.recentlyActive} signed in within 30 days · ${data.users.withoutProfile} without a profile`}
        />
        <Stat
          label="Data providers"
          value={String(data.providers.total)}
          note={`${data.providers.enabled} enabled · ${
            Object.entries(data.providers.byHealth).map(([key, value]) => `${key} ${value}`).join(" · ") || "no health row"
          }`}
          tone={data.providers.byHealth.failing ? "warning" : undefined}
        />
        <Stat
          label="Latest successful sync"
          value={data.sync.lastSuccessAt ? formatDateTime(data.sync.lastSuccessAt) : "None stored"}
          note={
            data.sync.lastAttemptAt
              ? `Last attempt ${formatDateTime(data.sync.lastAttemptAt)}`
              : "The worker has not recorded an attempt."
          }
        />
        <Stat
          label="Failed sync jobs (24 h)"
          value={String(data.sync.failures24h)}
          note={`${data.sync.failures} failed in the recent 500-job window`}
          tone={data.sync.failures24h > 0 ? "warning" : undefined}
        />
        <Stat
          label="Datasets"
          value={String(data.datasets.total)}
          note={`${data.datasets.published} published · ${data.datasets.awaitingApproval} submission(s) awaiting review`}
        />
        <Stat
          label="Active NCI alerts"
          value={String(data.alerts.published)}
          note={`${data.alerts.pendingReview} awaiting review · ${data.alerts.officialWarnings} official warning(s) preserved`}
          tone={data.alerts.pendingReview > 0 ? "warning" : undefined}
        />
        <Stat
          label="Forecast runs"
          value={String(data.forecasts.runs)}
          note={
            data.forecasts.latestRunAt
              ? `Latest issue ${formatDateTime(data.forecasts.latestRunAt)}`
              : "No forecast run is stored."
          }
        />
        <Stat
          label="Referenced assets"
          value={String(data.datasets.assets)}
          note={`${formatNumber(data.datasets.storedBytes / 1024 / 1024)} MiB referenced · ${data.storage.privateBuckets} private bucket(s)`}
        />
      </section>

      <section className="mt-6 grid gap-5 lg:grid-cols-2">
        <Panel title="Provider health" note="The latest recorded result per provider product, written after a real request.">
          {data.providers.total === 0 ? (
            <EmptyState
              title="No provider health is stored"
              detail="No synchronisation attempt has been recorded. This is not evidence that providers are healthy."
            />
          ) : (
            <KeyValue
              rows={[
                ["By health", Object.entries(data.providers.byHealth).map(([key, value]) => `${key} ${value}`).join(" · ")],
                ["Enabled", `${data.providers.enabled} of ${data.providers.total}`],
                ["Last success", data.providers.lastSuccessAt ? formatDateTime(data.providers.lastSuccessAt) : "none stored"],
              ]}
            />
          )}
          <SourceLine>
            Open <Link href="/admin/providers" className="underline underline-offset-2">Data providers</Link> to inspect
            licences, variables, coverage and to trigger one real synchronisation.
          </SourceLine>
        </Panel>

        <Panel title="Review queues" note="Nothing becomes public because it was generated.">
          <KeyValue
            rows={[
              ["Dataset submissions awaiting review", String(data.datasets.awaitingApproval)],
              ["Unreviewed dataset licences", String(data.datasets.unreviewedLicences)],
              ["Alerts awaiting review", String(data.alerts.pendingReview)],
              ["Insights not in the public feed", String(data.insights.pendingReview)],
              ["Active approved insights", String(data.insights.active)],
            ]}
          />
          <div className="mt-3 flex flex-wrap gap-2">
            <Link href="/admin/datasets" className="btn">Datasets</Link>
            <Link href="/admin/insights" className="btn">Insights</Link>
            <Link href="/admin/alerts" className="btn">Alerts</Link>
          </div>
        </Panel>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel title="Latest synchronisation jobs" note="Most recent attempts; a failed job retains its error summary.">
          {data.ingestion.lastJobs.length === 0 && data.sync.byStatus.succeeded === undefined ? (
            <EmptyState
              title="No synchronisation job is stored"
              detail="The queue has not run. This is not a statement that the schedule is correct."
            />
          ) : (
            <KeyValue
              rows={[
                ["Provider jobs by status", Object.entries(data.sync.byStatus).map(([key, value]) => `${key} ${value}`).join(" · ") || "none"],
                ["Ingestion jobs by status", Object.entries(data.ingestion.byStatus).map(([key, value]) => `${key} ${value}`).join(" · ") || "none"],
                ["Ingestion failures (recent window)", String(data.ingestion.failures)],
                ["Failed quality checks", String(data.processing.failedQualityChecks)],
                ["Latest processed data end", data.processing.latestDataEnd ?? "not recorded"],
              ]}
            />
          )}
          <SourceLine>A job state describes one attempt. It is not a data-quality statement.</SourceLine>
        </Panel>

        <Panel title="Forecast and model state" note="Forecast runs are retained independently; no run overwrites another.">
          <KeyValue
            rows={[
              ["Forecast runs stored", String(data.forecasts.runs)],
              ["Latest run", data.forecasts.latestRunAt ? formatDateTime(data.forecasts.latestRunAt) : "none"],
              ["Verification rows computed", String(data.forecasts.computedVerifications)],
              ["Verification rows withheld", `${data.forecasts.insufficientVerifications} (insufficient sample)`],
              ["Latest detection", data.forecasts.latestEvaluation
                ? `${data.forecasts.latestEvaluation.status} · ${formatDateTime(data.forecasts.latestEvaluation.started_at)} · ${data.forecasts.latestEvaluation.alerts_created} drafted`
                : "no evaluation stored"],
              ["Models by status", Object.entries(
                data.models.reduce<Record<string, number>>((acc, model) => {
                  acc[model.status] = (acc[model.status] ?? 0) + 1;
                  return acc;
                }, {}),
              ).map(([key, value]) => `${key} ${value}`).join(" · ") || "none"],
            ]}
          />
          <div className="mt-3 flex flex-wrap gap-2">
            <Link href="/admin/forecasts" className="btn">Forecast runs</Link>
            <Link href="/admin/models" className="btn">Model registry</Link>
          </div>
        </Panel>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-[1.3fr_1fr]">
        <Panel title="Recent administrative changes" note="The latest 12 audit rows. The table is append-only.">
          {data.recentAudit.length === 0 ? (
            <EmptyState title="No audit event is stored" detail="No privileged operation has been recorded." />
          ) : (
            <div className="overflow-auto">
              <table className="w-full min-w-[520px] border-collapse text-left text-[11.5px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                    <th className="px-2 py-2">Action</th>
                    <th className="px-2 py-2">Entity</th>
                    <th className="px-2 py-2">When</th>
                  </tr>
                </thead>
                <tbody>
                  {data.recentAudit.map((event) => (
                    <tr key={event.id} className="border-b border-rule/60">
                      <td className="px-2 py-2 font-mono text-[10.5px]">{event.action}</td>
                      <td className="px-2 py-2 text-ink-soft">{event.entity_type}</td>
                      <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">{formatDateTime(event.occurred_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        <Panel title="Approved configuration" note="Stored platform_settings. Safety invariants are not editable into an unsafe value.">
          <KeyValue
            rows={data.settings.slice(0, 8).map((setting) => [
              setting.key,
              typeof setting.value === "object" ? JSON.stringify(setting.value) : String(setting.value),
            ])}
          />
          <SourceLine>
            <Link href="/admin/settings" className="underline underline-offset-2">Open settings</Link> to inspect every value and its change history.
          </SourceLine>
        </Panel>
      </section>

      <section className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {( [
          ["Data providers", "/admin/providers", "Licences, health and manual sync"],
          ["Synchronisation", "/admin/synchronisation", "Jobs, logs and retries"],
          ["Users and roles", "/admin/users", "Invitations, suspension and access"],
          ["System health", "/admin/health", "Live probes and failures"],
        ] as Array<[string, string, string]> ).map(([label, href, note]) => (
          <Link key={href} href={href} className="card block p-4 hover:border-brand">
            <p className="text-[13px] font-medium text-ink">{label}</p>
            <p className="mt-1 text-[11.5px] leading-relaxed text-ink-soft">{note}</p>
          </Link>
        ))}
      </section>

      <SourceLine>
        This overview reports stored state. A green badge is the result of the query on this request, not a service-level
        guarantee. The Python climate API and provider reachability are probed separately on System health.
      </SourceLine>
    </div>
  );
}
