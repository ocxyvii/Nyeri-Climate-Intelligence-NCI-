import Link from "next/link";

import { Badge, PageHeader, Panel, SourceLine } from "@/components/ui/kit";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";

const REPORTS = [
  {
    slug: "daily-weather",
    group: "core",
    title: "Daily county weather summary",
    detail: "Today's forecast conditions, rainfall chance and the next 24 hours for one monitoring point.",
    includes: ["Today max/min", "Rain chance", "24-hour rainfall", "Model provenance"],
  },
  {
    slug: "weekly-climate",
    group: "core",
    title: "Weekly climate summary",
    detail: "Seven-day rainfall forecast and the latest stored monthly context, with the daily-observation gap stated.",
    includes: ["Seven-day table", "Monthly context", "Completeness", "Limitations"],
  },
  {
    slug: "rainfall",
    group: "core",
    title: "Monthly rainfall report",
    detail: "Monthly, seasonal and annual rainfall, anomaly and extreme-day statistics against the 1991–2020 baseline.",
    includes: ["60-month series", "Seasonal table", "Extremes", "Trend evidence"],
  },
  {
    slug: "agricultural-bulletin",
    group: "core",
    title: "Agricultural climate bulletin",
    detail: "Rainfall, dry-run and modelled soil-moisture guidance for a monitoring point, without crop-specific advice.",
    includes: ["Field guidance", "Season record", "Evidence and limits", "No crop advice"],
  },
  {
    slug: "drought",
    group: "core",
    title: "Drought monitoring report",
    detail: "SPI-3/6/12, persistence, classification and the explicit statement of what was not assessed.",
    includes: ["SPI series", "Persistence", "McKee classification", "Data gaps"],
  },
  {
    slug: "heavy-rainfall",
    group: "core",
    title: "Heavy rainfall monitoring report",
    detail: "Short-range accumulation and intensity, explicitly separated from flood forecasting.",
    includes: ["24/72-hour totals", "Peak hour", "Seven-day table", "No flood forecast"],
  },
  {
    slug: "seasonal-climate",
    group: "core",
    title: "Seasonal climate summary",
    detail: "Stored MAM and OND totals and trend evidence, with the absence of a seasonal outlook stated.",
    includes: ["12 seasons", "Mean", "Trend", "No outlook"],
  },
  {
    slug: "environmental-monitoring",
    group: "core",
    title: "Environmental monitoring report",
    detail: "Temperature anomaly, dataset state and the vegetation and soil-water indicators that are unavailable.",
    includes: ["Temperature", "Dataset state", "Unavailable indices", "Data gaps"],
  },
  {
    slug: "climate-overview",
    group: "additional",
    title: "County climate overview",
    detail: "Latest rainfall, temperature, anomaly and SPI for a selected monitoring point, with coverage and limits.",
    includes: ["Key indicator table", "Rainfall chart", "Source register", "Limitations"],
  },
  {
    slug: "data-quality",
    group: "additional",
    title: "Data availability and quality report",
    detail: "Dataset acquisition state, indicator coverage, freshness and failed runs for the county record.",
    includes: ["Acquisition table", "Coverage by indicator", "Freshness", "Provenance"],
  },
] as const;

const CORE_REPORTS = REPORTS.filter((report) => report.group === "core");
const ADDITIONAL_REPORTS = REPORTS.filter((report) => report.group === "additional");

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
        {CORE_REPORTS.map((report) => (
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

      <section className="mt-5">
        <Panel title="Additional briefs" note="Longer views retained for analysts.">
          <div className="grid gap-3 md:grid-cols-2">
            {ADDITIONAL_REPORTS.map((report) => (
              <div key={report.slug} className="border border-rule p-3">
                <p className="text-[13px] font-medium text-ink">{report.title}</p>
                <p className="mt-1 text-[11.5px] leading-relaxed text-ink-soft">{report.detail}</p>
                <Link href={`/reports/${report.slug}`} className="mt-2 inline-block font-mono text-[10px] uppercase tracking-[0.08em] text-brand underline underline-offset-2">Open report</Link>
              </div>
            ))}
          </div>
        </Panel>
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
