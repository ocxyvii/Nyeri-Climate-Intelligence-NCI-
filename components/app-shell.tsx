"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { navigation, secondaryNavigation } from "@/lib/navigation";
import { NairobiClock } from "@/components/nairobi-clock";
import { ThemeToggle } from "@/components/theme-toggle";

function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function AppShell({
  children,
  dataThrough,
  release,
}: {
  children: React.ReactNode;
  dataThrough: string;
  release: string;
}) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    const desktop = window.matchMedia("(min-width: 1024px)");
    const closeOnDesktop = () => {
      if (desktop.matches) setOpen(false);
    };
    closeOnDesktop();
    desktop.addEventListener("change", closeOnDesktop);
    return () => desktop.removeEventListener("change", closeOnDesktop);
  }, []);

  useEffect(() => {
    if (!open) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const first = dialogRef.current?.querySelector<HTMLElement>("a, button");
    first?.focus();
    return () => {
      document.body.style.overflow = previousOverflow;
      menuButton.current?.focus();
    };
  }, [open]);

  const sidebar = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between gap-3 px-5 py-4">
        <Link href="/" className="flex items-baseline gap-2.5" aria-label="NCI home">
          <span className="font-mono text-[15px] font-medium tracking-[0.22em] text-on-brand">NCI</span>
          <span className="text-[11px] leading-tight text-on-brand/60">Nyeri Climate<br />Intelligence</span>
        </Link>
        <button
          type="button"
          className="text-on-brand/70 lg:hidden"
          aria-label="Close navigation"
          onClick={() => setOpen(false)}
        >
          ✕
        </button>
      </div>

      <nav aria-label="Primary" className="mt-2 flex-1 overflow-y-auto px-3 pb-4">
        {navigation.map((group) => (
          <div key={group.label} className="mb-5">
            <p className="px-2 font-mono text-[9.5px] uppercase tracking-[0.18em] text-on-brand/40">
              {group.label}
            </p>
            <ul className="mt-1.5 space-y-0.5">
              {group.items.map((item) => {
                const active = isActive(pathname, item.href);
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      className={`block border-l-2 px-2 py-1.5 text-[13px] transition-colors ${
                        active
                          ? "border-signal bg-on-brand/10 text-on-brand"
                          : "border-transparent text-on-brand/70 hover:bg-on-brand/[0.06] hover:text-on-brand"
                      }`}
                    >
                      {item.label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>

      <div className="border-t border-on-brand/15 px-5 py-3.5">
        <p className="font-mono text-[9.5px] uppercase tracking-[0.14em] text-on-brand/45">Observations through</p>
        <p className="mt-1 font-mono text-[12px] text-on-brand/85">{dataThrough}</p>
        <p className="mt-2 text-[10.5px] leading-relaxed text-on-brand/50">
          No live weather feed. Values are validated reanalysis, not station observations.
        </p>
        <p className="mt-2 font-mono text-[9.5px] uppercase tracking-[0.12em] text-on-brand/35">{release}</p>
      </div>
    </div>
  );

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[252px_1fr]">
      <aside className="no-print hidden h-dvh border-r border-on-brand/10 bg-deep lg:sticky lg:top-0 lg:block">
        {sidebar}
      </aside>

      {open ? (
        <div ref={dialogRef} id="mobile-navigation" className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <button
            type="button"
            aria-label="Close navigation overlay"
            className="absolute inset-0 bg-black/50"
            onClick={() => setOpen(false)}
          />
          <aside className="relative h-full w-[264px] bg-deep shadow-xl">{sidebar}</aside>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-col">
        <header className="no-print sticky top-0 z-30 flex items-center justify-between gap-4 border-b border-rule bg-paper/95 px-4 py-2.5 backdrop-blur-sm md:px-7">
          <div className="flex min-w-0 items-center gap-3">
            <button
              ref={menuButton}
              type="button"
              className="btn lg:hidden"
              aria-expanded={open}
              aria-controls="mobile-navigation"
              onClick={() => setOpen(true)}
            >
              <span aria-hidden>☰</span>
              <span className="sr-only">Open navigation</span>
            </button>
            <div className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-0.5">
              <p className="truncate font-mono text-[10px] uppercase tracking-[0.12em] text-ink-faint">
                Nyeri County · Kenya
              </p>
              <span aria-hidden className="hidden text-ink-faint sm:inline">·</span>
              <NairobiClock />
            </div>
          </div>
          <div className="flex items-center gap-2">
            <span className="hidden items-center gap-1.5 border border-rule px-2 py-1 font-mono text-[9.5px] uppercase tracking-[0.1em] text-ink-soft sm:inline-flex">
              <span aria-hidden className="size-1.5 rounded-full bg-signal" />
              Validated reanalysis · to {dataThrough}
            </span>
            <ThemeToggle />
          </div>
        </header>

        <main id="main" className="min-w-0 flex-1 px-4 py-6 md:px-7 md:py-8">
          {children}
        </main>

        <footer className="no-print border-t border-rule px-4 py-5 text-[11.5px] leading-relaxed text-ink-faint md:px-7">
          <nav aria-label="More workspaces" className="mb-3 flex flex-wrap gap-x-4 gap-y-1.5 border-b border-rule pb-3">
            {secondaryNavigation.map((item) => (
              <Link key={item.href} href={item.href} className="text-ink-soft underline-offset-2 hover:text-ink hover:underline">
                {item.label}
              </Link>
            ))}
            <Link href="/admin" className="text-ink-soft underline-offset-2 hover:text-ink hover:underline">
              Administration
            </Link>
          </nav>
          <p>
            NCI is developed by OmniTrust Africa. It is not an official Kenya Meteorological Department
            product and is not endorsed by the County Government of Nyeri. It does not issue official
            forecasts or warnings.
          </p>
          <p className="mt-1.5">
            Values shown are stored analytical results. Reanalysis describes a grid cell, not a ward,
            farm or resident.
          </p>
        </footer>
      </div>
    </div>
  );
}
