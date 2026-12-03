import Link from "next/link";

import { Badge, PageHeader, Panel, SourceLine } from "@/components/ui/kit";
import { climateApiBase } from "@/lib/admin/backend";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;
export const metadata = { title: "Methodology and limitations" };

type PublicSummary = {
  available: boolean;
  run?: {
    id: string;
    status: string;
    engine_version: string;
    started_at: string;
    finished_at: string | null;
    summary?: { verification_status?: string; by_status?: Record<string, number> };
  };
  coverage?: {
    areas_observed?: number;
    areas_total?: number;
    cells?: number;
    sources?: string[];
    note?: string;
  } | null;
  note?: string;
};

async function readSummary(): Promise<PublicSummary | null> {
  try {
    const response = await fetch(new URL("/verification/summary", climateApiBase()), {
      headers: { accept: "application/json" },
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
    if (!response.ok) return null;
    return (await response.json()) as PublicSummary;
  } catch {
    return null;
  }
}

const PRODUCTS = [
  {
    product: "Constituency forecast (hourly and daily)",
    source: "Open-Meteo forecast API, default best-match surface",
    spatial: "Provider model grid (about 11 km for the named ECMWF/ICON surfaces), sampled at six constituency centroids. The stored record is a grid-cell value, not a station or ward value.",
    temporal: "Hourly values and daily aggregates for the forecast window",
    method: "Provider numerical weather prediction, retrieved without bias correction. Daily values are aggregates of the provider's hourly series.",
    limit:
      "A single deterministic provider is stored. There is no independent forecast ensemble or station truth in the database, so forecast skill for Nyeri is not established.",
  },
  {
    product: "Reanalysis daily series",
    source: "NASA POWER daily API (MERRA-2 based)",
    spatial: "MERRA-2 grid cell, 0.5° × 0.625°, point sample at the requested coordinate",
    temporal: "Daily",
    method: "Provider reanalysis; NCI stores the returned variables without downscaling.",
    limit:
      "This source is configured but no NASA POWER observation rows are currently stored. Its presence in the register is not evidence that it has been acquired.",
  },
  {
    product: "Rainfall, temperature, drought and agriculture indicators",
    source: "Derived by the NCI Python analytics engine from stored daily series",
    spatial: "Constituency centroid series; no interpolation to wards or farms",
    temporal: "Daily input, monthly/seasonal/annual outputs where defined",
    method:
      "Documented indicator definitions with a declared baseline (1991–2020 where the record supports it), transparent completeness and a stored engine version.",
    limit:
      "Indicators inherit the source grid's uncertainty. A complete indicator is not a ground measurement and does not resolve local microclimates.",
  },
  {
    product: "Drought and SPI",
    source: "NCI drought engine over stored rainfall",
    spatial: "Constituency centroid series",
    temporal: "Rolling accumulation windows",
    method: "Gamma-fitted SPI where the sample supports it; documented fallbacks and completeness checks.",
    limit:
      "A short or incomplete record can make a drought class unavailable. NCI reports the gap instead of forcing a class.",
  },
  {
    product: "Alerts and early warnings",
    source: "NCI rules over stored forecasts and indicators; official feeds are separate",
    spatial: "The area named on the alert, not a guarantee of uniform conditions",
    temporal: "Warning period stated on each alert",
    method:
      "Rule evaluation, reviewer approval and publication workflow. Alerts are auditable and expire.",
    limit:
      "NCI is not an official Kenya Meteorological Department product and does not issue official warnings. Alert accuracy is not claimed; verification requires subsequent evidence.",
  },
  {
    product: "Administrative boundaries and maps",
    source: "geoBoundaries KEN ADM1–ADM3",
    spatial: "Vector boundaries at the published administrative level",
    temporal: "Edition-dated, not continuously updated",
    method: "Validated geometry, topology checks and spatial joins.",
    limit: "A boundary is not a climate surface. Choropleths colour whole areas and can obscure within-area variation.",
  },
] as const;

export default async function MethodologyPage() {
  const summary = await readSummary();
  const run = summary?.run;
  const counts = run?.summary?.by_status ?? {};

  return (
    <div className="mx-auto max-w-[1080px]">
      <PageHeader
        eyebrow="Methodology"
        title="How NCI produces climate intelligence, and where it stops"
        intro="This page explains the data path, the spatial and temporal support of each product, the verification that has actually run, and the claims NCI does not make. A product page repeats the relevant limits beside its values."
        badges={
          <>
            <Badge tone="muted">Methodology v1.0.0</Badge>
            {run ? (
              <Badge tone={run.summary?.verification_status === "passed" ? "ok" : "warn"}>
                Verification {run.summary?.verification_status ?? run.status}
              </Badge>
            ) : (
              <Badge tone="muted">No verification run available</Badge>
            )}
          </>
        }
      />

      <section className="mt-8 grid gap-5 md:grid-cols-2">
        <Panel title="The production path">
          <ol className="space-y-2.5 text-[12.5px] leading-relaxed text-ink-soft">
            <li><span className="text-ink">1. Acquire.</span> A provider response is retrieved with its licence, retrieval time and source metadata. A failed request is recorded as a failure, not as an empty dataset.</li>
            <li><span className="text-ink">2. Validate.</span> Units, timestamps, coordinates, duplicates, missing values and physical ranges are checked before a row is used.</li>
            <li><span className="text-ink">3. Store.</span> Rows keep source, product, unit and observation time. Derived values keep the calculation version.</li>
            <li><span className="text-ink">4. Analyse.</span> The Python engine computes indicators against a declared baseline. The browser reads stored results; it does not calculate a climate value.</li>
            <li><span className="text-ink">5. Verify.</span> Quality, freshness, source overlap, forecast evidence, alert evidence, model monitoring and coverage are checked and stored with a run identifier.</li>
            <li><span className="text-ink">6. Publish with limits.</span> Public products disclose source, dates, resolution, method, uncertainty and known limitations.</li>
          </ol>
        </Panel>

        <Panel title="Current verification evidence" note="Read from the stored verification run, not an assertion.">
          {run ? (
            <>
              <dl className="divide-y divide-rule text-[12px]">
                {[
                  ["Last run", `${run.status} · ${run.engine_version}`],
                  ["Started", formatDateTime(run.started_at)],
                  ["Finished", run.finished_at ? formatDateTime(run.finished_at) : "not finished"],
                  ["Findings", String(run.summary?.by_status ? Object.values(run.summary.by_status).reduce((a, b) => a + b, 0) : 0)],
                  ["Pass / warning / missing", `${counts.pass ?? 0} / ${counts.warning ?? 0} / ${counts.missing ?? 0}`],
                  ["Failing checks", String(counts.fail ?? 0)],
                  [
                    "Coverage",
                    summary?.coverage
                      ? `${summary.coverage.areas_observed ?? 0} of ${summary.coverage.areas_total ?? 0} areas; ${summary.coverage.cells ?? 0} stored cells`
                      : "not available",
                  ],
                ].map(([label, value]) => (
                  <div key={label} className="flex items-start justify-between gap-4 py-2 first:pt-0 last:pb-0">
                    <dt className="text-ink-soft">{label}</dt>
                    <dd className="max-w-[60%] text-right text-ink">{value}</dd>
                  </div>
                ))}
              </dl>
              <p className="mt-3 text-[11.5px] leading-relaxed text-ink-soft">{summary?.note}</p>
            </>
          ) : (
            <div className="border border-dashed border-rule-strong bg-paper px-4 py-4">
              <p className="data-label">Unavailable</p>
              <p className="mt-1 text-[12.5px] leading-relaxed text-ink-soft">
                The public verification summary could not be read. NCI does not substitute a claim of validity for a
                missing result.
              </p>
            </div>
          )}
          <SourceLine>
            A run reports checks that executed. Missing evidence is recorded as missing and is not counted as a pass.
          </SourceLine>
        </Panel>
      </section>

      <Panel
        title="Product disclosures"
        note="Source, data and processing dates, resolution, method, uncertainty and limits for each public product family."
        className="mt-5"
      >
        <div className="space-y-4">
          {PRODUCTS.map((item) => (
            <article key={item.product} className="border-t border-rule pt-3 first:border-0 first:pt-0">
              <h3 className="text-[13.5px] font-medium text-ink">{item.product}</h3>
              <dl className="mt-2 grid gap-x-5 gap-y-1.5 text-[11.5px] leading-relaxed md:grid-cols-[130px_1fr]">
                <dt className="text-ink-faint">Source</dt>
                <dd className="text-ink-soft">{item.source}</dd>
                <dt className="text-ink-faint">Spatial support</dt>
                <dd className="text-ink-soft">{item.spatial}</dd>
                <dt className="text-ink-faint">Temporal support</dt>
                <dd className="text-ink-soft">{item.temporal}</dd>
                <dt className="text-ink-faint">Method</dt>
                <dd className="text-ink-soft">{item.method}</dd>
                <dt className="text-ink-faint">Known limitation</dt>
                <dd className="text-ink-soft">{item.limit}</dd>
              </dl>
            </article>
          ))}
        </div>
        <SourceLine>
          Data dates and processing dates are shown on each product from stored rows. This page states the method, not a
          guarantee that every product currently has a complete record.
        </SourceLine>
      </Panel>

      <section className="mt-5 grid gap-5 md:grid-cols-2">
        <Panel title="Uncertainty and confidence">
          <ul className="space-y-2 text-[12px] leading-relaxed text-ink-soft">
            <li>· Confidence is <span className="text-ink">limited</span> where one coarse grid cell and one provider are the only evidence.</li>
            <li>· Completeness is reported with each indicator. A value computed from a partial period is not presented as a complete-period value.</li>
            <li>· Missing values remain null and are shown as gaps. NCI does not fill them with zero or a regional mean.</li>
            <li>· Forecast intervals, where shown, are empirical and labelled uncalibrated. They are not official probability forecasts.</li>
            <li>· Cross-source disagreement is reported with resolution and method differences; it is not automatically treated as error in one source.</li>
            <li>· Alert verification distinguishes correct detection, false alarm, missed event and insufficient evidence. No accuracy rate is published before an adequate verified sample exists.</li>
          </ul>
        </Panel>

        <Panel title="Claims NCI does not make">
          <ul className="space-y-2 text-[12px] leading-relaxed text-ink-soft">
            <li>· NCI is not an official KMD product, forecast or warning service.</li>
            <li>· NCI is not endorsed by the County Government of Nyeri.</li>
            <li>· NCI is not scientifically validated for Nyeri. Reference tests validate arithmetic and definitions; they do not establish ground truth.</li>
            <li>· Coverage is not uniform across the county, and a constituency centroid is not a ward or farm measurement.</li>
            <li>· A published alert is not proof that the event occurred or that the warning period was correct.</li>
            <li>· No operational model is approved merely because a registry row or a monitoring report exists.</li>
          </ul>
          <div className="mt-3 flex flex-wrap gap-3">
            <Link href="/data" className="btn">Data register</Link>
            <Link href="/about" className="btn">About and authority</Link>
          </div>
        </Panel>
      </section>

      <Panel title="Verification documents" note="The detailed records behind this summary." className="mt-5">
        <ul className="grid gap-2 text-[12px] md:grid-cols-2">
          {[
            ["Data quality framework", "NCI_DATA_QUALITY_FRAMEWORK.md"],
            ["Source cross-validation", "NCI_SOURCE_CROSS_VALIDATION.md"],
            ["Forecast verification report", "NCI_FORECAST_VERIFICATION_REPORT.md"],
            ["Alert verification report", "NCI_ALERT_VERIFICATION_REPORT.md"],
            ["Data coverage report", "NCI_DATA_COVERAGE_REPORT.md"],
            ["Continuous improvement plan", "NCI_CONTINUOUS_IMPROVEMENT_PLAN.md"],
          ].map(([label, file]) => (
            <li key={file} className="flex items-baseline justify-between gap-2 border-b border-rule/60 py-1.5">
              <span className="text-ink-soft">{label}</span>
              <span className="font-mono text-[10px] text-ink-faint">docs/{file}</span>
            </li>
          ))}
        </ul>
        <SourceLine>
          Methodology and verification status are versioned with the engine. A change to a definition or a threshold
          requires a new version and a new run.
        </SourceLine>
      </Panel>
    </div>
  );
}
