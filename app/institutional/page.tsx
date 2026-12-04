import Link from "next/link";

import { BarChart, LineChart } from "@/components/charts/charts";
import { Badge, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { formatDate, formatDateTime, formatNumber, signed } from "@/lib/format";
import { freshnessTone, loadForecast, loadLocations, type FreshnessState } from "@/lib/live";
import type { Coverage } from "@/lib/risk";
import type { SummaryRow } from "@/lib/analytics";
import {
  loadCoverage,
  loadFreshness,
  loadRisk,
  loadSiteInfo,
  loadSites,
  loadSummary,
  loadTrends,
} from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type SiteComparison = {
  site: string;
  annual: SummaryRow | undefined;
  anomaly: SummaryRow | undefined;
  temperature: SummaryRow | undefined;
  spi: SummaryRow | undefined;
  trend: number | null;
  trendConclusion: string | null;
};

type ForecastRow = {
  site: string;
  rain24: number;
  rain72: number;
  rain7: number;
  peakHourly: number | null;
  state: FreshnessState;
  stateLabel: string;
  validTo: string | null;
};

export default async function InstitutionalPage() {
  const sites = await loadSites();
  const [infos, summaries, trendSets, coverage, freshness, riskCoverage, locations] = await Promise.all([
    loadSiteInfo(),
    Promise.all(sites.map((site) => loadSummary(site))),
    Promise.all(sites.map((site) => loadTrends(site))),
    loadCoverage(),
    loadFreshness(),
    loadRisk<Coverage>("/risk/coverage"),
    loadLocations(),
  ]);

  const siteForecasts = await Promise.all(
    sites.map(async (site) => {
      const location = locations.find(
        (entry) => entry.name.toLowerCase().replaceAll(/[^a-z]/g, "") === site.toLowerCase().replaceAll(/[^a-z]/g, ""),
      ) ?? locations.find((entry) => entry.level === "constituency");
      return location ? await loadForecast(location.slug) : null;
    }),
  );

  const comparisons: SiteComparison[] = sites.map((site, index) => {
    const rows = summaries[index] ?? [];
    const byId = new Map(rows.map((row) => [row.indicator_id, row]));
    const trend = trendSets[index]?.find((row) => row.indicator_id === "rainfall_trend");
    return {
      site,
      annual: byId.get("rainfall_annual_total"),
      anomaly: byId.get("rainfall_anomaly"),
      temperature: byId.get("temperature_mean_monthly"),
      spi: byId.get("spi_3"),
      trend: trend?.value ?? null,
      trendConclusion: (trend?.detail?.conclusion as string | undefined) ?? null,
    };
  });

  const annualPoints = comparisons
    .filter((row) => row.annual)
    .map((row) => ({ label: row.site, value: row.annual?.value ?? null }));
  const anomalyPoints = comparisons
    .filter((row) => row.anomaly)
    .map((row) => ({ label: row.site, value: row.anomaly?.value ?? null }));
  const gate = riskCoverage?.latest_run?.summary?.alert_gate?.[sites[0] ?? ""];
  const storedIndicators = coverage.filter((row) => row.result_count > 0).length;
  const withResults = coverage.filter((row) => row.result_count > 0);
  const distinctSites = new Set(infos.map((info) => info.latest_period_end)).size;
  const forecastRows: ForecastRow[] = siteForecasts.flatMap((forecast, index) => {
    if (!forecast) return [];
    const rain24 = (forecast.hourly.variables["precipitation"]?.values ?? [])
      .slice(0, 24)
      .reduce<number>((sum, value) => sum + (value ?? 0), 0);
    const hourly72 = (forecast.hourly.variables["precipitation"]?.values ?? []).slice(0, 72);
    const rain72 = hourly72.reduce<number>((sum, value) => sum + (value ?? 0), 0);
    const rain7 = forecast.daily.days.reduce<number>((sum, day) => sum + Number(day.precipitation_sum ?? 0), 0);
    return [{
      site: sites[index] ?? forecast.location.name,
      rain24,
      rain72,
      rain7,
      peakHourly: hourly72.length ? Math.max(...hourly72.map((value) => value ?? 0)) : null,
      state: forecast.freshness.state,
      stateLabel: forecast.freshness.label,
      validTo: forecast.run.valid_to,
    }];
  });
  const wetSites = [...comparisons]
    .filter((row) => row.anomaly?.value !== null && row.anomaly?.value !== undefined)
    .sort((a, b) => (b.anomaly?.value ?? 0) - (a.anomaly?.value ?? 0));
  const driest = wetSites.at(-1);
  const wettest = wetSites[0];
  const heaviestForecast = [...forecastRows].sort((a, b) => b.rain72 - a.rain72)[0];
  const forecastRun = siteForecasts.find(Boolean)?.run;
  const forecastCoverage = forecastRows.length;

  return (
    <div className="mx-auto max-w-[1180px]">
      <PageHeader
        eyebrow="County decision support · Nyeri"
        title="What a county briefing can and cannot conclude"
        intro="A professional workspace for agriculture, water, environment, disaster-risk and planning officers: the same stored indicators across all monitoring points, the current short-range rainfall signal, coverage and freshness. It is public-data-only because role-based access has not been implemented."
        badges={<><Badge tone="info">Decision support</Badge><Badge tone="warn">Access control pending</Badge><Badge tone="muted">Public data only</Badge></>}
      />

      <section aria-label="Workspace status" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-5">
        <Stat label="Monitoring points" value={String(sites.length)} note={`${riskCoverage?.latest_run?.summary?.distinct_series ?? 2} distinct daily series`} />
        <Stat label="Indicators with results" value={`${storedIndicators}`} note={`of ${coverage.length} registered`} />
        <Stat label="Latest period" value={infos[0]?.latest_period_end?.slice(0, 10) ?? "—"} note={`${distinctSites} distinct end date(s)`} />
        <Stat label="Alert gate" value={gate?.open ? "Open" : "Closed"} note={gate ? `${gate.data_age_days} days old · limit ${gate.stale_after_days}` : "Unavailable"} />
        <Stat label="Forecast coverage" value={`${forecastCoverage}/${sites.length}`} note={forecastRun ? `Run issued ${formatDateTime(forecastRun.generated_at)}` : "No forecast stored"} />
      </section>

      <section className="mt-8 grid gap-5 lg:grid-cols-3">
        <Panel title="Rainfall briefing" note="Latest stored monthly anomaly by monitoring point.">
          <p className="text-[12.5px] leading-relaxed text-ink-soft">
            {wettest ? `${wettest.site} has the largest positive monthly departure (${signed(wettest.anomaly?.value, 1, " mm")}).` : "No monthly anomaly is stored."}{" "}
            {driest ? `${driest.site} has the largest negative departure (${signed(driest.anomaly?.value, 1, " mm")}).` : ""}
          </p>
          <p className="mt-2 text-[11.5px] leading-relaxed text-ink-faint">
            An anomaly is not a drought class, a crop-loss estimate or a county-wide rainfall total.
          </p>
        </Panel>
        <Panel title="Short-range rainfall signal" note="Three-day accumulated forecast, highest point first.">
          <p className="text-[12.5px] leading-relaxed text-ink-soft">
            {heaviestForecast
              ? `${heaviestForecast.site}: ${formatNumber(heaviestForecast.rain72, 1)} mm in 72 hours, with a peak hourly value of ${heaviestForecast.peakHourly === null ? "—" : `${formatNumber(heaviestForecast.peakHourly, 1)} mm`}.`
              : "No forecast accumulation is stored for the monitoring points."}
          </p>
          <p className="mt-2 text-[11.5px] leading-relaxed text-ink-faint">
            This is rainfall monitoring only. It is not a flood forecast, a flood depth or an official warning.
          </p>
        </Panel>
        <Panel title="Coverage limits for a decision" note="The gaps that should stop a stronger conclusion.">
          <ul className="space-y-1.5 text-[12px] leading-relaxed text-ink-soft">
            <li>· Six points resolve to two reanalysis grid cells.</li>
            <li>· No crop area, population, exposure or vulnerability dataset.</li>
            <li>· No vegetation, soil-moisture observation or river-gauge series.</li>
            <li>· No flood model, official warning feed or seasonal forecast.</li>
          </ul>
        </Panel>
      </section>

      <section className="mt-5">
        <Panel title="Heavy-rain monitoring across points" note="The same forecast run for each verified constituency centroid. Values are model grid cells, not ward measurements, and no rainfall threshold is converted into a flood class.">
          {forecastRows.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] border-collapse text-left text-[12px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                    <th scope="col" className="px-2 py-2">Monitoring point</th>
                    <th scope="col" className="px-2 py-2 text-right">Rain 24 h</th>
                    <th scope="col" className="px-2 py-2 text-right">Rain 72 h</th>
                    <th scope="col" className="px-2 py-2 text-right">Rain 7 d</th>
                    <th scope="col" className="px-2 py-2 text-right">Peak hour</th>
                    <th scope="col" className="px-2 py-2">Forecast state</th>
                  </tr>
                </thead>
                <tbody>
                  {[...forecastRows].sort((a, b) => b.rain72 - a.rain72).map((row) => (
                    <tr key={row.site} className="border-b border-rule/60 last:border-0">
                      <th scope="row" className="px-2 py-1.5 font-medium text-ink">{row.site}</th>
                      <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(row.rain24, 1)} mm</td>
                      <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(row.rain72, 1)} mm</td>
                      <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(row.rain7, 1)} mm</td>
                      <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{row.peakHourly === null ? "—" : `${formatNumber(row.peakHourly, 1)} mm/h`}</td>
                      <td className="px-2 py-1.5"><Badge tone={freshnessTone(row.state)}>{row.stateLabel}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-[12.5px] leading-relaxed text-ink-soft">No forecast rows are stored. Historical indicators remain available below; no rainfall total is inferred.</p>
          )}
          <SourceLine>
            {forecastRun ? `Open-Meteo model run ${forecastRun.label}; valid to ${formatDateTime(forecastRun.valid_to)}.` : "No live forecast run."}{" "}
            Forecast coverage {forecastCoverage} of {sites.length} points. A 72-hour total is not a flood forecast.
          </SourceLine>
        </Panel>
      </section>

      <section className="mt-8 grid gap-5 lg:grid-cols-2">
        <Panel title="Annual rainfall, latest year" note="Each bar is a point extraction. Bars are not independent where points share a grid cell.">
          <BarChart points={annualPoints} unit="mm" ariaLabel="Annual rainfall by monitoring point" />
        </Panel>
        <Panel title="Latest monthly rainfall anomaly" note="Departure from each point's own 1991–2020 calendar-month mean.">
          <LineChart points={anomalyPoints} unit="mm" zeroLine ariaLabel="Rainfall anomaly by monitoring point" />
          <SourceLine>An anomaly is not a drought classification and no impact statement follows from it.</SourceLine>
        </Panel>
      </section>

      <section className="mt-5">
        <Panel title="Comparison table" note="Latest stored value per indicator. Empty cells mean no stored result, not zero.">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] border-collapse text-left text-[12.5px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">
                  <th scope="col" className="px-2 py-2">Point</th>
                  <th scope="col" className="px-2 py-2 text-right">Annual rainfall</th>
                  <th scope="col" className="px-2 py-2 text-right">Latest anomaly</th>
                  <th scope="col" className="px-2 py-2 text-right">Mean temp</th>
                  <th scope="col" className="px-2 py-2 text-right">SPI-3</th>
                  <th scope="col" className="px-2 py-2 text-right">Rain trend</th>
                  <th scope="col" className="px-2 py-2">Trend reading</th>
                </tr>
              </thead>
              <tbody>
                {comparisons.map((row) => (
                  <tr key={row.site} className="border-b border-rule/70 align-top last:border-0">
                    <th scope="row" className="px-2 py-2 font-medium text-ink">{row.site}</th>
                    <td className="px-2 py-2 text-right font-mono text-ink">{formatNumber(row.annual?.value)}</td>
                    <td className="px-2 py-2 text-right font-mono text-ink">{signed(row.anomaly?.value, 1, " mm")}</td>
                    <td className="px-2 py-2 text-right font-mono text-ink">{formatNumber(row.temperature?.value)}</td>
                    <td className="px-2 py-2 text-right font-mono text-ink">{formatNumber(row.spi?.value, 2)}</td>
                    <td className="px-2 py-2 text-right font-mono text-ink">{row.trend === null ? "—" : signed(row.trend, 2, " mm/yr")}</td>
                    <td className="px-2 py-2 text-[11px] text-ink-soft">{row.trendConclusion ?? "No trend stored"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <SourceLine>Units: mm, mm anomaly, °C, SPI standard deviations, mm/year. Trend method agreement is stored with each result.</SourceLine>
        </Panel>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-[1.2fr_1fr]">
        <Panel title="Indicator coverage" note="The institutional view is only as complete as this list.">
          <div className="max-h-80 overflow-auto">
            <table className="w-full border-collapse text-left text-[11.5px]">
              <thead className="sticky top-0 bg-paper-raised">
                <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                  <th scope="col" className="px-1.5 py-1.5">Indicator</th>
                  <th scope="col" className="px-1.5 py-1.5">Status</th>
                  <th scope="col" className="px-1.5 py-1.5 text-right">Rows</th>
                  <th scope="col" className="px-1.5 py-1.5">Last computed</th>
                </tr>
              </thead>
              <tbody>
                {withResults.map((row) => (
                  <tr key={row.indicator_id} className="border-b border-rule/60">
                    <td className="px-1.5 py-1.5 text-ink">{row.name}</td>
                    <td className="px-1.5 py-1.5 text-ink-soft">{row.status.replaceAll("_", " ")}</td>
                    <td className="px-1.5 py-1.5 text-right font-mono text-ink-soft">{row.result_count}</td>
                    <td className="px-1.5 py-1.5 font-mono text-[10px] text-ink-faint">{formatDate(row.last_computed_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>

        <div className="space-y-5">
          <Panel title="Access and permissions" note="The honest state of role enforcement.">
            <p className="text-[12px] leading-relaxed text-ink-soft">
              Authentication is not configured in this deployment: no Supabase session, sign-in screen or
              role claim exists. NCI therefore does not present this as a restricted workspace, and shows no
              data that would require one. All displayed values are the same public analytical results served
              elsewhere.
            </p>
            <p className="mt-2 text-[12px] leading-relaxed text-ink-soft">
              Alert review, model approval and dataset management remain operator-gated at the service level
              by credentials that the browser never holds. Role-based institutional access must be implemented
              before any restricted dataset is added.
            </p>
            <SourceLine>See <span className="font-mono text-[11px]">docs/NCI_NAVIGATION_AND_ROLES.md</span> for the proposed role map.</SourceLine>
          </Panel>

          <Panel title="Freshness" note="Calculation time and data recency are separate facts.">
            <ul className="divide-y divide-rule text-[11.5px]">
              {freshness.map((row) => (
                <li key={row.site} className="flex items-start justify-between gap-3 py-2 first:pt-0 last:pb-0">
                  <div>
                    <p className="text-ink">{row.site}</p>
                    <p className="font-mono text-[10px] text-ink-faint">{formatDateTime(row.last_successful_run)}</p>
                  </div>
                  <div className="text-right">
                    <p className="font-mono text-ink-soft">to {formatDate(row.latest_period_end)}</p>
                    <p className="font-mono text-[10px] text-ink-faint">{row.failed_runs} failed</p>
                  </div>
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </section>

      <section className="mt-5">
        <Panel title="County briefing inputs" note="What an officer can take into a meeting, and what must be added.">
          <div className="grid gap-4 text-[12px] leading-relaxed text-ink-soft md:grid-cols-3">
            <div>
              <p className="font-medium text-ink">Available now</p>
              <p className="mt-1">Annual and seasonal rainfall, anomalies, SPI, temperature summaries, trend tests and data coverage.</p>
            </div>
            <div>
              <p className="font-medium text-ink">Not available</p>
              <p className="mt-1">Population exposure, vulnerability, crop area, flood extent, live warnings, river levels, vegetation condition and seasonal projections.</p>
            </div>
            <div>
              <p className="font-medium text-ink">Use with</p>
              <p className="mt-1">KMD forecasts, county extension reports and disaster-management guidance. NCI is one input, not an authority.</p>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap gap-3">
            <Link href={`/reports/weekly-climate?site=${encodeURIComponent(sites[0] ?? "Kieni")}`} className="btn btn-primary">Weekly climate summary</Link>
            <Link href={`/reports/agricultural-bulletin?site=${encodeURIComponent(sites[0] ?? "Kieni")}`} className="btn">Agricultural bulletin</Link>
            <Link href={`/reports/heavy-rainfall?site=${encodeURIComponent(sites[0] ?? "Kieni")}`} className="btn">Heavy-rainfall report</Link>
            <Link href="/crops" className="btn">Crop evidence</Link>
            <Link href="/risk" className="btn">Risk evidence</Link>
            <Link href="/predictions" className="btn">Model status</Link>
          </div>
          <div className="mt-4 flex flex-wrap gap-4 border-t border-rule pt-3 text-[11.5px]">
            <a className="text-brand underline underline-offset-2" href={`/api/export/series?indicator=rainfall_monthly_total&site=${encodeURIComponent(sites[0] ?? "Kieni")}&limit=120`}>Monthly rainfall CSV</a>
            <a className="text-brand underline underline-offset-2" href={`/api/export/series?indicator=temperature_mean_monthly&site=${encodeURIComponent(sites[0] ?? "Kieni")}&limit=120`}>Monthly temperature CSV</a>
            <a className="text-brand underline underline-offset-2" href="/api/export/areas?level=ward">Ward boundaries GeoJSON</a>
          </div>
          <SourceLine>Exports describe the selected monitoring point, not every ward. The CSV header carries site, indicator, unit and completeness metadata.</SourceLine>
        </Panel>
      </section>
    </div>
  );
}
