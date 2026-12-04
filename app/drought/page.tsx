import { ChartTable, LineChart } from "@/components/charts/charts";
import { LocationPicker } from "@/components/location-picker";
import { InsightStrip } from "@/components/insight-feed";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { formatNumber, signed } from "@/lib/format";
import type { DroughtRow } from "@/lib/risk";
import { loadRisk, loadSeries, loadSites } from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ site?: string }>;

const MCKEE = [
  ["≥ 2.00", "extremely wet"],
  ["1.50 to 1.99", "severely wet"],
  ["1.00 to 1.49", "moderately wet"],
  ["−0.99 to 0.99", "near normal"],
  ["−1.00 to −1.49", "moderately dry"],
  ["−1.50 to −1.99", "severely dry"],
  ["≤ −2.00", "extremely dry"],
] as const;

export default async function DroughtPage({ searchParams }: { searchParams: Search }) {
  const { site: requested } = await searchParams;
  const sites = await loadSites();
  const site = requested && sites.includes(requested) ? requested : (sites[0] ?? "Kieni");

  const [drought, spi3, spi6, spi12] = await Promise.all([
    loadRisk<{ items: DroughtRow[]; note: string }>("/risk/drought", { site }),
    loadSeries("spi_3", site, 48),
    loadSeries("spi_6", site, 36),
    loadSeries("spi_12", site, 36),
  ]);

  const row = drought?.items?.[0];
  const points = (series: typeof spi3) =>
    series ? [...series.items].reverse().map((item) => ({ label: item.period_label, value: item.value })) : [];

  return (
    <div className="mx-auto max-w-[1180px]">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          eyebrow="Drought monitoring"
          title="Meteorological drought, stated precisely"
          intro="SPI measures a precipitation deficit against the same calendar month in 1991–2020. It is not an impact assessment: NCI does not declare agricultural or hydrological drought, and no drought warning is issued from a stale record."
          badges={<><Badge tone="warn">Experimental indicator</Badge><Badge tone="muted">Meteorological only</Badge></>}
        />
        <div className="no-print w-full sm:w-auto">
          <LocationPicker sites={sites} value={site} />
        </div>
      </div>

      <InsightStrip category="drought" site={site} />

      {!row ? (
        <div className="mt-8">
          <Unavailable
            title="No drought record stored"
            detail="The risk engine calculates SPI, persistence and status over the validated rainfall series. No substituted drought class is shown."
          />
        </div>
      ) : (
        <>
          <section aria-label="Drought status" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-5">
            <Stat label={`SPI-3 · ${row.period_label}`} value={formatNumber(row.spi_3, 2)} note={String(row.evidence.classes?.["3"] ?? "no class")} />
            <Stat label="SPI-6" value={formatNumber(row.spi_6, 2)} note={String(row.evidence.classes?.["6"] ?? "no class")} />
            <Stat label="SPI-12" value={formatNumber(row.spi_12, 2)} note={String(row.evidence.classes?.["12"] ?? "no class")} />
            <Stat label="Persistence" value={formatNumber(row.persistence_months, 0)} unit="months" note="Consecutive months with SPI-3 ≤ −1.00" tone={row.persistence_months > 0 ? "warning" : undefined} />
            <Stat label="3-month change" value={signed(row.change_3m, 2)} note="Change in SPI-3 over three months" />
          </section>

          <section className="mt-8 grid gap-5 lg:grid-cols-[1.5fr_1fr]">
            <Panel title="SPI-3 · last 48 months" note="Zero is the long-term normal. Bars and lines are not used to imply severity beyond the observed value.">
              <LineChart points={points(spi3)} unit="SD" zeroLine ariaLabel={`SPI-3 at ${site}`} />
              <ChartTable points={points(spi3)} unit="SPI" label="month" />
              <SourceLine>
                {spi3?.indicator.reference ?? "McKee, Doesken & Kleist (1993)."} · {spi3?.indicator.spatial_resolution ?? ""}
              </SourceLine>
            </Panel>

            <Panel title="Current assessment" note="The stored rule evaluation, including what was not assessed.">
              <dl className="space-y-3 text-[12.5px]">
                <div className="flex items-start justify-between gap-3">
                  <dt className="text-ink-soft">Meteorological class</dt>
                  <dd className="text-right font-mono text-ink">{row.drought_class}</dd>
                </div>
                <div className="flex items-start justify-between gap-3">
                  <dt className="text-ink-soft">Agricultural drought</dt>
                  <dd className="text-right font-mono text-[11px] uppercase text-ink-soft">{row.agricultural_status.replaceAll("_", " ")}</dd>
                </div>
                <div className="flex items-start justify-between gap-3">
                  <dt className="text-ink-soft">Hydrological drought</dt>
                  <dd className="text-right font-mono text-[11px] uppercase text-ink-soft">{row.hydrological_status.replaceAll("_", " ")}</dd>
                </div>
                <div className="flex items-start justify-between gap-3">
                  <dt className="text-ink-soft">Review required</dt>
                  <dd className="text-right font-mono text-[11px] uppercase text-ink">{row.review_required ? "yes" : "no"}</dd>
                </div>
              </dl>
              <div className="mt-3 border-t border-rule pt-3 text-[11.5px] leading-relaxed text-ink-soft">
                {row.evidence.reasons?.length ? row.evidence.reasons.join("; ") : "No rule fired for this period."}
              </div>
              <SourceLine>
                Confidence: limited. Coarse reanalysis grid cell; SPI not validated against an operational
                product. Agricultural and hydrological status require soil moisture, crop and flow data that
                NCI does not hold.
              </SourceLine>
            </Panel>
          </section>

          <section className="mt-5 grid gap-5 lg:grid-cols-2">
            <Panel title="Longer accumulation" note="SPI-6 and SPI-12 respond more slowly. A 12-month deficit is still precipitation-only.">
              <div className="space-y-5">
                <div>
                  <p className="data-label mb-1">SPI-6</p>
                  <LineChart points={points(spi6)} unit="SD" zeroLine ariaLabel={`SPI-6 at ${site}`} height={130} />
                </div>
                <div>
                  <p className="data-label mb-1">SPI-12</p>
                  <LineChart points={points(spi12)} unit="SD" zeroLine ariaLabel={`SPI-12 at ${site}`} height={130} />
                </div>
              </div>
            </Panel>

            <Panel title="Classification" note="Fixed published bands. NCI has not invented a local drought category.">
              <table className="w-full border-collapse text-left text-[12.5px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">
                    <th scope="col" className="px-2 py-2">SPI</th>
                    <th scope="col" className="px-2 py-2">Category</th>
                  </tr>
                </thead>
                <tbody>
                  {MCKEE.map(([range, label]) => (
                    <tr key={range} className="border-b border-rule/70 last:border-0">
                      <td className="px-2 py-1.5 font-mono text-ink-soft">{range}</td>
                      <td className="px-2 py-1.5 text-ink">{label}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <SourceLine>McKee, Doesken &amp; Kleist (1993). A category describes precipitation, not crops, water supply or food security.</SourceLine>
            </Panel>
          </section>

          <section className="mt-5">
            <Panel title="What is not available" note="Three distinctions that a single SPI value cannot cross.">
              <div className="grid gap-4 text-[12.5px] leading-relaxed text-ink-soft md:grid-cols-3">
                <div className="border-t border-rule pt-3">
                  <p className="font-medium text-ink">Agricultural drought</p>
                  <p className="mt-1">Requires soil moisture, a crop calendar and crop-specific water requirements. None is held.</p>
                </div>
                <div className="border-t border-rule pt-3">
                  <p className="font-medium text-ink">Hydrological drought</p>
                  <p className="mt-1">Requires streamflow, groundwater or reservoir records. None is held.</p>
                </div>
                <div className="border-t border-rule pt-3">
                  <p className="font-medium text-ink">Socioeconomic drought</p>
                  <p className="mt-1">Requires impact and vulnerability data. No impact assessment is produced.</p>
                </div>
              </div>
            </Panel>
          </section>
        </>
      )}
    </div>
  );
}
