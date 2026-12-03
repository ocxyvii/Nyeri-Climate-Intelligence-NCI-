import Link from "next/link";
import { notFound } from "next/navigation";

import { BarChart, LineChart } from "@/components/charts/charts";
import { PrintButton } from "@/components/print-button";
import { formatDate, formatDateTime, formatNumber, signed, unitLabel } from "@/lib/format";
import { dataSources, release, statusLabel } from "@/lib/platform-status";
import type { DroughtRow } from "@/lib/risk";
import {
  loadCoverage,
  loadFreshness,
  loadRisk,
  loadSites,
  loadSummaryByName,
  loadSeries,
  loadTrends,
} from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

const CONFIG = {
  "climate-overview": {
    title: "County climate overview",
    purpose: "Latest stored rainfall, temperature, anomaly and drought indicators for one monitoring point.",
  },
  rainfall: {
    title: "Rainfall report",
    purpose: "Monthly, seasonal and annual rainfall with anomaly, extremes and trend evidence.",
  },
  drought: {
    title: "Drought monitoring report",
    purpose: "Experimental meteorological drought indicators and persistence, with what was not assessed.",
  },
  "data-quality": {
    title: "Data availability and quality report",
    purpose: "Dataset acquisition state, indicator coverage, freshness and failed analysis runs.",
  },
} as const;

type ReportSlug = keyof typeof CONFIG;
type Search = Promise<{ site?: string }>;
type Params = Promise<{ report: string }>;

function isReport(slug: string): slug is ReportSlug {
  return slug in CONFIG;
}

export default async function ReportPage({
  params,
  searchParams,
}: {
  params: Params;
  searchParams: Search;
}) {
  const { report } = await params;
  if (!isReport(report)) notFound();
  const { site: requested } = await searchParams;

  const sites = await loadSites();
  const site = requested && sites.includes(requested) ? requested : (sites[0] ?? "Kieni");
  const config = CONFIG[report];

  const [summary, coverage, freshness, drought, trends] = await Promise.all([
    loadSummaryByName(site),
    loadCoverage(),
    loadFreshness(),
    loadRisk<{ items: DroughtRow[] }>("/risk/drought", { site }),
    loadTrends(site),
  ]);

  const anomaly = summary.get("rainfall_anomaly");
  const annual = summary.get("rainfall_annual_total");
  const temperature = summary.get("temperature_mean_monthly");
  const spi = summary.get("spi_3");
  const droughtRow = drought?.items?.[0];
  const anomalyDetail = (anomaly?.detail ?? {}) as { category?: string; percent_departure?: number; baseline_mean?: number };
  const rainfallTrend = trends.find((row) => row.indicator_id === "rainfall_trend");
  const siteFreshness = freshness.find((row) => row.site === site);
  const generatedAt = new Date().toISOString();

  const [monthly, seasonal] = await Promise.all([
    report === "rainfall" || report === "climate-overview" ? loadSeries("rainfall_monthly_total", site, report === "rainfall" ? 60 : 24) : Promise.resolve(null),
    report === "rainfall" ? loadSeries("rainfall_seasonal_total", site, 12) : Promise.resolve(null),
  ]);
  const spiSeries = report === "drought" ? await loadSeries("spi_3", site, 48) : null;

  const monthlyPoints = monthly
    ? [...monthly.items].reverse().map((item) => ({ label: item.period_label, value: item.value }))
    : [];
  const seasonalPoints = seasonal
    ? [...seasonal.items].reverse().map((item) => {
        const [year, season] = item.period_label.split("-");
        return { label: `${season} ${year}`, value: item.value };
      })
    : [];
  const spiPoints = spiSeries
    ? [...spiSeries.items].reverse().map((item) => ({ label: item.period_label, value: item.value }))
    : [];

  const facts =
    report === "drought"
      ? [
          ["SPI-3", droughtRow ? formatNumber(droughtRow.spi_3, 2) : "—", "standard deviations"],
          ["SPI-6", droughtRow ? formatNumber(droughtRow.spi_6, 2) : "—", "standard deviations"],
          ["SPI-12", droughtRow ? formatNumber(droughtRow.spi_12, 2) : "—", "standard deviations"],
          ["Persistence", droughtRow ? String(droughtRow.persistence_months) : "—", "consecutive months ≤ −1.00"],
        ]
      : report === "data-quality"
        ? [
            ["Indicators with results", String(coverage.filter((row) => row.result_count > 0).length), `of ${coverage.length} registered`],
            ["Datasets acquired", String(dataSources.filter((source) => source.status === "acquired").length), `of ${dataSources.length} investigated`],
            ["Latest period end", siteFreshness?.latest_period_end ?? "—", "data recency"],
            ["Failed runs", String(siteFreshness?.failed_runs ?? 0), `${site} analytics`],
          ]
        : [
            ["Annual rainfall", formatNumber(annual?.value), "mm"],
            ["Latest monthly anomaly", anomaly ? signed(anomaly.value, 1, " mm") : "—", anomalyDetail.category ?? "no class"],
            ["Mean temperature", formatNumber(temperature?.value), "°C"],
            ["SPI-3 (experimental)", spi ? formatNumber(spi.value, 2) : "—", "standard deviations"],
          ];

  return (
    <article className="mx-auto max-w-[900px] bg-paper-raised p-5 md:p-8">
      <header className="border-b-2 border-ink pb-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-ink">NCI · OmniTrust Africa</p>
            <h1 className="mt-2 text-[26px] font-medium leading-tight tracking-[-0.02em] text-ink">{config.title}</h1>
            <p className="mt-1.5 max-w-2xl text-[12.5px] leading-relaxed text-ink-soft">{config.purpose}</p>
          </div>
          <div className="no-print flex flex-wrap gap-2">
            <PrintButton />
            <Link href="/reports" className="btn">All reports</Link>
          </div>
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2 text-[11.5px] sm:grid-cols-4">
          <div><dt className="data-label">Area</dt><dd className="mt-0.5 text-ink">Nyeri County · {site}</dd></div>
          <div><dt className="data-label">Period</dt><dd className="mt-0.5 text-ink">{annual?.period_label ?? siteFreshness?.latest_period_end?.slice(0, 10) ?? "—"}</dd></div>
          <div><dt className="data-label">Generated</dt><dd className="mt-0.5 text-ink">{formatDateTime(generatedAt)}</dd></div>
          <div><dt className="data-label">Status</dt><dd className="mt-0.5 text-ink">Analytical brief · not an official warning</dd></div>
        </dl>
      </header>

      <section aria-label="Key figures" className="mt-5 grid gap-4 border-b border-rule pb-5 sm:grid-cols-2 lg:grid-cols-4">
        {facts.map(([label, value, note]) => (
          <div key={label}>
            <p className="data-label">{label}</p>
            <p className="mt-1 font-mono text-[20px] text-ink">{value}</p>
            <p className="text-[10.5px] leading-snug text-ink-faint">{note}</p>
          </div>
        ))}
      </section>

      {report === "climate-overview" ? (
        <section className="mt-5">
          <h2 className="text-[16px] font-medium text-ink">Rainfall, last 24 stored months</h2>
          <div className="mt-2">
            <LineChart points={monthlyPoints} unit="mm" ariaLabel={`Monthly rainfall at ${site}`} />
          </div>
          <p className="mt-2 text-[11.5px] leading-relaxed text-ink-soft">
            {anomaly
              ? `${anomaly.period_label} rainfall was ${formatNumber(anomaly.value)} mm, ${signed(
                  anomalyDetail.percent_departure,
                  1,
                  "%",
                )} against the 1991–2020 mean of ${formatNumber(anomalyDetail.baseline_mean)} mm (${anomalyDetail.category}).`
              : "No latest-month anomaly is stored."}{" "}
            This describes one reanalysis grid cell, not a ward.
          </p>
        </section>
      ) : null}

      {report === "rainfall" ? (
        <section className="mt-5 grid gap-6 md:grid-cols-2">
          <div>
            <h2 className="text-[15px] font-medium text-ink">Monthly totals</h2>
            <div className="mt-2"><LineChart points={monthlyPoints} unit="mm" height={170} ariaLabel="Monthly rainfall" /></div>
          </div>
          <div>
            <h2 className="text-[15px] font-medium text-ink">Seasonal totals</h2>
            <div className="mt-2"><BarChart points={seasonalPoints} unit="mm" height={170} ariaLabel="Seasonal rainfall" color="var(--positive)" /></div>
          </div>
          <div className="md:col-span-2">
            <h2 className="text-[15px] font-medium text-ink">Extreme and intensity statistics</h2>
            <table className="mt-2 w-full border-collapse text-left text-[11.5px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                  <th scope="col" className="px-1.5 py-1.5">Indicator</th>
                  <th scope="col" className="px-1.5 py-1.5 text-right">Value</th>
                  <th scope="col" className="px-1.5 py-1.5">Unit</th>
                  <th scope="col" className="px-1.5 py-1.5">Period</th>
                </tr>
              </thead>
              <tbody>
                {["rainfall_max_1day", "rainfall_max_5day", "rainfall_wet_days", "rainfall_consecutive_dry_days", "rainfall_sdii"]
                  .map((id) => summary.get(id))
                  .filter((row): row is NonNullable<typeof row> => Boolean(row))
                  .map((row) => (
                    <tr key={row.indicator_id} className="border-b border-rule/60">
                      <th scope="row" className="px-1.5 py-1.5 font-medium text-ink">{row.name}</th>
                      <td className="px-1.5 py-1.5 text-right font-mono text-ink">{formatNumber(row.value)}</td>
                      <td className="px-1.5 py-1.5 text-ink-soft">{unitLabel(row.unit)}</td>
                      <td className="px-1.5 py-1.5 font-mono text-ink-soft">{row.period_label}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
            {rainfallTrend ? (
              <p className="mt-2 text-[11.5px] leading-relaxed text-ink-soft">
                Annual rainfall trend {signed(rainfallTrend.value, 2, " mm/yr")} over {String(rainfallTrend.detail?.n ?? "—")} years;{" "}
                {String(rainfallTrend.detail?.conclusion ?? "no conclusion stored")}.
              </p>
            ) : null}
          </div>
        </section>
      ) : null}

      {report === "drought" ? (
        <section className="mt-5">
          <h2 className="text-[16px] font-medium text-ink">SPI-3, last 48 months</h2>
          <div className="mt-2"><LineChart points={spiPoints} unit="SD" zeroLine ariaLabel="SPI-3 series" /></div>
          <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-2 text-[11.5px] sm:grid-cols-4">
            <div><dt className="data-label">Class</dt><dd className="mt-0.5 text-ink">{droughtRow?.drought_class ?? "—"}</dd></div>
            <div><dt className="data-label">Meteorological only</dt><dd className="mt-0.5 text-ink">{droughtRow?.meteorological_only ? "yes" : "—"}</dd></div>
            <div><dt className="data-label">Agricultural</dt><dd className="mt-0.5 text-ink">{droughtRow?.agricultural_status.replaceAll("_", " ") ?? "—"}</dd></div>
            <div><dt className="data-label">Hydrological</dt><dd className="mt-0.5 text-ink">{droughtRow?.hydrological_status.replaceAll("_", " ") ?? "—"}</dd></div>
          </dl>
          <p className="mt-2 text-[11.5px] leading-relaxed text-ink-soft">
            {droughtRow?.evidence.reasons?.join("; ") ?? "No rule fired for this period."} SPI is precipitation-only,
            experimental, and not validated against an operational product.
          </p>
        </section>
      ) : null}

      {report === "data-quality" ? (
        <section className="mt-5">
          <h2 className="text-[16px] font-medium text-ink">Dataset acquisition state</h2>
          <table className="mt-2 w-full border-collapse text-left text-[11.5px]">
            <thead>
              <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                <th scope="col" className="px-1.5 py-1.5">Dataset</th>
                <th scope="col" className="px-1.5 py-1.5">Provider</th>
                <th scope="col" className="px-1.5 py-1.5">State</th>
              </tr>
            </thead>
            <tbody>
              {dataSources.map((source) => (
                <tr key={source.name} className="border-b border-rule/60">
                  <th scope="row" className="px-1.5 py-1.5 font-medium text-ink">{source.name}</th>
                  <td className="px-1.5 py-1.5 text-ink-soft">{source.provider}</td>
                  <td className="px-1.5 py-1.5 text-ink-soft">{statusLabel[source.status]}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h2 className="mt-5 text-[16px] font-medium text-ink">Indicators with stored results</h2>
          <table className="mt-2 w-full border-collapse text-left text-[11.5px]">
            <thead>
              <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                <th scope="col" className="px-1.5 py-1.5">Indicator</th>
                <th scope="col" className="px-1.5 py-1.5">Status</th>
                <th scope="col" className="px-1.5 py-1.5 text-right">Rows</th>
                <th scope="col" className="px-1.5 py-1.5">Last computed</th>
              </tr>
            </thead>
            <tbody>
              {coverage.filter((row) => row.result_count > 0).map((row) => (
                <tr key={row.indicator_id} className="border-b border-rule/60">
                  <th scope="row" className="px-1.5 py-1.5 font-medium text-ink">{row.name}</th>
                  <td className="px-1.5 py-1.5 text-ink-soft">{row.status.replaceAll("_", " ")}</td>
                  <td className="px-1.5 py-1.5 text-right font-mono text-ink-soft">{row.result_count}</td>
                  <td className="px-1.5 py-1.5 font-mono text-[10px] text-ink-faint">{formatDate(row.last_computed_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}

      <section className="mt-5 border-t border-rule pt-4">
        <h2 className="text-[13px] font-medium uppercase tracking-[0.08em] text-ink">Method and provenance</h2>
        <ul className="mt-2 space-y-1.5 text-[11.5px] leading-relaxed text-ink-soft">
          <li>· Indicator engine v{release.version.replace(/^0\./, "0.")} · baseline wmo-1991-2020 · indicators computed on the command line, served read-only.</li>
          <li>· Source: NASA POWER daily point extraction of a MERRA-2 grid cell (~0.5° × 0.625°). Reanalysis, not a station observation.</li>
          <li>· Data through {formatDate(siteFreshness?.latest_period_end ?? "2025-12-31")}; analysis run {formatDateTime(siteFreshness?.last_successful_run)}.</li>
          <li>· Geographic area: Nyeri County monitoring point “{site}”. Wards in this county are not individually measured.</li>
          <li>· Indicator status: implemented with limitations; SPI experimental. No model output is included in this report.</li>
        </ul>
        <h2 className="mt-4 text-[13px] font-medium uppercase tracking-[0.08em] text-ink">Limitations</h2>
        <ul className="mt-2 space-y-1.5 text-[11.5px] leading-relaxed text-ink-soft">
          <li>· Six monitoring points resolve to two reanalysis grid cells, so cross-point differences are not independent observations.</li>
          <li>· No population, vulnerability, crop, flood, vegetation or soil-moisture dataset is available; no exposure, impact or crop statement is made.</li>
          <li>· No live weather, official forecast or official warning is integrated. The alert gate is closed when data are older than 35 days.</li>
          <li>· Monthly values with incomplete daily coverage are reported as partial and are not scaled.</li>
        </ul>
        <p className="mt-4 border-t border-rule pt-3 text-[10.5px] leading-relaxed text-ink-faint">
          Nyeri Climate Intelligence · developed by OmniTrust Africa. Not an official Kenya Meteorological
          Department product and not endorsed by the County Government of Nyeri. This report is an analytical
          brief, not a warning. For high-impact decisions, use it alongside authoritative institutional
          guidance.
        </p>
        <p className="mt-1 font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
          NCI-{report.toUpperCase()}-{site.replaceAll(" ", "").toUpperCase()}-{generatedAt.slice(0, 10)}
        </p>
      </section>

      <div className="no-print mt-5 flex flex-wrap gap-3">
        <Link href={`/reports/${report}?site=${encodeURIComponent(site)}`} className="btn">Reload</Link>
        <Link href="/reports" className="btn">All reports</Link>
        <Link href={`/data`} className="btn">Method library</Link>
      </div>
    </article>
  );
}
