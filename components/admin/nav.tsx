"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const ITEMS = [
  { href: "/admin", label: "Overview", note: "Platform state" },
  { href: "/admin/providers", label: "Data providers", note: "Sources and licences" },
  { href: "/admin/synchronisation", label: "Synchronisation", note: "Jobs and logs" },
  { href: "/admin/datasets", label: "Datasets", note: "Catalogue and review" },
  { href: "/admin/insights", label: "Climate insights", note: "Evidence and approval" },
  { href: "/admin/forecasts", label: "Forecasts", note: "Runs and verification" },
  { href: "/admin/models", label: "Models", note: "Registry and promotion" },
  { href: "/admin/alerts", label: "Alerts", note: "Review and publication" },
  { href: "/admin/users", label: "Users and roles", note: "Access control" },
  { href: "/admin/verification", label: "Verification", note: "Quality and assurance" },
  { href: "/admin/health", label: "System health", note: "Live probes" },
  { href: "/admin/audit", label: "Audit logs", note: "Append-only history" },
  { href: "/admin/settings", label: "Settings", note: "Governed configuration" },
];

export function AdminNav() {
  const pathname = usePathname();

  return (
    <nav aria-label="Administration sections" className="lg:sticky lg:top-6 lg:self-start">
      <p className="data-label mb-2 hidden lg:block">Operations centre</p>
      <ul className="flex gap-1 overflow-x-auto pb-2 lg:block lg:space-y-0.5 lg:overflow-visible lg:pb-0">
        {ITEMS.map((item) => {
          const active =
            item.href === "/admin"
              ? pathname === "/admin"
              : pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <li key={item.href} className="shrink-0 lg:shrink">
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`block border px-3 py-2 transition-colors lg:border-0 lg:border-l ${
                  active
                    ? "border-brand bg-brand/5 text-ink lg:border-l-brand"
                    : "border-rule text-ink-soft hover:bg-wash hover:text-ink lg:border-l-rule"
                }`}
              >
                <span className="block whitespace-nowrap text-[12px] font-medium lg:whitespace-normal">
                  {item.label}
                </span>
                <span className="mt-0.5 hidden font-mono text-[9px] uppercase tracking-[0.06em] text-ink-faint lg:block">
                  {item.note}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
