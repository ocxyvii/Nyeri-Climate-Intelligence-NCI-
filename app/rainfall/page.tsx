import Link from "next/link";

import { BarChart, ChartTable, LineChart } from "@/components/charts/charts";
import { LocationPicker } from "@/components/location-picker";
import { InsightStrip } from "@/components/insight-feed";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { formatDate, formatDayName, formatNumber, percent, seasonSortValue, signed, unitLabel } from "@/lib/format";
import { locationSlug } from "@/lib/geo-server";
import { loadObservations } from "@/lib/live";
import {
  loadSeries,
  loadSites,
  loadSummaryByName,
  loadTrends,
} from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ site?: string; span?: string }>;

const SPANS = [
  { value: "24", label: "2 years" },
  { value: "60", label: "5 years" },
  { value: "120", label: "10 years" },
] as const;

function seasonLabel(label: string): string {
  const [year, season] = label.split("-");
  return season ? `${season} ${year}` : label;
}

export default async function RainfallPage({ searchParams }: { searchParams: Search }) {
  const { site: requested, span: requestedSpan } = await searchParams;
  const sites = await loadSites();
  const site = requested && sites.includes(requested) ? requested : (sites[0] ?? "Kieni");
  const span = SPANS.some((option) => option.value === requestedSpan) ? Number(requestedSpan) : 60;

  const [summary, monthly, annual, seasonal, anomalySeries, trends, recentDaily] = await Promise.all([
    loadSummaryByName(site),
    loadSeries("rainfall_monthly_total", site, span),
    loadSeries("rainfall_annual_total", site, 20),
    loadSeries("rainfall_seasonal_total", site, 200),
    loadSeries("rainfall_anomaly", site, 36),
    loadTrends(site),
    loadObservations("PRECTOTCORR", locationSlug(site), 14),
  ]);

  const rainfall = summary.get("rainfall_monthly_total");
  const anomaly = summary.get("rainfall_anomaly");
  const annualRow = summary.get("rainfall_annual_total");
  const wetDays = summary.get("rainfall_wet_days");
  const max1 = summary.get("rainfall_max_1day");
  const max5 = summary.get("rainfall_max_5day");
  const dry = summary.get("rainfall_consecutive_dry_days");
  const intensity = summary.get("rainfall_sdii");
  const anomalyDetail = (anomaly?.detail ?? {}) as {
    category?: string;
    percent_departure?: number;
    baseline_mean?: number;
    standardised_anomaly?: number;
  };
  const rainfallTrend = trends.find((row) => row.indicator_id === "rainfall_trend");
  const latestYear = monthly?.items[0]?.period_label.slice(0, 4) ?? null;
  const ytdRows = latestYear ? monthly?.items.filter((item) => item.period_label.startsWith(latestYear)) ?? [] : [];
  const ytdTotal = ytdRows.reduce((sum, item) => sum + (item.value ?? 0), 0);
  const recentRows = recentDaily?.items.slice(0, 14) ?? [];
  const lastSeven = recentRows.slice(0, 7);
  const sevenDayTotal = lastSeven.reduce((sum, item) => sum + item.value, 0);

  const allSummaries = await Promise.all(sites.map((name) => loadSummaryByName(name)));
  const comparison = sites.map((name, index) => {
    const map = allSummaries[index];
    if (!map) return { site: name, period: "—", rainfall: null, departure: null, category: "unavailable" };
    const month = map.get("rainfall_monthly_total");
    const anomalyRow = map.get("rainfall_anomaly");
    const detail = (anomalyRow?.detail ?? {}) as { percent_departure?: number; category?: string };
    return {
      site: name,
      period: month?.period_label ?? "—",
      rainfall: month?.value ?? null,
      departure: detail.percent_departure ?? null,
      category: detail.category ?? "unclassified",
    };
  });

  const monthlyPoints = monthly ? [...monthly.items].reverse().map((item) => ({ label: item.period_label, value: item.value })) : [];
  const annualPoints = annual ? [...annual.items].reverse().map((item) => ({ label: item.period_label, value: item.value })) : [];
  const seasonalPoints = seasonal
    ? [...seasonal.items]
        .sort((a, b) => seasonSortValue(a.period_label) - seasonSortValue(b.period_label))
        .slice(-12)
        .map((item) => ({ label: seasonLabel(item.period_label), value: item.value }))
    : [];
  const anomalyPoints = anomalySeries
    ? [...anomalySeries.items].reverse().map((item) => ({ label: item.period_label, value: item.value }))
    : [];

  return (
    <div className="mx-auto max-w-[1180px]">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          eyebrow="Rainfall intelligence"
          title="Rainfall across the stored record"
          intro="Monthly, seasonal and annual totals, anomalies and extreme-day statistics computed from validated daily rainfall. All values come from a NASA POWER point extraction of a MERRA-2 grid cell, not from a gauge in a ward."
          badges={<><Badge tone="info">Reanalysis</Badge><Badge tone="muted">Baseline 1991–2020</Badge></>}
        />
        <div className="no-print w-full sm:w-auto">
          <LocationPicker sites={sites} value={site} />
        </div>
      </div>

      <InsightStrip category="rainfall" site={site} />

      {!monthly ? (
        <div className="mt-8">
          <Unavailable
            title="No rainfall series returned"
            detail="The analytics service did not return a stored monthly rainfall series. No chart is drawn with substituted values."
          />
        </div>
      ) : (
        <>
          <section aria-label="Rainfall summary" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-5">
            <Stat label={`Latest month ${rainfall?.period_label ?? ""}`} value={formatNumber(rainfall?.value)} unit="mm" tone="water" />
            <Stat
              label="Departure from baseline"
              value={signed(anomalyDetail.percent_departure, 1, "%")}
              note={`${anomalyDetail.category ?? "unclassified"} · baseline ${formatNumber(anomalyDetail.baseline_mean)} mm`}
            />
            <Stat label={`Annual ${annualRow?.period_label ?? ""}`} value={formatNumber(annualRow?.value)} unit="mm" note={`${percent(annualRow?.completeness_pct)} complete`} tone="water" />
            <Stat
              label={`Year to date · ${latestYear ?? "no year"}`}
              value={ytdRows.length > 0 ? formatNumber(ytdTotal) : "—"}
              unit="mm"
              note={
                ytdRows.length === 12
                  ? "12 of 12 months stored; complete calendar year"
                  : ytdRows.length > 0
                    ? `${ytdRows.length} of 12 months stored; incomplete`
                    : "No monthly value stored for the latest year"
              }
              tone="water"
            />
            <Stat label="Wet days" value={formatNumber(wetDays?.value, 0)} unit="days" note="Daily total ≥ 1.0 mm" />
            <Stat label="Max consecutive dry days" value={formatNumber(dry?.value, 0)} unit="days" note={`${annualRow?.period_label ?? ""} · < 1.0 mm/day`} />
          </section>

          <section className="mt-5">
            <Panel
              title="Constituency comparison"
              note="The latest stored month and anomaly at each monitoring point. The six points resolve to two MERRA-2 grid cells, so neighbouring rows are not independent observations."
            >
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px] border-collapse text-left text-[12px]">
                  <thead>
                    <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.07em] text-ink-faint">
                      <th scope="col" className="px-2 py-2">Monitoring point</th>
                      <th scope="col" className="px-2 py-2">Latest month</th>
                      <th scope="col" className="px-2 py-2 text-right">Rainfall</th>
                      <th scope="col" className="px-2 py-2 text-right">Departure</th>
                      <th scope="col" className="px-2 py-2">Class</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparison.map((row) => (
                      <tr key={row.site} className="border-b border-rule/60 last:border-0">
                        <th scope="row" className="px-2 py-1.5 font-medium text-ink">{row.site}</th>
                        <td className="px-2 py-1.5 font-mono text-ink-soft">{row.period}</td>
                        <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(row.rainfall)} mm</td>
                        <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{signed(row.departure, 1, "%")}</td>
                        <td className="px-2 py-1.5 text-ink-soft">{row.category}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <SourceLine>A comparison of stored point values, not a spatial surface. No value is interpolated between monitoring points.</SourceLine>
            </Panel>
          </section>

          <section className="mt-8 grid gap-5 lg:grid-cols-2">
            <Panel title={`Monthly totals · last ${span} months`} note="Newest at the right. A missing month leaves a gap in the line.">
              <LineChart points={monthlyPoints} unit="mm" ariaLabel={`Monthly rainfall totals at ${site}`} />
              <ChartTable points={monthlyPoints} unit="mm" label="month" />
              <SourceLine>{monthly.indicator.limitations[0]}</SourceLine>
            </Panel>

            <Panel title="Rainfall anomaly" note="Departure from the 1991–2020 mean for the same calendar month. Positive is wetter than normal.">
              <LineChart
                points={anomalyPoints}
                unit="mm"
                zeroLine
                color="var(--water)"
                ariaLabel={`Monthly rainfall anomaly at ${site}`}
              />
              <ChartTable points={anomalyPoints} unit="mm" label="month" />
              <SourceLine>
                Baseline key {anomaly?.baseline_key ?? "wmo-1991-2020"}. An anomaly is a difference from a
                long-term average, not a drought or flood classification.
              </SourceLine>
            </Panel>
          </section>

          <section className="mt-5 grid gap-5 lg:grid-cols-2">
            <Panel title="Annual totals · last 20 years" note="Calendar-year totals from complete months. Incomplete years would be marked, not scaled silently.">
              <BarChart points={annualPoints} unit="mm" ariaLabel={`Annual rainfall totals at ${site}`} />
              <ChartTable points={annualPoints} unit="mm" label="year" />
            </Panel>

            <Panel title="Seasonal totals · last 12 seasons" note="MAM (March–May) and OND (October–December) calendar windows, not observed onset and cessation.">
              <BarChart points={seasonalPoints} unit="mm" ariaLabel={`Seasonal rainfall totals at ${site}`} color="var(--positive)" />
              <ChartTable points={seasonalPoints} unit="mm" label="season" />
            </Panel>
          </section>

          <section className="mt-5 grid gap-5 lg:grid-cols-[1fr_1.1fr]">
            <Panel title="Recent daily rainfall" note="The most recent stored NASA POWER daily totals, plus a seven-day sum. The provider publishes with latency, so the newest days may be absent rather than zero.">
              {recentRows.length > 0 ? (
                <>
                  <div className="mb-3 flex flex-wrap items-baseline gap-x-6 gap-y-1 border-b border-rule pb-2">
                    <p className="font-mono text-[20px] text-ink">{formatNumber(sevenDayTotal)} mm</p>
                    <p className="text-[11.5px] text-ink-soft">last {lastSeven.length} stored days · not a complete week if days are missing</p>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[320px] border-collapse text-left text-[12px]">
                      <thead>
                        <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.07em] text-ink-faint">
                          <th scope="col" className="px-2 py-1.5">Day</th>
                          <th scope="col" className="px-2 py-1.5 text-right">Rain</th>
                          <th scope="col" className="px-2 py-1.5">Kind</th>
                        </tr>
                      </thead>
                      <tbody>
                        {recentRows.map((row) => (
                          <tr key={row.observed_at} className="border-b border-rule/60 last:border-0">
                            <th scope="row" className="px-2 py-1.5 font-mono font-normal text-ink-soft">{formatDayName(row.observed_at)}</th>
                            <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(row.value)} {row.unit}</td>
                            <td className="px-2 py-1.5 font-mono text-[9.5px] uppercase text-ink-faint">{row.value_kind}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <SourceLine>Retrieved {formatDate(recentRows[0]?.retrieved_at)} · {recentDaily?.variable} at {site} · reanalysis, not a gauge.</SourceLine>
                </>
              ) : (
                <Unavailable title="No recent daily rainfall" detail="The live worker has not stored NASA POWER daily values for this monitoring point. No daily total is inferred from monthly data." />
              )}
            </Panel>

            <Panel title="Extreme and intensity statistics" note={`Latest annual values for ${annualRow?.period_label ?? "the latest year"}.`}>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[420px] border-collapse text-left text-[12.5px]">
                  <thead>
                    <tr className="border-b border-rule font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">
                      <th scope="col" className="px-2 py-2">Indicator</th>
                      <th scope="col" className="px-2 py-2 text-right">Value</th>
                      <th scope="col" className="px-2 py-2">Unit</th>
                      <th scope="col" className="px-2 py-2">Period</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[max1, max5, wetDays, dry, intensity].filter(Boolean).map((row) => (
                      <tr key={row!.indicator_id} className="border-b border-rule/70 last:border-0">
                        <th scope="row" className="px-2 py-2 font-medium text-ink">{row!.name}</th>
                        <td className="px-2 py-2 text-right font-mono text-ink">{formatNumber(row!.value, row!.unit === "days" ? 0 : 1)}</td>
                        <td className="px-2 py-2 text-ink-soft">{unitLabel(row!.unit)}</td>
                        <td className="px-2 py-2 font-mono text-ink-soft">{row!.period_label}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <SourceLine>Status: implemented with limitations. Thresholds and percentile definitions are documented in the indicator registry.</SourceLine>
            </Panel>

            <Panel title="Trend evidence" note="A slope alone is not a trend claim. The method agreement and significance are shown with it.">
              {rainfallTrend ? (
                <div className="space-y-3 text-[12.5px] leading-relaxed">
                  <p className="font-mono text-[22px] text-ink">
                    {signed(rainfallTrend.value, 2, "mm/yr")}
                  </p>
                  <p className="text-ink-soft">
                    {(rainfallTrend.detail?.conclusion as string | undefined) ?? "No conclusion stored."}
                  </p>
                  <dl className="grid grid-cols-2 gap-3 border-t border-rule pt-3 text-[12px]">
                    <div>
                      <dt className="data-label">Mann–Kendall p</dt>
                      <dd className="mt-0.5 font-mono text-ink">{formatNumber(rainfallTrend.detail?.mann_kendall_p as number | undefined, 3)}</dd>
                    </div>
                    <div>
                      <dt className="data-label">Years</dt>
                      <dd className="mt-0.5 font-mono text-ink">{formatNumber(rainfallTrend.detail?.n as number | undefined, 0)}</dd>
                    </div>
                  </dl>
                </div>
              ) : (
                <Unavailable title="No rainfall trend stored" detail="The record must meet the minimum length before a trend is computed." />
              )}
              <SourceLine>
                Trend methods: OLS, Mann–Kendall and Sen&apos;s slope. Significance is not practical importance and no trend is attributed to a cause.
              </SourceLine>
            </Panel>
          </section>

          <div className="no-print mt-6 flex flex-wrap items-center gap-3">
            <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">Window</span>
            {SPANS.map((option) => (
              <Link
                key={option.value}
                href={`/rainfall?site=${encodeURIComponent(site)}&span=${option.value}`}
                className={`border px-2.5 py-1 font-mono text-[10.5px] uppercase tracking-[0.08em] ${
                  span === Number(option.value) ? "border-brand bg-brand text-on-brand" : "border-rule-strong text-ink-soft hover:bg-wash"
                }`}
              >
                {option.label}
              </Link>
            ))}
            <Link href={`/reports/rainfall?site=${encodeURIComponent(site)}`} className="btn ml-auto">
              Rainfall report
            </Link>
          </div>
        </>
      )}
    </div>
  );
}
