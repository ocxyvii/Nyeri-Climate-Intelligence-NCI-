import Link from "next/link";

import { InsightStrip } from "@/components/insight-feed";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { formatNumber } from "@/lib/format";
import { analytics, acquisition } from "@/lib/platform-status";
import { loadCoverage, loadIndicators } from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

export default async function EnvironmentPage() {
  const [coverage, indicators] = await Promise.all([loadCoverage(), loadIndicators()]);
  const environmental = (indicators?.items ?? []).filter((item) =>
    ["vegetation", "environmental", "drought"].includes(item.category),
  );
  const environmentalCoverage = coverage.filter((row) =>
    ["vegetation", "environmental", "drought"].includes(row.category),
  );

  return (
    <div className="mx-auto max-w-[1180px]">
      <PageHeader
        eyebrow="Environmental monitoring"
        title="Environmental indicators and their actual coverage"
        intro="Vegetation, soil and terrain products registered by NCI, with their acquisition state. No satellite index, soil-moisture series or land-cover layer has been processed, so this workspace reports availability rather than inventing an environmental index."
        badges={<><Badge tone="muted">No NDVI/EVI processed</Badge><Badge tone="muted">No soil moisture</Badge></>}
      />

      <InsightStrip category="environmental" />

      <section aria-label="Environmental availability" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Registered vegetation indicators" value={String(environmental.filter((item) => item.category === "vegetation").length)} note="NDVI anomaly · status unavailable" />
        <Stat label="With stored results" value={String(environmentalCoverage.filter((row) => row.result_count > 0).length)} note="Of environmental and drought indicators" />
        <Stat label="Acquired datasets" value={String(acquisition.datasets)} note={`${acquisition.files} files · ${acquisition.checksPassed} checks passed`} />
        <Stat label="Environmental layers served" value="0" note="No raster tile service is published" />
      </section>

      <section className="mt-8 grid gap-5 lg:grid-cols-[1.2fr_1fr]">
        <Panel title="Indicator register" note="A registered indicator is a definition. Availability and status come from the analytics registry.">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] border-collapse text-left text-[12.5px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">
                  <th scope="col" className="px-2 py-2">Indicator</th>
                  <th scope="col" className="px-2 py-2">Category</th>
                  <th scope="col" className="px-2 py-2">Status</th>
                  <th scope="col" className="px-2 py-2 text-right">Stored rows</th>
                </tr>
              </thead>
              <tbody>
                {environmental.map((item) => {
                  const row = environmentalCoverage.find((entry) => entry.indicator_id === item.id);
                  return (
                    <tr key={item.id} className="border-b border-rule/70 last:border-0">
                      <th scope="row" className="px-2 py-2 font-medium text-ink">
                        {item.name}
                        <span className="mt-0.5 block max-w-md text-[11px] font-normal leading-snug text-ink-soft">{item.description}</span>
                      </th>
                      <td className="px-2 py-2 text-ink-soft">{item.category}</td>
                      <td className="px-2 py-2">
                        <Badge tone={item.status === "unavailable" ? "muted" : item.status === "experimental" ? "warn" : "ok"}>
                          {item.status.replaceAll("_", " ")}
                        </Badge>
                      </td>
                      <td className="px-2 py-2 text-right font-mono text-ink-soft">{row?.result_count ?? 0}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <SourceLine>Vegetation greenness is not crop health and not agricultural productivity. No NDVI value would be presented as yield.</SourceLine>
        </Panel>

        <div className="space-y-5">
          <Unavailable
            title="Vegetation condition is not computed"
            detail="Sentinel-2 and MODIS scene inventories do not include pixels. Cloud masking, a compositing period, a valid-pixel threshold and an NDVI/EVI baseline are all required before an anomaly could be shown."
          />
          <Unavailable
            title="Soil moisture is not computed"
            detail="ERA5-Land is not acquired (no CDS token). SoilGrids describes soil properties, not current water content, and cannot substitute for a soil-moisture series."
          />
          <Unavailable
            title="No environmental raster is served"
            detail={`A 30 m Copernicus DEM window and SoilGrids rasters are held (${formatNumber(acquisition.bytes / 1_048_576)} MiB total), but no tile service or published zonal statistic exists. The map therefore draws boundaries only.`}
          />
        </div>
      </section>

      <section className="mt-5">
        <Panel title="What would make this workspace operational" note="In dependency order.">
          <ol className="grid gap-3 text-[12.5px] leading-relaxed text-ink-soft md:grid-cols-2">
            <li className="border-l-2 border-rule pl-3">1. Acquire Sentinel-2 L2A pixels for the compositing periods and apply a documented cloud mask.</li>
            <li className="border-l-2 border-rule pl-3">2. Build NDVI/EVI composites at a stated resolution, with valid-pixel coverage per ward.</li>
            <li className="border-l-2 border-rule pl-3">3. Construct a multi-year baseline and report anomalies with their pixel coverage.</li>
            <li className="border-l-2 border-rule pl-3">4. Acquire ERA5-Land through a CDS account for soil moisture and evapotranspiration.</li>
            <li className="border-l-2 border-rule pl-3">5. Publish rasters through a tile service with a declared ramp and no-data rule.</li>
            <li className="border-l-2 border-rule pl-3">6. Validate vegetation anomalies against extension observations before any interpretation.</li>
          </ol>
          <div className="mt-4 flex flex-wrap gap-3">
            <Link href="/data" className="btn">Dataset register</Link>
            <Link href="/map" className="btn">Map layer status</Link>
            <Link href="/reports/environmental-monitoring" className="btn">Environmental monitoring report</Link>
          </div>
          <SourceLine>
            Registered indicator count: {analytics.indicatorsRegistered}. Vegetation and soil indicators are
            declared unavailable in the registry, not simply hidden here.
          </SourceLine>
        </Panel>
      </section>
    </div>
  );
}
