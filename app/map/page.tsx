import Link from "next/link";

import { NyeriMap } from "@/components/nyeri-map";
import { Badge, PageHeader, Panel, SourceLine } from "@/components/ui/kit";
import { formatNumber } from "@/lib/format";
import { loadSubcounties } from "@/lib/geo-server";
import { loadForecast, loadLocations } from "@/lib/live";
import { geography, risk } from "@/lib/platform-status";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type LayerRow = {
  name: string;
  status: "available" | "not served" | "no data" | "not integrated";
  detail: string;
  source: string;
};

const LAYERS: LayerRow[] = [
  {
    name: "County, constituency and ward boundaries",
    status: "available",
    detail: "37 validated features, generalised to 60 m for display. Click a ward for its name, measured area and parent-overlap share.",
    source: "geoBoundaries gbOpen 2026-11-02 · CC BY 4.0",
  },
  {
    name: "Administrative sub-counties",
    status: "no data",
    detail:
      "Eight records exist (Kieni East, Kieni West, Mathira East, Mathira West, Tetu, Mukurwe-ini, Nyeri Town, Othaya) with their ward memberships. Their boundaries are withheld: a union of the source's wards would overlap neighbouring constituencies, so no polygon is drawn.",
    source: "Nyeri administrative structure baseline 2026-12-03 · geometry withheld",
  },
  {
    name: "Live forecast monitoring points",
    status: "available",
    detail:
      "Six constituency centroids carry the current model forecast. Selecting a marker shows its temperature and 24-hour rainfall; the marker is a point, not a ward measurement.",
    source: "Open-Meteo numerical forecast · provider grid cell",
  },
  {
    name: "Rainfall and temperature surfaces",
    status: "not served",
    detail: "Six point extractions of two MERRA-2 grid cells. There is no continuous surface and no raster tile service, so drawing a county-wide colour wash would invent precision.",
    source: "NASA POWER daily · point values only",
  },
  {
    name: "Elevation and terrain",
    status: "not served",
    detail: "A 30.92 m Copernicus DEM window is held and a ward elevation product exists in the processing record, but no published tile or zonal layer is registered in the map service.",
    source: "Copernicus DEM GLO-30",
  },
  {
    name: "Vegetation indices",
    status: "no data",
    detail: "Sentinel-2 scenes are inventoried, but no pixels, cloud mask or NDVI composite has been produced.",
    source: "Sentinel-2 L2A inventory",
  },
  {
    name: "Soil moisture",
    status: "no data",
    detail: "ERA5-Land is not acquired, so no current soil-moisture field exists.",
    source: "ERA5-Land · not acquired",
  },
  {
    name: "Land cover",
    status: "no data",
    detail: "ESA WorldCover was deferred during acquisition. No categorical land-cover layer is held.",
    source: "ESA WorldCover · not acquired",
  },
  {
    name: "Drought and hazard footprints",
    status: "not served",
    detail: "Drought is calculated per monitoring point and per month. No polygon footprint has been derived, so no hazard shading is drawn.",
    source: "NCI risk engine",
  },
  {
    name: "Warning coverage",
    status: "not integrated",
    detail: "No KMD warning feed exists and no NCI alert is active, so there is no warning polygon to display.",
    source: "—",
  },
  {
    name: "Basemap",
    status: "available",
    detail: "OpenStreetMap raster tiles for orientation only. The basemap is not a climate dataset.",
    source: "© OpenStreetMap contributors",
  },
];

const statusTone: Record<LayerRow["status"], "ok" | "warn" | "muted" | "stop"> = {
  available: "ok",
  "not served": "warn",
  "no data": "muted",
  "not integrated": "muted",
};

export default async function MapPage() {
  const [{ items: subcounties, error: subcountyError }, locations] = await Promise.all([
    loadSubcounties(),
    loadLocations(),
  ]);
  const forecasts = await Promise.all(locations.map((location) => loadForecast(location.slug)));
  const markers = locations.map((location, index) => {
    const forecast = forecasts[index];
    const temperature = forecast?.hourly.variables["temperature_2m"]?.values[0] ?? null;
    const rain = forecast?.hourly.variables["precipitation"]?.values
      .slice(0, 24)
      .reduce<number>((sum, value) => sum + (value ?? 0), 0) ?? null;
    return {
      id: location.slug,
      label: location.display_name ?? location.name,
      detail: forecast
        ? `${formatNumber(temperature)} °C at the next hourly step · ${formatNumber(rain)} mm rain in the next 24 h · ${
            forecast.freshness.age_minutes === null
              ? `retrieved ${forecast.freshness.latest_data_at ?? "at an unrecorded time"}`
              : `retrieved ${formatNumber(forecast.freshness.age_minutes, 0)} min before build`
          }`
        : "No live forecast is stored for this monitoring point.",
      latitude: location.latitude,
      longitude: location.longitude,
    };
  });

  return (
    <div className="mx-auto max-w-[1240px]">
      <PageHeader
        eyebrow="Interactive climate map"
        title="Nyeri County, with only the layers that exist"
        intro="Administrative boundaries are served from the validated geographic database. No climate raster is drawn: the climate record exists at six monitoring points, and a county-wide colour surface from those points would misstate spatial precision."
        badges={
          <>
            <Badge tone="ok">Boundaries available</Badge>
            <Badge tone="info">Forecast points available</Badge>
            <Badge tone="warn">No climate raster served</Badge>
          </>
        }
      />

      <div className="mt-6 grid gap-5 xl:grid-cols-[1.75fr_1fr]">
        <div className="card overflow-hidden">
          <NyeriMap heightClass="h-[420px] w-full md:h-[600px]" markers={markers} />
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-rule px-4 py-2 font-mono text-[10px] text-ink-faint">
            <span>Storage EPSG:4326 · metric EPSG:32737 · MapLibre GL JS</span>
            <span>Six forecast points · no climate raster surface</span>
          </div>
        </div>

        <div className="space-y-5">
          <Panel title="Layer register" note="Every layer states its status, source and why it is or is not drawn.">
            <ul className="divide-y divide-rule">
              {LAYERS.map((layer) => (
                <li key={layer.name} className="py-3 first:pt-0 last:pb-0">
                  <div className="flex items-start justify-between gap-3">
                    <p className="text-[12.5px] font-medium text-ink">{layer.name}</p>
                    <Badge tone={statusTone[layer.status]}>{layer.status}</Badge>
                  </div>
                  <p className="mt-1 text-[11.5px] leading-relaxed text-ink-soft">{layer.detail}</p>
                  <p className="mt-1 font-mono text-[10px] text-ink-faint">{layer.source}</p>
                </li>
              ))}
            </ul>
          </Panel>

          <Panel title="Time, export and selection" note="What this map supports, and what it deliberately does not.">
            <p className="text-[12px] leading-relaxed text-ink-soft">
              Use the map search to find a boundary, the layer checkboxes to show or hide levels, and the ward
              fill slider to control opacity. Clicking a boundary or a forecast marker opens its details.
              There is no time slider because no time-enabled climate layer is published; adding one over a
              boundary-only map would imply a surface NCI does not hold.
            </p>
            <a
              href="/api/export/areas?level=ward"
              download
              className="mt-3 inline-block font-mono text-[10.5px] uppercase tracking-[0.08em] text-brand underline underline-offset-2"
            >
              Export ward boundaries (GeoJSON)
            </a>
          </Panel>

          <Panel title="Selecting an area" note="What a ward selection can and cannot return.">
            <p className="text-[12px] leading-relaxed text-ink-soft">
              A selected ward reports its boundary name, measured area in UTM 37S and its overlap share with
              the parent constituency. Climate indicators are <span className="text-ink">not</span> attached
              to a ward, because the underlying extraction is a grid-cell point. A value labelled with a ward
              name would imply a measurement NCI does not have.
            </p>
            <SourceLine>
              Ward boundaries cover {formatNumber(geography.wardCoveragePct)}% of the county area;{" "}
              {geography.uncoveredKm2} km² at the county edge are uncovered. Seven ward-to-constituency
              assignments agree on less than 95% of area and are flagged, not smoothed.
            </SourceLine>
          </Panel>

          <Panel title="Map evidence" note="Static facts from the validated geography.">
            <dl className="grid grid-cols-2 gap-3 text-[12px]">
              <div>
                <dt className="data-label">County area</dt>
                <dd className="mt-0.5 font-mono text-ink">{formatNumber(geography.countyAreaKm2)} km²</dd>
              </div>
              <div>
                <dt className="data-label">Wards</dt>
                <dd className="mt-0.5 font-mono text-ink">{geography.wards}</dd>
              </div>
              <div>
                <dt className="data-label">Constituencies</dt>
                <dd className="mt-0.5 font-mono text-ink">{geography.constituencies}</dd>
              </div>
              <div>
                <dt className="data-label">Monitoring points</dt>
                <dd className="mt-0.5 font-mono text-ink">{risk.hazardAssessments / 7}</dd>
              </div>
            </dl>
            <SourceLine>
              Six points share {risk.distinctSeries} distinct daily rainfall series, so the point network is
              not six independent observations.
            </SourceLine>
            <Link href="/data" className="mt-3 inline-block font-mono text-[10.5px] uppercase tracking-[0.08em] text-brand underline underline-offset-2">
              Geographic data record
            </Link>
          </Panel>
        </div>
      </div>

      <section aria-label="Administrative sub-counties" className="mt-5">
        <Panel
          title="Administrative sub-counties"
          note="Eight administrative sub-counties are registered and mapped to their electoral wards. Their boundaries are withheld because the source constituency and ward editions do not align; the records, parent context and ward membership remain authoritative for search and selection."
          action={
            <Link href="/search" className="font-mono text-[10px] uppercase tracking-[0.1em] text-brand underline underline-offset-2">
              Search a place
            </Link>
          }
        >
          {subcountyError ? (
            <p className="border border-dashed border-rule-strong bg-paper px-4 py-3 text-[12px] leading-relaxed text-ink-soft">
              The sub-county register could not be read: {subcountyError} No list is inferred from ward names.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[680px] border-collapse text-left text-[12px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                    <th scope="col" className="px-2 py-2">Sub-county</th>
                    <th scope="col" className="px-2 py-2">Official name</th>
                    <th scope="col" className="px-2 py-2">Constituency</th>
                    <th scope="col" className="px-2 py-2">Electoral wards</th>
                    <th scope="col" className="px-2 py-2">Boundary</th>
                  </tr>
                </thead>
                <tbody>
                  {subcounties.map((row) => (
                    <tr key={row.id} className="border-b border-rule/60 align-top last:border-0">
                      <th scope="row" className="px-2 py-2 font-medium text-ink">{row.display_name}</th>
                      <td className="px-2 py-2 text-ink-soft">{row.official_name}</td>
                      <td className="px-2 py-2 text-ink-soft">{row.constituency_names ?? "—"}</td>
                      <td className="px-2 py-2 text-ink-soft">
                        {(row.wards ?? []).map((ward) => ward.name).join(", ") || "—"}
                      </td>
                      <td className="px-2 py-2">
                        <Badge tone="muted">withheld</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <SourceLine>
            Kieni East and Kieni West are separate sub-counties inside Kieni constituency; Mathira East
            and Mathira West are separate inside Mathira. A sub-county is an administrative unit, a
            constituency is an electoral unit, and a ward is an electoral unit — the table keeps both
            parent relationships rather than merging them.
          </SourceLine>
        </Panel>
      </section>
    </div>
  );
}
