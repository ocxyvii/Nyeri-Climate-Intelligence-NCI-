import { AdminAction } from "@/components/admin/action";
import { Badge, EmptyState, KeyValue, PageHeader, Panel, SourceLine } from "@/components/ui/kit";
import { loadProviders } from "@/lib/admin/console";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

function healthTone(health: string): "ok" | "warn" | "stop" | "muted" {
  if (health === "healthy") return "ok";
  if (health === "degraded") return "warn";
  if (health === "failing" || health === "disabled") return "stop";
  return "muted";
}

const INTERVALS = [15, 30, 60, 120, 180, 360, 720, 1440];

export default async function ProvidersPage() {
  const { items, enriched, note } = await loadProviders();

  if (items.length === 0) {
    return (
      <div>
        <PageHeader
          eyebrow="Data operations"
          title="Data providers"
          intro="Provider identity, licence, coverage and health are read from stored rows and the service register."
          badges={<Badge tone="warn">No schedule stored</Badge>}
        />
        <div className="mt-6">
          <EmptyState
            title="No provider product is registered"
            detail="A provider appears only after a real synchronisation schedule exists. Run the live worker to register Open-Meteo and NASA POWER."
          />
        </div>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        eyebrow="Data operations"
        title="Data providers"
        intro="Enable or disable an acquisition product, inspect its licence and coverage, and start one real synchronisation. Credentials are never read or displayed; they stay in the server environment."
        badges={
          <>
            <Badge tone="info">{items.length} provider product(s)</Badge>
            <Badge tone={enriched ? "ok" : "warn"}>
              {enriched ? "Service register reachable" : "Service register unavailable"}
            </Badge>
          </>
        }
      />

      {note ? (
        <p className="mt-3 border border-warning/40 bg-warning/10 px-3 py-2 text-[12px] leading-relaxed text-warning">
          {note}
        </p>
      ) : null}

      <div className="mt-6 space-y-5">
        {items.map((provider) => {
          const intervals = Array.from(
            new Set([...(provider.interval_minutes ? [provider.interval_minutes] : []), ...INTERVALS]),
          ).sort((a, b) => a - b);
          return (
            <Panel
              key={provider.product_slug}
              title={provider.display_name}
              note={`${provider.provider_slug} / ${provider.product_slug}`}
              action={
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={healthTone(provider.health)}>{provider.health}</Badge>
                  <Badge tone={provider.enabled ? "ok" : "stop"}>
                    {provider.enabled ? "enabled" : "disabled"}
                  </Badge>
                </div>
              }
            >
              <div className="grid gap-5 lg:grid-cols-[1.1fr_0.9fr]">
                <KeyValue
                  rows={[
                    ["Connection status", provider.health],
                    ["Last attempt", formatDateTime(provider.last_attempt_at)],
                    ["Last successful sync", formatDateTime(provider.last_success_at)],
                    ["Latest available data", formatDateTime(provider.latest_data_at)],
                    ["Next recorded run", formatDateTime(provider.next_sync_at)],
                    ["Update schedule", provider.interval_minutes ? `every ${provider.interval_minutes} minutes` : "not stored"],
                    ["Consecutive failures", String(provider.failure_count)],
                    ["Access class", provider.access_class ?? "not recorded"],
                    ["Website", provider.website_url ?? "not recorded"],
                    ["Observations stored", String(provider.observation_count)],
                    ["Forecast runs stored", String(provider.forecast_run_count)],
                  ]}
                />
                <div className="space-y-3">
                  <div>
                    <p className="data-label">Licence</p>
                    <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{provider.licence ?? "Not recorded."}</p>
                  </div>
                  <div>
                    <p className="data-label">Attribution</p>
                    <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{provider.attribution ?? "Not recorded."}</p>
                  </div>
                  <div>
                    <p className="data-label">Geographic coverage</p>
                    <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">
                      {provider.geographic_coverage ?? "Not reported by the service register."}
                    </p>
                  </div>
                  <div>
                    <p className="data-label">Resolution</p>
                    <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">
                      {provider.spatial_resolution ?? "—"}
                      {provider.temporal_resolution ? ` · ${provider.temporal_resolution}` : ""}
                    </p>
                  </div>
                </div>
              </div>

              <div className="mt-4">
                <p className="data-label">Available variables</p>
                {provider.variables.length === 0 ? (
                  <p className="mt-1 text-[12px] text-ink-soft">
                    The service register is unavailable, so the variable list is withheld rather than guessed.
                  </p>
                ) : (
                  <ul className="mt-2 flex flex-wrap gap-1.5">
                    {provider.variables.map((variable) => (
                      <li
                        key={variable}
                        className="border border-rule bg-paper px-2 py-0.5 font-mono text-[10px] text-ink-soft"
                      >
                        {variable}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {provider.last_error ? (
                <div className="mt-4 border border-danger/40 bg-danger/5 px-3 py-2">
                  <p className="data-label text-danger">Last recorded error</p>
                  <p className="mt-1 break-words font-mono text-[10.5px] leading-relaxed text-ink-soft">
                    {provider.last_error}
                  </p>
                </div>
              ) : null}

              <div className="mt-5 flex flex-wrap items-start gap-4 border-t border-rule pt-4">
                <AdminAction
                  label="Synchronise now"
                  action="provider.sync"
                  payload={{ provider: provider.provider_slug }}
                  confirmText={`Start a real ${provider.display_name} request now? It will write new observations or a forecast run and record a job.`}
                  tone="primary"
                  disabled={!provider.enabled}
                />
                <AdminAction
                  label={provider.enabled ? "Disable provider" : "Enable provider"}
                  action="provider.toggle"
                  payload={{ provider: provider.provider_slug, enabled: !provider.enabled }}
                  confirmText={
                    provider.enabled
                      ? "Stop new acquisitions for this product? Stored data is retained."
                      : "Allow new acquisitions on the stored schedule?"
                  }
                  tone={provider.enabled ? "danger" : "default"}
                />
                <AdminAction
                  label="Update interval"
                  action="schedule.interval"
                  payload={{ provider: provider.provider_slug, product: provider.product_slug }}
                  fields={[
                    {
                      name: "intervalMinutes",
                      label: "Minutes between runs",
                      defaultValue: String(provider.interval_minutes ?? 60),
                      options: intervals.map((value) => ({ value: String(value), label: `${value} minutes` })),
                    },
                  ]}
                  disabled={!provider.enabled}
                />
              </div>
            </Panel>
          );
        })}
      </div>

      <SourceLine>
        Enabling a provider permits new acquisitions; it does not backfill history. Disabling a provider never deletes
        observations, forecast runs, logs or source-health history. A manual synchronisation still obeys the provider&apos;s
        licence and the worker&apos;s idempotency rules.
      </SourceLine>
    </div>
  );
}
