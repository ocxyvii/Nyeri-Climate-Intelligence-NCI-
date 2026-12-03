"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTransition } from "react";

import { siteDisplayName } from "@/lib/format";

export function SitePicker({ sites, value }: { sites: string[]; value: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [pending, startTransition] = useTransition();

  function change(next: string) {
    const params = new URLSearchParams(searchParams.toString());
    params.set("site", next);
    startTransition(() => {
      router.push(`${pathname}?${params.toString()}`);
    });
  }

  return (
    <label className="flex items-center gap-2 text-[11.5px] text-ink-soft">
      <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">Monitoring point</span>
      <select
        className="field"
        value={value}
        onChange={(event) => change(event.target.value)}
        disabled={sites.length === 0 || pending}
        aria-label="Select monitoring point"
      >
        {sites.map((site) => (
          <option key={site} value={site}>
            {siteDisplayName(site)} — constituency
          </option>
        ))}
      </select>
      {pending ? <span className="font-mono text-[9.5px] uppercase text-ink-faint">loading…</span> : null}
    </label>
  );
}
