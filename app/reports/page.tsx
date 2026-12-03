import Link from "next/link";

import { Badge, PageHeader, Panel, SourceLine } from "@/components/ui/kit";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";

const REPORTS = [
  {
    slug: "climate-overview",
    title: "County climate overview",
    detail: "Latest rainfall, temperature, anomaly and SPI for a selected monitoring point, with coverage and limits.",
    includes: ["Key indicator table", "Rainfall chart", "Source register", "Limitations"],
  },
  {
    slug: "rainfall",
    title: "Rainfall report",
    detail: "Monthly, seasonal and annual rainfall, anomaly and extreme-day statistics against the 1991–2020 baseline.",
    includes: ["60-month series", "Seasonal table", "Extremes", "Trend evidence"],
  },
  {
    slug: "drought",
    title: "Drought monitoring report",
    detail: "SPI-3/6/12, persistence, classification and the explicit statement of what was not assessed.",
    includes: ["SPI series", "Persistence", "McKee classification", "Data gaps"],
  },
  {
    slug: "data-quality",
    title: "Data availability and quality report",
    detail: "Dataset acquisition state, indicator coverage, freshness and failed runs for the county record.",
    includes: ["Acquisition table", "Coverage by indicator", "Freshness", "Provenance"],
  },
] as const;

export default function ReportsPage() {
  return (
    <div className="mx-auto max-w-[1100px]">
      <PageHeader
        eyebrow="Reports and exports"
        title="Briefs generated from stored results"
        intro="Each report is assembled server-side from the same values shown in the workspaces, with its period, sources, completeness and limitations. There are no sample charts or placeholder findings. Use print / save as PDF for a shareable copy."
        badges={<><Badge tone="info">Real data only</Badge><Badge tone="muted">Print to PDF</Badge></>}
      />

      <section className="mt-8 grid gap-5 md:grid-cols-2">
        {REPORTS.map((report) => (
          <Panel key={report.slug} title={report.title} note={report.detail}>
            <ul className="flex flex-wrap gap-1.5">
              {report.includes.map((item) => (
                <li key={item} className="border border-rule px-1.5 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.06em] text-ink-soft">
                  {item}
                </li>
              ))}
            </ul>
            <Link
              href={`/reports/${report.slug}`}
              className="btn btn-primary mt-4"
            >
              Open report
            </Link>
          </Panel>
        ))}
      </section>

      <section className="mt-5 grid gap-5 md:grid-cols-2">
        <Panel title="Data exports" note="CSV and GeoJSON generated from stored results and validated geometry.">
          <ul className="space-y-2 text-[12.5px]">
            <li><a className="text-brand underline underline-offset-2" href="/api/export/series?indicator=rainfall_monthly_total&site=Kieni&limit=120">Monthly rainfall CSV</a></li>
            <li><a className="text-brand underline underline-offset-2" href="/api/export/series?indicator=temperature_mean_monthly&site=Kieni&limit=120">Monthly temperature CSV</a></li>
            <li><a className="text-brand underline underline-offset-2" href="/api/export/series?indicator=spi_3&site=Kieni&limit=120">SPI-3 CSV (experimental)</a></li>
            <li><a className="text-brand underline underline-offset-2" href="/api/export/areas?level=ward">Ward boundaries GeoJSON</a></li>
          </ul>
          <SourceLine>
            GeoTIFF, NetCDF and Parquet are not offered: no raster time-series storage or authorised export
            pipeline exists. Restricted source files are never downloadable.
          </SourceLine>
        </Panel>

        <Panel title="Report integrity" note="What every generated brief carries.">
          <ul className="space-y-1.5 text-[12px] leading-relaxed text-ink-soft">
            <li>· Geographic area and monitoring point</li>
            <li>· Reporting period and generation time (Africa/Nairobi)</li>
            <li>· Dataset, indicator status, unit and completeness</li>
            <li>· Baseline key and methodology reference</li>
            <li>· Key findings limited to the stored values</li>
            <li>· Limitations and data gaps</li>
            <li>· NCI attribution and non-official status</li>
          </ul>
          <SourceLine>Reports are marked with the generating engine version where the underlying result records one.</SourceLine>
        </Panel>
      </section>

      <p className="mt-6 font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">
        Page generated {formatDateTime(new Date().toISOString())} · values are those stored at generation time
      </p>
    </div>
  );
}
