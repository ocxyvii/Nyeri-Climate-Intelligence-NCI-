import Link from "next/link";

import { ChartTable, LineChart } from "@/components/charts/charts";
import { LocationPicker } from "@/components/location-picker";
import { InsightStrip } from "@/components/insight-feed";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { formatDayName, formatNumber, percent, signed } from "@/lib/format";
import { locationSlug } from "@/lib/geo-server";
import { loadForecast, loadLocations, loadObservations } from "@/lib/live";
import { loadSeries, loadSites, loadSummaryByName, loadTrends } from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ site?: string; span?: string }>;

const SPANS = [
  { value: "60", label: "5 years" },
  { value: "120", label: "10 years" },
  { value: "240", label: "20 years" },
] as const;

export default async function TemperaturePage({ searchParams }: { searchParams: Search }) {
  const { site: requested, span: requestedSpan } = await searchParams;
  const sites = await loadSites();
  const site = requested && sites.includes(requested) ? requested : (sites[0] ?? "Kieni");
  const span = SPANS.some((option) => option.value === requestedSpan) ? Number(requestedSpan) : 60;

  const [summary, mean, min, max, anomaly, trends, locations] = await Promise.all([
    loadSummaryByName(site),
    loadSeries("temperature_mean_monthly", site, span),
    loadSeries("temperature_min_monthly", site, span),
    loadSeries("temperature_max_monthly", site, span),
    loadSeries("temperature_anomaly", site, 36),
    loadTrends(site),
    loadLocations(),
  ]);
  const liveLocation = locations.find((entry) => entry.name.toLowerCase() === site.toLowerCase()) ?? null;
  const [forecast, dailyMean, dailyMax, dailyMin] = liveLocation
    ? await Promise.all([
        loadForecast(locationSlug(liveLocation.name)),
        loadObservations("T2M", liveLocation.slug, 14),
        loadObservations("T2M_MAX", liveLocation.slug, 14),
        loadObservations("T2M_MIN", liveLocation.slug, 14),
      ])
    : [null, null, null, null];
  const outlook = forecast?.daily.days.slice(0, 7) ?? [];
  const recentDaily = (dailyMean?.items ?? []).map((row) => ({
    day: row.observed_at,
    mean: row.value,
    max: dailyMax?.items.find((item) => item.observed_at === row.observed_at)?.value ?? null,
    min: dailyMin?.items.find((item) => item.observed_at === row.observed_at)?.value ?? null,
    unit: row.unit,
  }));

  const meanRow = summary.get("temperature_mean_monthly");
  const minRow = summary.get("temperature_min_monthly");
  const maxRow = summary.get("temperature_max_monthly");
  const anomalyRow = summary.get("temperature_anomaly");
  const warmDays = summary.get("temperature_warm_days");
  const coldNights = summary.get("temperature_cold_nights");
  const heatEvents = summary.get("temperature_heat_events");
  const temperatureTrend = trends.find((row) => row.indicator_id === "temperature_trend");

  const toPoints = (series: typeof mean) =>
    series ? [...series.items].reverse().map((item) => ({ label: item.period_label, value: item.value })) : [];

  const meanPoints = toPoints(mean);
  const minPoints = toPoints(min);
  const maxPoints = toPoints(max);
  const anomalyPoints = toPoints(anomaly);

  return (
    <div className="mx-auto max-w-[1180px]">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          eyebrow="Temperature intelligence"
          title="Temperature and its extremes"
          intro="Monthly mean, minimum and maximum temperature from the validated daily product, with anomalies against the 1991–2020 baseline. Celsius values describe a reanalysis grid cell, not a station in a ward."
          badges={<><Badge tone="info">Reanalysis</Badge><Badge tone="warn">Heat events experimental</Badge></>}
        />
        <div className="no-print w-full sm:w-auto">
          <LocationPicker sites={sites} value={site} />
        </div>
      </div>

      <InsightStrip category="temperature" site={site} />

      {!mean ? (
        <div className="mt-8">
          <Unavailable title="No temperature series returned" detail="No stored monthly temperature series is available for this point." />
        </div>
      ) : (
        <>
          <section aria-label="Temperature summary" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-5">
            <Stat label={`Mean ${meanRow?.period_label ?? ""}`} value={formatNumber(meanRow?.value)} unit="°C" tone="heat" />
            <Stat label={`Maximum ${maxRow?.period_label ?? ""}`} value={formatNumber(maxRow?.value)} unit="°C" tone="heat" />
            <Stat label={`Minimum ${minRow?.period_label ?? ""}`} value={formatNumber(minRow?.value)} unit="°C" />
            <Stat
              label="Anomaly"
              value={signed(anomalyRow?.value, 2, "°C")}
              note={`vs 1991–2020 · ${percent(meanRow?.completeness_pct)} complete`}
            />
            <Stat label="Warm days" value={formatNumber(warmDays?.value, 0)} unit="days" note={`${warmDays?.period_label ?? ""} · above calendar P90`} />
          </section>

          <section className="mt-5">
            <Panel
              title={`Recent daily temperature · ${recentDaily.length} stored days`}
              note="NASA POWER daily mean, maximum and minimum for this monitoring point. These are reanalysis values with provider latency, not station observations."
            >
              {recentDaily.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[420px] border-collapse text-left text-[12px]">
                    <thead>
                      <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.07em] text-ink-faint">
                        <th scope="col" className="px-2 py-2">Day</th>
                        <th scope="col" className="px-2 py-2 text-right">Minimum</th>
                        <th scope="col" className="px-2 py-2 text-right">Mean</th>
                        <th scope="col" className="px-2 py-2 text-right">Maximum</th>
                      </tr>
                    </thead>
                    <tbody>
                      {recentDaily.map((row) => (
                        <tr key={row.day} className="border-b border-rule/60 last:border-0">
                          <th scope="row" className="px-2 py-1.5 font-mono font-normal text-ink-soft">{formatDayName(row.day)}</th>
                          <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(row.min)} {row.unit}</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(row.mean)} {row.unit}</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(row.max)} {row.unit}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <SourceLine>
                    NASA POWER MERRA-2 · {dailyMean?.count ?? 0} stored daily mean value(s) · provider publishes with several days of latency. Missing days are absent.
                  </SourceLine>
                </div>
              ) : (
                <Unavailable title="No recent daily temperature" detail="The live worker has not stored NASA POWER daily temperature for this point. Monthly indicators above remain available." />
              )}
            </Panel>
          </section>

          <section className="mt-8 grid gap-5 lg:grid-cols-2">
            <Panel title={`Monthly mean temperature · last ${span} months`} note="Stored monthly means. Missing months break the line.">
              <LineChart points={meanPoints} unit="°C" color="var(--heat)" ariaLabel={`Monthly mean temperature at ${site}`} />
              <ChartTable points={meanPoints} unit="°C" label="month" />
              <SourceLine>{mean.indicator.limitations[0]}</SourceLine>
            </Panel>

            <Panel title="Monthly range" note="Monthly minimum and maximum temperature on a shared scale.">
              <div className="space-y-5">
                <div>
                  <p className="data-label mb-1">Maximum</p>
                  <LineChart points={maxPoints} unit="°C" color="var(--heat)" ariaLabel={`Monthly maximum temperature at ${site}`} height={130} />
                </div>
                <div>
                  <p className="data-label mb-1">Minimum</p>
                  <LineChart points={minPoints} unit="°C" color="var(--water)" ariaLabel={`Monthly minimum temperature at ${site}`} height={130} />
                </div>
              </div>
              <SourceLine>Daily aggregation uses the validated daily T2M, T2M_MAX and T2M_MIN variables.</SourceLine>
            </Panel>
          </section>

          <section className="mt-5 grid gap-5 lg:grid-cols-[1.5fr_1fr]">
            <Panel title="Temperature anomaly" note="Departure from the same calendar month in 1991–2020. A positive value is warmer than normal.">
              <LineChart points={anomalyPoints} unit="°C" zeroLine color="var(--heat)" ariaLabel={`Monthly temperature anomaly at ${site}`} />
              <ChartTable points={anomalyPoints} unit="°C" label="month" />
            </Panel>

            <Panel title="Extremes and trend" note="Heat events are an experimental 3-day P90 definition, not a KMD heatwave warning.">
              <dl className="space-y-3 text-[12.5px]">
                <div className="flex items-baseline justify-between gap-3">
                  <dt className="text-ink-soft">Warm days (annual)</dt>
                  <dd className="font-mono text-ink">{formatNumber(warmDays?.value, 0)}</dd>
                </div>
                <div className="flex items-baseline justify-between gap-3">
                  <dt className="text-ink-soft">Cold nights (annual)</dt>
                  <dd className="font-mono text-ink">{formatNumber(coldNights?.value, 0)}</dd>
                </div>
                <div className="flex items-baseline justify-between gap-3">
                  <dt className="text-ink-soft">3-day heat events</dt>
                  <dd className="font-mono text-ink">{formatNumber(heatEvents?.value, 0)}</dd>
                </div>
                <div className="flex items-baseline justify-between gap-3 border-t border-rule pt-3">
                  <dt className="text-ink-soft">Trend</dt>
                  <dd className="font-mono text-ink">
                    {temperatureTrend ? signed(temperatureTrend.value, 3, "°C/yr") : "—"}
                  </dd>
                </div>
              </dl>
              <p className="mt-3 text-[11.5px] leading-relaxed text-ink-soft">
                {temperatureTrend
                  ? ((temperatureTrend.detail?.conclusion as string | undefined) ?? "No conclusion stored.")
                  : "No temperature trend is stored for this point."}
              </p>
              <SourceLine>Heat events are labelled experimental in the indicator registry. They are historical detections, never forecasts.</SourceLine>
            </Panel>
          </section>

          <div className="no-print mt-5 flex flex-wrap items-center gap-3">
            <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">Window</span>
            {SPANS.map((option) => (
              <Link
                key={option.value}
                href={`/temperature?site=${encodeURIComponent(site)}&span=${option.value}`}
                className={`border px-2.5 py-1 font-mono text-[10.5px] uppercase tracking-[0.08em] ${
                  span === Number(option.value) ? "border-brand bg-brand text-on-brand" : "border-rule-strong text-ink-soft hover:bg-wash"
                }`}
              >
                {option.label}
              </Link>
            ))}
          </div>

          <section className="mt-5">
            <Panel
              title="Short-range temperature outlook"
              note="Daily minimum and maximum from the live numerical forecast for the same constituency grid cell. This is a model forecast, not the historical record above and not a seasonal outlook."
            >
              {outlook.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[420px] border-collapse text-left text-[12px]">
                    <thead>
                      <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.07em] text-ink-faint">
                        <th scope="col" className="px-2 py-2">Day</th>
                        <th scope="col" className="px-2 py-2 text-right">Minimum</th>
                        <th scope="col" className="px-2 py-2 text-right">Maximum</th>
                      </tr>
                    </thead>
                    <tbody>
                      {outlook.map((day) => (
                        <tr key={String(day.date)} className="border-b border-rule/60 last:border-0">
                          <th scope="row" className="px-2 py-1.5 font-mono font-normal text-ink-soft">{formatDayName(String(day.date))}</th>
                          <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(day.temperature_2m_min as number)} °C</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(day.temperature_2m_max as number)} °C</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <SourceLine>
                    {forecast?.provider} · {forecast?.model} · issued {forecast?.run.generated_at ? new Date(forecast.run.generated_at).toLocaleString("en-GB", { timeZone: "Africa/Nairobi" }) : "—"}. Model output is not an official forecast.
                  </SourceLine>
                </div>
              ) : (
                <Unavailable title="No short-range outlook stored" detail="The live service returned no forecast for this constituency. The historical temperature record above is unaffected." />
              )}
            </Panel>
          </section>

          <section className="mt-5">
            <Panel title="What this cannot answer" note="Limits that matter before using a temperature value in a decision.">
              <ul className="grid gap-3 text-[12.5px] leading-relaxed text-ink-soft md:grid-cols-3">
                <li className="border-l-2 border-rule pl-3">
                  No station observation or urban heat variation. A single grid cell cannot represent Nyeri
                  Town&apos;s built-up heat or the Aberdare highlands at the same time.
                </li>
                <li className="border-l-2 border-rule pl-3">
                  No humidity, wind or radiant temperature, so no heat-stress index and no health warning is
                  derived.
                </li>
                <li className="border-l-2 border-rule pl-3">
                  No seasonal outlook or climate projection. The short-range model table above is not a
                  seasonal forecast, and the GFS cycle held by NCI is a forecast-hour-zero analysis.
                </li>
              </ul>
            </Panel>
          </section>
        </>
      )}
    </div>
  );
}
