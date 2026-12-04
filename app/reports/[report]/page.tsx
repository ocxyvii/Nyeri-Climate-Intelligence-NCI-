import Link from "next/link";
import { notFound } from "next/navigation";

import { BarChart, LineChart } from "@/components/charts/charts";
import { PrintButton } from "@/components/print-button";
import { buildFieldGuidance, guidanceStatusLabel } from "@/lib/agriculture-guidance";
import { formatDate, formatDateTime, formatNumber, seasonSortValue, signed, unitLabel } from "@/lib/format";
import { loadForecast, loadLocations } from "@/lib/live";
import { dataSources, release, statusLabel } from "@/lib/platform-status";
import type { AgricultureRow, DroughtRow } from "@/lib/risk";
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
    title: "Monthly rainfall report",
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
  "daily-weather": {
    title: "Daily county weather summary",
    purpose: "Today's short-range model conditions and next-24-hour rainfall for one monitoring point.",
  },
  "weekly-climate": {
    title: "Weekly climate summary",
    purpose: "Latest stored monthly context alongside the seven-day rainfall forecast, with the observation gap stated.",
  },
  "agricultural-bulletin": {
    title: "Agricultural climate bulletin",
    purpose: "Rainfall, dry-run and soil-moisture guidance for a monitoring point, without crop-specific advice.",
  },
  "heavy-rainfall": {
    title: "Heavy rainfall monitoring report",
    purpose: "Short-range rainfall accumulation and intensity, explicitly separated from flood forecasting.",
  },
  "seasonal-climate": {
    title: "Seasonal climate summary",
    purpose: "Stored MAM and OND totals and trend evidence, with the absence of a seasonal outlook stated.",
  },
  "environmental-monitoring": {
    title: "Environmental monitoring report",
    purpose: "Temperature anomaly, dataset state and the environmental indicators that are not available.",
  },
} as const;

type ReportSlug = keyof typeof CONFIG;
type Search = Promise<{ site?: string }>;
type Params = Promise<{ report: string }>;

function isReport(slug: string): slug is ReportSlug {
  return slug in CONFIG;
}

function ForecastDayTable({
  days,
  includeGust = false,
}: {
  days: Array<Record<string, number | string | null>>;
  includeGust?: boolean;
}) {
  return (
    <table className="mt-2 w-full border-collapse text-left text-[11.5px]">
      <thead>
        <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
          <th scope="col" className="px-1.5 py-1.5">Day</th>
          <th scope="col" className="px-1.5 py-1.5 text-right">Rain</th>
          <th scope="col" className="px-1.5 py-1.5 text-right">Chance</th>
          <th scope="col" className="px-1.5 py-1.5 text-right">Min</th>
          <th scope="col" className="px-1.5 py-1.5 text-right">Max</th>
          <th scope="col" className="px-1.5 py-1.5 text-right">ET₀</th>
          {includeGust ? <th scope="col" className="px-1.5 py-1.5 text-right">Gust</th> : null}
        </tr>
      </thead>
      <tbody>
        {days.map((day) => (
          <tr key={String(day.date)} className="border-b border-rule/60 last:border-0">
            <th scope="row" className="px-1.5 py-1.5 font-mono font-normal text-ink-soft">{formatDate(String(day.date))}</th>
            <td className="px-1.5 py-1.5 text-right font-mono text-ink">{formatNumber(day.precipitation_sum as number, 1)} mm</td>
            <td className="px-1.5 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.precipitation_probability_max as number, 0)}%</td>
            <td className="px-1.5 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.temperature_2m_min as number, 1)} °C</td>
            <td className="px-1.5 py-1.5 text-right font-mono text-ink">{formatNumber(day.temperature_2m_max as number, 1)} °C</td>
            <td className="px-1.5 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.et0_fao_evapotranspiration_sum as number, 1)} mm</td>
            {includeGust ? <td className="px-1.5 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.wind_gusts_10m_max as number, 1)} m/s</td> : null}
          </tr>
        ))}
      </tbody>
    </table>
  );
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

  const liveReports = new Set(["daily-weather", "weekly-climate", "agricultural-bulletin", "heavy-rainfall"]);
  const [summary, coverage, freshness, drought, trends, agriculture, locations] = await Promise.all([
    loadSummaryByName(site),
    loadCoverage(),
    loadFreshness(),
    loadRisk<{ items: DroughtRow[] }>("/risk/drought", { site }),
    loadTrends(site),
    loadRisk<{ items: AgricultureRow[] }>("/risk/agriculture", { site }),
    loadLocations(),
  ]);

  const liveLocation =
    locations.find((entry) => entry.name.toLowerCase().replaceAll(/[^a-z]/g, "") === site.toLowerCase().replaceAll(/[^a-z]/g, "")) ??
    locations.find((entry) => entry.level === "constituency") ??
    null;
  const liveForecast = liveReports.has(report) && liveLocation ? await loadForecast(liveLocation.slug) : null;

  const anomaly = summary.get("rainfall_anomaly");
  const annual = summary.get("rainfall_annual_total");
  const temperature = summary.get("temperature_mean_monthly");
  const spi = summary.get("spi_3");
  const droughtRow = drought?.items?.[0];
  const anomalyDetail = (anomaly?.detail ?? {}) as { category?: string; percent_departure?: number; baseline_mean?: number };
  const rainfallTrend = trends.find((row) => row.indicator_id === "rainfall_trend");
  const siteFreshness = freshness.find((row) => row.site === site);
  const generatedAt = new Date().toISOString();

  const wantsMonthly = ["rainfall", "climate-overview", "weekly-climate", "agricultural-bulletin", "seasonal-climate"].includes(report);
  const wantsSeasonal = ["rainfall", "agricultural-bulletin", "seasonal-climate"].includes(report);
  const [monthly, seasonal] = await Promise.all([
    wantsMonthly ? loadSeries("rainfall_monthly_total", site, report === "rainfall" ? 60 : 24) : Promise.resolve(null),
    wantsSeasonal ? loadSeries("rainfall_seasonal_total", site, 200) : Promise.resolve(null),
  ]);
  const spiSeries = report === "drought" ? await loadSeries("spi_3", site, 48) : null;

  const monthlyPoints = monthly
    ? [...monthly.items].reverse().map((item) => ({ label: item.period_label, value: item.value }))
    : [];
  const seasonalSorted = seasonal
    ? [...seasonal.items].sort((a, b) => seasonSortValue(a.period_label) - seasonSortValue(b.period_label))
    : [];
  const seasonalPoints = seasonalSorted.slice(-12).map((item) => {
    const [year, season] = item.period_label.split("-");
    return { label: `${season} ${year}`, value: item.value };
  });
  const spiPoints = spiSeries
    ? [...spiSeries.items].reverse().map((item) => ({ label: item.period_label, value: item.value }))
    : [];

  const daily = liveForecast?.daily.days ?? [];
  const hourlyRain = liveForecast?.hourly.variables["precipitation"]?.values ?? [];
  const rain24 = hourlyRain.slice(0, 24).reduce<number>((sum, value) => sum + (value ?? 0), 0);
  const rain72 = hourlyRain.slice(0, 72).reduce<number>((sum, value) => sum + (value ?? 0), 0);
  const rain7 = daily.reduce<number>((sum, day) => sum + Number(day.precipitation_sum ?? 0), 0);
  const wetDays7 = daily.filter((day) => Number(day.precipitation_sum ?? 0) >= 1).length;
  const peakHourly = hourlyRain.length ? Math.max(...hourlyRain.slice(0, 72).map((value) => value ?? 0)) : null;
  const today = daily[0] ?? null;
  const latestMonth = summary.get("rainfall_monthly_total");
  const latestAgriculture = agriculture?.items?.[0] ?? null;
  const latestSeasonItem = seasonalSorted.at(-1) ?? null;
  const latestSeason = latestAgriculture
    ? { season: latestAgriculture.season, year: latestAgriculture.year, total_mm: latestAgriculture.total_mm, departure_pct: latestAgriculture.departure_pct }
    : latestSeasonItem
      ? (() => {
          const [year, season] = latestSeasonItem.period_label.split("-");
          return { season: season ?? "Season", year: Number(year), total_mm: latestSeasonItem.value ?? 0, departure_pct: null };
        })()
      : null;
  const guidance = buildFieldGuidance({
    site,
    forecast: liveForecast,
    monthly: latestMonth ? { period_label: latestMonth.period_label, value: latestMonth.value } : null,
    anomaly: anomaly ? { value: anomaly.value, detail: anomaly.detail } : null,
    spi: spi ? { period_label: spi.period_label, value: spi.value } : null,
    latestSeason,
  });
  const seasonalMean = seasonalPoints.length
    ? seasonalPoints.reduce((sum, point) => sum + (point.value ?? 0), 0) / seasonalPoints.length
    : null;
  const reportPeriod = liveForecast
    ? `${formatDate(liveForecast.run.valid_from)} to ${formatDate(liveForecast.run.valid_to)}`
    : annual?.period_label ?? siteFreshness?.latest_period_end?.slice(0, 10) ?? "—";
  const completeness = liveForecast
    ? "Forecast horizon present; daily observations not stored"
    : annual?.completeness_pct !== undefined && annual?.completeness_pct !== null
      ? `${formatNumber(annual.completeness_pct, 0)}% of annual days`
      : "Not reported";
  const dataThrough = liveForecast
    ? formatDate(liveForecast.run.valid_to)
    : formatDate(siteFreshness?.latest_period_end);

  let facts: Array<[string, string, string]>;
  if (report === "drought") {
    facts = [
      ["SPI-3", droughtRow ? formatNumber(droughtRow.spi_3, 2) : "—", "standard deviations"],
      ["SPI-6", droughtRow ? formatNumber(droughtRow.spi_6, 2) : "—", "standard deviations"],
      ["SPI-12", droughtRow ? formatNumber(droughtRow.spi_12, 2) : "—", "standard deviations"],
      ["Persistence", droughtRow ? String(droughtRow.persistence_months) : "—", "consecutive months ≤ −1.00"],
    ];
  } else if (report === "data-quality") {
    facts = [
      ["Indicators with results", String(coverage.filter((row) => row.result_count > 0).length), `of ${coverage.length} registered`],
      ["Datasets acquired", String(dataSources.filter((source) => source.status === "acquired").length), `of ${dataSources.length} investigated`],
      ["Latest period end", siteFreshness?.latest_period_end ?? "—", "data recency"],
      ["Failed runs", String(siteFreshness?.failed_runs ?? 0), `${site} analytics`],
    ];
  } else if (report === "daily-weather") {
    facts = [
      ["Today's maximum", today ? `${formatNumber(today.temperature_2m_max as number, 1)} °C` : "—", "model forecast"],
      ["Today's minimum", today ? `${formatNumber(today.temperature_2m_min as number, 1)} °C` : "—", "model forecast"],
      ["Rain today", today ? `${formatNumber(today.precipitation_sum as number, 1)} mm` : "—", today ? `${formatNumber(today.precipitation_probability_max as number, 0)}% chance` : "no daily value"],
      ["Rain next 24 h", formatNumber(rain24, 1), "mm · hourly forecast sum"],
    ];
  } else if (report === "weekly-climate") {
    facts = [
      ["Rain next 7 days", formatNumber(rain7, 1), "mm · model forecast"],
      ["Wet days forecast", String(wetDays7), "days ≥ 1 mm"],
      ["Latest stored month", latestMonth ? `${formatNumber(latestMonth.value, 1)} mm` : "—", latestMonth?.period_label ?? "no stored month"],
      ["Monthly departure", anomaly ? signed(anomalyDetail.percent_departure, 1, "%") : "—", anomalyDetail.category ?? "no anomaly"],
    ];
  } else if (report === "agricultural-bulletin") {
    facts = [
      ["Latest season", latestSeason ? `${formatNumber(latestSeason.total_mm, 1)} mm` : "—", latestSeason ? `${latestSeason.season} ${latestSeason.year}` : "no season stored"],
      ["Season departure", latestSeason?.departure_pct !== null && latestSeason?.departure_pct !== undefined ? signed(latestSeason.departure_pct, 1, "%") : "—", "vs point baseline"],
      ["Rain next 7 days", formatNumber(rain7, 1), "mm · model forecast"],
      ["SPI-3 (experimental)", spi ? formatNumber(spi.value, 2) : "—", "precipitation only"],
    ];
  } else if (report === "heavy-rainfall") {
    facts = [
      ["Rain next 24 h", formatNumber(rain24, 1), "mm · hourly forecast sum"],
      ["Rain next 72 h", formatNumber(rain72, 1), "mm · hourly forecast sum"],
      ["Seven-day total", formatNumber(rain7, 1), "mm · daily forecast"],
      ["Peak hourly rain", peakHourly === null ? "—" : `${formatNumber(peakHourly, 1)} mm/h`, "maximum in 72 h"],
    ];
  } else if (report === "seasonal-climate") {
    facts = [
      ["Latest season", latestSeason ? `${formatNumber(latestSeason.total_mm, 1)} mm` : "—", latestSeason ? `${latestSeason.season} ${latestSeason.year}` : "no season stored"],
      ["12-season mean", formatNumber(seasonalMean, 1), "mm · stored seasons"],
      ["Rainfall trend", rainfallTrend ? signed(rainfallTrend.value, 2, " mm/yr") : "—", rainfallTrend ? String(rainfallTrend.detail?.conclusion ?? "no conclusion") : "no trend stored"],
      ["SPI-3 (experimental)", spi ? formatNumber(spi.value, 2) : "—", "precipitation only"],
    ];
  } else if (report === "environmental-monitoring") {
    facts = [
      ["Mean temperature", temperature ? `${formatNumber(temperature.value, 1)} °C` : "—", temperature?.period_label ?? "no stored month"],
      ["Temperature anomaly", summary.get("temperature_anomaly") ? signed(summary.get("temperature_anomaly")?.value, 2, "°C") : "—", "vs point baseline"],
      ["Datasets acquired", String(dataSources.filter((source) => source.status === "acquired").length), `of ${dataSources.length} investigated`],
      ["Vegetation index", "Unavailable", "no NDVI/EVI pixels processed"],
    ];
  } else {
    facts = [
      ["Annual rainfall", formatNumber(annual?.value), "mm"],
      ["Latest monthly anomaly", anomaly ? signed(anomaly.value, 1, " mm") : "—", anomalyDetail.category ?? "no class"],
      ["Mean temperature", formatNumber(temperature?.value), "°C"],
      ["SPI-3 (experimental)", spi ? formatNumber(spi.value, 2) : "—", "standard deviations"],
    ];
  }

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
        <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2 text-[11.5px] sm:grid-cols-3 lg:grid-cols-6">
          <div><dt className="data-label">Area</dt><dd className="mt-0.5 text-ink">Nyeri County · {site}</dd></div>
          <div><dt className="data-label">Reporting period</dt><dd className="mt-0.5 text-ink">{reportPeriod}</dd></div>
          <div><dt className="data-label">{liveForecast ? "Valid to" : "Data through"}</dt><dd className="mt-0.5 text-ink">{dataThrough}</dd></div>
          <div><dt className="data-label">Generated</dt><dd className="mt-0.5 text-ink">{formatDateTime(generatedAt)}</dd></div>
          <div><dt className="data-label">Completeness</dt><dd className="mt-0.5 text-ink">{completeness}</dd></div>
          <div><dt className="data-label">Authority</dt><dd className="mt-0.5 text-ink">Analytical brief · not an official warning</dd></div>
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

      {report === "daily-weather" ? (
        <section className="mt-5">
          <h2 className="text-[16px] font-medium text-ink">Today and tomorrow</h2>
          {liveForecast ? (
            <>
              <ForecastDayTable days={daily.slice(0, 2)} />
              <p className="mt-2 text-[11.5px] leading-relaxed text-ink-soft">
                Daily values from the {liveForecast.provider} {liveForecast.model} run issued{" "}
                {formatDateTime(liveForecast.run.generated_at)}. Model output, not a station observation.
              </p>
            </>
          ) : (
            <p className="mt-2 text-[11.5px] leading-relaxed text-ink-soft">No forecast run is stored for this point. No weather values are substituted.</p>
          )}
        </section>
      ) : null}

      {report === "weekly-climate" ? (
        <section className="mt-5 space-y-5">
          <div>
            <h2 className="text-[16px] font-medium text-ink">Seven-day rainfall forecast</h2>
            {liveForecast ? (
              <ForecastDayTable days={daily} />
            ) : (
              <p className="mt-2 text-[11.5px] leading-relaxed text-ink-soft">No forecast run is stored. The stored monthly context below remains a historical value.</p>
            )}
          </div>
          <div>
            <h2 className="text-[16px] font-medium text-ink">Latest stored monthly context</h2>
            {monthlyPoints.length > 0 ? <LineChart points={monthlyPoints} unit="mm" height={160} ariaLabel={`Monthly rainfall at ${site}`} /> : <p className="mt-2 text-[11.5px] text-ink-soft">No monthly series is stored.</p>}
            <p className="mt-2 text-[11.5px] leading-relaxed text-ink-soft">
              NCI has no stored daily observation series for this point, so this summary does not report “last week&apos;s observed rainfall”. It reports the latest complete month and the coming seven days separately.
            </p>
          </div>
        </section>
      ) : null}

      {report === "agricultural-bulletin" ? (
        <section className="mt-5 space-y-5">
          <div>
            <h2 className="text-[16px] font-medium text-ink">Field guidance for the forecast period</h2>
            <div className="mt-2 space-y-3">
              {guidance.map((item) => (
                <div key={item.id} className="border border-rule px-3 py-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <p className="text-[12.5px] font-medium text-ink">{item.question}</p>
                    <span className="font-mono text-[9px] uppercase tracking-[0.08em] text-ink-faint">{guidanceStatusLabel[item.status]}</span>
                  </div>
                  <p className="mt-1 text-[11.5px] leading-relaxed text-ink-soft">{item.answer}</p>
                  <p className="mt-1 text-[10.5px] leading-relaxed text-ink-faint">
                    Evidence: {item.evidence.join(" ")} Valid: {item.validity} Limits: {item.limitations.join(" ")}
                  </p>
                </div>
              ))}
            </div>
            <p className="mt-2 text-[11px] leading-relaxed text-ink-faint">
              No crop-specific instruction is made. NCI holds no verified ward crop stage, variety, crop area or local pest observation.
            </p>
          </div>
          <div>
            <h2 className="text-[16px] font-medium text-ink">Seasonal rainfall record</h2>
            {seasonalPoints.length > 0 ? <BarChart points={seasonalPoints} unit="mm" height={170} ariaLabel="Seasonal rainfall" color="var(--positive)" /> : <p className="mt-2 text-[11.5px] text-ink-soft">No seasonal series is stored.</p>}
          </div>
        </section>
      ) : null}

      {report === "heavy-rainfall" ? (
        <section className="mt-5">
          <h2 className="text-[16px] font-medium text-ink">Seven-day rainfall accumulation</h2>
          {liveForecast ? <ForecastDayTable days={daily} includeGust /> : <p className="mt-2 text-[11.5px] leading-relaxed text-ink-soft">No forecast run is stored. No rainfall total is inferred.</p>}
          <p className="mt-2 border-l-2 border-warning pl-3 text-[11.5px] leading-relaxed text-ink-soft">
            These are rainfall accumulations, not flood depths or inundation extents. NCI holds no river gauge, catchment runoff calibration or hydraulic model, so no flood forecast is produced.
          </p>
        </section>
      ) : null}

      {report === "seasonal-climate" ? (
        <section className="mt-5">
          <h2 className="text-[16px] font-medium text-ink">MAM and OND totals, last 12 seasons</h2>
          {seasonalPoints.length > 0 ? (
            <>
              <BarChart points={seasonalPoints} unit="mm" height={170} ariaLabel="Seasonal rainfall" color="var(--positive)" />
              <table className="mt-2 w-full border-collapse text-left text-[11.5px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                    <th scope="col" className="px-1.5 py-1.5">Season</th>
                    <th scope="col" className="px-1.5 py-1.5 text-right">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {seasonalPoints.map((point) => (
                    <tr key={point.label} className="border-b border-rule/60 last:border-0">
                      <th scope="row" className="px-1.5 py-1.5 font-medium text-ink">{point.label}</th>
                      <td className="px-1.5 py-1.5 text-right font-mono text-ink">{formatNumber(point.value, 1)} mm</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : (
            <p className="mt-2 text-[11.5px] text-ink-soft">No seasonal series is stored.</p>
          )}
          <p className="mt-2 text-[11.5px] leading-relaxed text-ink-soft">
            This is a historical seasonal record, not a seasonal outlook. NCI holds no official or experimental seasonal forecast.
          </p>
        </section>
      ) : null}

      {report === "environmental-monitoring" ? (
        <section className="mt-5">
          <h2 className="text-[16px] font-medium text-ink">Environmental evidence state</h2>
          <table className="mt-2 w-full border-collapse text-left text-[11.5px]">
            <thead>
              <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                <th scope="col" className="px-1.5 py-1.5">Dataset</th>
                <th scope="col" className="px-1.5 py-1.5">State</th>
              </tr>
            </thead>
            <tbody>
              {dataSources.filter((source) => ["Sentinel-2 L2A", "Sentinel-1 GRD", "SoilGrids 2.0", "Copernicus DEM GLO-30", "MODIS MOD13Q1", "ERA5-Land"].includes(source.name)).map((source) => (
                <tr key={source.name} className="border-b border-rule/60 last:border-0">
                  <th scope="row" className="px-1.5 py-1.5 font-medium text-ink">{source.name}</th>
                  <td className="px-1.5 py-1.5 text-ink-soft">{statusLabel[source.status]}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-[11.5px] leading-relaxed text-ink-soft">
            Vegetation indices and current soil moisture are not computed. Scene inventories, a DEM and soil properties do not constitute a vegetation-condition or soil-water product.
          </p>
        </section>
      ) : null}

      <section className="mt-5 border-t border-rule pt-4">
        <h2 className="text-[13px] font-medium uppercase tracking-[0.08em] text-ink">Method and provenance</h2>
        <ul className="mt-2 space-y-1.5 text-[11.5px] leading-relaxed text-ink-soft">
          <li>· Indicator engine v{release.version.replace(/^0\./, "0.")} · baseline wmo-1991-2020 · indicators computed on the command line, served read-only.</li>
          <li>· Source: NASA POWER daily point extraction of a MERRA-2 grid cell (~0.5° × 0.625°). Reanalysis, not a station observation.</li>
          {liveForecast ? (
            <li>· Forecast source: {liveForecast.provider} · {liveForecast.model} · run issued {formatDateTime(liveForecast.run.generated_at)} · spatial resolution {liveForecast.spatial_resolution}. Model output, not a station observation.</li>
          ) : null}
          <li>· Data through {formatDate(siteFreshness?.latest_period_end ?? "2025-12-31")}; analysis run {formatDateTime(siteFreshness?.last_successful_run)}.</li>
          <li>· Geographic area: Nyeri County monitoring point “{site}”. Wards in this county are not individually measured.</li>
          <li>· Indicator status: implemented with limitations; SPI experimental. {liveForecast ? "The forecast is included as a separately labelled model product." : "No forecast output is included in this report."}</li>
        </ul>
        <h2 className="mt-4 text-[13px] font-medium uppercase tracking-[0.08em] text-ink">Limitations</h2>
        <ul className="mt-2 space-y-1.5 text-[11.5px] leading-relaxed text-ink-soft">
          <li>· Six monitoring points resolve to two reanalysis grid cells, so cross-point differences are not independent observations.</li>
          <li>· No population, vulnerability or exposure dataset is available; no impact statement is made.</li>
          {liveForecast ? (
            <li>· The forecast is grid-cell output and may be stale. It is not an official KMD product and is not a warning.</li>
          ) : null}
          {report === "agricultural-bulletin" ? (
            <li>· No crop stage, variety, ward crop area, soil test or local pest observation is held; no crop-specific or planting advice is made.</li>
          ) : null}
          {report === "heavy-rainfall" || report === "weekly-climate" || report === "daily-weather" ? (
            <li>· Rainfall accumulation is not a flood forecast. No river gauge, catchment model or flood depth is held.</li>
          ) : null}
          {report === "environmental-monitoring" ? (
            <li>· NDVI/EVI and current soil moisture are not computed. No vegetation or soil-water condition is stated.</li>
          ) : null}
          <li>· No official warning feed is integrated. The alert gate is closed when data are older than 35 days.</li>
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
