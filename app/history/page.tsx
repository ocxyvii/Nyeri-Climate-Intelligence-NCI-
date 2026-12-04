import Link from "next/link";

import { ChartTable, LineChart } from "@/components/charts/charts";
import { LocationPicker } from "@/components/location-picker";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { formatNumber, seasonSortValue, signed, unitLabel } from "@/lib/format";
import { loadSeries, loadSites, loadTrends } from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ site?: string }>;

function seasonLabel(label: string): string {
  const [year, season] = label.split("-");
  return season ? `${season} ${year}` : label;
}

export default async function ClimateHistoryPage({ searchParams }: { searchParams: Search }) {
  const { site: requested } = await searchParams;
  const sites = await loadSites();
  const site = requested && sites.includes(requested) ? requested : (sites[0] ?? "Kieni");

  const [rainfall, temperature, rainAnomaly, tempAnomaly, annual, seasonal, trends] = await Promise.all([
    loadSeries("rainfall_monthly_total", site, 240),
    loadSeries("temperature_mean_monthly", site, 240),
    loadSeries("rainfall_anomaly", site, 240),
    loadSeries("temperature_anomaly", site, 240),
    loadSeries("rainfall_annual_total", site, 35),
    loadSeries("rainfall_seasonal_total", site, 200),
    loadTrends(site),
  ]);

  const points = (series: typeof rainfall) =>
    series ? [...series.items].reverse().map((item) => ({ label: item.period_label, value: item.value })) : [];
  const seasonalRows = seasonal
    ? [...seasonal.items]
        .sort((a, b) => seasonSortValue(a.period_label) - seasonSortValue(b.period_label))
        .slice(-20)
    : [];
  const rainfallTrend = trends.find((row) => row.indicator_id === "rainfall_trend");
  const temperatureTrend = trends.find((row) => row.indicator_id === "temperature_trend");
  const latestRain = rainfall?.items[0];
  const latestTemp = temperature?.items[0];

  return (
    <div className="mx-auto max-w-[1180px]">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          eyebrow="Climate record · 1991 to present"
          title="Climate history, with the record type attached"
          intro="Long-term monthly rainfall and temperature for a Nyeri monitoring point, with anomalies against the 1991–2020 baseline. Every value in this workspace is modelled reanalysis or a derived indicator. NCI holds no station observation series, so no observation is implied."
          badges={
            <>
              <Badge tone="info">Reanalysis · not station observations</Badge>
              <Badge tone="muted">Baseline 1991–2020</Badge>
            </>
          }
        />
        <div className="no-print w-full sm:w-auto">
          <LocationPicker sites={sites} value={site} />
        </div>
      </div>

      <section aria-label="Record coverage" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Rainfall record" value={latestRain?.period_label ?? "—"} note={rainfall ? `${rainfall.items.length} stored months returned` : "No stored monthly series"} tone="water" />
        <Stat label="Temperature record" value={latestTemp?.period_label ?? "—"} note={temperature ? `${temperature.items.length} stored months returned` : "No stored monthly series"} tone="heat" />
        <Stat label="Rainfall trend" value={rainfallTrend ? signed(rainfallTrend.value, 2, "mm/yr") : "—"} note={rainfallTrend ? "OLS / Mann–Kendall / Sen's slope evidence" : "No trend stored"} />
        <Stat label="Temperature trend" value={temperatureTrend ? signed(temperatureTrend.value, 3, "°C/yr") : "—"} note={temperatureTrend ? "Statistical evidence, not attribution" : "No trend stored"} />
      </section>

      <section aria-label="Historical rainfall" className="mt-8 grid gap-5 lg:grid-cols-2">
        <Panel title="Monthly rainfall · up to 20 years" note="Stored monthly totals. The line breaks where a month is missing; missing months are never interpolated.">
          {rainfall ? (
            <>
              <LineChart points={points(rainfall)} unit="mm" height={230} ariaLabel={`Historical monthly rainfall at ${site}`} />
              <ChartTable points={points(rainfall)} unit="mm" label="month" />
              <SourceLine>
                {rainfall.indicator.name} · {unitLabel(rainfall.indicator.unit)} · {rainfall.indicator.spatial_resolution} ·{" "}
                {rainfall.indicator.reference ?? "Indicator registry reference not recorded"}.
              </SourceLine>
            </>
          ) : (
            <Unavailable title="No historical rainfall series" detail="The analytics service returned no stored monthly rainfall for this point. No value is reconstructed from another series." />
          )}
        </Panel>

        <Panel title="Monthly mean temperature · up to 20 years" note="Stored monthly means from the validated daily product. This is reanalysis, not a thermometer record.">
          {temperature ? (
            <>
              <LineChart points={points(temperature)} unit="°C" color="var(--heat)" height={230} ariaLabel={`Historical monthly temperature at ${site}`} />
              <ChartTable points={points(temperature)} unit="°C" label="month" />
              <SourceLine>{temperature.indicator.limitations[0]}</SourceLine>
            </>
          ) : (
            <Unavailable title="No historical temperature series" detail="No stored monthly temperature series is available for this point." />
          )}
        </Panel>
      </section>

      <section aria-label="Historical anomalies" className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel title="Rainfall anomaly history" note="Departure from the same calendar month in the 1991–2020 baseline. Positive is wetter than normal; it is not a drought or flood classification.">
          {rainAnomaly ? (
            <>
              <LineChart points={points(rainAnomaly)} unit="mm" zeroLine height={210} ariaLabel={`Historical rainfall anomaly at ${site}`} />
              <ChartTable points={points(rainAnomaly)} unit="mm" label="month" />
              <SourceLine>Baseline key {rainAnomaly.items[0]?.baseline_key ?? "wmo-1991-2020"}. A long record still describes one grid cell.</SourceLine>
            </>
          ) : (
            <Unavailable title="No rainfall anomaly series" detail="An anomaly requires a stored baseline comparison; none is available for this point." />
          )}
        </Panel>

        <Panel title="Temperature anomaly history" note="Departure from the same calendar month in 1991–2020. Positive is warmer than normal.">
          {tempAnomaly ? (
            <>
              <LineChart points={points(tempAnomaly)} unit="°C" zeroLine color="var(--heat)" height={210} ariaLabel={`Historical temperature anomaly at ${site}`} />
              <ChartTable points={points(tempAnomaly)} unit="°C" label="month" />
              <SourceLine>Temperature anomalies are computed from reanalysis. They are not urban heat measurements.</SourceLine>
            </>
          ) : (
            <Unavailable title="No temperature anomaly series" detail="No stored temperature anomaly is available for this point." />
          )}
        </Panel>
      </section>

      <section aria-label="Annual and seasonal history" className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel title="Annual rainfall" note="Calendar-year totals. An incomplete year is reported with its completeness, not scaled up silently.">
          {annual ? (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-[12px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.07em] text-ink-faint">
                    <th scope="col" className="px-2 py-2">Year</th>
                    <th scope="col" className="px-2 py-2 text-right">Rainfall</th>
                    <th scope="col" className="px-2 py-2 text-right">Completeness</th>
                  </tr>
                </thead>
                <tbody>
                  {[...annual.items].reverse().map((row) => (
                    <tr key={row.period_label} className="border-b border-rule/60 last:border-0">
                      <th scope="row" className="px-2 py-1.5 font-mono font-normal text-ink-soft">{row.period_label}</th>
                      <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(row.value)} mm</td>
                      <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                        {row.completeness_pct === null || row.completeness_pct === undefined
                          ? "not stored"
                          : `${formatNumber(row.completeness_pct, 0)}%`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <SourceLine>Annual totals can include incomplete years; the completeness column is the qualifier.</SourceLine>
            </div>
          ) : (
            <Unavailable title="No annual series" detail="No stored annual rainfall total is available." />
          )}
        </Panel>

        <Panel title="Seasonal history" note="Calendar MAM and OND windows. Onset and cessation are not observed, so these are fixed windows, not growing seasons.">
          {seasonal ? (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-[12px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.07em] text-ink-faint">
                    <th scope="col" className="px-2 py-2">Season</th>
                    <th scope="col" className="px-2 py-2 text-right">Total</th>
                    <th scope="col" className="px-2 py-2 text-right">Completeness</th>
                  </tr>
                </thead>
                <tbody>
                  {[...seasonalRows].reverse().map((row) => (
                    <tr key={row.period_label} className="border-b border-rule/60 last:border-0">
                      <th scope="row" className="px-2 py-1.5 font-mono font-normal text-ink-soft">{seasonLabel(row.period_label)}</th>
                      <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(row.value)} mm</td>
                      <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                        {row.completeness_pct === null || row.completeness_pct === undefined
                          ? "not stored"
                          : `${formatNumber(row.completeness_pct, 0)}%`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <SourceLine>Seasonal totals are fixed calendar windows and can include incomplete periods.</SourceLine>
            </div>
          ) : (
            <Unavailable title="No seasonal series" detail="No stored seasonal rainfall total is available." />
          )}
        </Panel>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-[1.2fr_1fr]">
        <Panel title="Trend evidence" note="A slope is not a trend claim on its own. The stored method results are shown together.">
          <div className="grid gap-4 sm:grid-cols-2">
            {[rainfallTrend, temperatureTrend].filter(Boolean).map((trend) => (
              <div key={trend!.indicator_id} className="border-t border-rule pt-3">
                <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">{trend!.indicator_id.replaceAll("_", " ")}</p>
                <p className="mt-1 font-mono text-[20px] text-ink">
                  {signed(trend!.value, trend!.indicator_id.includes("temperature") ? 3 : 2, trend!.unit)}
                </p>
                <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">
                  {(trend!.detail?.conclusion as string | undefined) ?? "No conclusion stored."}
                </p>
                <p className="mt-1 font-mono text-[10px] text-ink-faint">
                  n = {formatNumber(trend!.detail?.n as number | undefined, 0)} · p = {formatNumber(trend!.detail?.mann_kendall_p as number | undefined, 3)}
                </p>
              </div>
            ))}
            {!rainfallTrend && !temperatureTrend ? (
              <p className="text-[12px] text-ink-soft">No trend result is stored for this point.</p>
            ) : null}
          </div>
          <SourceLine>Methods: OLS, Mann–Kendall and Sen&apos;s slope. Statistical significance is not practical importance, and no trend is attributed to a cause.</SourceLine>
        </Panel>

        <Panel title="Record types and limits" note="What this history can and cannot represent.">
          <ul className="space-y-3 text-[12.5px] leading-relaxed text-ink-soft">
            <li><span className="font-medium text-ink">Reanalysis, not observation.</span> NASA POWER MERRA-2 values describe a grid cell. NCI holds no station series for Nyeri.</li>
            <li><span className="font-medium text-ink">Satellite and reanalysis are different.</span> Satellite products are inventoried but no satellite climate series is processed in this workspace.</li>
            <li><span className="font-medium text-ink">No projection.</span> The record is historical analysis. NCI holds no downscaled climate projection for a ward.</li>
            <li><span className="font-medium text-ink">Coverage is uneven.</span> The six monitoring points resolve to two distinct rainfall series, so cross-site differences are not independent observations.</li>
          </ul>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link href={`/rainfall?site=${encodeURIComponent(site)}`} className="btn">Rainfall workspace</Link>
            <Link href={`/temperature?site=${encodeURIComponent(site)}`} className="btn">Temperature workspace</Link>
            <Link href="/data" className="btn">Data register</Link>
          </div>
        </Panel>
      </section>
    </div>
  );
}
