import Link from "next/link";

import { BarChart, ChartTable } from "@/components/charts/charts";
import { LocationPicker } from "@/components/location-picker";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { buildFieldGuidance, guidanceStatusLabel, type GuidanceStatus } from "@/lib/agriculture-guidance";
import { formatDate, formatDateTime, formatNumber, seasonSortValue, signed, siteDisplayName } from "@/lib/format";
import { loadForecast, loadLocations } from "@/lib/live";
import type { DroughtRow } from "@/lib/risk";
import { loadRisk, loadSeries, loadSites, loadSummaryByName } from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ site?: string }>;

const statusTone: Record<GuidanceStatus, "warn" | "info" | "ok" | "muted"> = {
  act: "warn",
  watch: "info",
  normal: "ok",
  unavailable: "muted",
};

const normalise = (value: string | null | undefined) =>
  (value ?? "").toLowerCase().replaceAll(/[^a-z]/g, "");

export default async function AgriculturePage({ searchParams }: { searchParams: Search }) {
  const { site: requested } = await searchParams;
  const sites = await loadSites();
  const site = requested && sites.includes(requested) ? requested : (sites[0] ?? "Kieni");
  const locations = await loadLocations();
  const liveLocation = locations.find((entry) => normalise(entry.name) === normalise(site)) ?? locations[0] ?? null;

  const [forecast, seasonal, summary, drought] = await Promise.all([
    liveLocation ? loadForecast(liveLocation.slug) : Promise.resolve(null),
    loadSeries("rainfall_seasonal_total", site, 200),
    loadSummaryByName(site),
    loadRisk<{ items: DroughtRow[] }>("/risk/drought", { site }),
  ]);

  const monthlyRow = summary.get("rainfall_monthly_total");
  const anomaly = summary.get("rainfall_anomaly");
  const spi = summary.get("spi_3");
  const seasonalItems = seasonal ? [...seasonal.items].sort((a, b) => seasonSortValue(a.period_label) - seasonSortValue(b.period_label)) : [];
  const recentSeasons = seasonalItems.slice(-12);
  const latestSeasonRow = seasonalItems[seasonalItems.length - 1] ?? null;
  const latestSeason = latestSeasonRow
    ? (() => {
        const [year, season] = latestSeasonRow.period_label.split("-");
        return { season: season ?? "Season", year: Number(year), total_mm: latestSeasonRow.value ?? 0, departure_pct: null };
      })()
    : null;
  const guidance = buildFieldGuidance({
    site,
    forecast,
    monthly: monthlyRow ? { period_label: monthlyRow.period_label, value: monthlyRow.value } : null,
    anomaly: anomaly ? { value: anomaly.value, detail: anomaly.detail } : null,
    spi: spi ? { period_label: spi.period_label, value: spi.value } : null,
    latestSeason,
  });
  const droughtRow = drought?.items?.[0];
  const seasonalPoints = recentSeasons.map((item) => {
    const [year, season] = item.period_label.split("-");
    return { label: `${season} ${year}`, value: item.value };
  });
  const daily = forecast?.daily.days ?? [];
  const soil = forecast?.hourly.variables["soil_moisture_0_to_10cm"];
  const soilValues = (soil?.values ?? []).filter((value): value is number => value !== null);
  const soilStart = soilValues[0] ?? null;
  const soilEnd = soilValues[soilValues.length - 1] ?? null;
  const rain7 = daily.reduce((sum, day) => sum + Number(day.precipitation_sum ?? 0), 0);

  return (
    <div className="mx-auto max-w-[1180px]">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          eyebrow="Farmer climate service · Nyeri County"
          title="What this week may mean for the field"
          intro={`Practical guidance for ${siteDisplayName(site)}, built from the latest stored month, the short-range forecast and NCI's experimental drought indicators. Every item shows its evidence and limits. NCI does not replace a county agricultural extension officer or an official forecast.`}
          badges={
            <>
              <Badge tone="info">Plain-language field guidance</Badge>
              <Badge tone="muted">No crop-specific advice</Badge>
              {forecast ? <Badge tone={forecast.freshness.state === "stale" ? "warn" : "ok"}>Forecast · {forecast.freshness.label}</Badge> : <Badge tone="stop">No forecast stored</Badge>}
            </>
          }
        />
        <div className="no-print w-full sm:w-auto">
          <LocationPicker sites={sites} value={site} />
        </div>
      </div>

      <section aria-label="Field service status" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-5">
        <Stat
          label="Latest stored month"
          value={monthlyRow ? formatNumber(monthlyRow.value, 1) : "—"}
          unit="mm"
          note={monthlyRow ? `${monthlyRow.period_label} · latest complete month` : "No stored monthly value"}
          tone="water"
        />
        <Stat
          label="Monthly departure"
          value={anomaly ? signed((anomaly.detail?.percent_departure as number | undefined) ?? null, 1, "%") : "—"}
          note={anomaly ? "Against the point's 1991–2020 mean" : "No anomaly stored"}
        />
        <Stat
          label="Rain next 7 days"
          value={forecast ? formatNumber(rain7, 1) : "—"}
          unit="mm"
          note={forecast ? `Model run to ${formatDate(forecast.run.valid_to)}` : "No live forecast"}
          tone="water"
        />
        <Stat
          label="SPI-3 (experimental)"
          value={spi ? formatNumber(spi.value, 2) : "—"}
          note={spi ? "Precipitation only · not agricultural drought" : "No SPI stored"}
        />
        <Stat
          label="Surface soil moisture"
          value={soilStart === null || soilEnd === null ? "—" : `${formatNumber(soilStart, 2)} → ${formatNumber(soilEnd, 2)}`}
          unit="m³/m³"
          note="Modelled 0–10 cm layer · not a measurement"
        />
      </section>

      <section aria-label="Field decisions" className="mt-8">
        <Panel
          title="Field decisions this week"
          note="These are deterministic readings of stored data, not a crop model. Read the evidence and validity under each answer before acting."
          action={<Link href="/crops" className="font-mono text-[10px] uppercase tracking-[0.08em] text-brand underline underline-offset-2">Crop requirements</Link>}
        >
          {!forecast && !monthlyRow ? (
            <Unavailable
              title="No field guidance can be built"
              detail="Neither a live forecast nor a stored monthly rainfall value is available. NCI does not fill the gap with a generic seasonal statement."
            />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {guidance.map((item) => (
                <article key={item.id} className="border border-rule p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <h3 className="max-w-[34ch] text-[13.5px] font-medium leading-snug text-ink">{item.question}</h3>
                    <Badge tone={statusTone[item.status]}>{guidanceStatusLabel[item.status]}</Badge>
                  </div>
                  <p className="mt-2 text-[12.5px] leading-relaxed text-ink">{item.answer}</p>
                  {item.action ? (
                    <p className="mt-2 border-l-2 border-brand/50 pl-2.5 text-[12px] leading-relaxed text-ink-soft">
                      <span className="font-medium text-ink">What to consider: </span>{item.action}
                    </p>
                  ) : null}
                  <details className="mt-3 border-t border-rule pt-2">
                    <summary className="cursor-pointer font-mono text-[10px] uppercase tracking-[0.08em] text-ink-soft">
                      Evidence, validity and limits
                    </summary>
                    <ul className="mt-2 space-y-1 text-[11px] leading-relaxed text-ink-soft">
                      {item.evidence.map((line) => <li key={line}>· {line}</li>)}
                    </ul>
                    <p className="mt-2 font-mono text-[9.5px] uppercase tracking-[0.06em] text-ink-faint">Valid: {item.validity}</p>
                    <ul className="mt-1.5 space-y-1 text-[10.5px] leading-relaxed text-ink-faint">
                      {item.limitations.map((line) => <li key={line}>· {line}</li>)}
                    </ul>
                    <p className="mt-2 text-[10px] text-ink-faint">Source: {item.source}</p>
                  </details>
                </article>
              ))}
            </div>
          )}
          <SourceLine>
            No recommendation here is a crop-specific instruction. NCI holds no verified crop stage, variety, ward crop area or local pest observation, and does not issue planting, spraying or fertiliser advice.
          </SourceLine>
        </Panel>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-[1.25fr_1fr]">
        <Panel title="Expected rainfall · next seven days" note="Daily model totals from the same run used above. A day is not a farm and a forecast is not an observation.">
          {daily.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[580px] border-collapse text-left text-[12px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                    <th scope="col" className="px-2 py-2">Day</th>
                    <th scope="col" className="px-2 py-2 text-right">Rain</th>
                    <th scope="col" className="px-2 py-2 text-right">Chance</th>
                    <th scope="col" className="px-2 py-2 text-right">Min</th>
                    <th scope="col" className="px-2 py-2 text-right">Max</th>
                    <th scope="col" className="px-2 py-2 text-right">ET₀</th>
                  </tr>
                </thead>
                <tbody>
                  {daily.map((day) => (
                    <tr key={String(day.date)} className="border-b border-rule/60 last:border-0">
                      <th scope="row" className="whitespace-nowrap px-2 py-1.5 font-mono text-[11px] font-normal text-ink-soft">{formatDate(String(day.date))}</th>
                      <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(day.precipitation_sum as number, 1)} mm</td>
                      <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.precipitation_probability_max as number, 0)}%</td>
                      <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.temperature_2m_min as number, 1)} °C</td>
                      <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(day.temperature_2m_max as number, 1)} °C</td>
                      <td className="px-2 py-1.5 text-right font-mono text-ink-soft">{formatNumber(day.et0_fao_evapotranspiration_sum as number, 1)} mm</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Unavailable title="No daily forecast values" detail="The live service returned no seven-day daily values for this point. No replacement values are drawn." />
          )}
          <SourceLine>
            {forecast ? `${forecast.provider} · ${forecast.model} · issued ${formatDateTime(forecast.run.generated_at)} · ${forecast.spatial_resolution}.` : "No forecast run stored."}{" "}
            ET₀ is reference evapotranspiration, not crop water use.
          </SourceLine>
        </Panel>

        <Panel title="Soil moisture in this run" note="The forecast carries a modelled 0–10 cm surface-layer value. It is not a soil test and not a root-zone measurement.">
          {soil ? (
            <>
              <dl className="divide-y divide-rule text-[12.5px]">
                <div className="flex items-baseline justify-between gap-3 py-2 first:pt-0"><dt className="text-ink-soft">Start of run</dt><dd className="font-mono text-ink">{soilStart === null ? "—" : `${formatNumber(soilStart, 3)} ${soil.unit}`}</dd></div>
                <div className="flex items-baseline justify-between gap-3 py-2"><dt className="text-ink-soft">End of 72-hour run</dt><dd className="font-mono text-ink">{soilEnd === null ? "—" : `${formatNumber(soilEnd, 3)} ${soil.unit}`}</dd></div>
                <div className="flex items-baseline justify-between gap-3 py-2"><dt className="text-ink-soft">Change</dt><dd className="font-mono text-ink">{soilStart === null || soilEnd === null ? "—" : signed(soilEnd - soilStart, 3)}</dd></div>
              </dl>
              <p className="mt-3 text-[12px] leading-relaxed text-ink-soft">
                A falling surface value alongside little forecast rain is a reason to check your own field by hand. It is not a reason to apply a fixed irrigation amount.
              </p>
            </>
          ) : (
            <Unavailable title="No modelled soil-moisture values" detail="This provider run does not include the soil-moisture variable. No soil-moisture value is inferred from rainfall." />
          )}
          <SourceLine>Modelled forecast variable, 0–10 cm. No ERA5-Land, gauge or field sensor series is held.</SourceLine>
        </Panel>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-[1.3fr_1fr]">
        <Panel title="Seasonal rainfall · last 12 seasons" note="Calendar MAM and OND windows. Onset and cessation are not observed, so a season's length may differ from the actual growing window.">
          {seasonalPoints.length > 0 ? (
            <>
              <BarChart points={seasonalPoints} unit="mm" ariaLabel={`Seasonal rainfall totals at ${site}`} color="var(--positive)" />
              <ChartTable points={seasonalPoints} unit="mm" label="season" />
            </>
          ) : (
            <Unavailable title="No seasonal series" detail="The analytics service returned no stored seasonal rainfall series. No seasonal value is drawn." />
          )}
          <SourceLine>{seasonal?.indicator.limitations[0] ?? "Seasonal values are stored reanalysis aggregates, not farm measurements."}</SourceLine>
        </Panel>

        <Panel title="Agricultural drought evidence" note="NCI's drought index is precipitation-only. It is not an agricultural drought declaration.">
          <dl className="space-y-2.5 text-[12.5px]">
            <div className="flex justify-between gap-3"><dt className="text-ink-soft">SPI-3</dt><dd className="font-mono text-ink">{spi ? formatNumber(spi.value, 2) : "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-ink-soft">SPI-6</dt><dd className="font-mono text-ink">{droughtRow ? formatNumber(droughtRow.spi_6, 2) : "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-ink-soft">SPI-12</dt><dd className="font-mono text-ink">{droughtRow ? formatNumber(droughtRow.spi_12, 2) : "—"}</dd></div>
            <div className="flex justify-between gap-3 border-t border-rule pt-2"><dt className="text-ink-soft">Agricultural drought</dt><dd className="font-mono text-[11px] uppercase text-ink-soft">{droughtRow?.agricultural_status.replaceAll("_", " ") ?? "not assessed"}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-ink-soft">Hydrological drought</dt><dd className="font-mono text-[11px] uppercase text-ink-soft">{droughtRow?.hydrological_status.replaceAll("_", " ") ?? "not assessed"}</dd></div>
          </dl>
          <p className="mt-3 text-[11.5px] leading-relaxed text-ink-soft">
            {droughtRow?.evidence.reasons?.join("; ") ?? "No rule fired for this period. Agricultural drought needs soil moisture, crop stage and water-balance evidence that NCI does not hold."}
          </p>
          <Link href="/drought" className="mt-3 inline-block font-mono text-[10.5px] uppercase tracking-[0.08em] text-brand underline underline-offset-2">Open drought evidence</Link>
        </Panel>
      </section>

      <section className="mt-5 grid gap-5 md:grid-cols-2">
        <Panel title="What is not assessed" note="The limits are part of the service, not a footnote.">
          <ul className="space-y-2 text-[12px] leading-relaxed text-ink-soft">
            <li>· <span className="text-ink">Vegetation health:</span> no NDVI/EVI pixels or anomaly series are processed.</li>
            <li>· <span className="text-ink">Crop condition:</span> no crop stage, variety, area or local pest observation is held.</li>
            <li>· <span className="text-ink">Soil water:</span> only a modelled 0–10 cm forecast layer; no measured root-zone moisture.</li>
            <li>· <span className="text-ink">Seasonal outlook:</span> no seasonal forecast is integrated; the seasonal chart is a historical record.</li>
            <li>· <span className="text-ink">Official advisory:</span> no KMD warning or county extension advisory feed is integrated.</li>
          </ul>
        </Panel>
        <Panel title="Use a crop reference, not a crop instruction" note="Requirements can inform a conversation with an extension officer; they cannot diagnose your field.">
          <p className="text-[12.5px] leading-relaxed text-ink-soft">
            Coffee, tea, maize, beans, Irish potato, horticultural vegetables and dairy fodder each have different water, temperature and soil requirements. NCI now publishes those requirements with sources.
          </p>
          <p className="mt-2 text-[12.5px] leading-relaxed text-ink-soft">
            It does not know which crop is in your ward, which variety you planted or what growth stage it has reached, so it will not turn this week&apos;s forecast into a crop-specific warning.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link href="/crops" className="btn btn-primary">Crop requirements</Link>
            <Link href="/reports/agricultural-bulletin" className="btn">Agricultural bulletin</Link>
          </div>
        </Panel>
      </section>
    </div>
  );
}
