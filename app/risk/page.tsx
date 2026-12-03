import { InsightStrip } from "@/components/insight-feed";
import { fetchRisk } from "@/lib/risk";
import type {
  AgricultureRow,
  AlertRow,
  Assessment,
  Coverage,
  DroughtRow,
  ExposureResponse,
  ForecastResponse,
  Hazard,
  HazardList,
  ModelDefinition,
  PredictionRow,
  VulnerabilityResponse,
} from "@/lib/risk";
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

function Panel({
  title,
  note,
  children,
}: {
  title: string;
  note?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="border border-rule bg-paper p-5">
      <h2 className="text-[16px] font-medium text-ink">{title}</h2>
      {note ? <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{note}</p> : null}
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Unavailable({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="border border-dashed border-rule-strong bg-paper px-4 py-4">
      <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-soft">Not available</p>
      <h3 className="mt-1 text-[14px] font-medium text-ink">{title}</h3>
      <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{detail}</p>
    </div>
  );
}

const statusTone: Record<string, "ok" | "warn" | "stop" | "muted"> = {
  monitoring: "warn",
  experimental: "warn",
  planned: "muted",
  unavailable: "muted",
};

/* --------------------------------------------------------------------- page */

type MethodologyResponse = {
  methodology: {
    id: string;
    version: string;
    framework: string;
    combination_method: string;
    weighting: string;
    normalisation: string;
    spatial_resolution: string;
    missing_data_treatment: string;
    limitations: string[];
    review_status: string;
  };
  levels: string[];
};

export default async function RiskPage() {
  const coverage = await fetchRisk<Coverage>("/risk/coverage", {}, 60);
  if (!coverage.ok) {
    return (
      <main className="mx-auto max-w-[1180px] px-5 py-16 md:px-8">
        <h1 className="text-[26px] font-medium tracking-tight text-ink">Climate risk and early warning</h1>
        <p className="mt-2 max-w-2xl text-[14px] leading-relaxed text-ink-soft">
          The risk layer is computed by the command-line engine and stored in PostgreSQL. The read
          service is not answering, so no hazard, drought, prediction or alert can be shown.
        </p>
        <div className="mt-6">
          <Unavailable
            title="Risk service unreachable"
            detail="Start the NCI climate API with a configured NCI_DATABASE_URL, then reload. Nothing is displayed rather than showing placeholder hazards or predictions."
          />
        </div>
      </main>
    );
  }

  const sites = coverage.data.sites;
  const site = sites[0]?.site ?? null;
  const gate = site ? coverage.data.latest_run?.summary?.alert_gate?.[site] : undefined;

  const [hazardList, exposure, vulnerability, methodology, models, alerts, forecasts, drought, agriculture, predictions, assessments] =
    await Promise.all([
      fetchRisk<HazardList>("/risk/hazards"),
      fetchRisk<ExposureResponse>("/risk/exposure"),
      fetchRisk<VulnerabilityResponse>("/risk/vulnerability"),
      fetchRisk<MethodologyResponse>("/risk/methodology"),
      fetchRisk<{ items: ModelDefinition[]; governance: { deployment_status: string; rules: string[] } }>("/risk/models"),
      fetchRisk<{ items: AlertRow[]; note: string }>("/risk/alerts", { site: site ?? undefined }),
      fetchRisk<ForecastResponse>("/risk/forecasts"),
      fetchRisk<{ items: DroughtRow[]; note: string; status: string }>("/risk/drought", { site: site ?? undefined }),
      fetchRisk<{ items: AgricultureRow[]; crop_specific: boolean; note: string }>("/risk/agriculture", { site: site ?? undefined }),
      fetchRisk<{ items: PredictionRow[]; note: string; data_class: string }>("/risk/predictions", { site: site ?? undefined }),
      fetchRisk<{ items: Assessment[]; note: string }>("/risk/assessments", { site: site ?? undefined }),
    ]);

  const hazards = hazardList.ok ? hazardList.data.items : [];
  const assessmentByHazard = new Map(
    (assessments.ok ? assessments.data.items : []).map((item) => [item.hazard_id, item]),
  );
  const droughtRow = drought.ok ? drought.data.items[0] : undefined;
  const seasons = agriculture.ok ? agriculture.data.items : [];
  const predictionRows = predictions.ok ? predictions.data.items : [];
  const alertRows = alerts.ok ? alerts.data.items : [];
  const cycles = forecasts.ok ? forecasts.data.cycles : [];
  const registryCounts = coverage.data.hazard_registry.by_status;
  const eventCount = sites.reduce((sum, row) => sum + Number(row.extreme_events), 0);
  const assessmentCount = sites.reduce((sum, row) => sum + Number(row.hazard_assessments), 0);
  const floodHazards = hazards.filter((item) => item.group === "hydrological");
  const exposureHeld = exposure.ok ? exposure.data.items.filter((item) => item.status === "acquired") : [];
  const distinctSeries = coverage.data.latest_run?.summary?.distinct_series ?? sites.length;

  return (
    <main className="mx-auto max-w-[1180px] px-5 py-14 md:px-8">
      <header className="max-w-3xl">
        <div className="flex flex-wrap items-center gap-3">
          <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-ink-soft">
            {release.stage} · v{release.version}
          </p>
          <Badge tone="muted">Hazard screening · no risk classification</Badge>
          <Badge tone="muted">Not an official warning service</Badge>
        </div>
        <h1 className="mt-3 text-[30px] font-medium tracking-tight text-ink">
          Climate risk and early warning
        </h1>
        <p className="mt-3 text-[14px] leading-relaxed text-ink-soft">
          NCI assesses climate hazards from the validated Stage 4 products and Stage 5 indicators. A
          full climate risk classification requires exposure and vulnerability evidence. Neither has
          been acquired, so this page reports hazard levels only and states that limitation on every
          assessment. No official Kenya Meteorological Department forecast or warning is integrated.
        </p>
      </header>

      <InsightStrip category="drought" />

      <section className="mt-8 grid gap-x-8 gap-y-5 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="Registered hazards"
          value={String(coverage.data.hazard_registry.total)}
          note={`${registryCounts.monitoring ?? 0} monitoring · ${registryCounts.experimental ?? 0} experimental · ${registryCounts.planned ?? 0} planned · ${registryCounts.unavailable ?? 0} unavailable`}
        />
        <Stat
          label="Hazard assessments"
          value={String(assessmentCount)}
          note={`${sites.length} points · ${distinctSeries} distinct rainfall series`}
        />
        <Stat
          label="Detected events"
          value={eventCount.toLocaleString("en-GB")}
          note="Historical detections, not forecasts"
        />
        <Stat
          label="Reviewed alerts"
          value={String(alertRows.length)}
          note={gate ? `Data ${gate.data_age_days} days old · alert gate closed` : "Alert gate state unavailable"}
        />
      </section>

      <section className="mt-12 grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        <Panel
          title="Why there is no risk map"
          note="IPCC AR6 risk framing: risk is the interaction of hazard, exposure and vulnerability. A hazard layer alone is not a risk classification."
        >
          <dl className="space-y-4 text-[13px] leading-relaxed">
            <div>
              <dt className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">Hazard</dt>
              <dd className="mt-0.5 text-ink">
                Assessed at {sites.length} points from reanalysis grid cells. Levels use fixed published
                thresholds (McKee SPI bands and the site&apos;s own baseline percentiles).
              </dd>
            </div>
            <div>
              <dt className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">Exposure</dt>
              <dd className="mt-0.5 text-ink">
                {exposure.ok && !exposure.data.status.available
                  ? "Not quantified. No population, settlement, road, facility, agricultural-land or water-infrastructure dataset is held."
                  : "See the exposure registry for the datasets held and their coverage."}
              </dd>
            </div>
            <div>
              <dt className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">Vulnerability</dt>
              <dd className="mt-0.5 text-ink">
                {vulnerability.ok
                  ? `${vulnerability.data.status.indicators_acquired} of ${vulnerability.data.status.indicators_total} socioeconomic indicators acquired. No composite score is produced.`
                  : "Vulnerability registry unavailable."}
              </dd>
            </div>
          </dl>
          {methodology.ok ? (
            <p className="mt-4 border-t border-rule pt-3 text-[12px] leading-relaxed text-ink-soft">
              <span className="text-ink">Method: </span>
              {methodology.data.methodology.combination_method} {methodology.data.methodology.weighting}{" "}
              Review status: {methodology.data.methodology.review_status}.
            </p>
          ) : null}
        </Panel>

        <div className="space-y-4">
          {exposure.ok ? (
            <Unavailable
              title="Exposure is not quantified"
              detail={
                exposure.data.status.reason ??
                "Exposure datasets are held but no asset class has been aggregated."
              }
            />
          ) : null}
          {vulnerability.ok ? (
            <Unavailable
              title="Vulnerability is not scored"
              detail={`${vulnerability.data.status.missing_required.length} required indicators are missing: ${vulnerability.data.status.missing_required.join(", ").replaceAll("_", " ")}.`}
            />
          ) : null}
          <div className="border border-rule bg-paper px-4 py-3">
            <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-soft">Held exposure data</p>
            <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">
              {exposureHeld.length > 0
                ? exposureHeld.map((item) => `${item.name} (${item.status})`).join(", ")
                : "No exposure dataset has been acquired."}{" "}
              Administrative boundaries carry no exposure attribute.
            </p>
          </div>
        </div>
      </section>

      <section className="mt-12">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <div>
            <h2 className="text-[18px] font-medium text-ink">Hazard registry</h2>
            <p className="mt-1 max-w-3xl text-[13px] leading-relaxed text-ink-soft">
              Every registered hazard is listed with its status and, where computed, the latest level at{" "}
              {site ?? "this site"}. A registry entry is a definition, not an operational capability.
            </p>
          </div>
          <Badge tone="muted">{coverage.data.hazard_registry.operational} operational</Badge>
        </div>

        <div className="mt-4 overflow-x-auto border border-rule">
          <table className="w-full border-collapse text-[13px]">
            <thead>
              <tr className="border-b border-rule bg-paper text-left font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">
                <th className="px-3 py-2">Hazard</th>
                <th className="px-3 py-2">Group</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Latest level</th>
                <th className="px-3 py-2">Basis</th>
              </tr>
            </thead>
            <tbody>
              {hazards.map((hazard: Hazard) => {
                const assessment = assessmentByHazard.get(hazard.id);
                return (
                  <tr key={hazard.id} className="border-b border-rule align-top last:border-0">
                    <td className="px-3 py-2">
                      <p className="text-ink">{hazard.name}</p>
                      <p className="mt-0.5 max-w-md text-[11px] leading-snug text-ink-soft">{hazard.definition}</p>
                    </td>
                    <td className="px-3 py-2 text-ink-soft">{hazard.group}</td>
                    <td className="px-3 py-2">
                      <Badge tone={statusTone[hazard.status] ?? "muted"}>{hazard.status}</Badge>
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px] uppercase tracking-[0.08em] text-ink">
                      {assessment?.level ?? "not computed"}
                    </td>
                    <td className="px-3 py-2 max-w-xs text-[11px] leading-snug text-ink-soft">
                      {assessment?.basis ?? hazard.detection}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-[12px] leading-relaxed text-ink-soft">
          Levels are hazard screening values. The exposure and vulnerability columns of every stored
          assessment are <span className="font-mono text-[11px]">not_available</span>, so no risk class,
          impact estimate or warning is implied.
        </p>
      </section>

      <section className="mt-12 grid gap-6 lg:grid-cols-2">
        <Panel
          title={`Drought monitoring · ${droughtRow?.period_label ?? "no period"}`}
          note="SPI is precipitation-only, fitted per calendar month on the 1991–2020 baseline. Experimental and not validated against an operational SPI product."
        >
          {drought.ok && droughtRow ? (
            <>
              <div className="grid grid-cols-3 gap-3">
                {[
                  ["SPI-3", droughtRow.spi_3],
                  ["SPI-6", droughtRow.spi_6],
                  ["SPI-12", droughtRow.spi_12],
                ].map(([label, value]) => (
                  <div key={String(label)} className="border-t border-rule pt-2">
                    <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">{label}</p>
                    <p className="mt-1 text-[18px] text-ink">
                      {typeof value === "number" ? value.toFixed(2) : "—"}
                    </p>
                    <p className="text-[11px] leading-tight text-ink-soft">
                      {droughtRow.evidence.classes?.[String(label).replace("SPI-", "")] ?? ""}
                    </p>
                  </div>
                ))}
              </div>
              <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-rule pt-3 text-[12px] sm:grid-cols-3">
                <div>
                  <dt className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">Class</dt>
                  <dd className="mt-0.5 text-ink">{droughtRow.drought_class}</dd>
                </div>
                <div>
                  <dt className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">Persistence</dt>
                  <dd className="mt-0.5 text-ink">{droughtRow.persistence_months} month(s)</dd>
                </div>
                <div>
                  <dt className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">3-month change</dt>
                  <dd className="mt-0.5 text-ink">
                    {droughtRow.change_3m === null ? "—" : droughtRow.change_3m.toFixed(2)}
                  </dd>
                </div>
              </dl>
              <p className="mt-3 border-t border-rule pt-3 text-[12px] leading-relaxed text-ink-soft">
                {droughtRow.evidence.reasons?.join("; ")}. Agricultural drought:{" "}
                <span className="text-ink">{droughtRow.agricultural_status.replaceAll("_", " ")}</span>;
                hydrological drought:{" "}
                <span className="text-ink">{droughtRow.hydrological_status.replaceAll("_", " ")}</span>.
                Review required: {droughtRow.review_required ? "yes" : "no"}.
              </p>
            </>
          ) : (
            <Unavailable
              title="No drought record stored"
              detail="Run `nci-risk monitor --persist` over the validated products to calculate SPI and drought status."
            />
          )}
        </Panel>

        <Panel
          title="Early-warning centre"
          note="NCI-generated alerts require human review and approval. Emergency severity is reserved for an authorised institution and cannot be produced by the rule engine."
        >
          <div className="space-y-3">
            <div className="border border-rule px-3 py-2">
              <div className="flex items-center justify-between gap-3">
                <p className="text-[13px] text-ink">Official KMD warnings</p>
                <Badge tone="muted">not integrated</Badge>
              </div>
              <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">
                No KMD feed or formal agreement exists. NCI does not display a substitute as an official
                warning.
              </p>
            </div>

            <div className="border border-rule px-3 py-2">
              <div className="flex items-center justify-between gap-3">
                <p className="text-[13px] text-ink">NCI alert issuance</p>
                <Badge tone={gate?.open ? "warn" : "muted"}>{gate?.open ? "open" : "closed"}</Badge>
              </div>
              <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">
                {gate?.reason ??
                  "The alert gate compares the latest observation date with today. An alert about current conditions is not issued from stale data."}
              </p>
            </div>

            {alertRows.length === 0 ? (
              <Unavailable
                title="No reviewed NCI alert"
                detail="An empty list means no reviewed alert exists. It does not mean conditions are safe. Detected historical events and the drought status remain visible as analysis."
              />
            ) : (
              <ul className="space-y-2">
                {alertRows.map((alert) => (
                  <li key={alert.id} className="border-l-2 border-rule-strong pl-3">
                    <p className="text-[13px] text-ink">{alert.title}</p>
                    <p className="text-[11px] text-ink-soft">
                      {alert.severity} · {alert.status} · valid to{" "}
                      {new Date(alert.valid_to).toISOString().slice(0, 10)} · approved by{" "}
                      {alert.approved_by ?? "not recorded"}
                    </p>
                    <p className="mt-1 text-[12px] leading-snug text-ink-soft">{alert.summary}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Panel>
      </section>

      <section className="mt-12 grid gap-6 lg:grid-cols-2">
        <Panel
          title="Agricultural climate monitoring"
          note="Seasonal rainfall and dry spells only. No verified crop calendar, crop distribution, soil moisture or vegetation condition is held, so no crop-specific or planting statement is made."
        >
          {seasons.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-[12px]">
                <thead>
                  <tr className="border-b border-rule text-left font-mono text-[10px] uppercase tracking-[0.1em] text-ink-soft">
                    <th className="px-2 py-2">Season</th>
                    <th className="px-2 py-2 text-right">Total</th>
                    <th className="px-2 py-2 text-right">Departure</th>
                    <th className="px-2 py-2">Comparison</th>
                    <th className="px-2 py-2 text-right">Dry spell</th>
                  </tr>
                </thead>
                <tbody>
                  {seasons.map((season) => (
                    <tr key={`${season.season}-${season.year}`} className="border-b border-rule last:border-0">
                      <td className="px-2 py-2 text-ink">
                        {season.season} {season.year}
                      </td>
                      <td className="px-2 py-2 text-right text-ink">{season.total_mm.toFixed(1)} mm</td>
                      <td className="px-2 py-2 text-right text-ink-soft">
                        {season.departure_pct > 0 ? "+" : ""}
                        {season.departure_pct.toFixed(1)}%
                      </td>
                      <td className="px-2 py-2 text-ink-soft">{season.comparison}</td>
                      <td className="px-2 py-2 text-right text-ink-soft">{season.longest_dry_spell_days} d</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-3 text-[12px] leading-relaxed text-ink-soft">
                Comparison is the percentile rank within the site&apos;s own 1991–2020 distribution.
                Baseline mean for {seasons[0]?.season}: {seasons[0]?.baseline_mean_mm.toFixed(1)} mm. This
                describes rainfall, not a crop outcome.
              </p>
            </div>
          ) : (
            <Unavailable title="No seasonal assessment stored" detail="Seasonal monitoring requires a complete MAM or OND season." />
          )}
        </Panel>

        <Panel
          title="Flood-related assessment"
          note="A DEM alone cannot establish where flooding will occur. NCI publishes no flood map, depth or hazard class."
        >
          <ul className="space-y-3">
            {floodHazards.map((hazard) => (
              <li key={hazard.id} className="border-l-2 border-rule-strong pl-3">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-[13px] text-ink">{hazard.name}</p>
                  <Badge tone="muted">{hazard.status}</Badge>
                </div>
                <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{hazard.detection}</p>
                <p className="mt-1 text-[11px] leading-snug text-ink-soft">{hazard.limitations[0]}</p>
              </li>
            ))}
          </ul>
          <p className="mt-4 border-t border-rule pt-3 text-[12px] leading-relaxed text-ink-soft">
            Rainfall extremes are monitored as a meteorological hazard. They are not substituted for a
            flood observation or a hydraulic model.
          </p>
        </Panel>
      </section>

      <section className="mt-12">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <div>
            <h2 className="text-[18px] font-medium text-ink">Predictive intelligence</h2>
            <p className="mt-1 max-w-3xl text-[13px] leading-relaxed text-ink-soft">
              Experimental one-month statistical models, evaluated with chronological walk-forward
              validation and compared with climatology and persistence. None is approved or deployed.
            </p>
          </div>
          <Badge tone="muted">experimental · not an official forecast</Badge>
        </div>

        {predictionRows.length > 0 ? (
          <div className="mt-4 overflow-x-auto border border-rule">
            <table className="w-full border-collapse text-[13px]">
              <thead>
                <tr className="border-b border-rule bg-paper text-left font-mono text-[10px] uppercase tracking-[0.12em] text-ink-soft">
                  <th className="px-3 py-2">Target</th>
                  <th className="px-3 py-2">Valid</th>
                  <th className="px-3 py-2">Prediction</th>
                  <th className="px-3 py-2">Baseline</th>
                  <th className="px-3 py-2">Model</th>
                  <th className="px-3 py-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {predictionRows.map((row) => (
                  <tr key={`${row.model_key}-${row.target}`} className="border-b border-rule last:border-0">
                    <td className="px-3 py-2 text-ink">{row.target.replaceAll("_", " ")}</td>
                    <td className="px-3 py-2 text-ink-soft">{row.valid_at}</td>
                    <td className="px-3 py-2 text-ink">
                      {row.value}
                      {row.lower_bound !== null && row.upper_bound !== null ? (
                        <span className="text-ink-soft">
                          {" "}
                          (80% {row.lower_bound}–{row.upper_bound})
                        </span>
                      ) : null}
                    </td>
                    <td className="px-3 py-2 text-ink-soft">
                      {row.baseline_value ?? "—"} · {row.baseline_name}
                    </td>
                    <td className="px-3 py-2 font-mono text-[10px] uppercase tracking-[0.06em] text-ink-soft">
                      {row.model_key} v{row.version}
                    </td>
                    <td className="px-3 py-2 font-mono text-[10px] uppercase tracking-[0.06em] text-ink-soft">
                      {row.model_status}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="mt-4">
            <Unavailable
              title="No stored prediction"
              detail="Predictions are produced by `nci-risk monitor --persist` and stored with the model version that produced them."
            />
          </div>
        )}

        {models.ok ? (
          <div className="mt-6 grid gap-4 lg:grid-cols-3">
            {models.data.items.map((model) => (
              <div key={model.key} className="border border-rule bg-paper p-4">
                <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-soft">
                  {model.model_type} · v{model.version}
                </p>
                <h3 className="mt-1 text-[14px] font-medium text-ink">{model.name}</h3>
                <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{model.purpose}</p>
                <p className="mt-2 text-[11px] leading-snug text-ink-soft">
                  Baselines: {model.baselines.join(", ")}. Target: {model.target.replaceAll("_", " ")} at{" "}
                  {model.horizon_months}-month horizon.
                </p>
                <p className="mt-2 text-[11px] leading-snug text-ink-soft">{model.limitations[0]}</p>
              </div>
            ))}
          </div>
        ) : null}
      </section>

      <section className="mt-12 grid gap-6 lg:grid-cols-2">
        <Panel
          title="Weather forecast integration"
          note="A held NWP cycle is described exactly as it is. Forecast hour 0 is an analysis with no lead time."
        >
          {forecasts.ok ? (
            <>
              <p className="text-[12px] leading-relaxed text-ink-soft">{forecasts.data.capability.reason}</p>
              <dl className="mt-3 grid grid-cols-2 gap-2 text-[12px]">
                <div>
                  <dt className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-soft">Horizon</dt>
                  <dd className="text-ink">
                    {forecasts.data.capability.forecast_horizon_available ? "available" : "not available"}
                  </dd>
                </div>
                <div>
                  <dt className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-soft">Official warnings</dt>
                  <dd className="text-ink">
                    {forecasts.data.capability.official_warnings_integrated ? "integrated" : "not integrated"}
                  </dd>
                </div>
              </dl>
              {(() => {
                const cycle = cycles[0];
                return cycle ? (
                  <div className="mt-3 border-t border-rule pt-2 text-[12px] leading-relaxed text-ink-soft">
                    <p className="text-ink">Held cycle</p>
                    <p>
                      {cycle.source_id} · run {cycle.run_time} · f{String(cycle.forecast_hour).padStart(3, "0")} ·{" "}
                      {cycle.variables.join(", ")} · grid {cycle.grid_shape}
                    </p>
                    <p className="font-mono text-[10px] text-ink-soft">sha256 {cycle.sha256.slice(0, 16)}…</p>
                  </div>
                ) : (
                  <p className="mt-3 text-[12px] text-ink-soft">No forecast cycle metadata is stored.</p>
                );
              })()}
            </>
          ) : (
            <Unavailable title="Forecast registry unavailable" detail="The risk service did not return forecast source metadata." />
          )}
        </Panel>

        <Panel
          title="Long-term climate projections"
          note="Projections are not forecasts, and a coarse global model is not resampled to a ward."
        >
          {coverage.data.projections.available ? (
            <p className="text-[12px] text-ink-soft">Projection data is available.</p>
          ) : (
            <Unavailable
              title="No projection data held"
              detail={coverage.data.projections.reason}
            />
          )}
          <ul className="mt-3 space-y-1 text-[12px] leading-relaxed text-ink-soft">
            <li>Observed historical analysis: Stage 5 indicators, 1991–2025.</li>
            <li>Weather forecast: not available (one f000 analysis cycle only).</li>
            <li>NCI prediction: experimental one-month statistical models.</li>
            <li>Climate projection: not available.</li>
          </ul>
        </Panel>
      </section>

      <section className="mt-12 border-t border-rule pt-6 text-[12px] leading-relaxed text-ink-soft">
        <p>
          <span className="text-ink">Provenance. </span>
          Hazards, drought status, events and predictions are calculated by the NCI risk engine from
          validated Stage 4 products and stored with a run identifier, input digest, methodology version
          and model version. Six requested points resolve to two distinct rainfall series, so cross-site
          counts are not independent observations. Detected events are historical analysis, not
          forecasts. NCI does not replace the Kenya Meteorological Department, county disaster-management
          authorities, qualified hydrologists or agricultural extension officers.
        </p>
      </section>
    </main>
  );
}
