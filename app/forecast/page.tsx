import Link from "next/link";

import { LocationPicker } from "@/components/location-picker";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { loadComparison, loadForecastSummary } from "@/lib/forecast";
import { formatDate, formatDateTime, formatNumber } from "@/lib/format";
import {
  freshnessTone,
  loadForecast,
  loadLocations,
  loadObservations,
  loadProviders,
  weatherCodeLabel,
} from "@/lib/live";
import { loadSites } from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ location?: string; site?: string }>;

const normalise = (value: string | null | undefined) =>
  (value ?? "").toLowerCase().replaceAll(/[^a-z]/g, "");

export default async function ForecastPage({ searchParams }: { searchParams: Search }) {
  const { location: requested, site: requestedSite } = await searchParams;

  const [providers, locations, sites] = await Promise.all([loadProviders(), loadLocations(), loadSites()]);
  const defaultLocation =
    locations.find((entry) => entry.level === "constituency")?.slug ?? locations[0]?.slug ?? "nyeri-town";
  const siteLocation = requestedSite
    ? locations.find(
        (entry) =>
          normalise(entry.name) === normalise(requestedSite) ||
          normalise(entry.display_name) === normalise(requestedSite),
      )
    : undefined;
  const location = requested && locations.some((entry) => entry.slug === requested)
    ? requested
    : siteLocation?.slug ?? defaultLocation;
  const selectedSite =
    sites.find((site) => normalise(site) === normalise(requestedSite)) ??
    locations.find((entry) => entry.slug === location)?.name ??
    sites[0] ?? "Kieni";

  const [forecast, precipitation, horizonSummary, modelComparison] = await Promise.all([
    loadForecast(location),
    loadObservations("PRECTOTCORR", location, 10),
    loadForecastSummary(),
    loadComparison(72),
  ]);
  const areaKey = Object.keys(horizonSummary?.models[0]?.horizons["72"] ?? {}).find(
    (name) => name.toLowerCase().replaceAll(" ", "-") === location,
  );
  const horizonModels = (horizonSummary?.models ?? []).filter((model) => model.has_values);
  const areaName =
    locations.find((entry) => entry.slug === location)?.display_name ??
    forecast?.location.name ??
    location;
  const degraded = providers.filter((provider) => provider.health === "failing").length;
  const observationProvider = providers.find((provider) => provider.provider === "nasa-power");

  const hourly = forecast?.hourly;
  const hours = hourly ? hourly.times.slice(0, 24) : [];
  const daily = forecast?.daily.days ?? [];
  const windUnit = hourly?.variables["wind_speed_10m"]?.unit || "m/s";
  const gustUnit = hourly?.variables["wind_gusts_10m"]?.unit || windUnit;

  return (
    <div className="mx-auto max-w-[1180px]">
      <div className="flex flex-wrap items-start justify-between gap-4">
      <PageHeader
        eyebrow="Live data · Nyeri County"
        title="A numerical forecast, with its source and age attached"
        intro="Open-Meteo model output at the six verified Nyeri constituency centroids, plus NASA POWER reanalysis at the same points. Neither is an official Kenya Meteorological Department product; no value here is a station observation."
        badges={
          <>
            <Badge tone="warn">Model forecast · not official</Badge>
            {forecast ? (
              <Badge tone={freshnessTone(forecast.freshness.state)}>
                {forecast.freshness.label}
                {forecast.freshness.age_minutes !== null
                  ? ` · ${Math.round(forecast.freshness.age_minutes)} min old`
                  : ""}
              </Badge>
            ) : (
              <Badge tone="stop">No forecast stored</Badge>
            )}
          </>
        }
      />
        <div className="no-print w-full sm:w-auto">
          <LocationPicker sites={sites} value={selectedSite} />
        </div>
      </div>

      <nav aria-label="Forecast location" className="no-print mt-5 flex flex-wrap gap-2">
        {locations.map((entry) => (
          <Link
            key={entry.slug}
            href={`/forecast?location=${entry.slug}`}
            className={`rounded-full border px-3 py-1 font-mono text-[10.5px] uppercase tracking-[0.08em] transition-colors ${
              entry.slug === location
                ? "border-brand bg-brand/10 text-brand"
                : "border-rule text-ink-soft hover:border-rule-strong"
            }`}
          >
            <span className="block">{entry.display_name ?? entry.name}</span>
            <span className="block text-[8px] tracking-[0.12em] text-ink-faint">Constituency</span>
          </Link>
        ))}
      </nav>

      <section aria-label="Forecast horizons" className="mt-6 grid gap-5 lg:grid-cols-[1.3fr_1fr]">
        <Panel
          title="24, 48 and 72 hours, and the seven-day outlook"
          note="Rain totals are sums of the model's hourly values inside each window; the seven-day column uses the daily product. Every column is a model value, not an observation."
        >
          {areaKey && horizonModels.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] border-collapse text-left text-[12px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                    <th className="py-1.5">Model</th>
                    <th className="py-1.5 text-right">Rain 24 h</th>
                    <th className="py-1.5 text-right">Rain 48 h</th>
                    <th className="py-1.5 text-right">Rain 72 h</th>
                    <th className="py-1.5 text-right">Rain 7 d</th>
                    <th className="py-1.5 text-right">T max</th>
                    <th className="py-1.5 text-right">Gust max</th>
                  </tr>
                </thead>
                <tbody>
                  {horizonModels.map((model) => {
                    const h24 = model.horizons["24"]?.[areaKey];
                    const h48 = model.horizons["48"]?.[areaKey];
                    const h72 = model.horizons["72"]?.[areaKey];
                    const week = model.week?.[areaKey];
                    return (
                      <tr key={model.model_key} className="border-b border-rule/60">
                        <td className="py-1.5 text-ink">{model.model_key}</td>
                        <td className="py-1.5 text-right font-mono">{h24 ? `${formatNumber(h24.rain_mm, 1)} mm` : "—"}</td>
                        <td className="py-1.5 text-right font-mono">{h48 ? `${formatNumber(h48.rain_mm, 1)} mm` : "—"}</td>
                        <td className="py-1.5 text-right font-mono">{h72 ? `${formatNumber(h72.rain_mm, 1)} mm` : "—"}</td>
                        <td className="py-1.5 text-right font-mono">{week ? `${formatNumber(week.rain_mm, 1)} mm` : "—"}</td>
                        <td className="py-1.5 text-right font-mono">
                          {h24?.temperature_max_c !== null && h24?.temperature_max_c !== undefined ? `${formatNumber(h24.temperature_max_c, 1)} °C` : "—"}
                        </td>
                        <td className="py-1.5 text-right font-mono">
                          {h24?.wind_gust_max_ms !== null && h24?.wind_gust_max_ms !== undefined ? `${formatNumber(h24.wind_gust_max_ms, 1)} m/s` : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <Unavailable
              title="No multi-model horizon values stored"
              detail="Run `nci-forecast ingest` to fetch the registered models. A model that returned no values is listed below rather than filled in."
            />
          )}
          <SourceLine>
            Each model is shown separately. NCI does not average models, and agreement between them is not
            evidence that the forecast is correct.{" "}
            <Link href="/alerts" className="text-brand underline underline-offset-2">Alert centre</Link>.
          </SourceLine>
        </Panel>

        <Panel
          title="Model comparison · 72-hour rain"
          note="Difference from ECMWF IFS and the spread across models. A spread above the threshold is reported as disagreement."
        >
          {modelComparison && modelComparison.rows.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[380px] border-collapse text-left text-[12px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                    <th className="py-1.5">Area</th>
                    {modelComparison.models.map((model) => (
                      <th key={model.model_key} className="py-1.5 text-right">{model.model_key.replace("ecmwf_", "").replace("noaa_", "")}</th>
                    ))}
                    <th className="py-1.5 text-right">Spread</th>
                  </tr>
                </thead>
                <tbody>
                  {modelComparison.rows.map((row) => (
                    <tr key={row.area} className="border-b border-rule/60">
                      <td className="py-1.5 text-ink">{row.area}</td>
                      {modelComparison.models.map((model) => (
                        <td key={model.model_key} className="py-1.5 text-right font-mono">
                          {row.rain_mm[model.model_key] !== undefined ? formatNumber(row.rain_mm[model.model_key] ?? 0, 1) : "—"}
                        </td>
                      ))}
                      <td className="py-1.5 text-right font-mono">
                        {row.spread_mm === null ? "—" : `${formatNumber(row.spread_mm, 1)} mm`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Unavailable
              title="Comparison unavailable"
              detail="At least two models with stored values for the same window are needed. One model is a forecast, not a comparison."
            />
          )}
          {(modelComparison?.excluded ?? []).length > 0 ? (
            <ul className="mt-2 space-y-1 text-[11px] text-ink-soft">
              {(modelComparison?.excluded ?? []).map((entry) => (
                <li key={entry.model_key}>
                  <span className="font-mono text-[9.5px] text-ink-faint">{entry.model_key}</span> excluded — {entry.reason}
                </li>
              ))}
            </ul>
          ) : null}
        </Panel>
      </section>

      {forecast ? (
        <>
          <section aria-label="Forecast summary" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-5">
            <Stat
              label="Run issued"
              value={formatDateTime(forecast.run.generated_at)}
              note={`Run label ${forecast.run.label}`}
            />
            <Stat
              label="Valid"
              value={`${formatDateTime(forecast.run.valid_from)}`}
              note={`to ${formatDateTime(forecast.run.valid_to)} · ${forecast.run.horizon_hours ?? "—"} h horizon`}
            />
            <Stat
              label="Location"
              value={areaName}
              note={
                forecast.location.latitude !== null
                  ? `${forecast.location.level ?? "area"} centroid ${forecast.location.latitude.toFixed(3)}, ${forecast.location.longitude?.toFixed(3)}`
                  : "Coordinates unavailable"
              }
            />
            <Stat
              label="Model"
              value={forecast.provider ?? "—"}
              note={`${forecast.model} · ${forecast.spatial_resolution}`}
            />
            <Stat
              label="Retrieved"
              value={formatDateTime(forecast.freshness.latest_data_at)}
              note={`Quality: ${forecast.freshness.label} · ${forecast.temporal_resolution}`}
            />
          </section>

          <section className="mt-5 grid gap-5 lg:grid-cols-[1.6fr_1fr]">
            <Panel
              title="Next 24 hours"
              note="Hourly values on the provider grid. Times are Africa/Nairobi; the stored timestamps are UTC."
            >
              {hours.length === 0 ? (
                <Unavailable
                  title="No hourly values in this run"
                  detail="The stored run has no hourly rows for this location. Re-run the live worker and check the job log."
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[920px] border-collapse text-left text-[12px]">
                    <thead>
                      <tr className="border-b border-rule font-mono text-[10px] uppercase tracking-[0.08em] text-ink-faint">
                        <th scope="col" className="px-2 py-2">Time</th>
                        <th scope="col" className="px-2 py-2 text-right">Temp</th>
                        <th scope="col" className="px-2 py-2 text-right">Dew pt</th>
                        <th scope="col" className="px-2 py-2 text-right">RH</th>
                        <th scope="col" className="px-2 py-2 text-right">Rain</th>
                        <th scope="col" className="px-2 py-2 text-right">Rain %</th>
                        <th scope="col" className="px-2 py-2 text-right">Wind</th>
                        <th scope="col" className="px-2 py-2 text-right">Gust</th>
                        <th scope="col" className="px-2 py-2 text-right">Cloud</th>
                        <th scope="col" className="px-2 py-2 text-right">UV</th>
                        <th scope="col" className="px-2 py-2 text-right">Pressure</th>
                        <th scope="col" className="px-2 py-2">Conditions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {hours.map((time, index) => {
                        const get = (variable: string) =>
                          forecast.hourly.variables[variable]?.values[index] ?? null;
                        return (
                          <tr key={time} className="border-b border-rule/60 last:border-0">
                            <th scope="row" className="whitespace-nowrap px-2 py-1.5 font-mono text-[11px] font-normal text-ink-soft">
                              {formatDateTime(time)}
                            </th>
                            <td className="px-2 py-1.5 text-right font-mono text-ink">
                              {formatNumber(get("temperature_2m"), 1)} °C
                            </td>
                            <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                              {formatNumber(get("dew_point_2m"), 1)} °C
                            </td>
                            <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                              {formatNumber(get("relative_humidity_2m"), 0)}%
                            </td>
                            <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                              {formatNumber(get("precipitation"), 1)} mm
                            </td>
                            <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                              {get("precipitation_probability") === null
                                ? "—"
                                : `${formatNumber(get("precipitation_probability"), 0)}%`}
                            </td>
                            <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                              {formatNumber(get("wind_speed_10m"), 1)} {windUnit}
                            </td>
                            <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                              {formatNumber(get("wind_gusts_10m"), 1)} {gustUnit}
                            </td>
                            <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                              {formatNumber(get("cloud_cover"), 0)}%
                            </td>
                            <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                              {formatNumber(get("uv_index"), 1)}
                            </td>
                            <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                              {formatNumber(get("surface_pressure"), 1)} hPa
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
              <SourceLine>
                {forecast.attribution ?? "Provider attribution not stored"} · {forecast.licence ?? "licence not recorded"} ·{" "}
                {forecast.temporal_resolution}. A grid-cell value is not a measurement at a farm or a ward.
              </SourceLine>
            </Panel>

            <div className="space-y-5">
              <Panel title="Provider health" note="Every row is written by the synchronisation worker after a real request.">
                <ul className="divide-y divide-rule text-[12px]">
                  {providers.length === 0 ? (
                    <li className="py-2 text-ink-soft">
                      No provider health row exists yet. The live worker has not run against this database.
                    </li>
                  ) : (
                    providers.map((provider) => (
                      <li key={provider.product} className="py-2.5 first:pt-0 last:pb-0">
                        <div className="flex items-baseline justify-between gap-2">
                          <p className="text-ink">{provider.name}</p>
                          <Badge tone={freshnessTone(provider.freshness)}>{provider.freshness_label}</Badge>
                        </div>
                        <dl className="mt-1 space-y-0.5 font-mono text-[10.5px] text-ink-faint">
                          <div className="flex justify-between gap-2">
                            <dt>last attempt</dt>
                            <dd className="text-right text-ink-soft">{formatDateTime(provider.last_attempt_at)}</dd>
                          </div>
                          <div className="flex justify-between gap-2">
                            <dt>latest data</dt>
                            <dd className="text-right text-ink-soft">{formatDateTime(provider.latest_data_at)}</dd>
                          </div>
                          <div className="flex justify-between gap-2">
                            <dt>next sync</dt>
                            <dd className="text-right text-ink-soft">{formatDateTime(provider.next_sync_at)}</dd>
                          </div>
                          <div className="flex justify-between gap-2">
                            <dt>interval</dt>
                            <dd className="text-right text-ink-soft">{provider.interval_minutes} min</dd>
                          </div>
                          <div className="flex justify-between gap-2">
                            <dt>failures</dt>
                            <dd className="text-right text-ink-soft">{provider.failure_count}</dd>
                          </div>
                        </dl>
                        {provider.last_error ? (
                          <p className="mt-1 text-[10.5px] leading-relaxed text-warning">{provider.last_error}</p>
                        ) : null}
                      </li>
                    ))
                  )}
                </ul>
                <SourceLine>
                  {degraded === 0
                    ? "No provider is in a failing state."
                    : `${degraded} provider(s) failing; their last valid values are retained and labelled.`}
                </SourceLine>
              </Panel>

              <Panel
                title={`NASA POWER rainfall · ${precipitation?.items[0]?.location ?? areaName}`}
                note="Daily MERRA-2 reanalysis at the area centroid. Published with several days of latency."
              >
                {precipitation ? (
                  <table className="w-full border-collapse text-left text-[12px]">
                    <thead>
                      <tr className="border-b border-rule font-mono text-[10px] uppercase tracking-[0.08em] text-ink-faint">
                        <th scope="col" className="px-2 py-2">Day</th>
                        <th scope="col" className="px-2 py-2 text-right">Rain</th>
                        <th scope="col" className="px-2 py-2">Kind</th>
                      </tr>
                    </thead>
                    <tbody>
                      {precipitation.items.slice(0, 7).map((row) => (
                        <tr key={row.observed_at} className="border-b border-rule/60 last:border-0">
                          <th scope="row" className="px-2 py-1.5 font-mono text-[11px] font-normal text-ink-soft">
                            {formatDate(row.observed_at)}
                          </th>
                          <td className="px-2 py-1.5 text-right font-mono text-ink">
                            {formatNumber(row.value, 1)} {row.unit}
                          </td>
                          <td className="px-2 py-1.5 text-[10.5px] uppercase tracking-[0.06em] text-ink-faint">
                            {row.value_kind}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <Unavailable
                    title="No stored POWER observation"
                    detail="The worker has not stored a daily value for this location. NASA POWER publishes with a multi-day latency; check the provider health row above."
                  />
                )}
                <SourceLine>
                  {observationProvider?.attribution ?? "NASA POWER"} · fill values are dropped, never drawn as zero.
                  Recent days not yet published by the provider are absent rather than estimated.
                </SourceLine>
              </Panel>
            </div>
          </section>

          <section className="mt-5">
            <Panel title="Seven-day outlook" note="Daily aggregates derived by the provider from its own hourly output.">
              {daily.length === 0 ? (
                <Unavailable
                  title="No daily values in this run"
                  detail="The stored run contains hourly values only. Re-run the worker to ingest the daily aggregates."
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[600px] border-collapse text-left text-[12px]">
                    <thead>
                      <tr className="border-b border-rule font-mono text-[10px] uppercase tracking-[0.08em] text-ink-faint">
                        <th scope="col" className="px-2 py-2">Day</th>
                        <th scope="col" className="px-2 py-2 text-right">Min</th>
                        <th scope="col" className="px-2 py-2 text-right">Max</th>
                        <th scope="col" className="px-2 py-2 text-right">Rain</th>
                        <th scope="col" className="px-2 py-2 text-right">Rain prob.</th>
                        <th scope="col" className="px-2 py-2 text-right">UV</th>
                        <th scope="col" className="px-2 py-2 text-right">ET₀</th>
                        <th scope="col" className="px-2 py-2">Conditions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {daily.map((day) => (
                        <tr key={String(day.date)} className="border-b border-rule/60 last:border-0">
                          <th scope="row" className="whitespace-nowrap px-2 py-1.5 font-mono text-[11px] font-normal text-ink-soft">
                            {formatDate(String(day.date))}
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
                            {day.precipitation_probability_max === null ||
                            day.precipitation_probability_max === undefined
                              ? "—"
                              : `${formatNumber(day.precipitation_probability_max as number, 0)}%`}
                          </td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                            {formatNumber(day.uv_index_max as number, 1)}
                          </td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink-soft">
                            {formatNumber(day.et0_fao_evapotranspiration_sum as number, 1)} mm
                          </td>
                          <td className="px-2 py-1.5 text-ink-soft">
                            {weatherCodeLabel(day.weather_code as number | null)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <SourceLine>
                A seven-day model outlook is not a seasonal forecast and carries no official warning status.
                {forecast.freshness.age_minutes !== null
                  ? ` Last successful retrieval: ${formatDateTime(forecast.freshness.latest_data_at)} (${Math.round(forecast.freshness.age_minutes)} minutes before this page was built).`
                  : ""}
              </SourceLine>
            </Panel>
          </section>
        </>
      ) : (
        <div className="mt-8">
          <Unavailable
            title="No live forecast is stored"
            detail="The live service returned no run for this location. Either the worker has not run against this database, or the provider request failed — the provider health panel below says which. No placeholder forecast is drawn."
          />
          <div className="mt-5">
            <Panel title="Provider health" note="Synchronisation state as recorded by the worker.">
              {providers.length === 0 ? (
                <p className="text-[12px] text-ink-soft">
                  No provider has ever run against this database. Start the worker with{" "}
                  <code className="font-mono text-[11px]">nci-live sync --due</code>.
                </p>
              ) : (
                <ul className="divide-y divide-rule text-[12px]">
                  {providers.map((provider) => (
                    <li key={provider.product} className="flex items-baseline justify-between gap-2 py-2">
                      <span className="text-ink">{provider.name}</span>
                      <Badge tone={freshnessTone(provider.freshness)}>{provider.freshness_label}</Badge>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          </div>
        </div>
      )}
    </div>
  );
}
