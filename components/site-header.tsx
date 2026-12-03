import Link from "next/link";
import { release } from "@/lib/platform-status";

const navigation = [
  { href: "/search", label: "Find a place" },
  { href: "/analytics", label: "Analytics" },
  { href: "/risk", label: "Risk & warnings" },
  { href: "#capabilities", label: "Capabilities" },
  { href: "#geography", label: "Geography" },
  { href: "#integrity", label: "Data integrity" },
  { href: "#sources", label: "Sources" },
];

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-40 border-b border-rule bg-paper/95 supports-[backdrop-filter]:bg-paper/85 supports-[backdrop-filter]:backdrop-blur-sm">
      <div className="mx-auto flex max-w-[1180px] items-center justify-between gap-6 px-5 py-3.5 md:px-8">
        <Link href="/" className="flex items-baseline gap-3">
          <span className="font-mono text-[13px] font-medium tracking-[0.22em] text-deep">NCI</span>
          <span aria-hidden className="hidden h-4 w-px translate-y-0.5 bg-rule-strong sm:block" />
          <span className="hidden text-[13px] text-ink-soft sm:block">Nyeri Climate Intelligence</span>
        </Link>

        <nav aria-label="Primary" className="hidden items-center gap-7 text-[13px] text-ink-soft lg:flex">
          {navigation.map((item) =>
            item.href.startsWith("/") ? (
              <Link key={item.href} href={item.href} className="transition-colors hover:text-ink">
                {item.label}
              </Link>
            ) : (
              <a key={item.href} href={item.href} className="transition-colors hover:text-ink">
                {item.label}
              </a>
            ),
          )}
        </nav>

        <p className="flex items-center gap-2 rounded-full border border-rule px-2.5 py-1">
          <span aria-hidden className="size-1.5 rounded-full bg-signal" />
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-soft">
            {release.label} · v{release.version}
          </span>
        </p>
      </div>
    </header>
  );
}
