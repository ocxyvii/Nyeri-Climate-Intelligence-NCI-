import { AdminAction } from "@/components/admin/action";
import { Badge, EmptyState, KeyValue, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { loadProviders, loadSyncConsole } from "@/lib/admin/console";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

function statusTone(status: string): "ok" | "warn" | "stop" | "muted" {
  if (status === "succeeded") return "ok";
  if (status === "failed") return "stop";
  if (status === "running" || status === "queued") return "warn";
  return "muted";
}

function duration(job: { started_at: string; finished_at: string | null }): string {
  if (!job.finished_at) return "in progress";
  const seconds = Math.max(0, (new Date(job.finished_at).getTime() - new Date(job.started_at).getTime()) / 1000);
  if (seconds < 60) return `${seconds.toFixed(1)} s`;
  return `${(seconds / 60).toFixed(1)} min`;
}

export default async function SynchronisationPage() {
  const [sync, providers] = await Promise.all([loadSyncConsole(), loadProviders()]);

  return (
    <div>
      <PageHeader
        eyebrow="Data operations"
        title="Synchronisation control"
        intro="Start a real provider request, retry a failed job, or cancel a job that has not started. The worker refuses a duplicate run for the same provider and records every attempt."
        badges={
          <>
            <Badge tone={sync.byStatus.failed ? "warn" : "ok"}>
              {sync.byStatus.failed ?? 0} failed job(s)
            </Badge>
            <Badge tone="muted">{sync.items.length} recent attempt(s)</Badge>
          </>
        }
      />

      <section aria-label="Synchronisation statistics" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="Latest success"
          value={sync.lastSuccess ? formatDateTime(sync.lastSuccess.finished_at) : "None stored"}
          note={sync.lastSuccess ? `${sync.lastSuccess.provider_slug} / ${sync.lastSuccess.product_slug}` : "No successful job is stored."}
        />
        <Stat
          label="Failed (window)"
          value={String(sync.byStatus.failed ?? 0)}
          note={`${sync.items.length} jobs in the recent window`}
          tone={sync.byStatus.failed ? "warning" : undefined}
        />
        <Stat
          label="Observations written"
          value={String(sync.items.reduce((sum, job) => sum + (job.observations_written ?? 0), 0))}
          note="Across the jobs listed below, including duplicates replaced by an idempotent replay."
        />
        <Stat
          label="Forecast values written"
          value={String(sync.items.reduce((sum, job) => sum + (job.forecast_values_written ?? 0), 0))}
          note="Forecast values are replaced per run, never appended to another run."
        />
      </section>

      <Panel title="Run a synchronisation now" note="This calls the real provider. A disabled product is refused rather than forced." className="mt-6">
        <div className="grid gap-4 md:grid-cols-2">
          {providers.items.map((provider) => (
            <div key={provider.product_slug} className="border border-rule bg-paper p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-[12.5px] font-medium text-ink">{provider.display_name}</p>
                <Badge tone={provider.enabled ? "ok" : "stop"}>
                  {provider.enabled ? "enabled" : "disabled"}
                </Badge>
              </div>
              <p className="mt-1 font-mono text-[9.5px] text-ink-faint">
                {provider.provider_slug} / {provider.product_slug} · schedule{" "}
                {provider.interval_minutes ? `${provider.interval_minutes} min` : "not stored"}
              </p>
              <p className="mt-1 text-[11.5px] text-ink-soft">
                Last success {formatDateTime(provider.last_success_at)} · latest data{" "}
                {formatDateTime(provider.latest_data_at)}
              </p>
              <div className="mt-2">
                <AdminAction
                  label={`Synchronise ${provider.provider_slug}`}
                  action="provider.sync"
                  payload={{ provider: provider.provider_slug }}
                  confirmText={`Start a real ${provider.display_name} request now?`}
                  tone="primary"
                  disabled={!provider.enabled}
                  compact
                />
              </div>
            </div>
          ))}
          {providers.items.length === 0 ? (
            <EmptyState
              title="No provider schedule is stored"
              detail="There is nothing the worker can acquire until a provider product is registered."
            />
          ) : null}
        </div>
        <SourceLine>
          A manual run does not change the stored schedule or the next due time until the worker records a new health row.
        </SourceLine>
      </Panel>

      <Panel title="Job history" note="One row per attempt. The worker records status, counts and any error summary." className="mt-5">
        {sync.items.length === 0 ? (
          <EmptyState
            title="No synchronisation job is stored"
            detail="No provider request has been attempted. Use the control above to start a real one."
          />
        ) : (
          <div className="overflow-auto">
            <table className="w-full min-w-[920px] border-collapse text-left text-[11.5px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                  <th className="px-2 py-2">Provider / product</th>
                  <th className="px-2 py-2">Status</th>
                  <th className="px-2 py-2">Trigger</th>
                  <th className="px-2 py-2">Started</th>
                  <th className="px-2 py-2">Duration</th>
                  <th className="px-2 py-2 text-right">Received</th>
                  <th className="px-2 py-2 text-right">Observations</th>
                  <th className="px-2 py-2 text-right">Forecast values</th>
                  <th className="px-2 py-2">Error</th>
                  <th className="px-2 py-2">Action</th>
                </tr>
              </thead>
              <tbody>
                {sync.items.map((job) => (
                  <tr key={job.id} className="border-b border-rule/60 align-top">
                    <td className="px-2 py-2">
                      <span className="font-mono text-[10.5px] text-ink">{job.provider_slug}</span>
                      <br />
                      <span className="font-mono text-[9.5px] text-ink-faint">{job.product_slug}</span>
                      <br />
                      <span className="font-mono text-[9px] text-ink-faint">{job.id.slice(0, 8)}</span>
                    </td>
                    <td className="px-2 py-2">
                      <Badge tone={statusTone(job.status)}>{job.status}</Badge>
                    </td>
                    <td className="px-2 py-2 text-ink-soft">
                      {job.trigger_source}
                      {job.requested_by ? <span className="block font-mono text-[9px] text-ink-faint">{job.requested_by}</span> : null}
                    </td>
                    <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">{formatDateTime(job.started_at)}</td>
                    <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">{duration(job)}</td>
                    <td className="px-2 py-2 text-right font-mono">{job.records_received ?? "—"}</td>
                    <td className="px-2 py-2 text-right font-mono">{job.observations_written ?? "—"}</td>
                    <td className="px-2 py-2 text-right font-mono">{job.forecast_values_written ?? "—"}</td>
                    <td className="max-w-[240px] px-2 py-2 text-[10.5px] leading-snug text-ink-soft">
                      {job.error ?? "—"}
                    </td>
                    <td className="px-2 py-2">
                      {job.status === "failed" ? (
                        <AdminAction
                          label="Retry"
                          action="sync.retry"
                          payload={{ jobId: job.id }}
                          confirmText={`Retry the ${job.provider_slug} synchronisation now?`}
                          compact
                        />
                      ) : job.status === "queued" ? (
                        <AdminAction
                          label="Cancel"
                          action="sync.cancel"
                          payload={{ jobId: job.id }}
                          confirmText="Cancel this queued job? A running request is allowed to finish."
                          tone="danger"
                          compact
                        />
                      ) : (
                        <span className="text-[10px] text-ink-faint">not available</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <SourceLine>
          Download progress is recorded as counts, not bytes: the worker reports the records it received and wrote.
          Byte-level progress and a mid-request cancel are not implemented, so the console does not display them.
        </SourceLine>
      </Panel>

      <section className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel title="Job logs" note="The most recent worker log lines. Error detail is safe to display and contains no credential.">
          {sync.logs.length === 0 ? (
            <EmptyState title="No log line is stored" detail="No job has written a log entry." />
          ) : (
            <ul className="max-h-[420px] space-y-2 overflow-auto text-[11px]">
              {sync.logs.slice(0, 40).map((log) => (
                <li key={log.id} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={log.level === "error" ? "stop" : log.level === "warning" ? "warn" : "muted"}>
                      {log.level}
                    </Badge>
                    <span className="font-mono text-[9px] text-ink-faint">{String(log.job_id).slice(0, 8)}</span>
                    <span className="font-mono text-[9px] text-ink-faint">{formatDateTime(log.created_at)}</span>
                  </div>
                  <p className="mt-1 text-ink">{log.message}</p>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel title="Operational notes" note="What the stored job state does and does not mean.">
          <KeyValue
            rows={[
              ["Duplicate prevention", "Provider advisory lock plus a 20-minute running-job check before a manual run."],
              ["Idempotency", "Each attempt has a unique (provider, product, run-window) key; a replay updates the same job."],
              ["Cancellation", "Supported only for a queued job. A running provider request is allowed to finish."],
              ["Retry", "Runs the provider immediately with force, retaining the earlier failed job in history."],
              ["Failure isolation", "One provider failing does not stop the other provider from running."],
              ["Stored history", "Disabling or retrying never deletes a previous job, log line or observation."],
            ]}
          />
        </Panel>
      </section>
    </div>
  );
}
