import Link from "next/link";

import { LineChart } from "@/components/charts/charts";
import { LocationPicker } from "@/components/location-picker";
import { NyeriMap } from "@/components/nyeri-map";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import {
  formatDate,
  formatDateTime,
  formatDayName,
  formatNumber,
  formatTime,
  signed,
  siteDisplayName,
  unitLabel,
} from "@/lib/format";
import { loadInsights, loadInsightSummary, severityTone } from "@/lib/insights";
import {
  freshnessTone,
  loadForecast,
  loadLocations,
  loadObservations,
  loadProviders,
  weatherCodeLabel,
} from "@/lib/live";
import type { AlertRow, Coverage, DroughtRow } from "@/lib/risk";
import {
  loadCoverage,
  loadFreshness,
  loadRisk,
  loadSeries,
  loadSites,
  loadSummaryByName,
} from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ site?: string }>;

export default async function OverviewPage({ searchParams }: { searchParams: Search }) {
  const { site: requested } = await searchParams;
  const sites = await loadSites();
  const site = requested && sites.includes(requested) ? requested : (sites[0] ?? "Kieni");

  const liveLocations = await loadLocations();
  const liveSlug =
    liveLocations.find((entry) => entry.name.toLowerCase() === site.toLowerCase())?.slug ??
    liveLocations[0]?.slug ??
    "nyeri-town";

  const [summary, monthly, coverage, freshness, riskCoverage, drought, models, liveProviders, liveForecast, activeInsights, insightSummary, alertFeed, recentRain] =
    await Promise.all([
      loadSummaryByName(site),
      loadSeries("rainfall_monthly_total", site, 36),
      loadCoverage(),
      loadFreshness(),
      loadRisk<Coverage>("/risk/coverage"),
      loadRisk<{ items: DroughtRow[]; note: string }>("/risk/drought", { site }),
      loadRisk<{ items: Array<{ model_key: string; status: string }> }>("/risk/models"),
      loadProviders(),
      loadForecast(liveSlug),
      loadInsights({ limit: 4 }),
      loadInsightSummary(),
      loadRisk<{ items: AlertRow[]; total: number }>("/risk/alerts"),
      loadObservations("PRECTOTCORR", liveSlug, 7),
    ]);

  const activeAlerts = (alertFeed?.items ?? []).filter((alert) => {
    if (alert.status !== "published" && alert.status !== "approved") return false;
    const until = new Date(alert.valid_to).getTime();
    return Number.isFinite(until) && until > Date.now();
  });

  const rainfall = summary.get("rainfall_monthly_total");
  const anomaly = summary.get("rainfall_anomaly");
  const annual = summary.get("rainfall_annual_total");
  const temperature = summary.get("temperature_mean_monthly");
  const tempAnomaly = summary.get("temperature_anomaly");
  const spi = summary.get("spi_3");
  const dryDays = summary.get("rainfall_consecutive_dry_days");
  const droughtRow = drought?.items?.[0];
  const gate = riskCoverage?.latest_run?.summary?.alert_gate?.[site];
  const indicatorCount = coverage.length;
  const availableIndicators = coverage.filter((row) => row.result_count > 0).length;
  const modelsEvaluated = models?.items?.length ?? 0;

  const anomalyDetail = (anomaly?.detail ?? {}) as {
    category?: string;
    percent_departure?: number;
    baseline_mean?: number;
  };

  const insights: string[] = [];
  if (anomaly) {
    insights.push(
      `${anomaly.period_label} rainfall was ${formatNumber(rainfall?.value)} mm, ${signed(
        anomalyDetail.percent_departure,
        1,
        "%",
      )} against the 1991–2020 mean of ${formatNumber(anomalyDetail.baseline_mean)} mm — classified “${
        anomalyDetail.category ?? "not classified"
      }”.`,
    );
  }
  if (spi) {
    insights.push(
      `SPI-3 at the end of ${spi.period_label} was ${formatNumber(spi.value, 2)} (${
        spi.detail?.category ?? "category not stored"
      }). SPI is precipitation-only and experimental.`,
    );
  }
  if (droughtRow) {
    insights.push(
      `Drought persistence: ${droughtRow.persistence_months} month(s) at or below SPI-3 −1.00; agricultural and hydrological drought are not assessed.`,
    );
  }
  if (annual) {
    insights.push(`The ${annual.period_label} annual total was ${formatNumber(annual.value)} mm; ${formatNumber(annual.completeness_pct, 0)}% of days in the year were complete.`);
  }

  const modelsApproved = models?.items?.filter((model) => model.status === "approved" || model.status === "deployed").length ?? 0;

  const liveRain24 = liveForecast?.hourly.variables["precipitation"]?.values
    .slice(0, 24)
    .reduce<number>((sum, value) => sum + (value ?? 0), 0);
  const liveNextHourTemp = liveForecast?.hourly.variables["temperature_2m"]?.values[0] ?? null;
  const liveNextHourCode = liveForecast?.hourly.variables["weather_code"]?.values[0] ?? null;
  const liveFailing = liveProviders.filter((provider) => provider.health === "failing").length;
  const today = liveForecast?.daily.days?.[0] ?? null;
  const week = liveForecast?.daily.days ?? [];
  const nextTwelve = liveForecast ? liveForecast.hourly.times.slice(0, 12) : [];
  const windUnit = liveForecast?.hourly.variables["wind_speed_10m"]?.unit || "m/s";
  const uvUnit = liveForecast?.daily.units["uv_index_max"] || "UV index";

  return (
    <div className="mx-auto max-w-[1180px]">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          eyebrow="Public climate intelligence · Nyeri County"
          title={`What the record shows for ${siteDisplayName(site)}`}
          intro="Validated reanalysis and computed indicators for Nyeri County, plus a live Open-Meteo forecast for the selected area. Each value is labelled with its provider, issue and retrieval time, and freshness. Neither source is an official KMD product and neither is a station observation."
          badges={
            <>
              <Badge tone="info">Constituency · {siteDisplayName(site)}</Badge>
              <Badge tone="info">Reanalysis · not a station observation</Badge>
              <Badge tone={liveForecast ? freshnessTone(liveForecast.freshness.state) : "muted"}>
                {liveForecast ? `Live forecast · ${liveForecast.freshness.label}` : "Live forecast · unavailable"}
              </Badge>
            </>
          }
        />
        <div className="no-print w-full sm:w-auto">
          <LocationPicker sites={sites} value={site} />
        </div>
      </div>

      <section aria-label="Live sources" className="mt-6">
        <Panel
          title="Live sources"
          note="Fetched from provider APIs by the NCI worker, not computed in this page. A model forecast and a reanalysis product are shown separately and neither is an observation."
          action={
            <Link href="/forecast" className="font-mono text-[10px] uppercase tracking-[0.1em] text-brand underline underline-offset-2">
              Full forecast
            </Link>
          }
        >
          {liveForecast ? (
            <>
              <div className="grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
                <Stat
                  label="Forecast run issued"
                  value={formatDateTime(liveForecast.run.generated_at)}
                  note={`${liveForecast.provider} · ${liveForecast.model}`}
                />
                <Stat
                  label="Valid until"
                  value={formatDateTime(liveForecast.run.valid_to)}
                  note={`Status: ${liveForecast.status} · model output`}
                />
                <Stat
                  label="Rain next 24 h"
                  value={formatNumber(liveRain24, 1)}
                  unit="mm"
                  tone="water"
                  note={`Sum of the provider's hourly values at the ${liveForecast.location.name} centroid`}
                />
                <Stat
                  label="Next hour"
                  value={formatNumber(liveNextHourTemp, 1)}
                  unit="°C"
                  note={`${weatherCodeLabel(liveNextHourCode)} · ${liveForecast.location.name} grid cell`}
                />
              </div>
              <p className="mt-4 border-t border-rule pt-2.5 font-mono text-[10px] leading-relaxed text-ink-faint">
                {liveForecast.freshness.label}
                {liveForecast.freshness.age_minutes !== null
                  ? ` · retrieved ${Math.round(liveForecast.freshness.age_minutes)} min before this page was built`
                  : ""}
                {" · "}
                {liveProviders.length} provider(s) registered
                {liveFailing > 0 ? ` · ${liveFailing} failing` : ""}
                {" · "}
                {liveForecast.attribution ?? "attribution not recorded"}
              </p>
            </>
          ) : (
            <Unavailable
              title="No live forecast is stored"
              detail="The live service returned no run. The worker may not have run against this database, or the provider request failed; the forecast page shows which provider is failing. No placeholder forecast is shown here."
            />
          )}
        </Panel>
      </section>

      {liveForecast && today ? (
        <>
          <section aria-label="Today and the week ahead" className="mt-6 grid gap-5 lg:grid-cols-[1.55fr_1fr]">
            <Panel
              title={`Today at ${liveForecast.location.name}`}
              note="Model forecast for the provider grid cell containing this area. It is not a station reading and not an official KMD forecast."
              action={
                <Link href={`/forecast?location=${liveForecast.location.slug}`} className="font-mono text-[10px] uppercase tracking-[0.1em] text-brand underline underline-offset-2">
                  Weather detail
                </Link>
              }
            >
              <div className="grid gap-x-8 gap-y-6 sm:grid-cols-3 lg:grid-cols-5">
                <Stat
                  label="Max temperature"
                  value={formatNumber(today.temperature_2m_max as number, 1)}
                  unit="°C"
                  tone="heat"
                />
                <Stat
                  label="Min temperature"
                  value={formatNumber(today.temperature_2m_min as number, 1)}
                  unit="°C"
                />
                <Stat
                  label="Rain today"
                  value={formatNumber(today.precipitation_sum as number, 1)}
                  unit="mm"
                  tone="water"
                />
                <Stat
                  label="Rain chance"
                  value={formatNumber(today.precipitation_probability_max as number, 0)}
                  unit="%"
                  tone="water"
                />
                <Stat
                  label="Max gust"
                  value={formatNumber(today.wind_gusts_10m_max as number, 1)}
                  unit={windUnit}
                  note={weatherCodeLabel(today.weather_code as number | null)}
                />
                <Stat
                  label="Humidity now"
                  value={formatNumber(liveForecast.hourly.variables["relative_humidity_2m"]?.values[0], 0)}
                  unit="%"
                  note="Model value at 2 m"
                />
                <Stat
                  label="Wind now"
                  value={formatNumber(liveForecast.hourly.variables["wind_speed_10m"]?.values[0], 1)}
                  unit={windUnit}
                  note={`Gust ${formatNumber(liveForecast.hourly.variables["wind_gusts_10m"]?.values[0], 1)} ${windUnit}`}
                />
              </div>

              <div className="mt-5 border-t border-rule pt-3">
                <p className="data-label">Next 12 hours</p>
                {nextTwelve.length === 0 ? (
                  <p className="mt-1 text-[12px] text-ink-soft">No hourly values are stored in this run.</p>
                ) : (
                  <div className="mt-2 overflow-x-auto">
                    <table className="w-full min-w-[560px] border-collapse text-left text-[12px]">
                      <thead>
                        <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                          <th scope="col" className="px-2 py-1.5">Time</th>
                          <th scope="col" className="px-2 py-1.5 text-right">Temp</th>
                          <th scope="col" className="px-2 py-1.5 text-right">Rain</th>
                          <th scope="col" className="px-2 py-1.5 text-right">Rain %</th>
                          <th scope="col" className="px-2 py-1.5 text-right">Wind</th>
                          <th scope="col" className="px-2 py-1.5">Conditions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {nextTwelve.map((time, index) => {
                          const get = (variable: string) =>
                            liveForecast.hourly.variables[variable]?.values[index] ?? null;
                          return (
                            <tr key={time} className="border-b border-rule/60 last:border-0">
                              <th scope="row" className="whitespace-nowrap px-2 py-1.5 font-mono text-[11px] font-normal text-ink-soft">
                                {formatTime(time)}
                              </th>
                              <td className="px-2 py-1.5 text-right font-mono text-ink">
                                {formatNumber(get("temperature_2m"), 1)} °C
                              </td>
                              <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                                {formatNumber(get("precipitation"), 1)} mm
                              </td>
                              <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                                {formatNumber(get("precipitation_probability"), 0)}%
                              </td>
                              <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                                {formatNumber(get("wind_speed_10m"), 1)} {windUnit}
                              </td>
                              <td className="px-2 py-1.5 text-ink-soft">
                                {weatherCodeLabel(get("weather_code"))}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
              <SourceLine>
                All values are model forecast output from {liveForecast.provider} ({liveForecast.model}) · issued{" "}
                {formatDateTime(liveForecast.run.generated_at)} · retrieved {formatDateTime(liveForecast.freshness.latest_data_at)}{" "}
                · {liveForecast.spatial_resolution} · {liveForecast.licence ?? "licence not recorded"} · quality:{" "}
                {liveForecast.freshness.label.toLowerCase()}. A grid-cell value is not a measurement at a farm or a ward.
              </SourceLine>
            </Panel>

            <div className="space-y-5">
              <Panel
                title="Recent rainfall"
                note="NASA POWER MERRA-2 reanalysis at the same centroid. Published with several days of latency, so the newest days are absent rather than estimated."
              >
                {recentRain && recentRain.items.length > 0 ? (
                  <table className="w-full border-collapse text-left text-[12px]">
                    <thead>
                      <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                        <th scope="col" className="px-2 py-1.5">Day</th>
                        <th scope="col" className="px-2 py-1.5 text-right">Rain</th>
                        <th scope="col" className="px-2 py-1.5">Kind</th>
                      </tr>
                    </thead>
                    <tbody>
                      {recentRain.items.slice(0, 7).map((row) => (
                        <tr key={row.observed_at} className="border-b border-rule/60 last:border-0">
                          <th scope="row" className="whitespace-nowrap px-2 py-1.5 font-mono text-[11px] font-normal text-ink-soft">
                            {formatDayName(row.observed_at)}
                          </th>
                          <td className="px-2 py-1.5 text-right font-mono text-ink">
                            {formatNumber(row.value, 1)} {row.unit}
                          </td>
                          <td className="px-2 py-1.5 font-mono text-[9.5px] uppercase tracking-[0.06em] text-ink-faint">
                            {row.value_kind}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <Unavailable
                    title="No stored reanalysis rainfall"
                    detail="The live worker has not stored a NASA POWER daily value for this location. Recent days are shown only when the provider has published them."
                  />
                )}
                <SourceLine>
                  {recentRain ? `${recentRain.count} stored value(s) · variable ${recentRain.variable} · unit ${recentRain.unit}` : "Observation service unavailable"} · reanalysis is not a gauge measurement.
                </SourceLine>
              </Panel>

              <Panel title="Active warnings and alerts" note="Official warnings and NCI analytical alerts are never merged.">
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-3 border border-rule px-3 py-2">
                    <p className="text-[12.5px] text-ink">Official KMD warnings</p>
                    <Badge tone="muted">not integrated</Badge>
                  </div>
                  <div className="flex items-center justify-between gap-3 border border-rule px-3 py-2">
                    <p className="text-[12.5px] text-ink">Active NCI alerts</p>
                    <Badge tone={activeAlerts.length > 0 ? "warn" : "muted"}>{activeAlerts.length}</Badge>
                  </div>
                  <Link href="/predictions" className="flex items-center justify-between gap-3 border border-dashed border-rule px-3 py-2 hover:bg-wash">
                    <p className="text-[12.5px] text-ink-soft">Experimental predictive signals</p>
                    <Badge tone="muted">not warnings</Badge>
                  </Link>
                </div>
                {activeAlerts.length > 0 ? (
                  <ul className="mt-3 space-y-2">
                    {activeAlerts.map((alert) => (
                      <li key={alert.id} className="border-l-2 border-warning pl-3">
                        <p className="text-[12.5px] font-medium text-ink">{alert.title}</p>
                        <p className="mt-0.5 font-mono text-[10px] uppercase tracking-[0.08em] text-ink-faint">
                          {alert.severity} · valid to {formatDateTime(alert.valid_to)}
                        </p>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-3 text-[11.5px] leading-relaxed text-ink-soft">
                    No approved alert is currently valid. An empty list is not evidence that conditions are safe.
                  </p>
                )}
                <Link href="/warnings" className="mt-3 inline-block font-mono text-[10.5px] uppercase tracking-[0.08em] text-brand underline underline-offset-2">
                  Warning centre
                </Link>
              </Panel>
            </div>
          </section>

          <section aria-label="Seven-day outlook" className="mt-5">
            <Panel
              title="Seven-day outlook"
              note="Daily aggregates issued by the provider from its own hourly output. A seven-day model outlook is not a seasonal forecast and carries no warning status."
            >
              <div className="overflow-x-auto">
                <table className="w-full min-w-[620px] border-collapse text-left text-[12px]">
                  <thead>
                    <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                      <th scope="col" className="px-2 py-2">Day</th>
                      <th scope="col" className="px-2 py-2 text-right">Min</th>
                      <th scope="col" className="px-2 py-2 text-right">Max</th>
                      <th scope="col" className="px-2 py-2 text-right">Rain</th>
                      <th scope="col" className="px-2 py-2 text-right">Rain chance</th>
                      <th scope="col" className="px-2 py-2 text-right">UV</th>
                      <th scope="col" className="px-2 py-2">Conditions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {week.map((day) => (
                      <tr key={String(day.date)} className="border-b border-rule/60 last:border-0">
                        <th scope="row" className="whitespace-nowrap px-2 py-1.5 font-mono text-[11px] font-normal text-ink-soft">
                          {formatDayName(String(day.date))}
                        </th>
                        <td className="px-2 py-1.5 text-right font-mono text-ink">
                          {formatNumber(day.temperature_2m_min as number, 1)} °C
                        </td>
                        <td className="px-2 py-1.5 text-right font-mono text-ink">
                          {formatNumber(day.temperature_2m_max as number, 1)} °C
                        </td>
                        <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                          {formatNumber(day.precipitation_sum as number, 1)} mm
                        </td>
                        <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                          {formatNumber(day.precipitation_probability_max as number, 0)}%
                        </td>
                        <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                          {formatNumber(day.uv_index_max as number, 1)}
                        </td>
                        <td className="px-2 py-1.5 text-ink-soft">{weatherCodeLabel(day.weather_code as number | null)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <SourceLine>
                UV column unit: {uvUnit}. Times are Africa/Nairobi; stored timestamps are UTC. Retrieved{" "}
                {formatDateTime(liveForecast.freshness.latest_data_at)}; spatial resolution {liveForecast.spatial_resolution}.
              </SourceLine>
            </Panel>
          </section>
        </>
      ) : null}

      <section aria-label="Map preview" className="mt-6 grid gap-5 lg:grid-cols-[1.5fr_1fr]">
        <div className="card overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule px-4 py-2.5">
            <p className="text-[13px] font-medium text-ink">Map preview · Nyeri County</p>
            <Link href={`/map?site=${encodeURIComponent(site)}`} className="font-mono text-[10px] uppercase tracking-[0.08em] text-brand underline underline-offset-2">
              Open full map
            </Link>
          </div>
          <NyeriMap heightClass="h-[280px] w-full md:h-[330px]" initialLevels={{ ward: true }} />
        </div>
        <Panel title="Data health" note="Every source states whether it is current, delayed or unusable. Calculation time is not data recency.">
          <ul className="divide-y divide-rule text-[12px]">
            {liveProviders.length === 0 ? (
              <li className="py-2 text-ink-soft">No live provider has reported health. Only stored reanalysis and indicators are available.</li>
            ) : (
              liveProviders.map((provider) => (
                <li key={provider.product} className="flex items-start justify-between gap-3 py-2 first:pt-0 last:pb-0">
                  <div>
                    <p className="text-ink">{provider.name}</p>
                    <p className="mt-0.5 font-mono text-[10px] text-ink-faint">
                      {provider.latest_data_at ? `latest ${formatDateTime(provider.latest_data_at)}` : "never succeeded"}
                    </p>
                  </div>
                  <Badge tone={freshnessTone(provider.freshness)}>{provider.freshness_label}</Badge>
                </li>
              ))
            )}
            {freshness[0] ? (
              <li className="py-2 text-ink-soft">
                Stored indicators: latest period {formatDate(freshness[0].latest_period_end)} · last successful run{" "}
                {formatDateTime(freshness[0].last_successful_run)} · {freshness.reduce((sum, row) => sum + row.failed_runs, 0)} failed run(s).
              </li>
            ) : null}
          </ul>
          <SourceLine>
            {liveForecast
              ? `${liveForecast.provider} forecast is ${liveForecast.freshness.label.toLowerCase()}. Reanalysis coverage ends 2025-12-31.`
              : "No live forecast is stored. Historical indicators remain available and are labelled by period."}
          </SourceLine>
        </Panel>
      </section>

      <section aria-label="Climate insights" className="mt-6">
        <Panel
          title="What the evidence says now"
          note="Deterministic statements from stored analytical results, each with its rule, evidence, confidence and reassessment date."
          action={
            <Link href="/insights" className="font-mono text-[10px] uppercase tracking-[0.1em] text-brand underline underline-offset-2">
              All insights
            </Link>
          }
        >
          {activeInsights.length === 0 ? (
            <p className="text-[12px] leading-relaxed text-ink-soft">
              No active insight is stored. The engine may not have run, or every condition was inside its
              near-normal band.{" "}
              <Link href="/insights" className="text-brand underline underline-offset-2">See the rule register</Link>.
            </p>
          ) : (
            <ul className="divide-y divide-rule text-[12px]">
              {activeInsights.map((insight) => (
                <li key={insight.id} className="py-2.5 first:pt-0 last:pb-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={severityTone(insight.severity)}>{insight.severity}</Badge>
                    <span className="font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                      {insight.category} · {insight.confidence} confidence
                    </span>
                  </div>
                  <p className="mt-1 text-ink">{insight.title}</p>
                  <p className="mt-0.5 leading-relaxed text-ink-soft">{insight.summary}</p>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-3 border-t border-rule pt-2 font-mono text-[10px] text-ink-faint">
            {insightSummary
              ? `${insightSummary.by_severity.reduce((sum, row) => sum + row.total, 0)} active · engine run ${formatDateTime(
                  insightSummary.last_run?.finished_at ?? insightSummary.last_run?.started_at,
                )} · severity is an indicator band, not an impact assessment`
              : "Insight summary unavailable"}
          </p>
        </Panel>
      </section>

      {sites.length === 0 ? (
        <div className="mt-8">
          <Unavailable
            title="Analytics service unreachable"
            detail="The read service did not return a monitoring point, so no climate value is shown. Start the NCI climate API with NCI_DATABASE_URL configured and reload."
          />
        </div>
      ) : (
        <>
          <section aria-label="Key conditions" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-5">
            <Stat
              label={`Annual rainfall ${annual?.period_label ?? ""}`}
              value={formatNumber(annual?.value, 1)}
              unit="mm"
              note={annual ? `${formatNumber(annual.completeness_pct, 0)}% complete · point grid cell` : "No stored result"}
              tone="water"
            />
            <Stat
              label={`Rainfall ${rainfall?.period_label ?? ""}`}
              value={formatNumber(rainfall?.value, 1)}
              unit="mm"
              note={anomalyDetail.category ? `${signed(anomalyDetail.percent_departure, 1, "%")} vs 1991–2020 · ${anomalyDetail.category}` : "Baseline comparison unavailable"}
              tone="water"
            />
            <Stat
              label={`Mean temperature ${temperature?.period_label ?? ""}`}
              value={formatNumber(temperature?.value, 1)}
              unit="°C"
              note={tempAnomaly ? `${signed(tempAnomaly.value, 2, "°C")} anomaly` : "Anomaly unavailable"}
              tone="heat"
            />
            <Stat
              label="SPI-3 (experimental)"
              value={spi ? formatNumber(spi.value, 2) : "—"}
              note={spi ? `${spi.detail?.category ?? "no class"} · precipitation only` : "No SPI stored"}
            />
            <Stat
              label="Alert gate"
              value={gate?.open ? "Open" : "Closed"}
              note={gate ? `${gate.data_age_days} days since last observation (limit ${gate.stale_after_days})` : "Gate state not stored"}
              tone={gate?.open ? "warning" : undefined}
            />
          </section>

          <section className="mt-8 grid gap-5 lg:grid-cols-[1.55fr_1fr]">
            <Panel
              title="Rainfall, last 36 stored months"
              note="Monthly totals from the validated daily product. Missing months break the line; nothing is interpolated."
            >
              {monthly ? (
                <>
                  <LineChart
                    points={[...monthly.items].reverse().map((item) => ({ label: item.period_label, value: item.value }))}
                    unit="mm"
                    ariaLabel={`Monthly rainfall totals at ${site}, last 36 months`}
                  />
                  <SourceLine>
                    {monthly.indicator.name} · {unitLabel(monthly.indicator.unit)} ·{" "}
                    {monthly.indicator.spatial_resolution} · latest {monthly.items[0]?.period_label ?? "—"}.
                  </SourceLine>
                </>
              ) : (
                <Unavailable title="No monthly series" detail="The analytics service returned no stored monthly rainfall series." />
              )}
            </Panel>

            <Panel title="Read this correctly" note="What these numbers are, and what they are not.">
              <ul className="space-y-3 text-[12.5px] leading-relaxed text-ink-soft">
                <li>
                  <span className="font-medium text-ink">One grid cell, not a ward.</span> The six monitoring
                  points resolve to two MERRA-2 grid cells. A value describes that extraction, not a farm or
                  a settlement in the same ward.
                </li>
                <li>
                  <span className="font-medium text-ink">Reanalysis is not observed weather.</span> NASA
                  POWER is a modelled product. No KMD station feed is integrated, so there is no live
                  temperature, humidity or wind reading.
                </li>
                <li>
                  <span className="font-medium text-ink">No warning is implied.</span> No current NCI alert
                  exists and no official warning feed is integrated. Historical conditions remain visible
                  as analysis, and an empty alert list is not evidence that conditions are safe.
                </li>
              </ul>
              <div className="mt-4 border-t border-rule pt-3">
                <p className="data-label">Registered indicators</p>
                <p className="mt-1 text-[12.5px] text-ink-soft">
                  {availableIndicators} with stored results of {indicatorCount} registered. {modelsEvaluated} model
                  candidate(s), {modelsApproved} approved.
                </p>
              </div>
            </Panel>
          </section>

          <section className="mt-8 grid gap-5 lg:grid-cols-3">
            <Panel title="Climate insights" note="Generated only from the stored values above.">
              {insights.length > 0 ? (
                <ul className="space-y-2.5 text-[12.5px] leading-relaxed text-ink-soft">
                  {insights.map((insight) => (
                    <li key={insight} className="border-l-2 border-rule pl-3">
                      {insight}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[12.5px] text-ink-soft">No stored indicator supports an insight for this point.</p>
              )}
            </Panel>

            <Panel title="Seasonal conditions" note="Calendar MAM and OND windows, compared with each point's own baseline.">
              {droughtRow ? (
                <dl className="space-y-3 text-[12.5px]">
                  <div className="flex items-baseline justify-between gap-3">
                    <dt className="text-ink-soft">SPI-6</dt>
                    <dd className="font-mono text-ink">{formatNumber(droughtRow.spi_6, 2)}</dd>
                  </div>
                  <div className="flex items-baseline justify-between gap-3">
                    <dt className="text-ink-soft">SPI-12</dt>
                    <dd className="font-mono text-ink">{formatNumber(droughtRow.spi_12, 2)}</dd>
                  </div>
                  <div className="flex items-baseline justify-between gap-3">
                    <dt className="text-ink-soft">Dry spell (annual max)</dt>
                    <dd className="font-mono text-ink">{formatNumber(dryDays?.value, 0)} days</dd>
                  </div>
                  <div className="flex items-baseline justify-between gap-3">
                    <dt className="text-ink-soft">Agricultural drought</dt>
                    <dd className="font-mono text-[11px] uppercase text-ink-soft">
                      {droughtRow.agricultural_status.replaceAll("_", " ")}
                    </dd>
                  </div>
                </dl>
              ) : (
                <Unavailable
                  title="No drought record"
                  detail="SPI and persistence are calculated by the risk engine over the validated rainfall series."
                />
              )}
              <Link href="/drought" className="mt-4 inline-block font-mono text-[10.5px] uppercase tracking-[0.08em] text-brand underline underline-offset-2">
                Open drought workspace
              </Link>
            </Panel>

            <Panel title="Early warnings" note="Absence of an alert is not evidence that conditions are safe.">
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-3 border border-rule px-3 py-2">
                  <p className="text-[12.5px] text-ink">Official KMD warnings</p>
                  <Badge tone="muted">not integrated</Badge>
                </div>
                <div className="flex items-center justify-between gap-3 border border-rule px-3 py-2">
                  <p className="text-[12.5px] text-ink">Active NCI alerts</p>
                  <Badge tone={activeAlerts.length > 0 ? "warn" : "muted"}>{activeAlerts.length}</Badge>
                </div>
              </div>
              {gate ? (
                <p className="mt-3 text-[11.5px] leading-relaxed text-ink-soft">{gate.reason}</p>
              ) : (
                <p className="mt-3 text-[11.5px] leading-relaxed text-ink-soft">Alert gate state not stored.</p>
              )}
              <Link href="/warnings" className="mt-3 inline-block font-mono text-[10.5px] uppercase tracking-[0.08em] text-brand underline underline-offset-2">
                Warning centre
              </Link>
            </Panel>
          </section>

          <section className="mt-8">
            <Panel
              title="Data freshness by monitoring point"
              note="Calculation time is not data recency. Both are shown, and no dataset is implied to update live."
            >
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] border-collapse text-left text-[12.5px]">
                  <thead>
                    <tr className="border-b border-rule font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">
                      <th scope="col" className="px-2 py-2">Monitoring point</th>
                      <th scope="col" className="px-2 py-2">Latest period end</th>
                      <th scope="col" className="px-2 py-2">Last analysed</th>
                      <th scope="col" className="px-2 py-2 text-right">Failed runs</th>
                      <th scope="col" className="px-2 py-2">Confidence</th>
                    </tr>
                  </thead>
                  <tbody>
                    {freshness.map((row) => (
                      <tr key={row.site} className="border-b border-rule/70 last:border-0">
                        <th scope="row" className="px-2 py-2 font-medium text-ink">{row.site}</th>
                        <td className="px-2 py-2 font-mono text-ink-soft">{formatDate(row.latest_period_end)}</td>
                        <td className="px-2 py-2 font-mono text-ink-soft">{formatDateTime(row.last_successful_run)}</td>
                        <td className="px-2 py-2 text-right font-mono text-ink-soft">{row.failed_runs}</td>
                        <td className="px-2 py-2 text-ink-soft">limited · coarse grid cell</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <SourceLine>
                Reanalysis coverage ends 2025-12-31. The alert gate requires an observation no older than 35
                days, so no current warning can be issued from this record.
              </SourceLine>
            </Panel>
          </section>

          <section className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {[
              ["rainfall", "Rainfall", "Monthly, seasonal, annual and extremes"],
              ["temperature", "Temperature", "Mean, range, anomalies and heat events"],
              ["map", "Climate map", "Verified boundaries and layer register"],
              ["reports", "Reports", "Printable briefs and real data exports"],
            ].map(([href, title, note]) => (
              <Link key={href} href={`/${href}`} className="card group p-4 hover:border-rule-strong">
                <p className="text-[14px] font-medium text-ink group-hover:text-brand">{title}</p>
                <p className="mt-1 text-[12px] leading-snug text-ink-soft">{note}</p>
                <span aria-hidden className="mt-3 block font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">Open →</span>
              </Link>
            ))}
          </section>
        </>
      )}
    </div>
  );
}
