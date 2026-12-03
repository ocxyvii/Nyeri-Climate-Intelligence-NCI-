import { Badge, EmptyState, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { loadAuditLog } from "@/lib/admin/console";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

export default async function AuditPage({
  searchParams,
}: {
  searchParams: Promise<{ action?: string; entityType?: string; since?: string }>;
}) {
  const params = await searchParams;
  const data = await loadAuditLog({
    action: params.action,
    entityType: params.entityType,
    since: params.since,
  });
  const failures = data.logs.filter((row) =>
    ["failed", "rejected", "denied"].some((word) => String(row.action).toLowerCase().includes(word)),
  );

  return (
    <div>
      <PageHeader
        eyebrow="Security and accountability"
        title="Administrative audit log"
        intro="Every privileged change is appended with an actor, action, timestamp, affected record and result. The table rejects update and delete at the database level; this console cannot rewrite history."
        badges={
          <>
            <Badge tone="info">{data.logs.length} row(s)</Badge>
            <Badge tone="muted">Append-only</Badge>
          </>
        }
      />

      <section aria-label="Audit statistics" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Stored events" value={String(data.logs.length)} note="Filtered, up to 200 rows" />
        <Stat label="Refused or failed actions" value={String(failures.length)} note="Matched from the action label" tone={failures.length ? "warning" : undefined} />
        <Stat label="Auth events" value={String(data.authEvents.length)} note="Supabase Auth audit entries (latest 200)" />
        <Stat label="Window" value={params.since ?? "all stored"} note="Filtered by occurred_at" />
      </section>

      <form className="mt-6 grid gap-3 border border-rule bg-paper-raised p-4 sm:grid-cols-[1fr_1fr_1fr_auto] sm:items-end" action="/admin/audit" method="get">
        <label className="text-[10.5px] text-ink-soft">
          <span className="data-label block">Action contains</span>
          <input name="action" defaultValue={params.action ?? ""} className="field mt-1 w-full" placeholder="alert.publish" />
        </label>
        <label className="text-[10.5px] text-ink-soft">
          <span className="data-label block">Entity type</span>
          <input name="entityType" defaultValue={params.entityType ?? ""} className="field mt-1 w-full" placeholder="alert" />
        </label>
        <label className="text-[10.5px] text-ink-soft">
          <span className="data-label block">Occurred on or after</span>
          <input type="date" name="since" defaultValue={params.since ?? ""} className="field mt-1 w-full" />
        </label>
        <button type="submit" className="btn">Apply filters</button>
      </form>

      <Panel title="Administrative events" note="Actor, action, entity and before/after state. Service-role actions may have no actor identity." className="mt-5">
        {data.logs.length === 0 ? (
          <EmptyState title="No audit event matches" detail="No privileged operation is stored for this filter." />
        ) : (
          <div className="overflow-auto">
            <table className="w-full min-w-[980px] border-collapse text-left text-[11.5px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                  <th className="px-2 py-2">When</th>
                  <th className="px-2 py-2">Actor</th>
                  <th className="px-2 py-2">Action</th>
                  <th className="px-2 py-2">Entity</th>
                  <th className="px-2 py-2">Request</th>
                  <th className="px-2 py-2">Change</th>
                </tr>
              </thead>
              <tbody>
                {data.logs.map((row) => (
                  <tr key={row.id} className="border-b border-rule/60 align-top">
                    <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">{formatDateTime(row.occurred_at)}</td>
                    <td className="px-2 py-2 text-[10.5px] text-ink-soft">
                      {row.actor_id ? String(row.actor_id).slice(0, 8) : "service"}
                      <span className="block font-mono text-[9px] text-ink-faint">{row.actor_role ?? "no role"}</span>
                    </td>
                    <td className="px-2 py-2 font-mono text-[10.5px] text-ink">{row.action}</td>
                    <td className="px-2 py-2 text-[10.5px] text-ink-soft">
                      {row.entity_type}
                      {row.entity_id ? (
                        <span className="block font-mono text-[9px] text-ink-faint">{String(row.entity_id).slice(0, 8)}</span>
                      ) : null}
                    </td>
                    <td className="px-2 py-2 font-mono text-[9px] text-ink-faint">
                      {row.request_id ? String(row.request_id).slice(0, 12) : "—"}
                    </td>
                    <td className="px-2 py-2">
                      <details>
                        <summary className="cursor-pointer font-mono text-[9px] uppercase tracking-[0.06em] text-brand">
                          before / after
                        </summary>
                        <pre className="mt-1 max-h-[180px] w-[320px] overflow-auto border border-rule bg-paper p-2 font-mono text-[9.5px]">
                          {JSON.stringify({ before: row.before, after: row.after }, null, 2)}
                        </pre>
                      </details>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title="Authentication events" note="Read from Supabase Auth through a service-role-only function. No token or password is returned." className="mt-5">
        {data.authError ? (
          <p className="text-[11.5px] text-warning">
            Authentication history could not be read: {data.authError}. Administrative audit rows above are unaffected.
          </p>
        ) : data.authEvents.length === 0 ? (
          <EmptyState
            title="No authentication event is stored"
            detail="Supabase Auth has not recorded a sign-in, token refresh or sign-out in its audit table."
          />
        ) : (
          <div className="overflow-auto">
            <table className="w-full min-w-[620px] border-collapse text-left text-[11.5px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                  <th className="px-2 py-2">When</th>
                  <th className="px-2 py-2">Action</th>
                  <th className="px-2 py-2">Actor</th>
                  <th className="px-2 py-2">Source address</th>
                </tr>
              </thead>
              <tbody>
                {data.authEvents.map((event) => (
                  <tr key={event.event_id} className="border-b border-rule/60">
                    <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">{formatDateTime(event.occurred_at)}</td>
                    <td className="px-2 py-2 font-mono text-[10.5px] text-ink">{event.action}</td>
                    <td className="px-2 py-2 text-ink-soft">{event.actor}</td>
                    <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">{event.ip_address ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <SourceLine>
          Auth records are kept by Supabase, not rewritten by NCI. A missing event is not evidence that no sign-in
          happened; it means the Auth audit table holds no matching row.
        </SourceLine>
      </Panel>
    </div>
  );
}
