import Link from "next/link";

import { AdminGate } from "@/components/admin/gate";
import { AdminNav } from "@/components/admin/nav";
import { Badge } from "@/components/ui/kit";
import { getAdminIdentity } from "@/lib/admin/guard";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

export default async function AdminConsoleLayout({ children }: { children: React.ReactNode }) {
  const guard = await getAdminIdentity();
  if (!guard.ok) {
    return <AdminGate reason={guard.reason} message={guard.message} />;
  }

  return (
    <div className="mx-auto max-w-[1320px] px-4 pb-12 pt-6 sm:px-6">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-rule pb-4">
        <div>
          <p className="eyebrow">NCI operations centre · restricted</p>
          <p className="mt-1 text-[15px] font-medium text-ink">Platform administration</p>
          <p className="mt-1 font-mono text-[10.5px] text-ink-faint">
            {guard.identity.displayName ?? guard.identity.email ?? guard.identity.id}
            {guard.identity.organisation ? ` · ${guard.identity.organisation}` : ""}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="ok">system_admin</Badge>
          <Badge tone="muted">Session checked {formatDateTime(new Date().toISOString())}</Badge>
          <Link href="/" className="btn">
            Public site
          </Link>
          <form action="/auth/signout" method="post">
            <button type="submit" className="btn">
              Sign out
            </button>
          </form>
        </div>
      </header>

      <div className="mt-6 grid gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
        <AdminNav />
        <main id="main" className="min-w-0">
          {children}
        </main>
      </div>
    </div>
  );
}
