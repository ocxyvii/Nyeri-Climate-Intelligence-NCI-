import Link from "next/link";

import { SitePicker } from "@/components/site-picker";
import { Badge, PageHeader, Panel, SourceLine, Stat, Unavailable } from "@/components/ui/kit";
import { formatDateTime, formatNumber } from "@/lib/format";
import type { ForecastResponse, ModelDefinition, PredictionRow } from "@/lib/risk";
import { loadRisk, loadSites } from "@/lib/server-data";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Search = Promise<{ site?: string }>;

type Evaluation = {
  metric: string;
  value: number | null;
  baseline_value: number | null;
  sample_size: number | null;
  spatial_scope: string | null;
};

type ModelDetail = {
  model: ModelDefinition;
  versions: Array<{ version: string; status: string; created_at: string; approved_at: string | null; deployed_at: string | null }>;
  evaluations: Evaluation[];
};

const CLASSES = [
  ["Official weather forecast", "KMD", "Not integrated. NCI cannot display one."],
  ["Third-party NWP", "NOAA GFS", "One analysis cycle (forecast hour 0) is held. It is not a forecast horizon."],
  ["NCI experimental prediction", "NCI", "Stored, labelled, evaluated; not approved or deployed."],
  ["NCI validated prediction", "NCI", "None. No model has passed independent validation."],
  ["Climate projection", "CMIP6 / CORDEX", "Not acquired. No projection value is displayed."],
] as const;

export default async function PredictionsPage({ searchParams }: { searchParams: Search }) {
  const { site: requested } = await searchParams;
  const sites = await loadSites();
  const site = requested && sites.includes(requested) ? requested : (sites[0] ?? "Kieni");

  const [models, predictions, forecasts, projections] = await Promise.all([
    loadRisk<{ items: ModelDefinition[]; governance: { deployment_status: string; rules: string[] } }>("/risk/models"),
    loadRisk<{ items: PredictionRow[]; note: string; data_class: string }>("/risk/predictions", { site }),
    loadRisk<ForecastResponse>("/risk/forecasts"),
    loadRisk<{ sources: Array<{ id: string; product: string; scenario: string; status: string; limitations: string[] }> }>("/risk/projections"),
  ]);

  const modelItems = models?.items ?? [];
  const details = await Promise.all(
    modelItems.map((model) => loadRisk<ModelDetail>(`/risk/models/${model.key}`)),
  );
  const detailByKey = new Map(
    details.filter((detail): detail is ModelDetail => Boolean(detail)).map((detail) => [detail.model.key, detail]),
  );
  const predictionRows = predictions?.items ?? [];
  const cycle = forecasts?.cycles?.[0];
  const capability = forecasts?.capability;

  return (
    <div className="mx-auto max-w-[1180px]">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          eyebrow="Predictive intelligence"
          title="What the models predict, and whether they earned it"
          intro="Three one-month candidates are evaluated with chronological walk-forward backtests against climatology and persistence. None is approved or deployed. Stored outputs are experimental predictions, labelled with their model, version, validation status and interval."
          badges={<><Badge tone="warn">Experimental · not approved</Badge><Badge tone="muted">No official forecast</Badge></>}
        />
        <div className="no-print">
          <SitePicker sites={sites} value={site} />
        </div>
      </div>

      <section aria-label="Prediction status" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Model candidates" value={String(modelItems.length)} note="All evaluating · 0 approved · 0 deployed" />
        <Stat label="Stored predictions" value={String(predictionRows.length)} note={`${site} · valid 2026-01 · 1-month horizon`} />
        <Stat label="Forecast horizon" value={capability?.forecast_horizon_available ? "Yes" : "No"} note="Held GFS cycle is forecast hour 0 (analysis)" />
        <Stat label="Projections" value="0" note="CMIP6 and CORDEX not acquired" />
      </section>

      <section className="mt-8 grid gap-5 lg:grid-cols-[1.2fr_1fr]">
        <Panel title={`Stored predictions · ${site}`} note="Every row names its model, status, feature cutoff and baseline. An interval is shown only where one was computed.">
          {predictionRows.length === 0 ? (
            <Unavailable title="No prediction stored" detail="No model output is stored for this point. Nothing is generated in the browser." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[620px] border-collapse text-left text-[12px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">
                    <th scope="col" className="px-2 py-2">Target</th>
                    <th scope="col" className="px-2 py-2 text-right">Value</th>
                    <th scope="col" className="px-2 py-2">80% interval</th>
                    <th scope="col" className="px-2 py-2 text-right">Baseline</th>
                    <th scope="col" className="px-2 py-2">Model / status</th>
                    <th scope="col" className="px-2 py-2">Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {predictionRows.map((row) => (
                    <tr key={`${row.model_key}-${row.target}`} className="border-b border-rule/70 align-top last:border-0">
                      <th scope="row" className="px-2 py-2 font-medium text-ink">
                        {row.target}
                        <span className="mt-0.5 block font-mono text-[10px] font-normal text-ink-faint">
                          valid {row.valid_at.slice(0, 7)} · as of {row.features_asof.slice(0, 10)}
                        </span>
                      </th>
                      <td className="px-2 py-2 text-right font-mono text-ink">
                        {row.target.startsWith("probability") ? row.value.toFixed(3) : formatNumber(row.value)}
                      </td>
                      <td className="px-2 py-2 font-mono text-[11px] text-ink-soft">
                        {row.lower_bound === null || row.upper_bound === null
                          ? "not computed"
                          : `${formatNumber(row.lower_bound)} – ${formatNumber(row.upper_bound)}`}
                      </td>
                      <td className="px-2 py-2 text-right font-mono text-ink-soft">
                        {formatNumber(row.baseline_value)}
                        <span className="mt-0.5 block text-[10px]">{row.baseline_name}</span>
                      </td>
                      <td className="px-2 py-2 text-[11px] text-ink-soft">
                        {row.model_key}
                        <span className="mt-0.5 block font-mono text-[10px] uppercase text-ink-faint">{row.model_status}</span>
                      </td>
                      <td className="px-2 py-2 text-[10px] uppercase tracking-[0.06em] text-ink-faint">
                        {row.evidence_class.replaceAll("_", " ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <SourceLine>
            {predictions?.note ??
              "NCI predictions are experimental model outputs, not forecasts, not observed values and not warnings."}
          </SourceLine>
        </Panel>

        <div className="space-y-5">
          <Panel title="Forecast sources" note="Held cycles and what they can support.">
            <dl className="space-y-3 text-[12px]">
              <div className="flex items-start justify-between gap-3">
                <dt className="text-ink-soft">Official forecast feed</dt>
                <dd className="text-right font-mono text-[10.5px] uppercase text-ink-faint">not integrated</dd>
              </div>
              <div className="flex items-start justify-between gap-3">
                <dt className="text-ink-soft">GFS cycles held</dt>
                <dd className="text-right font-mono text-ink">{forecasts?.cycles?.length ?? 0}</dd>
              </div>
              <div className="flex items-start justify-between gap-3">
                <dt className="text-ink-soft">Projection sources</dt>
                <dd className="text-right font-mono text-ink">{projections?.sources?.length ?? 0} registered · 0 acquired</dd>
              </div>
            </dl>
            {cycle ? (
              <div className="mt-3 border-t border-rule pt-3 text-[11.5px] leading-relaxed text-ink-soft">
                <p className="text-ink">{cycle.source_id}</p>
                <p className="mt-0.5">Run {formatDateTime(cycle.run_time)} · forecast hour {cycle.forecast_hour}</p>
                <p className="mt-0.5">{cycle.variables.join(", ")} · grid {cycle.grid_shape}</p>
                <p className="mt-1 font-mono text-[10px] text-ink-faint">sha256 {cycle.sha256.slice(0, 16)}…</p>
              </div>
            ) : null}
            {capability ? <p className="mt-3 text-[11.5px] leading-relaxed text-ink-soft">{capability.reason}</p> : null}
            <SourceLine>An analysis at forecast hour zero is not a forecast. No rainfall field was extracted from the held cycle.</SourceLine>
          </Panel>

          <Panel title="Information classes" note="Never interchangeable.">
            <ul className="divide-y divide-rule text-[12px]">
              {CLASSES.map(([label, owner, state]) => (
                <li key={label} className="py-2 first:pt-0 last:pb-0">
                  <div className="flex items-baseline justify-between gap-2">
                    <p className="text-ink">{label}</p>
                    <span className="font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">{owner}</span>
                  </div>
                  <p className="mt-0.5 text-[11px] leading-relaxed text-ink-soft">{state}</p>
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </section>

      <section className="mt-5">
        <h2 className="text-[17px] font-medium text-ink">Model evaluation record</h2>
        <p className="mt-1 max-w-3xl text-[12.5px] leading-relaxed text-ink-soft">
          Out-of-sample metrics against the stated baseline. A model that does not beat its baseline is
          reported as failing; none is promoted because training finished. Rainfall does not beat
          climatology. Temperature improves MAE by about 7.5%. The drought classifier has low recall.
        </p>
        <div className="mt-4 grid gap-5 lg:grid-cols-3">
          {modelItems.map((model) => {
            const detail = detailByKey.get(model.key);
            return (
              <Panel key={model.key} title={model.name} note={model.purpose}>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="warn">{model.status}</Badge>
                  <span className="font-mono text-[10px] text-ink-faint">v{model.version}</span>
                  <span className="font-mono text-[10px] text-ink-faint">· {model.model_type}</span>
                </div>
                <dl className="mt-3 space-y-1.5 text-[11.5px]">
                  <div className="flex justify-between gap-2">
                    <dt className="text-ink-faint">Target</dt>
                    <dd className="text-right text-ink-soft">{model.target}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-ink-faint">Horizon</dt>
                    <dd className="text-ink-soft">{model.horizon_months} month</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-ink-faint">Baselines</dt>
                    <dd className="text-right text-ink-soft">{model.baselines.join("; ")}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-ink-faint">Approved</dt>
                    <dd className="text-ink-soft">{detail?.versions?.[0]?.approved_at ? formatDateTime(detail.versions[0].approved_at) : "no"}</dd>
                  </div>
                </dl>

                {detail && detail.evaluations.length > 0 ? (
                  <div className="mt-3 overflow-x-auto border-t border-rule pt-2">
                    <table className="w-full border-collapse text-left text-[11px]">
                      <thead>
                        <tr className="font-mono text-[9.5px] uppercase tracking-[0.06em] text-ink-faint">
                          <th scope="col" className="px-1 py-1">Metric</th>
                          <th scope="col" className="px-1 py-1 text-right">Model</th>
                          <th scope="col" className="px-1 py-1 text-right">Baseline</th>
                          <th scope="col" className="px-1 py-1 text-right">n</th>
                        </tr>
                      </thead>
                      <tbody>
                        {detail.evaluations.slice(0, 8).map((evaluation) => (
                          <tr key={`${model.key}-${evaluation.metric}-${evaluation.sample_size}`} className="border-t border-rule/60">
                            <td className="px-1 py-1 text-ink-soft">{evaluation.metric}</td>
                            <td className="px-1 py-1 text-right font-mono text-ink">{formatNumber(evaluation.value, 3)}</td>
                            <td className="px-1 py-1 text-right font-mono text-ink-soft">{formatNumber(evaluation.baseline_value, 3)}</td>
                            <td className="px-1 py-1 text-right font-mono text-ink-faint">{evaluation.sample_size ?? "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="mt-3 border-t border-rule pt-2 text-[11px] text-ink-soft">No evaluation rows returned.</p>
                )}

                <p className="mt-2 text-[10.5px] leading-relaxed text-ink-faint">
                  {model.limitations[0]} {model.limitations[1] ?? ""}
                </p>
              </Panel>
            );
          })}
        </div>
        <SourceLine>
          Intervals are empirical 80% residual intervals and are not calibrated probabilities. No model
          includes an ensemble spread. Prior approved models and their evaluation history are retained in
          the registry.
          <Link href="/data" className="ml-1 text-brand underline underline-offset-2">Registry details</Link>
        </SourceLine>
      </section>

      <section className="mt-5">
        <Panel title="Projection sources" note="Registered, not acquired. No projection value is displayed.">
          <ul className="grid gap-3 text-[12px] leading-relaxed text-ink-soft md:grid-cols-2">
            {(projections?.sources ?? []).map((source) => (
              <li key={source.id} className="border-t border-rule pt-2">
                <div className="flex items-baseline justify-between gap-2">
                  <p className="text-ink">{source.product}</p>
                  <Badge tone="muted">{source.status.replaceAll("_", " ")}</Badge>
                </div>
                <p className="mt-0.5 font-mono text-[10px] text-ink-faint">{source.scenario}</p>
                <p className="mt-1">{source.limitations[0]}</p>
              </li>
            ))}
          </ul>
          <SourceLine>
            A projection is not a forecast. No coarse model is resampled to a ward, and no single model is
            presented as the future.
          </SourceLine>
        </Panel>
      </section>
    </div>
  );
}
