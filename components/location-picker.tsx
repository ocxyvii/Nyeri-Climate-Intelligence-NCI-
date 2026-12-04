"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState, useTransition } from "react";

import type { PlaceOption } from "@/app/api/geo/places/route";
import { siteDisplayName } from "@/lib/format";

const STORAGE_KEY = "nci-default-location";
const LEVEL_LABEL: Record<PlaceOption["level"], string> = {
  county: "County",
  constituency: "Constituency",
  sub_county: "Administrative sub-county",
  ward: "Electoral ward",
};

/**
 * One location selector for every public workspace.
 *
 * Climate indicators exist for six constituency monitoring points. A ward or
 * sub-county can be selected, but the panel always states which parent series
 * is being shown; it never labels a grid-cell value as a ward measurement.
 */
export function LocationPicker({
  sites,
  value,
  compact = false,
}: {
  sites: string[];
  value: string;
  compact?: boolean;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [pending, startTransition] = useTransition();
  const [open, setOpen] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [options, setOptions] = useState<PlaceOption[]>(() =>
    sites.map((site) => ({
      id: `site:${site}`,
      level: "constituency",
      label: siteDisplayName(site),
      parent: null,
      site,
      geometryStatus: "published",
    })),
  );
  const panel = useRef<HTMLDivElement | null>(null);

  const place = searchParams.get("place");
  const selectedLabel =
    place ??
    options.find((option) => option.site === value && option.level === "constituency")?.label ??
    siteDisplayName(value);

  useEffect(() => {
    try {
      const stored = window.localStorage.getItem(STORAGE_KEY);
      if (!stored) return;
      const parsed = JSON.parse(stored) as { site?: string; place?: string };
      if (!searchParams.get("site") && parsed.site && sites.includes(parsed.site)) {
        const params = new URLSearchParams(searchParams.toString());
        params.set("site", parsed.site);
        if (parsed.place) params.set("place", parsed.place);
        router.replace(`${pathname}?${params.toString()}`);
      }
    } catch {
      // Storage is optional; the URL remains the source of truth.
    }
    // Apply the retained default once per mounted page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!open || loaded) return;
    const controller = new AbortController();
    void fetch("/api/geo/places", { signal: controller.signal, headers: { accept: "application/json" } })
      .then(async (response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return (await response.json()) as { options: PlaceOption[] };
      })
      .then((body) => {
        if (Array.isArray(body.options) && body.options.length > 0) setOptions(body.options);
        setLoaded(true);
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setLoadError(
          cause instanceof Error
            ? `The full place register could not be loaded (${cause.message}). Constituency options remain available.`
            : "The full place register could not be loaded. Constituency options remain available.",
        );
        setLoaded(true);
      });
    return () => controller.abort();
  }, [open, loaded]);

  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const grouped = useMemo(() => {
    const text = query.trim().toLowerCase();
    const matches = options.filter(
      (option) =>
        !text ||
        option.label.toLowerCase().includes(text) ||
        (option.parent ?? "").toLowerCase().includes(text),
    );
    return (Object.keys(LEVEL_LABEL) as PlaceOption["level"][]).map((level) => ({
      level,
      items: matches.filter((option) => option.level === level),
    }));
  }, [options, query]);

  function choose(option: PlaceOption) {
    const params = new URLSearchParams(searchParams.toString());
    params.set("site", option.site);
    if (option.level === "constituency") params.delete("place");
    else params.set("place", option.label);
    try {
      window.localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ site: option.site, place: option.level === "constituency" ? undefined : option.label }),
      );
    } catch {
      // Storage can be blocked; the URL still carries the selection.
    }
    setOpen(false);
    setQuery("");
    startTransition(() => router.push(`${pathname}?${params.toString()}`));
  }

  return (
    <div className={`relative ${compact ? "" : "min-w-[240px]"}`}>
      <button
        type="button"
        className="field flex w-full items-center justify-between gap-3 text-left"
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((current) => !current)}
      >
        <span className="min-w-0">
          <span className="block font-mono text-[9px] uppercase tracking-[0.12em] text-ink-faint">
            Location
          </span>
          <span className="mt-0.5 block truncate text-[12.5px] text-ink">{selectedLabel}</span>
        </span>
        <span aria-hidden className="font-mono text-[10px] text-ink-faint">
          {pending ? "…" : "▾"}
        </span>
      </button>

      {place ? (
        <p className="mt-1 text-[10.5px] leading-snug text-ink-faint">
          Climate values: {siteDisplayName(value)} constituency grid cell
        </p>
      ) : null}

      {open ? (
        <div
          ref={panel}
          className="absolute right-0 z-40 mt-1 w-[min(360px,calc(100vw-2rem))] border border-rule-strong bg-paper-raised p-3 shadow-xl"
        >
          <label className="block">
            <span className="data-label">Search the register</span>
            <input
              autoFocus
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Ward, sub-county, constituency…"
              className="field mt-1 w-full"
            />
          </label>

          <div className="mt-2 max-h-72 overflow-y-auto" role="listbox" aria-label="Locations">
            {grouped.map((group) =>
              group.items.length > 0 ? (
                <div key={group.level} className="mb-3 last:mb-0">
                  <p className="px-1 font-mono text-[9px] uppercase tracking-[0.14em] text-ink-faint">
                    {LEVEL_LABEL[group.level]}
                  </p>
                  <ul className="mt-1">
                    {group.items.map((option) => {
                      const active = option.level === "constituency" && option.site === value && !place;
                      return (
                        <li key={option.id}>
                          <button
                            type="button"
                            role="option"
                            aria-selected={active}
                            onClick={() => choose(option)}
                            className={`w-full px-2 py-1.5 text-left text-[12px] hover:bg-wash ${
                              active ? "bg-deep/8 text-brand" : "text-ink"
                            }`}
                          >
                            <span className="block">{option.label}</span>
                            <span className="block font-mono text-[9.5px] uppercase tracking-[0.06em] text-ink-faint">
                              {option.parent
                                ? `${option.parent} · values at ${siteDisplayName(option.site)}`
                                : option.level === "county"
                                  ? `All monitoring points · default ${siteDisplayName(option.site)}`
                                  : `Values at ${siteDisplayName(option.site)}`}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ) : null,
            )}
          </div>

          {loadError ? (
            <p className="mt-2 border-t border-rule pt-2 text-[11px] leading-relaxed text-warning">
              {loadError}
            </p>
          ) : null}
          <p className="mt-2 border-t border-rule pt-2 text-[10.5px] leading-relaxed text-ink-faint">
            Climate series are stored for six constituency monitoring points. Selecting a ward keeps its
            parent context and shows the parent constituency series; no ward-level climate value is implied.
          </p>
        </div>
      ) : null}
    </div>
  );
}
