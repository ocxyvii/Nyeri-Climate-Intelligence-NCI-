import Link from "next/link";

import { Badge, PageHeader, Panel, SourceLine } from "@/components/ui/kit";
import { formatNumber } from "@/lib/format";
import { LEVEL_LABEL, locationSlug, searchPlaces } from "@/lib/geo-server";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ q?: string }>;

function contextLine(item: Awaited<ReturnType<typeof searchPlaces>>["items"][number]): string {
  if (item.level === "ward") {
    const parts = [`Constituency: ${item.parent_display_name ?? "not recorded"}`];
    parts.push(`Sub-county: ${item.subcounty_name ?? "not recorded"}`);
    return parts.join(" · ");
  }
  if (item.level === "sub_county") {
    return item.constituency_names
      ? `Administrative sub-county within ${item.constituency_names} constituency`
      : "Administrative sub-county; constituency mapping not recorded";
  }
  if (item.level === "constituency") return "Electoral constituency";
  return LEVEL_LABEL[item.level];
}

function forecastTarget(item: Awaited<ReturnType<typeof searchPlaces>>["items"][number]): {
  name: string;
  label: string;
} | null {
  if (item.level === "constituency") {
    return { name: item.name, label: `Forecast at ${item.display_name} centroid` };
  }
  if (item.level === "ward" && item.parent_display_name) {
    return {
      name: item.parent_display_name === "Mukurwe-ini" ? "Mukurweni" : item.parent_display_name,
      label: `Forecast at ${item.parent_display_name} constituency centroid`,
    };
  }
  if (item.level === "sub_county" && item.constituency_names) {
    const first = item.constituency_names.split(",")[0]?.trim();
    if (first) {
      return {
        name: first === "Mukurwe-ini" ? "Mukurweni" : first,
        label: `Forecast at ${first} constituency centroid`,
      };
    }
  }
  return null;
}

export default async function SearchPage({ searchParams }: { searchParams: Search }) {
  const { q } = await searchParams;
  const query = (q ?? "").trim();
  const { items, total, error } = query ? await searchPlaces(query) : { items: [], total: 0, error: null };

  return (
    <div className="mx-auto max-w-[1100px]">
      <PageHeader
        eyebrow="Geographic reference · Nyeri County"
        title="Find a place, with its administrative level"
        intro="Search the verified register by official name or alias. Every result states whether it is a county, constituency, administrative sub-county or electoral ward, and which parent it belongs to. Kieni East and Kieni West are separate sub-counties; Iria-ini exists once in Mathira and once in Othaya."
        badges={<Badge tone="info">6 constituencies · 8 sub-counties · 30 wards</Badge>}
      />

      <form action="/search" method="get" className="mt-6 flex flex-wrap items-end gap-3 border border-rule bg-paper-raised p-4">
        <label htmlFor="place" className="min-w-[220px] flex-1">
          <span className="data-label block">Place name</span>
          <input
            id="place"
            name="q"
            type="search"
            defaultValue={query}
            placeholder="Kieni East, Gakawa, Karatina, Mukurweini…"
            className="field mt-1 w-full"
            autoComplete="off"
          />
        </label>
        <button type="submit" className="btn btn-primary">
          Search register
        </button>
      </form>

      {error ? (
        <div className="mt-6 border border-danger/40 bg-danger/5 px-4 py-3 text-[12.5px] leading-relaxed text-ink-soft">
          {error} No result list is shown, because an unavailable service is not the same as no match.
        </div>
      ) : null}

      {query && !error ? (
        <section aria-label="Search results" className="mt-6">
          <Panel
            title={`${total} result${total === 1 ? "" : "s"} for “${query}”`}
            note="Aliases resolve to the same record; they never create a second administrative unit."
          >
            {items.length === 0 ? (
              <div className="border border-rule bg-paper px-4 py-5">
                <p className="text-[13px] font-medium text-ink">No verified place matches that name.</p>
                <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">
                  Check the spelling, or try the official form used in the register (for example
                  “Mukurwe-ini”, “Naromoru/Kiamathaga” or “Ruring&apos;u”). A name that is not in the
                  register is not guessed.
                </p>
              </div>
            ) : (
              <ul className="divide-y divide-rule">
                {items.map((item) => {
                  const target = forecastTarget(item);
                  return (
                    <li key={item.id} className="py-4 first:pt-0 last:pb-0">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <p className="text-[15px] font-medium text-ink">{item.display_name}</p>
                          <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.08em] text-brand">
                            {LEVEL_LABEL[item.level]}
                          </p>
                          <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{contextLine(item)}</p>
                          {item.official_name && item.official_name !== item.display_name ? (
                            <p className="mt-1 text-[11px] text-ink-faint">Official name: {item.official_name}</p>
                          ) : null}
                        </div>
                        <div className="text-right">
                          {item.area_km2 !== null ? (
                            <p className="font-mono text-[12px] text-ink">{formatNumber(item.area_km2, 1)} km²</p>
                          ) : null}
                          <p className="mt-1 font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                            {item.geometry_status === "published" ? "boundary published" : "boundary not published"}
                          </p>
                        </div>
                      </div>
                      <div className="mt-2 flex flex-wrap items-center gap-3">
                        {target ? (
                          <Link
                            href={`/forecast?location=${encodeURIComponent(locationSlug(target.name))}`}
                            className="font-mono text-[10px] uppercase tracking-[0.08em] text-brand underline underline-offset-2"
                          >
                            {target.label}
                          </Link>
                        ) : null}
                        {item.level === "ward" ? (
                          <Link
                            href={`/map#ward-${item.id}`}
                            className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-soft underline underline-offset-2"
                          >
                            Boundary on the map
                          </Link>
                        ) : null}
                      </div>
                      {item.geometry_status !== "published" && item.geometry_note ? (
                        <p className="mt-2 border-l-2 border-warning/60 pl-3 text-[11px] leading-relaxed text-ink-soft">
                          {item.geometry_note}
                        </p>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            )}
            <SourceLine>
              Source: NCI geographic register built from geoBoundaries gbOpen 2026-11-02 ward polygons and the
              Nyeri administrative structure baseline 2026-12-03. Sub-county boundaries are withheld, not
              estimated.
            </SourceLine>
          </Panel>
        </section>
      ) : null}
    </div>
  );
}
