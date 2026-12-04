import Link from "next/link";

import { LocationPicker } from "@/components/location-picker";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { formatDate, formatDateTime, formatNumber, formatTime, siteDisplayName } from "@/lib/format";
import { freshnessTone, loadForecast, loadLocations, loadObservations, loadProviders, weatherCodeLabel } from "@/lib/live";
import { loadRisk, loadSites, loadSummaryByName } from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ site?: string }>;

type Hazard = {
  id: string;
  name: string;
  group: string;
  status: string;
  detection: string;
  limitations: string[];
};

const WATER_EVIDENCE = [
  {
    item: "Catchments",
    status: "Not delineated",
    detail: "No conditioned DEM flow direction, pour points or catchment boundaries have been produced. The verified county and ward polygons are administrative, not hydrological.",
  },
  {
    item: "River network",
    status: "Not held",
    detail: "No river or stream centreline, order, channel width or drainage density is stored.",
  },
  {
    item: "Terrain and slope",
    status: "Acquired, not served",
    detail: "A Copernicus GLO-30 DEM window is held (about 30.9 m), but no slope, flow accumulation or terrain-wetness product is published.",
  },
  {
    item: "Soil",
    status: "Acquired, not interpreted",
    detail: "SoilGrids describes soil properties. It is not a current soil-water measurement and no infiltration or water-holding product has been derived.",
  },
  {
    item: "Land cover",
    status: "Not acquired",
    detail: "No land-cover or impervious-surface layer is held, so runoff coefficients cannot be assigned.",
  },
  {
    item: "Rainfall accumulation and intensity",
    status: "Available",
    detail: "Stored forecast hourly and daily rainfall supports 24-hour, 72-hour, seven-day and peak-hour monitoring. It does not establish runoff or channel capacity.",
  },
  {
    item: "Historical flood information",
    status: "Not held",
    detail: "No flood inventory, observed extent, depth or impact record is stored for calibration or reporting.",
  },
  {
    item: "Water-level observations",
    status: "Not held",
    detail: "No river gauge, dam level, borehole or streamflow feed is integrated.",
  },
] as const;

export default async function FloodPage({ searchParams }: { searchParams: Search }) {
  const { site: requested } = await searchParams;
  const sites = await loadSites();
  const site = requested && sites.includes(requested) ? requested : (sites[0] ?? "Kieni");
  const [locations, providers] = await Promise.all([loadLocations(), loadProviders()]);
  const liveLocation =
    locations.find((entry) => entry.name.toLowerCase() === site.toLowerCase()) ??
    locations.find((entry) => entry.level === "constituency") ??
    locations[0] ??
    null;

  const [forecast, recentRain, summary, drought, hazards, coverage] = await Promise.all([
    liveLocation ? loadForecast(liveLocation.slug) : Promise.resolve(null),
    liveLocation ? loadObservations("PRECTOTCORR", liveLocation.slug, 14) : Promise.resolve(null),
    loadSummaryByName(site),
    loadRisk<{ items: Array<{ period_label: string; spi_3: number | null; drought_class: string; agricultural_status: string; hydrological_status: string }> }>("/risk/drought", { site }),
    loadRisk<{ items: Hazard[] }>("/risk/hazards"),
    loadRisk<{ latest_run?: { summary?: { alert_gate?: Record<string, { open: boolean; reason: string; data_age_days: number }> } } }>("/risk/coverage"),
  ]);

  const daily = forecast?.daily.days ?? [];
  const hourly = forecast?.hourly;
  const next24 = hourly ? hourly.variables["precipitation"]?.values.slice(0, 24) ?? [] : [];
  const next72 = hourly ? hourly.variables["precipitation"]?.values.slice(0, 72) ?? [] : [];
  const rain24 = next24.reduce<number>((sum, value) => sum + (value ?? 0), 0);
  const rain72 = next72.reduce<number>((sum, value) => sum + (value ?? 0), 0);
  const maxHourly = next24.length ? Math.max(...next24.map((value) => value ?? 0)) : null;
  const maxHourlyIndex = maxHourly === null ? -1 : next24.findIndex((value) => (value ?? 0) === maxHourly);
  const weekTotal = daily.reduce<number>((sum, day) => sum + Number(day.precipitation_sum ?? 0), 0);
  const max1 = summary.get("rainfall_max_1day");
  const max5 = summary.get("rainfall_max_5day");
  const wetDays = summary.get("rainfall_wet_days");
  const dryDays = summary.get("rainfall_consecutive_dry_days");
  const gate = coverage?.latest_run?.summary?.alert_gate?.[site];
  const floodHazards = (hazards?.items ?? []).filter((hazard) => hazard.group === "hydrological");
  const droughtRow = drought?.items?.[0];
  const failing = providers.filter((provider) => provider.health === "failing").length;
  const rainPoints = recentRain?.items.slice(0, 14) ?? [];
  const rain7 = rainPoints.slice(0, 7);

  return (
    <div className="mx-auto max-w-[1180px]">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          eyebrow="Flood and heavy-rain monitoring · Nyeri County"
          title="Heavy rainfall, without pretending to model a flood"
          intro="Rainfall totals and intensity from the stored forecast and reanalysis records, presented as meteorological monitoring. NCI holds no flood inundation model, river-gauge feed, flood-depth map or flood warning. A large rainfall total is not a flood forecast."
          badges={
            <>
              <Badge tone="warn">Rainfall monitoring only</Badge>
              <Badge tone="muted">No flood map or depth</Badge>
              <Badge tone="muted">Not an official warning</Badge>
            </>
          }
        />
        <div className="no-print w-full sm:w-auto">
          <LocationPicker sites={sites} value={site} />
        </div>
      </div>

      <section className="mt-8">
        <Panel title="Water and flood intelligence register" note="What has been investigated, what is held, and what is still missing. A dataset being acquired does not make a flood model valid.">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] border-collapse text-left text-[12px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                  <th scope="col" className="px-2 py-2">Evidence</th>
                  <th scope="col" className="px-2 py-2">State</th>
                  <th scope="col" className="px-2 py-2">What it means</th>
                </tr>
              </thead>
              <tbody>
                {WATER_EVIDENCE.map((row) => (
                  <tr key={row.item} className="border-b border-rule/60 align-top last:border-0">
                    <th scope="row" className="px-2 py-2 font-medium text-ink">{row.item}</th>
                    <td className="px-2 py-2">
                      <Badge tone={row.status === "Available" ? "ok" : row.status.startsWith("Acquired") ? "info" : "muted"}>{row.status}</Badge>
                    </td>
                    <td className="px-2 py-2 text-[11.5px] leading-relaxed text-ink-soft">{row.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <SourceLine>
            Rainfall monitoring is not a flood forecast. NCI publishes no flood depth, inundation boundary or flood class because no validated hydrological or hydraulic model exists.
          </SourceLine>
        </Panel>
      </section>

      {!forecast ? (
        <section className="mt-8">
          <Unavailable
            title="No live rainfall forecast is stored"
            detail="Heavy-rain monitoring needs a current model run. The live service returned none; provider health is shown below. Historical rainfall extremes remain available in the Rainfall workspace."
          />
          <div className="mt-5">
            <Panel title="Source health" note="Recorded by the synchronisation worker.">
              <ul className="divide-y divide-rule text-[12px]">
                {providers.length === 0 ? (
                  <li className="py-2 text-ink-soft">No provider health row exists yet.</li>
                ) : (
                  providers.map((provider) => (
                    <li key={provider.product} className="flex flex-wrap items-baseline justify-between gap-2 py-2">
                      <span className="text-ink">{provider.name}</span>
                      <Badge tone={freshnessTone(provider.freshness)}>{provider.freshness_label}</Badge>
                    </li>
                  ))
                )}
              </ul>
            </Panel>
          </div>
        </section>
      ) : (
        <>
          <section aria-label="Heavy rainfall outlook" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-5">
            <Stat label="Rain next 24 h" value={formatNumber(rain24)} unit="mm" tone="water" note="Sum of stored hourly forecast values" />
            <Stat label="Rain next 72 h" value={formatNumber(rain72)} unit="mm" tone="water" note="Hourly forecast horizon is 72 h" />
            <Stat label="Seven-day total" value={formatNumber(weekTotal)} unit="mm" tone="water" note="Sum of daily forecast values" />
            <Stat label="Peak hourly rain" value={formatNumber(maxHourly)} unit="mm/h" note={maxHourlyIndex >= 0 && hourly ? formatTime(hourly.times[maxHourlyIndex]) : "No hourly values"} />
            <Stat label="Alert gate" value={gate ? (gate.open ? "Open" : "Closed") : "—"} note={gate ? `${gate.data_age_days} days since observation` : "Gate state not returned by the risk service"} tone={gate?.open ? "warning" : undefined} />
          </section>

          <section className="mt-8 grid gap-5 lg:grid-cols-[1.4fr_1fr]">
            <Panel title="72-hour rainfall timeline" note="Hourly model rainfall. This is a meteorological forecast, not a flood forecast or a warning.">
              {hourly && next72.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[620px] border-collapse text-left text-[12px]">
                    <thead>
                      <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.07em] text-ink-faint">
                        <th scope="col" className="px-2 py-2">Time</th>
                        <th scope="col" className="px-2 py-2 text-right">Rain</th>
                        <th scope="col" className="px-2 py-2 text-right">Probability</th>
                        <th scope="col" className="px-2 py-2 text-right">Humidity</th>
                        <th scope="col" className="px-2 py-2">Conditions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {hourly.times.slice(0, 72).map((time, index) => {
                        const rain = hourly.variables["precipitation"]?.values[index] ?? null;
                        if (index % 3 !== 0 && (rain ?? 0) === 0) return null;
                        return (
                          <tr key={time} className="border-b border-rule/60 last:border-0">
                            <th scope="row" className="whitespace-nowrap px-2 py-1.5 font-mono text-[11px] font-normal text-ink-soft">{formatTime(time)}</th>
                            <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(rain)} mm</td>
                            <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(hourly.variables["precipitation_probability"]?.values[index], 0)}%</td>
                            <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(hourly.variables["relative_humidity_2m"]?.values[index], 0)}%</td>
                            <td className="px-2 py-1.5 text-ink-soft">{weatherCodeLabel(hourly.variables["weather_code"]?.values[index] as number | null)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                  <p className="mt-2 font-mono text-[10px] text-ink-faint">Rows are sampled every three hours when rain is zero; every rainy hour is shown.</p>
                </div>
              ) : (
                <Unavailable title="No hourly rainfall in this run" detail="The forecast run has no hourly precipitation values for this location." />
              )}
              <SourceLine>
                {forecast.provider} · {forecast.model} · issued {formatDateTime(forecast.run.generated_at)} ·{" "}
                {forecast.spatial_resolution}. Values describe a grid cell, not a river catchment.
              </SourceLine>
            </Panel>

            <div className="space-y-5">
              <Panel title="Historical rainfall extremes" note="Stored annual indicators from the validated daily record. These describe what has been recorded, not a current flood risk.">
                <dl className="space-y-2 text-[12.5px]">
                  <div className="flex justify-between gap-3"><dt className="text-ink-soft">Maximum 1-day rainfall</dt><dd className="font-mono text-ink">{formatNumber(max1?.value)} mm</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-ink-soft">Maximum 5-day rainfall</dt><dd className="font-mono text-ink">{formatNumber(max5?.value)} mm</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-ink-soft">Wet days (≥ 1 mm)</dt><dd className="font-mono text-ink">{formatNumber(wetDays?.value, 0)}</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-ink-soft">Longest dry spell</dt><dd className="font-mono text-ink">{formatNumber(dryDays?.value, 0)} days</dd></div>
                  <div className="flex justify-between gap-3 border-t border-rule pt-2"><dt className="text-ink-soft">Period</dt><dd className="font-mono text-ink">{droughtRow?.period_label ?? "—"}</dd></div>
                </dl>
                <SourceLine>Indicators are calculated from one reanalysis grid cell. A point maximum is not a county-wide maximum.</SourceLine>
              </Panel>

              <Panel title="Recent reanalysis rainfall" note="NASA POWER daily totals, published with latency. Missing days are absent rather than set to zero.">
                {rain7.length > 0 ? (
                  <table className="w-full border-collapse text-left text-[12px]">
                    <thead>
                      <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.07em] text-ink-faint">
                        <th scope="col" className="px-2 py-2">Day</th>
                        <th scope="col" className="px-2 py-2 text-right">Rain</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rain7.map((row) => (
                        <tr key={row.observed_at} className="border-b border-rule/60 last:border-0">
                          <th scope="row" className="px-2 py-1.5 font-mono font-normal text-ink-soft">{formatDate(row.observed_at)}</th>
                          <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(row.value)} {row.unit}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <Unavailable title="No recent reanalysis rainfall" detail="The worker has not stored a NASA POWER daily value for this point." />
                )}
                <SourceLine>Reanalysis is not a rain gauge. Recent days not yet published by the provider are absent.</SourceLine>
              </Panel>
            </div>
          </section>

          <section className="mt-5 grid gap-5 lg:grid-cols-[1.2fr_1fr]">
            <Panel title="Why there is no flood map" note="The missing inputs are stated rather than filled with a derived inundation surface.">
              <ul className="space-y-3 text-[12.5px] leading-relaxed text-ink-soft">
                <li><span className="font-medium text-ink">No river or streamflow observations.</span> Rainfall cannot establish channel capacity or a flood wave.</li>
                <li><span className="font-medium text-ink">No hydraulic or hydrologic model.</span> A DEM and rainfall do not determine flood depth or extent.</li>
                <li><span className="font-medium text-ink">No exposure or impact data.</span> Population, roads, settlements and facilities are not held, so no impact statement is possible.</li>
                <li><span className="font-medium text-ink">No official warning feed.</span> KMD and mandated disaster authorities issue official warnings; NCI does not substitute one.</li>
                <li><span className="font-medium text-ink">No validated chain to an impact statement.</span> Catchment delineation, runoff calibration, channel capacity and a hydraulic model would all be required before a depth or extent could be published.</li>
              </ul>
              <div className="mt-4 flex flex-wrap gap-2">
                <Link href="/reports/heavy-rainfall" className="btn btn-primary">Heavy-rainfall report</Link>
                <Link href="/risk" className="btn">Hazard evidence</Link>
                <Link href="/warnings" className="btn">Early warnings</Link>
                <Link href="/data" className="btn">Data gaps</Link>
              </div>
            </Panel>

            <Panel title="Registered hydrological hazards" note="Definitions and status from the risk registry, not a current flood assessment.">
              {floodHazards.length > 0 ? (
                <ul className="space-y-3">
                  {floodHazards.map((hazard) => (
                    <li key={hazard.id} className="border-l-2 border-rule-strong pl-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-[12.5px] font-medium text-ink">{hazard.name}</p>
                        <Badge tone="muted">{hazard.status}</Badge>
                      </div>
                      <p className="mt-1 text-[11.5px] leading-relaxed text-ink-soft">{hazard.detection}</p>
                      {hazard.limitations[0] ? <p className="mt-1 text-[10.5px] leading-relaxed text-ink-faint">{hazard.limitations[0]}</p> : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <Unavailable title="No hydrological hazard entry" detail="The risk registry returned no hydrological hazard, so no flood capability is implied." />
              )}
              <SourceLine>{failing === 0 ? "No provider is in a failing state." : `${failing} provider(s) failing; last valid values remain labelled.`}</SourceLine>
            </Panel>
          </section>

          <section className="mt-5">
            <Panel title="Seven-day rainfall outlook" note="Daily model totals for the same grid cell, with probability. No threshold is converted into a flood class.">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px] border-collapse text-left text-[12px]">
                  <thead>
                    <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.07em] text-ink-faint">
                      <th scope="col" className="px-2 py-2">Day</th>
                      <th scope="col" className="px-2 py-2 text-right">Rain</th>
                      <th scope="col" className="px-2 py-2 text-right">Probability</th>
                      <th scope="col" className="px-2 py-2 text-right">Max gust</th>
                      <th scope="col" className="px-2 py-2">Conditions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {daily.map((day) => (
                      <tr key={String(day.date)} className="border-b border-rule/60 last:border-0">
                        <th scope="row" className="px-2 py-1.5 font-mono font-normal text-ink-soft">{formatDate(String(day.date))}</th>
                        <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(day.precipitation_sum as number)} mm</td>
                        <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.precipitation_probability_max as number, 0)}%</td>
                        <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.wind_gusts_10m_max as number)} m/s</td>
                        <td className="px-2 py-1.5 text-ink-soft">{weatherCodeLabel(day.weather_code as number | null)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <SourceLine>Forecast for {siteDisplayName(site)} constituency centroid. Model output is not an official KMD warning and does not describe a flood.</SourceLine>
            </Panel>
          </section>
        </>
      )}
    </div>
  );
}
