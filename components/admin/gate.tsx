import Link from "next/link";

import { Badge, EmptyState, PageHeader, Panel, SourceLine } from "@/components/ui/kit";

export function AdminGate({ reason, message }: { reason: string; message: string }) {
  return (
    <div className="mx-auto max-w-3xl px-4 py-10">
      <PageHeader
        eyebrow="Platform administration"
        title="Administration is a restricted workspace"
        intro="This area performs a server-side identity and role check before reading operational data. It is not hidden with CSS and no administrative query runs for an unauthorised visitor."
        badges={<Badge tone="warn">Access controlled</Badge>}
      />
      <div className="mt-6">
        <EmptyState
          title={
            reason === "unauthenticated"
              ? "Sign in required"
              : reason === "forbidden"
                ? "This account is not an administrator"
                : reason === "unconfigured"
                  ? "Authentication is not configured"
                  : "Administration is not available"
          }
          detail={message}
          href="/admin/login"
          linkLabel="Sign in with an administrator account"
        />
      </div>
      <Panel title="What this workspace controls" note="Only after the server-side role check passes." className="mt-5">
        <ul className="grid gap-2 text-[12.5px] leading-relaxed text-ink-soft sm:grid-cols-2">
          <li>· Provider health, licences and manual synchronisation</li>
          <li>· Synchronisation jobs, logs and failures</li>
          <li>· Dataset review, licence decisions and quality</li>
          <li>· Insight evidence and publication review</li>
          <li>· Forecast runs, verification and model registry</li>
          <li>· Alert review, approval and publication</li>
          <li>· Users, roles, suspension and access history</li>
          <li>· Live system health, audit and configuration</li>
        </ul>
        <SourceLine>
          No example users, fake integrations or invented approvals are rendered. Empty sections mean no stored
          record exists.
        </SourceLine>
      </Panel>
      <Link href="/" className="btn mt-6 inline-flex">
        Return to the public site
      </Link>
    </div>
  );
}
