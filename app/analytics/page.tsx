import { fetchAnalytics } from "@/lib/analytics";
import type {
  CoverageRow,
  FreshnessRow,
  IndicatorList,
  Series,
  SiteRow,
  SpiResponse,
  SummaryRow,
  TrendRow,
} from "@/lib/analytics";
import { release } from "@/lib/platform-status";

export const dynamic = "force-dynamic";
export const revalidate = 0;

/* ------------------------------------------------------------------ helpers */

function Badge({ tone, children }: { tone: "ok" | "warn" | "stop" | "muted"; children: React.ReactNode }) {
  const styles = {
    ok: "border-deep/25 bg-deep/8 text-deep",
    warn: "border-amber-600/30 bg-amber-500/10 text-amber-800",
    stop: "border-red-600/30 bg-red-500/8 text-red-800",
    muted: "border-rule bg-paper text-ink-soft",
  } as const;
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.12em] ${styles[tone]}`}>
      {children}
    </span>
  );
}

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="border-t border-rule pt-3">
      <dt className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-soft">{label}</dt>
      <dd className="mt-1 text-[19px] font-medium text-ink">{value}</dd>
      {note ? <p className="mt-1 text-[12px] leading-snug text-ink-soft">{note}</p> : null}
    </div>
  );
}

function Unavailable({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="border border-dashed border-rule-strong bg-paper px-4 py-5">
      <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-soft">Not available</p>
      <h3 className="mt-1 text-[15px] font-medium text-ink">{title}</h3>
      <p className="mt-1 text-[13px] leading-relaxed text-ink-soft">{detail}</p>
    </div>
  );
}

function Bars({
  values,
  height = 84,
}: {
  values: { label: string; value: number }[];
  height?: number;
}) {
  if (values.length === 0) return null;
  const max = Math.max(...values.map((item) => item.value));
  const min = Math.min(...values.map((item) => item.value), 0);
  const span = max - min || 1;
  return (
    <div className="mt-3">
      <div className="flex items-end gap-[2px]" style={{ height }} role="img" aria-label="Annual totals">
        {values.map((item) => {
          const ratio = (item.value - min) / span;
          return (
            <div key={item.label} className="group relative flex flex-1 flex-col justify-end" title={`${item.label}: ${item.value}`}>
              <div
                className="w-full bg-deep/70 transition-colors group-hover:bg-deep"
                style={{ height: `${Math.max(ratio * 100, 1)}%` }}
              />
            </div>
          );
        })}
      </div>
      <div className="mt-1 flex justify-between font-mono text-[10px] text-ink-soft">
        <span>{values[0]?.label ?? ""}</span>
        <span>{values[values.length - 1]?.label ?? ""}</span>
      </div>
    </div>
  );
}

/* --------------------------------------------------------------------- page */

export default async function AnalyticsPage() {
  const indicators = await fetchAnalytics<IndicatorList>("/analytics/indicators", {}, 600);
  const sitesResult = await fetchAnalytics<{ items: SiteRow[] }>("/analytics/sites");
  const coverage = await fetchAnalytics<{ items: CoverageRow[] }>("/analytics/completeness");
  const freshness = await fetchAnalytics<{ items: FreshnessRow[] }>("/analytics/freshness");

  if (!indicators.ok || !sitesResult.ok) {
    return (
      <main className="mx-auto max-w-[1180px] px-5 py-16 md:px-8">
        <h1 className="text-[26px] font-medium tracking-tight text-ink">Climate analytics</h1>
        <p className="mt-2 max-w-2xl text-[14px] leading-relaxed text-ink-soft">
          NCI analytics are computed by the command-line engine and stored in PostgreSQL. The
          read service is not answering, so no analytical result can be shown.
        </p>
        <div className="mt-6">
          <Unavailable
            title="Analytics service unreachable"
            detail="Start the NCI climate API with a configured NCI_DATABASE_URL, then reload. Nothing is displayed rather than displaying placeholder values."
          />
        </div>
      </main>
    );
  }

  const registry = indicators.data;
  const sites = sitesResult.data.items;
  const site = sites[0]?.site ?? null;

  const [rainfall, temperature, trends, spi3, spi6, spi12, extremes, summary] = await Promise.all([
    fetchAnalytics<Series>("/analytics/series", { indicator: "rainfall_annual_total", site: site ?? undefined, limit: 40 }),
    fetchAnalytics<Series>("/analytics/series", { indicator: "temperature_mean_monthly", site: site ?? undefined, limit: 36 }),
    fetchAnalytics<{ items: TrendRow[] }>("/analytics/trends", { site: site ?? undefined }),
    fetchAnalytics<SpiResponse>("/analytics/spi", { scale: 3, site: site ?? undefined, limit: 1 }),
    fetchAnalytics<SpiResponse>("/analytics/spi", { scale: 6, site: site ?? undefined, limit: 1 }),
    fetchAnalytics<SpiResponse>("/analytics/spi", { scale: 12, site: site ?? undefined, limit: 1 }),
    fetchAnalytics<Series>("/analytics/series", { indicator: "rainfall_consecutive_dry_days", site: site ?? undefined, limit: 1 }),
    fetchAnalytics<{ items: SummaryRow[] }>("/analytics/summary", { site: site ?? undefined }),
  ]);

  const perSite = await Promise.all(
    sites.map((row) =>
      fetchAnalytics<Series>("/analytics/series", {
        indicator: "rainfall_annual_total",
        site: row.site,
        limit: 40,
      }),
    ),
  );

  const annual = rainfall.ok ? rainfall.data.items : [];
  const chronological = [...annual].reverse();
  const annualBars = chronological
    .filter((item) => item.value !== null)
    .map((item) => ({ label: item.period_label, value: Number(item.value) }));

  const baselineYears = chronological.filter(
    (item) => item.value !== null && Number(item.period_label) >= 1991 && Number(item.period_label) <= 2020,
  );
  const baselineMean =
    baselineYears.length > 0
      ? baselineYears.reduce((sum, item) => sum + Number(item.value), 0) / baselineYears.length
      : null;
  const latestAnnual = annual.find((item) => item.value !== null) ?? null;
  const latestDeparture =
    latestAnnual && baselineMean !== null
      ? ((Number(latestAnnual.value) - baselineMean) / baselineMean) * 100
      : null;

  const monthlyTemp = temperature.ok ? [...temperature.data.items].reverse().slice(-36) : [];

  const rainfallTrend = trends.ok
    ? trends.data.items.find((row) => row.indicator_id === "rainfall_trend" && row.site === site)
    : undefined;
  const temperatureTrend = trends.ok
    ? trends.data.items.find((row) => row.indicator_id === "temperature_trend" && row.site === site)
    : undefined;

  const spiCards = [spi3, spi6, spi12].map((result, index) => {
    const scale = [3, 6, 12][index];
    const row = result.ok ? result.data.items[0] : undefined;
    return { scale, row, status: result.ok ? result.data.status : "unavailable" };
  });

  const latestExtreme = extremes.ok ? extremes.data.items[0] : undefined;

  // Group sites whose stored annual series are identical: NASA POWER returns one
  // series per grid cell, so equal series mean one cell, not independent places.
  const signatureBySite = perSite.map((result, index) => ({
    site: sites[index]?.site ?? `site-${index}`,
    signature: result.ok
      ? result.data.items.map((item) => item.value).join("|")
      : `unavailable-${index}`,
  }));
  const distinctSignatures = new Set(signatureBySite.map((entry) => entry.signature));

  const counts = registry.summary.by_status;
  const unavailableIndicators = registry.items.filter(
    (item) => item.status === "unavailable" || item.status === "planned",
  );
  const coverageByIndicator = new Map((coverage.ok ? coverage.data.items : []).map((row) => [row.indicator_id, row]));
  const freshnessRow = freshness.ok ? freshness.data.items.find((row) => row.site === site) : undefined;

  const summaryRows = summary.ok ? summary.data.items : [];

  return (
    <main className="mx-auto max-w-[1180px] px-5 py-14 md:px-8">
      <header className="max-w-3xl">
        <div className="flex flex-wrap items-center gap-3">
          <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-ink-soft">
            {release.stage} · v{release.version}
          </p>
          <Badge tone="warn">Historical analysis · not a forecast</Badge>
        </div>
        <h1 className="mt-3 text-[30px] font-medium tracking-tight text-ink">Climate analytics</h1>
        <p className="mt-3 text-[14px] leading-relaxed text-ink-soft">
          Indicators computed from validated Stage 4 products. Every value below is read from the
          analytics database with its indicator definition, baseline, unit, period and quality
          status. Rainfall and temperature are point samples of coarse reanalysis grid cells, not
          ward measurements, and no indicator here is an official Kenya Meteorological Department
          product.
        </p>
      </header>

      <section className="mt-8 grid gap-x-8 gap-y-5 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Analysed points" value={String(sites.length)} note={`${distinctSignatures.size} distinct source series`} />
        <Stat
          label="Indicator results stored"
          value={(coverage.ok ? coverage.data.items.reduce((sum, row) => sum + Number(row.result_count), 0) : 0).toLocaleString("en-GB")}
          note="One row per indicator, site and period"
        />
        <Stat
          label="Operational indicators"
          value={String(counts.implemented_with_limitations ?? 0)}
          note={`${counts.experimental ?? 0} experimental · ${counts.planned ?? 0} planned · ${counts.unavailable ?? 0} unavailable`}
        />
        <Stat
          label="Baseline"
          value="1991–2020"
          note={
            freshnessRow?.last_successful_run
              ? `Calculated ${new Date(freshnessRow.last_successful_run).toISOString().slice(0, 16).replace("T", " ")} UTC`
              : "Calculation time unavailable"
          }
        />
      </section>

      <section className="mt-12 grid gap-6 lg:grid-cols-[1.35fr_1fr]">
        <div className="border border-rule bg-paper p-5">
          <div className="flex items-baseline justify-between gap-4">
            <div>
              <h2 className="text-[16px] font-medium text-ink">Annual rainfall at {site ?? "no site"}</h2>
              <p className="mt-1 text-[12px] text-ink-soft">
                {rainfall.ok ? rainfall.data.indicator.spatial_resolution : "Series unavailable"} · mm per
                calendar year
              </p>
            </div>
            {rainfallTrend ? (
              <Badge tone={rainfallTrend.detail?.significant ? "warn" : "muted"}>
                {rainfallTrend.detail?.significant ? "trend significant at 5%" : "no significant trend"}
              </Badge>
            ) : null}
          </div>

          {annualBars.length > 0 ? (
            <>
              <Bars values={annualBars} />
              {latestAnnual ? (
                <dl className="mt-4 grid grid-cols-2 gap-4 border-t border-rule pt-3 text-[13px] sm:grid-cols-3">
                  <div>
                    <dt className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">{latestAnnual.period_label}</dt>
                    <dd className="mt-0.5 text-ink">{Number(latestAnnual.value).toFixed(1)} mm</dd>
                  </div>
                  <div>
                    <dt className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">1991–2020 mean</dt>
                    <dd className="mt-0.5 text-ink">{baselineMean === null ? "—" : `${baselineMean.toFixed(1)} mm`}</dd>
                  </div>
                  <div>
                    <dt className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">Departure</dt>
                    <dd className="mt-0.5 text-ink">
                      {latestDeparture === null ? "—" : `${latestDeparture > 0 ? "+" : ""}${latestDeparture.toFixed(1)} %`}
                    </dd>
                  </div>
                </dl>
              ) : null}
              {rainfallTrend ? (
                <p className="mt-3 border-t border-rule pt-3 text-[12px] leading-relaxed text-ink-soft">
                  <span className="text-ink">Trend: </span>
                  {String(rainfallTrend.detail?.conclusion ?? "not reported")}. Mann-Kendall
                  p = {String(rainfallTrend.detail?.mann_kendall_p ?? "—")}; Sen slope{" "}
                  {rainfallTrend.value.toFixed(2)} mm/year over {String(rainfallTrend.detail?.n ?? "—")} years.
                  A trend in the observed record is not attribution and not a prediction.
                </p>
              ) : null}
            </>
          ) : (
            <div className="mt-4">
              <Unavailable
                title="No rainfall series stored"
                detail="Run `nci-analytics run --persist` to calculate and store indicators for the acquired products."
              />
            </div>
          )}
        </div>

        <div className="space-y-4">
          <div className="border border-rule bg-paper p-5">
            <h2 className="text-[16px] font-medium text-ink">Drought indicators (experimental)</h2>
            <p className="mt-1 text-[12px] text-ink-soft">
              SPI is precipitation-only, fitted per calendar month on the 1991–2020 baseline at this
              point. It is not an agricultural, hydrological or official drought classification.
            </p>
            <div className="mt-4 grid grid-cols-3 gap-3">
              {spiCards.map((card) => (
                <div key={card.scale} className="border-t border-rule pt-2">
                  <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">SPI-{card.scale}</p>
                  <p className="mt-1 text-[17px] text-ink">{card.row ? Number(card.row.spi).toFixed(2) : "—"}</p>
                  <p className="text-[11px] leading-tight text-ink-soft">{card.row?.period_label ?? "no value"}</p>
                  <p className="text-[11px] leading-tight text-ink">{card.row?.category ?? ""}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="border border-rule bg-paper p-5">
            <h2 className="text-[16px] font-medium text-ink">Temperature anomalies</h2>
            <p className="mt-1 text-[12px] text-ink-soft">
              Monthly mean temperature, {temperature.ok ? temperature.data.indicator.spatial_resolution : "series unavailable"}.
              Bars are the stored monthly series in °C.
            </p>
            {monthlyTemp.length > 0 ? (
              <Bars
                values={monthlyTemp.map((item) => ({ label: item.period_label, value: Number(item.value) }))}
                height={60}
              />
            ) : (
              <p className="mt-3 text-[12px] text-ink-soft">No temperature series stored for this site.</p>
            )}
            {temperatureTrend ? (
              <p className="mt-3 border-t border-rule pt-2 text-[12px] leading-relaxed text-ink-soft">
                {String(temperatureTrend.detail?.conclusion ?? "not reported")} · Sen slope{" "}
                {temperatureTrend.value.toFixed(4)} °C/year
              </p>
            ) : null}
          </div>
        </div>
      </section>

      <section className="mt-12">
        <h2 className="text-[18px] font-medium text-ink">Geographic comparison</h2>
        <p className="mt-1 max-w-3xl text-[13px] leading-relaxed text-ink-soft">
          {distinctSignatures.size === sites.length
            ? `${sites.length} requested points resolved to ${distinctSignatures.size} distinct source series.`
            : `${sites.length} requested points resolved to only ${distinctSignatures.size} distinct source series: points inside the same reanalysis grid cell receive identical data. Equal values below are not independent observations, and the spread understates real differences between places.`}
        </p>
        <div className="mt-4 overflow-x-auto border border-rule">
          <table className="w-full border-collapse text-[13px]">
            <thead>
              <tr className="border-b border-rule bg-paper text-left font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">
                <th className="px-3 py-2">Point</th>
                <th className="px-3 py-2">Latest annual rainfall</th>
                <th className="px-3 py-2">Period</th>
                <th className="px-3 py-2">Confidence</th>
                <th className="px-3 py-2">Latest data</th>
              </tr>
            </thead>
            <tbody>
              {sites.map((row, index) => {
                const series = perSite[index];
                const latest =
                  series && series.ok
                    ? series.data.items.find((item) => item.value !== null)
                    : undefined;
                return (
                  <tr key={row.site} className="border-b border-rule last:border-0">
                    <td className="px-3 py-2 text-ink">{row.site}</td>
                    <td className="px-3 py-2 text-ink">
                      {latest ? `${Number(latest.value).toFixed(1)} mm` : "—"}
                    </td>
                    <td className="px-3 py-2 text-ink-soft">{latest?.period_label ?? "—"}</td>
                    <td className="px-3 py-2 text-ink-soft">{row.confidence ?? "—"}</td>
                    <td className="px-3 py-2 text-ink-soft">{row.latest_period_end ?? "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="mt-12 grid gap-6 lg:grid-cols-2">
        <div>
          <h2 className="text-[18px] font-medium text-ink">Indicator coverage</h2>
          <p className="mt-1 text-[13px] text-ink-soft">
            Every registered indicator is listed, including those with zero results. A capability
            that is not implemented is visible rather than absent.
          </p>
          <div className="mt-3 max-h-[420px] overflow-y-auto border border-rule">
            <table className="w-full border-collapse text-[12px]">
              <thead className="sticky top-0 bg-paper">
                <tr className="border-b border-rule text-left font-mono text-[10px] uppercase tracking-[0.1em] text-ink-soft">
                  <th className="px-3 py-2">Indicator</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2 text-right">Results</th>
                </tr>
              </thead>
              <tbody>
                {registry.items.map((item) => {
                  const row = coverageByIndicator.get(item.id);
                  return (
                    <tr key={item.id} className="border-b border-rule last:border-0">
                      <td className="px-3 py-1.5 text-ink">{item.name}</td>
                      <td className="px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.08em] text-ink-soft">
                        {item.status.replaceAll("_", " ")}
                      </td>
                      <td className="px-3 py-1.5 text-right tabular-nums text-ink-soft">
                        {Number(row?.result_count ?? 0).toLocaleString("en-GB")}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div>
          <h2 className="text-[18px] font-medium text-ink">Latest extremes at {site ?? "this point"}</h2>
          {latestExtreme && latestExtreme.value !== null ? (
            <div className="mt-3 space-y-3">
              <p className="text-[13px] text-ink-soft">
                Year {latestExtreme.period_label}: longest run of dry days (under 1.0 mm) was{" "}
                <span className="text-ink">{Number(latestExtreme.value).toFixed(0)} days</span>.
              </p>
              <div className="grid grid-cols-2 gap-3">
                {[
                  ["rainfall_max_1day", "Max 1-day rainfall", "mm"],
                  ["rainfall_max_5day", "Max 5-day rainfall", "mm"],
                  ["rainfall_wet_days", "Wet days (≥1 mm)", "days"],
                  ["temperature_warm_days", "Warm days (above P90)", "days"],
                ].map(([indicatorId, label, unit]) => {
                  const row = summaryRows.find((item) => item.indicator_id === indicatorId);
                  return (
                    <div key={indicatorId} className="border-t border-rule pt-2">
                      <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-soft">{label}</p>
                      <p className="mt-1 text-[15px] text-ink">
                        {row ? `${Number(row.value).toFixed(1)} ${unit}` : "—"}
                      </p>
                      <p className="text-[11px] text-ink-soft">{row?.period_label ?? "not stored"}</p>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className="mt-3">
              <Unavailable title="No extreme indices stored" detail="Extremes require a year with at least 90% daily coverage." />
            </div>
          )}

          <h3 className="mt-6 text-[15px] font-medium text-ink">Registered but not available</h3>
          <ul className="mt-2 space-y-2">
            {unavailableIndicators.map((item) => (
              <li key={item.id} className="border-l-2 border-rule-strong pl-3">
                <p className="text-[13px] text-ink">
                  {item.name} <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-soft">· {item.status}</span>
                </p>
                <p className="text-[12px] leading-snug text-ink-soft">{item.limitations[0]}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="mt-12 border-t border-rule pt-6 text-[12px] leading-relaxed text-ink-soft">
        <p>
          <span className="text-ink">Provenance. </span>
          Indicators are calculated by the NCI analytics engine from validated Stage 4 products,
          stored with a run identifier, an input digest, the baseline key and version, and the
          engine version. Values are historical or satellite/reanalysis-derived estimates; none is a
          forecast, warning or official statistic. Missing periods are null, never zero.
        </p>
      </section>
    </main>
  );
}
