import Link from "next/link";

import { BarChart, ChartTable } from "@/components/charts/charts";
import { SitePicker } from "@/components/site-picker";
import { InsightStrip } from "@/components/insight-feed";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { formatNumber, signed } from "@/lib/format";
import type { AgricultureRow, DroughtRow } from "@/lib/risk";
import { loadRisk, loadSeries, loadSites } from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ site?: string }>;

export default async function AgriculturePage({ searchParams }: { searchParams: Search }) {
  const { site: requested } = await searchParams;
  const sites = await loadSites();
  const site = requested && sites.includes(requested) ? requested : (sites[0] ?? "Kieni");

  const [agriculture, drought, seasonal] = await Promise.all([
    loadRisk<{ items: AgricultureRow[]; crop_specific: boolean; note: string }>("/risk/agriculture", { site }),
    loadRisk<{ items: DroughtRow[] }>("/risk/drought", { site }),
    loadSeries("rainfall_seasonal_total", site, 12),
  ]);

  const seasons = agriculture?.items ?? [];
  const droughtRow = drought?.items?.[0];
  const seasonalPoints = seasonal
    ? [...seasonal.items]
        .reverse()
        .map((item) => {
          const [year, season] = item.period_label.split("-");
          return { label: `${season} ${year}`, value: item.value };
        })
    : [];

  return (
    <div className="mx-auto max-w-[1180px]">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          eyebrow="Agricultural climate intelligence"
          title="Rainfall seasons, dry spells and what they do not prove"
          intro="Seasonal rainfall and dry-spell statistics for the monitoring points, in language intended for farmers and extension officers. NCI holds no crop calendar, crop distribution or soil-moisture series, so it issues no crop-specific or planting recommendation."
          badges={<><Badge tone="muted">No crop-specific assessment</Badge><Badge tone="warn">No planting advice</Badge></>}
        />
        <div className="no-print">
          <SitePicker sites={sites} value={site} />
        </div>
      </div>

      <InsightStrip category="agricultural" site={site} />

      {seasons.length === 0 ? (
        <div className="mt-8">
          <Unavailable
            title="No seasonal record stored"
            detail="Seasonal summaries are calculated by the risk engine from validated daily rainfall. No seasonal value is inferred."
          />
        </div>
      ) : (
        <>
          <section aria-label="Seasonal summary" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
            {seasons.slice(0, 2).map((season) => (
              <Stat
                key={`${season.season}-${season.year}`}
                label={`${season.season} ${season.year} rainfall`}
                value={formatNumber(season.total_mm)}
                unit="mm"
                note={`${signed(season.departure_pct, 1, "%")} vs baseline · ${season.comparison}`}
                tone="water"
              />
            ))}
            <Stat
              label="Longest dry spell"
              value={formatNumber(Math.max(...seasons.map((season) => season.longest_dry_spell_days)), 0)}
              unit="days"
              note="Inside the recorded seasons · < 1.0 mm/day"
            />
            <Stat
              label="Rainfall reliability"
              value={seasonal ? formatNumber(seasonal.items[0]?.value, 2) : "—"}
              note="Coefficient of variation of the baseline (latest season row)"
            />
          </section>

          <section className="mt-8 grid gap-5 lg:grid-cols-[1.4fr_1fr]">
            <Panel title="Seasonal totals · last 12 seasons" note="Calendar MAM and OND windows. Onset and cessation are not observed, so a season's length may differ from the actual growing window.">
              <BarChart points={seasonalPoints} unit="mm" ariaLabel={`Seasonal rainfall totals at ${site}`} color="var(--positive)" />
              <ChartTable points={seasonalPoints} unit="mm" label="season" />
              <SourceLine>{seasonal?.indicator.limitations[0]}</SourceLine>
            </Panel>

            <Panel title="Season detail" note="Departure and percentile rank come from the point's own 1991–2020 distribution.">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[420px] border-collapse text-left text-[12px]">
                  <thead>
                    <tr className="border-b border-rule font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">
                      <th scope="col" className="px-2 py-2">Season</th>
                      <th scope="col" className="px-2 py-2 text-right">Total</th>
                      <th scope="col" className="px-2 py-2 text-right">Dep.</th>
                      <th scope="col" className="px-2 py-2">Rank</th>
                      <th scope="col" className="px-2 py-2 text-right">Dry</th>
                    </tr>
                  </thead>
                  <tbody>
                    {seasons.map((season) => (
                      <tr key={`${season.season}-${season.year}`} className="border-b border-rule/70 last:border-0">
                        <th scope="row" className="px-2 py-2 font-medium text-ink">{season.season} {season.year}</th>
                        <td className="px-2 py-2 text-right font-mono text-ink">{formatNumber(season.total_mm)}</td>
                        <td className="px-2 py-2 text-right font-mono text-ink-soft">{signed(season.departure_pct, 1, "%")}</td>
                        <td className="px-2 py-2 text-ink-soft">{season.comparison}</td>
                        <td className="px-2 py-2 text-right font-mono text-ink-soft">{season.longest_dry_spell_days} d</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <SourceLine>Percentile rank in the point&apos;s own baseline. Values are not independent across sites that share a grid cell.</SourceLine>
            </Panel>
          </section>

          <section className="mt-5 grid gap-5 lg:grid-cols-[1fr_1fr]">
            <Panel title="What this means for a growing season" note="Plain-language conditions, with the limits attached.">
              <div className="space-y-3 text-[12.5px] leading-relaxed text-ink-soft">
                {seasons.slice(0, 2).map((season) => (
                  <p key={`${season.season}-${season.year}`} className="border-l-2 border-rule pl-3">
                    <span className="font-medium text-ink">{season.season} {season.year}:</span>{" "}
                    {formatNumber(season.total_mm)} mm, {signed(season.departure_pct, 1, "%")} against the
                    long-term mean ({season.comparison}); longest dry spell {season.longest_dry_spell_days} days.
                  </p>
                ))}
                {droughtRow ? (
                  <p className="border-l-2 border-rule pl-3">
                    <span className="font-medium text-ink">Soil and crop condition:</span> not assessed.
                    Soil moisture, vegetation condition and crop-specific water requirements are unavailable,
                    so the rainfall figures above cannot be translated into a yield or loss statement.
                  </p>
                ) : null}
              </div>
              <SourceLine>
                Seasonal totals describe one reanalysis grid cell. They do not describe every farm in a ward,
                and they are not a crop forecast, a food-security statement or an extension recommendation.
              </SourceLine>
            </Panel>

            <Panel title="Why no crop-specific advice" note="Every missing input that would be required before naming a crop.">
              <ul className="space-y-2 text-[12px] leading-relaxed text-ink-soft">
                <li>· No verified crop calendar (planting and harvest windows) from KALRO or the county.</li>
                <li>· No crop distribution or area, so no crop-specific exposure.</li>
                <li>· No crop water or temperature requirements at variety level.</li>
                <li>· No soil moisture or evapotranspiration series.</li>
                <li>· No vegetation-condition index or validated crop-stress threshold.</li>
              </ul>
              <p className="mt-3 text-[12px] leading-relaxed text-ink-soft">
                For planting decisions, consult a county agricultural extension officer and the Kenya
                Meteorological Department. NCI does not replace either.
              </p>
              <Link href="/data" className="mt-3 inline-block font-mono text-[10.5px] uppercase tracking-[0.08em] text-brand underline underline-offset-2">
                Data gaps and sources
              </Link>
            </Panel>
          </section>
        </>
      )}
    </div>
  );
}
