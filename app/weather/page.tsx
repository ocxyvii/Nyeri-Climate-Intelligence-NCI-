import Link from "next/link";

import { LocationPicker } from "@/components/location-picker";
import { NairobiClock } from "@/components/nairobi-clock";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { formatDateTime, formatDayName, formatNumber, formatTime, siteDisplayName } from "@/lib/format";
import { freshnessTone, loadForecast, loadLocations, loadProviders, weatherCodeLabel } from "@/lib/live";
import { loadSites } from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ site?: string }>;

function windDirection(degrees: number | null | undefined): string {
  if (degrees === null || degrees === undefined || !Number.isFinite(degrees)) return "—";
  const points = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
  return points[Math.round(((degrees % 360) / 22.5)) % 16] ?? "—";
}

export default async function WeatherPage({ searchParams }: { searchParams: Search }) {
  const { site: requested } = await searchParams;
  const sites = await loadSites();
  const site = requested && sites.includes(requested) ? requested : (sites[0] ?? "Kieni");

  const [locations, providers] = await Promise.all([loadLocations(), loadProviders()]);
  const liveLocation =
    locations.find((entry) => entry.name.toLowerCase() === site.toLowerCase()) ??
    locations.find((entry) => entry.display_name?.toLowerCase() === siteDisplayName(site).toLowerCase()) ??
    locations.find((entry) => entry.level === "constituency") ??
    locations[0] ??
    null;
  const forecast = liveLocation ? await loadForecast(liveLocation.slug) : null;

  const hourly = forecast?.hourly;
  const now = hourly?.times.length ? 0 : -1;
  const value = (variable: string, index = now) =>
    index >= 0 ? (hourly?.variables[variable]?.values[index] ?? null) : null;
  const unit = (variable: string, fallback = "") => hourly?.variables[variable]?.unit || fallback;
  const today = forecast?.daily.days?.[0] ?? null;
  const days = forecast?.daily.days ?? [];
  const hours = hourly?.times.slice(0, 24) ?? [];
  const failing = providers.filter((provider) => provider.health === "failing").length;
  const condition = weatherCodeLabel(value("weather_code") as number | null);

  return (
    <div className="mx-auto max-w-[1180px]">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          eyebrow="Weather workspace · Nyeri County"
          title={`Model weather for ${siteDisplayName(site)}`}
          intro="Hourly and daily numerical weather output for the provider grid cell containing this constituency. This is a model forecast, not a station observation and not an official Kenya Meteorological Department product. Variables the provider did not return are shown as unavailable rather than estimated."
          badges={
            <>
              <Badge tone="warn">Model forecast · not official</Badge>
              {forecast ? (
                <Badge tone={freshnessTone(forecast.freshness.state)}>{forecast.freshness.label}</Badge>
              ) : (
                <Badge tone="stop">No run stored</Badge>
              )}
              <NairobiClock />
            </>
          }
        />
        <div className="no-print w-full sm:w-auto">
          <LocationPicker sites={sites} value={site} />
        </div>
      </div>

      {!forecast ? (
        <section className="mt-8">
          <Unavailable
            title="No weather run is stored for this monitoring point"
            detail="The live service returned no forecast. The worker may not have run, or the provider request failed; provider health is shown below. No placeholder weather value is displayed."
          />
          <div className="mt-5">
            <Panel title="Source health" note="Recorded by the synchronisation worker after real provider requests.">
              <ul className="divide-y divide-rule text-[12px]">
                {providers.length === 0 ? (
                  <li className="py-2 text-ink-soft">No provider health row exists yet.</li>
                ) : (
                  providers.map((provider) => (
                    <li key={provider.product} className="flex flex-wrap items-baseline justify-between gap-2 py-2">
                      <span className="text-ink">{provider.name}</span>
                      <span className="flex items-center gap-2">
                        <Badge tone={freshnessTone(provider.freshness)}>{provider.freshness_label}</Badge>
                        <span className="font-mono text-[10px] text-ink-faint">
                          {provider.last_success_at ? formatDateTime(provider.last_success_at) : "never succeeded"}
                        </span>
                      </span>
                    </li>
                  ))
                )}
              </ul>
            </Panel>
          </div>
        </section>
      ) : (
        <>
          <nav aria-label="Weather sections" className="no-print mt-5 flex flex-wrap gap-2">
            {[
              ["#current", "Current conditions"],
              ["#hourly", "Hourly"],
              ["#daily", "Daily"],
              ["#details", "Weather details"],
            ].map(([href, label]) => (
              <a key={href} href={href} className="border border-rule px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.07em] text-ink-soft hover:bg-wash">
                {label}
              </a>
            ))}
          </nav>

          <section id="current" aria-label="Current conditions" className="mt-6 scroll-mt-20">
            <Panel
              title={`Current model conditions · ${forecast.location.name}`}
              note="The next hourly step in the stored run. It is a model value for a grid cell, not a reading from a weather station."
            >
              <div className="grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
                <Stat label="Temperature" value={formatNumber(value("temperature_2m"))} unit={unit("temperature_2m", "°C")} tone="heat" note={condition} />
                <Stat
                  label="Today's range"
                  value={today ? `${formatNumber(today.temperature_2m_min as number)} – ${formatNumber(today.temperature_2m_max as number)}` : "—"}
                  unit="°C"
                  note="Daily minimum and maximum from the same run"
                />
                <Stat label="Rain next hour" value={formatNumber(value("precipitation"))} unit={unit("precipitation", "mm")} tone="water" note={`${formatNumber(value("precipitation_probability"), 0)}% chance in this hour`} />
                <Stat label="Relative humidity" value={formatNumber(value("relative_humidity_2m"), 0)} unit={unit("relative_humidity_2m", "%")} note="Model value at 2 m" />
                <Stat label="Wind" value={formatNumber(value("wind_speed_10m"))} unit={unit("wind_speed_10m", "m/s")} note={`From ${windDirection(value("wind_direction_10m"))} · gust ${formatNumber(value("wind_gusts_10m"))} ${unit("wind_gusts_10m", "m/s")}`} />
                <Stat label="Cloud cover" value={formatNumber(value("cloud_cover"), 0)} unit={unit("cloud_cover", "%")} note="Total cloud fraction" />
                <Stat label="Pressure" value={formatNumber(value("surface_pressure"))} unit={unit("surface_pressure", "hPa")} note="Surface pressure at the grid cell" />
                <Stat label="UV index" value={formatNumber(value("uv_index"))} unit={unit("uv_index", "")} note="Hourly UV index; not a health warning" />
              </div>
              <div className="mt-5 grid gap-3 border-t border-rule pt-3 text-[12px] leading-relaxed text-ink-soft sm:grid-cols-3">
                <p>
                  <span className="font-medium text-ink">Apparent temperature: </span>
                  not returned by this provider run. NCI does not derive a feels-like value from other variables.
                </p>
                <p>
                  <span className="font-medium text-ink">Sunrise and sunset: </span>
                  not stored in this forecast product. No astronomical time is estimated.
                </p>
                <p>
                  <span className="font-medium text-ink">Dew point: </span>
                  {formatNumber(value("dew_point_2m"))} {unit("dew_point_2m", "°C")} at the next hourly step.
                </p>
              </div>
              <SourceLine>
                {forecast.provider} · {forecast.model} · issued {formatDateTime(forecast.run.generated_at)} · retrieved{" "}
                {formatDateTime(forecast.freshness.latest_data_at)} · {forecast.spatial_resolution} ·{" "}
                {forecast.licence ?? "licence not recorded"}.
              </SourceLine>
            </Panel>
          </section>

          <section id="hourly" aria-label="Hourly forecast" className="mt-5 scroll-mt-20">
            <Panel title="Next 24 hours" note="Hourly model steps in Africa/Nairobi time. Missing values stay blank; they are not replaced with zero.">
              {hours.length === 0 ? (
                <Unavailable title="No hourly values in this run" detail="The stored run contains no hourly rows for this location." />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[860px] border-collapse text-left text-[12px]">
                    <thead>
                      <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.07em] text-ink-faint">
                        <th scope="col" className="px-2 py-2">Time</th>
                        <th scope="col" className="px-2 py-2 text-right">Temp</th>
                        <th scope="col" className="px-2 py-2 text-right">Rain</th>
                        <th scope="col" className="px-2 py-2 text-right">Rain %</th>
                        <th scope="col" className="px-2 py-2 text-right">Humidity</th>
                        <th scope="col" className="px-2 py-2 text-right">Wind</th>
                        <th scope="col" className="px-2 py-2 text-right">Gust</th>
                        <th scope="col" className="px-2 py-2">Conditions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {hours.map((time, index) => (
                        <tr key={time} className="border-b border-rule/60 last:border-0">
                          <th scope="row" className="whitespace-nowrap px-2 py-1.5 font-mono text-[11px] font-normal text-ink-soft">{formatTime(time)}</th>
                          <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(value("temperature_2m", index))} °C</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(value("precipitation", index))} mm</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(value("precipitation_probability", index), 0)}%</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(value("relative_humidity_2m", index), 0)}%</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(value("wind_speed_10m", index))} {windDirection(value("wind_direction_10m", index))}</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(value("wind_gusts_10m", index))} {unit("wind_gusts_10m", "m/s")}</td>
                          <td className="px-2 py-1.5 text-ink-soft">{weatherCodeLabel(value("weather_code", index) as number | null)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <SourceLine>Times are Africa/Nairobi; stored timestamps are UTC. Wind direction is the direction the wind comes from.</SourceLine>
            </Panel>
          </section>

          <section id="daily" aria-label="Daily forecast" className="mt-5 scroll-mt-20">
            <Panel title="Daily and seven-day outlook" note="Daily aggregates produced by the provider from its own hourly output. This is not a seasonal forecast and carries no warning status.">
              {days.length === 0 ? (
                <Unavailable title="No daily values in this run" detail="The stored run contains hourly values only." />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[720px] border-collapse text-left text-[12px]">
                    <thead>
                      <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.07em] text-ink-faint">
                        <th scope="col" className="px-2 py-2">Day</th>
                        <th scope="col" className="px-2 py-2 text-right">Min</th>
                        <th scope="col" className="px-2 py-2 text-right">Max</th>
                        <th scope="col" className="px-2 py-2 text-right">Rain</th>
                        <th scope="col" className="px-2 py-2 text-right">Rain prob.</th>
                        <th scope="col" className="px-2 py-2 text-right">Max gust</th>
                        <th scope="col" className="px-2 py-2 text-right">UV</th>
                        <th scope="col" className="px-2 py-2">Conditions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {days.map((day) => (
                        <tr key={String(day.date)} className="border-b border-rule/60 last:border-0">
                          <th scope="row" className="whitespace-nowrap px-2 py-1.5 font-mono text-[11px] font-normal text-ink-soft">{formatDayName(String(day.date))}</th>
                          <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(day.temperature_2m_min as number)} °C</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(day.temperature_2m_max as number)} °C</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.precipitation_sum as number)} mm</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.precipitation_probability_max as number, 0)}%</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.wind_gusts_10m_max as number)} {unit("wind_gusts_10m", "m/s")}</td>
                          <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.uv_index_max as number)}</td>
                          <td className="px-2 py-1.5 text-ink-soft">{weatherCodeLabel(day.weather_code as number | null)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <SourceLine>Seven-day horizon, {forecast.temporal_resolution}, {forecast.spatial_resolution}. Retrieved {formatDateTime(forecast.freshness.latest_data_at)}.</SourceLine>
            </Panel>
          </section>

          <section id="details" aria-label="Weather details" className="mt-5 grid gap-5 scroll-mt-20 lg:grid-cols-[1.2fr_1fr]">
            <Panel title="Weather details and units" note="Every variable stored in the hourly run, with its own unit. A dash means the provider did not return a value.">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[420px] border-collapse text-left text-[12px]">
                  <thead>
                    <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.07em] text-ink-faint">
                      <th scope="col" className="px-2 py-2">Variable</th>
                      <th scope="col" className="px-2 py-2 text-right">Value</th>
                      <th scope="col" className="px-2 py-2">Unit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {([
                      ["Temperature at 2 m", "temperature_2m"],
                      ["Apparent temperature", "apparent_temperature"],
                      ["Dew point", "dew_point_2m"],
                      ["Relative humidity", "relative_humidity_2m"],
                      ["Precipitation", "precipitation"],
                      ["Precipitation probability", "precipitation_probability"],
                      ["Cloud cover", "cloud_cover"],
                      ["Surface pressure", "surface_pressure"],
                      ["UV index", "uv_index"],
                      ["Wind speed", "wind_speed_10m"],
                      ["Wind direction", "wind_direction_10m"],
                      ["Wind gust", "wind_gusts_10m"],
                      ["Soil moisture (0–10 cm)", "soil_moisture_0_to_10cm"],
                      ["Reference evapotranspiration", "et0_fao_evapotranspiration"],
                    ] as Array<[string, string]>).map(([label, key]) => (
                      <tr key={key} className="border-b border-rule/60 last:border-0">
                        <th scope="row" className="px-2 py-1.5 font-normal text-ink">{label}</th>
                        <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(value(key), key.includes("humidity") || key.includes("cloud") || key.includes("probability") ? 0 : 1)}</td>
                        <td className="px-2 py-1.5 text-ink-soft">{hourly?.variables[key]?.unit ?? "not returned"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <SourceLine>Hourly variables are read from the stored provider response. NCI does not derive missing variables from unrelated ones.</SourceLine>
            </Panel>

            <div className="space-y-5">
              <Panel title="Forecast source and issue time" note="The provenance required to interpret a model value.">
                <dl className="space-y-2 text-[12px]">
                  <div className="flex justify-between gap-3"><dt className="text-ink-soft">Provider</dt><dd className="text-right text-ink">{forecast.provider}</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-ink-soft">Model</dt><dd className="text-right text-ink">{forecast.model}</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-ink-soft">Run issued</dt><dd className="text-right font-mono text-ink">{formatDateTime(forecast.run.generated_at)}</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-ink-soft">Valid to</dt><dd className="text-right font-mono text-ink">{formatDateTime(forecast.run.valid_to)}</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-ink-soft">Retrieved</dt><dd className="text-right font-mono text-ink">{formatDateTime(forecast.freshness.latest_data_at)}</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-ink-soft">Spatial resolution</dt><dd className="text-right text-ink">{forecast.spatial_resolution}</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-ink-soft">Temporal resolution</dt><dd className="text-right text-ink">{forecast.temporal_resolution}</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-ink-soft">Provider health</dt><dd className="text-right text-ink">{failing === 0 ? "no failing provider" : `${failing} failing`}</dd></div>
                </dl>
                <SourceLine>{forecast.attribution ?? "Provider attribution not recorded"} · {forecast.licence ?? "licence not recorded"}.</SourceLine>
              </Panel>

              <Panel title="Where to go next" note="The same run, connected to the rest of the service.">
                <div className="flex flex-wrap gap-2">
                  <Link href={`/forecast?location=${encodeURIComponent(forecast.location.slug)}`} className="btn">Full forecast</Link>
                  <Link href={`/flood?site=${encodeURIComponent(site)}`} className="btn">Heavy rain</Link>
                  <Link href={`/map?site=${encodeURIComponent(site)}`} className="btn">Map</Link>
                </div>
                <p className="mt-3 text-[11.5px] leading-relaxed text-ink-soft">
                  Looking for historical rainfall or temperature? Those are reanalysis records, not this forecast.
                  Open <Link href={`/history?site=${encodeURIComponent(site)}`} className="text-brand underline underline-offset-2">Climate History</Link>.
                </p>
              </Panel>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
