import { InviteAdmin, UserAdmin } from "@/components/admin/action";
import { Badge, EmptyState, KeyValue, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { loadUsersAdmin } from "@/lib/admin/console";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

const ROLES = [
  { value: "member", label: "member" },
  { value: "institutional_analyst", label: "institutional_analyst" },
  { value: "institutional_manager", label: "institutional_manager" },
  { value: "system_admin", label: "system_admin" },
];

export default async function UsersPage() {
  const { users, authError, permissions, rolePermissions, audit, reviews } = await loadUsersAdmin();
  const active = users.filter((user) => user.is_active);
  const suspended = users.filter((user) => !user.is_active);
  const admins = users.filter((user) => user.role === "system_admin");
  const userAudit = audit.filter(
    (row) => row.entity_type === "profile" || String(row.action).startsWith("user."),
  );

  return (
    <div>
      <PageHeader
        eyebrow="Access control"
        title="Users and roles"
        intro="Authentication is established by Supabase Auth; authorisation is read from the NCI profile. An administrator cannot change their own role or active state, and the last active administrator cannot be removed."
        badges={
          <>
            <Badge tone="info">{users.length} account(s)</Badge>
            <Badge tone={suspended.length ? "warn" : "ok"}>{suspended.length} suspended</Badge>
            <Badge tone="ok">{admins.length} system_admin</Badge>
          </>
        }
      />

      {authError ? (
        <p className="mt-3 border border-warning/40 bg-warning/10 px-3 py-2 text-[12px] text-warning">
          Supabase Auth user records could not be listed: {authError}. Profile rows below are still read from the
          database, but email and sign-in history are withheld.
        </p>
      ) : null}

      <section aria-label="User statistics" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Accounts" value={String(users.length)} note="Supabase Auth identities visible to the service role" />
        <Stat label="Active profiles" value={String(active.length)} note="is_active = true; RLS treats inactive as unauthorised" tone="positive" />
        <Stat label="Suspended" value={String(suspended.length)} note="Cannot read or act through RLS" tone={suspended.length ? "warning" : undefined} />
        <Stat label="Administrators" value={String(admins.length)} note="system_admin; at least one must remain active" />
      </section>

      <Panel title="Invite an account" note="The invitation is sent by Supabase Auth; the NCI profile and role are recorded now." className="mt-6">
        <InviteAdmin roles={ROLES} />
        <SourceLine>
          An invitation creates an identity but no scientific or publication privilege beyond the selected role. The
          role is audited. MFA is not implemented in this application; enable it in Supabase Auth before institutional
          deployment.
        </SourceLine>
      </Panel>

      <Panel title="Accounts" note="Search with the browser's find function; the table is the complete visible set." className="mt-5">
        {users.length === 0 ? (
          <EmptyState
            title="No account is visible"
            detail="No Supabase Auth user exists, or the service-role key cannot list them. No example account is shown."
          />
        ) : (
          <div className="overflow-auto">
            <table className="w-full min-w-[980px] border-collapse text-left text-[11.5px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                  <th className="px-2 py-2">Account</th>
                  <th className="px-2 py-2">Role / state</th>
                  <th className="px-2 py-2">Last sign-in</th>
                  <th className="px-2 py-2">Created</th>
                  <th className="px-2 py-2">Administration</th>
                </tr>
              </thead>
              <tbody>
                {users.map((user) => (
                  <tr key={user.id} className="border-b border-rule/60 align-top">
                    <td className="px-2 py-2">
                      <span className="block text-[12px] text-ink">{user.email ?? user.id}</span>
                      <span className="block text-[10px] text-ink-soft">
                        {user.display_name ?? "no display name"}
                        {user.organisation ? ` · ${user.organisation}` : ""}
                      </span>
                      <span className="block font-mono text-[9px] text-ink-faint">{user.id}</span>
                      {!user.has_profile ? (
                        <span className="mt-1 block font-mono text-[9px] uppercase text-warning">no NCI profile</span>
                      ) : null}
                    </td>
                    <td className="px-2 py-2">
                      <Badge tone={user.is_active ? "ok" : "stop"}>{user.is_active ? "active" : "suspended"}</Badge>
                      <span className="mt-1 block font-mono text-[9.5px] text-ink-soft">{user.role ?? "no role"}</span>
                      {user.suspension_reason ? (
                        <span className="mt-1 block text-[9.5px] text-ink-faint">{user.suspension_reason}</span>
                      ) : null}
                    </td>
                    <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">{formatDateTime(user.last_sign_in_at)}</td>
                    <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">{formatDateTime(user.created_at)}</td>
                    <td className="px-2 py-2">
                      {user.has_profile ? (
                        <UserAdmin user={user} roles={ROLES} />
                      ) : (
                        <span className="text-[10.5px] text-ink-faint">
                          No profile exists; invitation or profile bootstrap is required before role assignment.
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <SourceLine>
          Self-service role escalation is blocked by RLS. An administrator who changes a role or suspends an account
          writes an audit row containing the previous and new state.
        </SourceLine>
      </Panel>

      <section className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel title="Permission catalogue" note="Roles and permissions as stored; this is not an inferred matrix.">
          {permissions.length === 0 ? (
            <EmptyState title="No permission is stored" detail="The permission catalogue is empty." />
          ) : (
            <div className="space-y-3">
              {ROLES.map((role) => {
                const codes = rolePermissions
                  .filter((row) => row.role === role.value)
                  .map((row) => row.permission_code)
                  .sort();
                return (
                  <details key={role.value} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                    <summary className="cursor-pointer text-[12px] text-ink">
                      {role.value} <span className="font-mono text-[10px] text-ink-faint">({codes.length})</span>
                    </summary>
                    <ul className="mt-1 grid gap-1 sm:grid-cols-2">
                      {codes.length === 0 ? (
                        <li className="text-[10.5px] text-ink-faint">No permission assigned.</li>
                      ) : (
                        codes.map((code) => (
                          <li key={code} className="font-mono text-[10px] text-ink-soft">
                            {code}
                          </li>
                        ))
                      )}
                    </ul>
                  </details>
                );
              })}
            </div>
          )}
          <SourceLine>
            Permissions gate data, model and publication actions. They do not replace the alert reviewer/approver keys,
            which are held outside the browser session.
          </SourceLine>
        </Panel>

        <Panel title="Access reviews" note="Periodic review records; an empty list means none is scheduled.">
          {reviews.length === 0 ? (
            <EmptyState title="No access review is stored" detail="No periodic access review has been scheduled." />
          ) : (
            <KeyValue
              rows={reviews.map((review) => [
                `${review.period_start} → ${review.period_end}`,
                `${review.status}${review.reviewer ? ` · ${review.reviewer}` : ""}${
                  review.completed_at ? ` · ${formatDateTime(review.completed_at)}` : ""
                }`,
              ])}
            />
          )}
        </Panel>
      </section>

      <Panel title="Recent access and role history" note="Profile and user actions from the append-only audit log." className="mt-5">
        {userAudit.length === 0 ? (
          <EmptyState title="No user audit event is stored" detail="No invitation, role change or suspension has been recorded." />
        ) : (
          <ul className="max-h-[360px] space-y-2 overflow-auto text-[11px]">
            {userAudit.slice(0, 40).map((row) => (
              <li key={row.id} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-[10px] text-ink">{row.action}</span>
                  <span className="font-mono text-[9px] text-ink-faint">{String(row.entity_id ?? "").slice(0, 8)}</span>
                  <span className="font-mono text-[9px] text-ink-faint">{formatDateTime(row.occurred_at)}</span>
                </div>
                <pre className="mt-1 max-h-[80px] overflow-auto font-mono text-[9.5px] text-ink-soft">
                  {JSON.stringify({ before: row.before, after: row.after }, null, 0)}
                </pre>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}
