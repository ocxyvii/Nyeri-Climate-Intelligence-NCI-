import { AdminAction, SettingEditor } from "@/components/admin/action";
import { Badge, EmptyState, PageHeader, Panel, SourceLine } from "@/components/ui/kit";
import { loadSettingsAdmin } from "@/lib/admin/console";
import { SETTING_LABELS } from "@/lib/admin/settings";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

const INTERVALS = [15, 30, 60, 120, 180, 360, 720, 1440];

export default async function SettingsPage() {
  const { settings, schedules } = await loadSettingsAdmin();

  return (
    <div>
      <PageHeader
        eyebrow="Configuration"
        title="Platform settings"
        intro="Values are validated on the server and every change is written to the audit log. Safety invariants cannot be edited into an unsafe value, and a setting change does not recompute stored results."
        badges={
          <>
            <Badge tone="info">{settings.length} setting(s)</Badge>
            <Badge tone="muted">{schedules.length} schedule(s)</Badge>
          </>
        }
      />

      <div className="mt-6 space-y-4">
        {settings.length === 0 ? (
          <EmptyState title="No setting is stored" detail="The platform_settings table is empty." />
        ) : (
          settings.map((setting) => (
            <Panel
              key={setting.key}
              title={SETTING_LABELS[setting.key] ?? setting.key}
              note={setting.description}
              action={
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={setting.is_public ? "info" : "muted"}>
                    {setting.is_public ? "public read" : "administrator only"}
                  </Badge>
                  <Badge tone="muted">updated {formatDateTime(setting.updated_at)}</Badge>
                </div>
              }
            >
              <p className="mb-2 font-mono text-[10px] text-ink-faint">{setting.key}</p>
              <SettingEditor settingKey={setting.key} value={setting.value} />
              {setting.updated_by ? (
                <p className="mt-2 font-mono text-[9.5px] text-ink-faint">last changed by {setting.updated_by}</p>
              ) : null}
            </Panel>
          ))
        )}
      </div>

      <Panel title="Provider schedules" note="The worker is due when the last attempt is older than the interval. Changing an interval does not run a job." className="mt-5">
        {schedules.length === 0 ? (
          <EmptyState title="No schedule is stored" detail="No provider product is scheduled." />
        ) : (
          <div className="overflow-auto">
            <table className="w-full min-w-[760px] border-collapse text-left text-[11.5px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                  <th className="px-2 py-2">Provider / product</th>
                  <th className="px-2 py-2">Enabled</th>
                  <th className="px-2 py-2">Interval</th>
                  <th className="px-2 py-2">Updated</th>
                  <th className="px-2 py-2">Change</th>
                </tr>
              </thead>
              <tbody>
                {schedules.map((schedule) => {
                  const options = Array.from(
                    new Set([schedule.interval_minutes, ...INTERVALS]),
                  ).sort((a, b) => Number(a) - Number(b));
                  return (
                    <tr key={`${schedule.provider_slug}:${schedule.product_slug}`} className="border-b border-rule/60 align-top">
                      <td className="px-2 py-2">
                        <span className="font-mono text-[10.5px] text-ink">{schedule.provider_slug}</span>
                        <span className="block font-mono text-[9px] text-ink-faint">{schedule.product_slug}</span>
                        {schedule.description ? (
                          <span className="mt-1 block text-[10px] text-ink-soft">{schedule.description}</span>
                        ) : null}
                      </td>
                      <td className="px-2 py-2">
                        <Badge tone={schedule.enabled ? "ok" : "stop"}>{schedule.enabled ? "enabled" : "disabled"}</Badge>
                      </td>
                      <td className="px-2 py-2 font-mono text-[10px] text-ink-soft">{schedule.interval_minutes} min</td>
                      <td className="px-2 py-2 font-mono text-[9.5px] text-ink-faint">
                        {formatDateTime(schedule.updated_at)}
                        {schedule.updated_by ? <span className="block">by {schedule.updated_by}</span> : null}
                      </td>
                      <td className="px-2 py-2">
                        <AdminAction
                          label="Set interval"
                          action="schedule.interval"
                          payload={{ provider: schedule.provider_slug, product: schedule.product_slug }}
                          fields={[
                            {
                              name: "intervalMinutes",
                              label: "Minutes",
                              defaultValue: String(schedule.interval_minutes),
                              options: options.map((value) => ({ value: String(value), label: `${value} minutes` })),
                            },
                          ]}
                          disabled={!schedule.enabled}
                          compact
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <SourceLine>
          The schedule is a cadence, not a guarantee. The worker records the actual next run after an attempt. Disabled
          products are skipped until enabled.
        </SourceLine>
      </Panel>

      <Panel title="Validation and safety" note="What the server refuses, regardless of what the form submits." className="mt-5">
        <ul className="space-y-2 text-[11.5px] leading-relaxed text-ink-soft">
          <li>· Human approval for NCI alerts cannot be disabled.</li>
          <li>· Automatic model promotion cannot be enabled; datasets cannot become public by default.</li>
          <li>· An alert reviewer cannot also publish; experimental signals require review.</li>
          <li>· Forecast freshness bands must increase: recent &lt; delayed &lt; stale.</li>
          <li>· Enabled products must be registered provider products; geographic coverage requires a valid county code.</li>
          <li>· SPI scales are limited to the documented set; completeness must be between 0 and 100 percent.</li>
          <li>· Every accepted change is written to the append-only audit log with the actor and timestamp.</li>
        </ul>
        <SourceLine>
          A rejected value changes nothing. These validators restate database and workflow guarantees; they are not a
          substitute for the database constraints that also enforce them.
        </SourceLine>
      </Panel>
    </div>
  );
}
