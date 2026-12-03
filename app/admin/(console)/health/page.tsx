import { Badge, EmptyState, KeyValue, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { loadSystemHealth } from "@/lib/admin/health";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

function tone(status: string): "ok" | "warn" | "stop" | "muted" {
  if (status === "ok") return "ok";
  if (status === "degraded") return "warn";
  if (status === "down") return "stop";
  return "muted";
}

export default async function HealthPage() {
  const health = await loadSystemHealth();
  const down = health.checks.filter((check) => check.status === "down");
  const degraded = health.checks.filter((check) => check.status === "degraded");
  const providerSummaryRows: Array<[string, string]> = [
    ...Object.entries(health.providerSummary).map(([key, value]) => [key, String(value)] as [string, string]),
    ["Overdue products", String(health.overdueProducts.length)] as [string, string],
  ];

  return (
    <div>
      <PageHeader
        eyebrow="Operations"
        title="System health and monitoring"
        intro="Each check performs a request now. A failure names what could not be reached; it never returns a credential, DSN or raw provider payload. A rendered page is not an uptime guarantee."
        badges={
          <>
            <Badge tone={down.length ? "stop" : degraded.length ? "warn" : "ok"}>
              {down.length ? `${down.length} down` : degraded.length ? `${degraded.length} degraded` : "Checks passed"}
            </Badge>
            <Badge tone="muted">Checked {formatDateTime(health.checkedAt)}</Badge>
          </>
        }
        actions={
          <>
            <a href="/api/health" className="btn" target="_blank" rel="noreferrer">
              Web health JSON
            </a>
            <a href="/api/health/database" className="btn" target="_blank" rel="noreferrer">
              Database probe JSON
            </a>
          </>
        }
      />

      <section aria-label="Health summary" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Checks" value={String(health.checks.length)} note="Performed on this request" />
        <Stat label="Down" value={String(down.length)} note={down.map((check) => check.label).join(", ") || "none"} tone={down.length ? "warning" : "positive"} />
        <Stat label="Degraded" value={String(degraded.length)} note={degraded.map((check) => check.label).join(", ") || "none"} tone={degraded.length ? "warning" : undefined} />
        <Stat
          label="Last data sync"
          value={health.lastSync ? formatDateTime(String(health.lastSync.finished_at)) : "None stored"}
          note={health.lastSync ? `${health.lastSync.provider_slug} / ${health.lastSync.product_slug}` : "No successful synchronisation is stored."}
        />
      </section>

      <section className="mt-6 grid gap-4 md:grid-cols-2">
        {health.checks.map((check) => (
          <div key={check.id} className="card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[13px] font-medium text-ink">{check.label}</p>
              <div className="flex items-center gap-2">
                <Badge tone={tone(check.status)}>{check.status}</Badge>
                {check.latencyMs !== null && check.latencyMs !== undefined ? (
                  <span className="font-mono text-[9.5px] text-ink-faint">{check.latencyMs} ms</span>
                ) : null}
              </div>
            </div>
            <p className="mt-2 break-words text-[11.5px] leading-relaxed text-ink-soft">{check.detail}</p>
          </div>
        ))}
      </section>

      <section className="mt-6 grid gap-5 lg:grid-cols-2">
        <Panel title="Provider status" note="Recorded health, not a live request to every provider.">
          {Object.keys(health.providerSummary).length === 0 ? (
            <EmptyState title="No provider health is stored" detail="The worker has not recorded a provider attempt." />
          ) : (
            <KeyValue rows={providerSummaryRows} />
          )}
          {health.overdueProducts.length > 0 ? (
            <ul className="mt-3 space-y-1 text-[11px] text-ink-soft">
              {health.overdueProducts.map((row) => (
                <li key={`${row.provider_slug}:${row.product_slug}`} className="border-t border-rule pt-1 first:border-0 first:pt-0">
                  {row.provider_slug} / {row.product_slug} · due {formatDateTime(row.next_sync_at)}
                </li>
              ))}
            </ul>
          ) : null}
          <SourceLine>
            A provider is overdue when its stored next-run time has passed. That is a scheduling observation, not proof
            the provider is down.
          </SourceLine>
        </Panel>

        <Panel title="Recent critical failures" note="Only stored failures. Safe summaries; no secret or raw payload.">
          {health.recentFailures.length === 0 ? (
            <EmptyState title="No recent failure is stored" detail="No failed ingestion, analytics or provider job is in the recent window." />
          ) : (
            <ul className="space-y-2 text-[11px]">
              {health.recentFailures.map((failure, index) => (
                <li key={`${failure.source}-${index}`} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="stop">{failure.source}</Badge>
                    <span className="text-ink">{failure.label}</span>
                    <span className="font-mono text-[9px] text-ink-faint">{formatDateTime(failure.at)}</span>
                  </div>
                  <p className="mt-1 break-words text-ink-soft">{failure.detail}</p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </section>

      <Panel title="What is not measured" note="The console does not invent an operational metric where the platform has no instrument." className="mt-5">
        <KeyValue
          rows={[
            ["Uptime / SLA", "No historical uptime series is recorded. The page reports the current probe, not a percentage."],
            ["Request error rate", "No application request counter is stored. Provider and job failure rates are shown instead."],
            ["CPU / memory", "No host metrics are collected by this application."],
            ["External provider latency", "Provider health records outcome and timing of the worker's request, not a continuous latency series."],
            ["Background scheduler", "A successful job is evidence the worker ran. A stopped loop is inferred from overdue products, not a heartbeat."],
          ]}
        />
      </Panel>
    </div>
  );
}
