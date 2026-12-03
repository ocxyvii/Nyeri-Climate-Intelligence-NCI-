import { ChartTable, LineChart } from "@/components/charts/charts";
import { SitePicker } from "@/components/site-picker";
import { InsightStrip } from "@/components/insight-feed";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { formatNumber, percent, signed } from "@/lib/format";
import { loadSeries, loadSites, loadSummaryByName, loadTrends } from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ site?: string }>;

export default async function TemperaturePage({ searchParams }: { searchParams: Search }) {
  const { site: requested } = await searchParams;
  const sites = await loadSites();
  const site = requested && sites.includes(requested) ? requested : (sites[0] ?? "Kieni");

  const [summary, mean, min, max, anomaly, trends] = await Promise.all([
    loadSummaryByName(site),
    loadSeries("temperature_mean_monthly", site, 60),
    loadSeries("temperature_min_monthly", site, 60),
    loadSeries("temperature_max_monthly", site, 60),
    loadSeries("temperature_anomaly", site, 36),
    loadTrends(site),
  ]);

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
        <div className="no-print">
          <SitePicker sites={sites} value={site} />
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

          <section className="mt-8 grid gap-5 lg:grid-cols-2">
            <Panel title="Monthly mean temperature" note="Five years of stored monthly means. Missing months break the line.">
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
                  No forecast. The GFS cycle held by NCI is a forecast-hour-zero analysis, not a temperature
                  outlook.
                </li>
              </ul>
            </Panel>
          </section>
        </>
      )}
    </div>
  );
}
