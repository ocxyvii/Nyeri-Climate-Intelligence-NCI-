import { Badge, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { loadNotificationSummary } from "@/lib/forecast";

export const dynamic = "force-dynamic";
export const revalidate = 0;

const CHANNEL_LABELS: Record<string, string> = {
  in_app: "In-app",
  email: "Email",
  sms: "SMS",
  whatsapp: "WhatsApp",
};

export default async function NotificationsPage() {
  const summary = await loadNotificationSummary();
  const channels = summary?.channels ?? [];
  const deliveries = summary?.deliveries ?? [];
  const queued = deliveries.filter((row) => row.status === "queued").reduce((sum, row) => sum + row.total, 0);
  const blocked = deliveries.filter((row) => row.status === "blocked").reduce((sum, row) => sum + row.total, 0);

  return (
    <div className="mx-auto max-w-[1000px]">
      <PageHeader
        eyebrow="Notification centre"
        title="What NCI can actually deliver"
        intro="A notification is only recorded as queued when a provider is configured for that channel. Without a provider the row is stored as blocked with the reason, so the centre never shows a delivery that did not happen."
        badges={
          <>
            <Badge tone="muted">{queued} queued</Badge>
            <Badge tone="warn">{blocked} blocked</Badge>
          </>
        }
      />

      <section aria-label="Delivery counts" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-3">
        <Stat label="Channels configured" value={`${channels.filter((row) => row.provider_configured).length}/${channels.length}`} note="In-app only by default" />
        <Stat label="Queued deliveries" value={String(queued)} note="Awaiting a configured sender" />
        <Stat label="Blocked deliveries" value={String(blocked)} note="Recorded with an explicit reason" />
      </section>

      <section className="mt-6 grid gap-5 lg:grid-cols-[1fr_1fr]">
        <Panel title="Channels" note="Provider presence is read from the service environment at request time.">
          <ul className="space-y-2 text-[12px]">
            {channels.map((channel) => (
              <li key={channel.channel} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-ink">{CHANNEL_LABELS[channel.channel] ?? channel.channel}</span>
                  <Badge tone={channel.provider_configured ? "ok" : "muted"}>
                    {channel.provider_configured ? channel.provider : "not configured"}
                  </Badge>
                </div>
                <p className="mt-0.5 text-ink-soft">
                  {channel.channel === "in_app"
                    ? "Always available inside NCI. Queued rows appear for verified subscribers."
                    : channel.provider_configured
                      ? "Provider configured. Delivery still requires a verified subscriber and passes the rate limit."
                      : `No ${channel.channel} provider is configured, so requests are stored as blocked rather than sent.`}
                </p>
              </li>
            ))}
          </ul>
          <SourceLine>
            Email needs an SMTP/provider configuration; SMS and WhatsApp need an approved business provider. Until
            then NCI records intent and reason, and sends nothing.
          </SourceLine>
        </Panel>

        <Panel title="Delivery ledger" note="One row per alert, subscriber and channel; duplicates are refused.">
          {deliveries.length === 0 ? (
            <p className="text-[12px] text-ink-soft">
              No delivery has been recorded. Notifications are created only when an alert is published.
            </p>
          ) : (
            <table className="w-full border-collapse text-left text-[12px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                  <th className="py-1.5">Channel</th>
                  <th className="py-1.5">Status</th>
                  <th className="py-1.5 text-right">Rows</th>
                </tr>
              </thead>
              <tbody>
                {deliveries.map((row) => (
                  <tr key={`${row.channel}-${row.status}`} className="border-b border-rule/60">
                    <td className="py-1.5 text-ink">{CHANNEL_LABELS[row.channel] ?? row.channel}</td>
                    <td className="py-1.5 text-ink-soft">{row.status}</td>
                    <td className="py-1.5 text-right font-mono">{row.total}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <SourceLine>
            Preferences are written through the operator-authenticated API
            (<span className="font-mono">POST /notifications/preferences</span>). A new preference is unverified
            and stays blocked until verification.
          </SourceLine>
        </Panel>
      </section>

      <section className="mt-5">
        <Panel title="Subscriptions" note="Verified subscriptions only are eligible for delivery.">
          {(summary?.preferences ?? []).length === 0 ? (
            <p className="text-[12px] text-ink-soft">No subscription is stored.</p>
          ) : (
            <ul className="space-y-1.5 text-[12px]">
              {(summary?.preferences ?? []).map((row) => (
                <li key={row.channel} className="flex justify-between gap-2">
                  <span className="text-ink">{CHANNEL_LABELS[row.channel] ?? row.channel}</span>
                  <span className="font-mono text-[11px] text-ink-soft">
                    {row.total} subscribed · {row.verified} verified
                  </span>
                </li>
              ))}
            </ul>
          )}
          <SourceLine>{summary?.note ?? "Notification summary unavailable."}</SourceLine>
        </Panel>
      </section>
    </div>
  );
}
