import { Badge, EmptyState, KeyValue, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { loadForecastsAdmin } from "@/lib/admin/console";
import { formatDateTime, formatNumber } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type Product = { slug?: string; name?: string; model_name?: string; is_experimental?: boolean };

function productOf(run: { forecast_products?: unknown }): Product | null {
  const value = run.forecast_products;
  if (!value) return null;
  return (Array.isArray(value) ? value[0] : value) as Product;
}

function statusTone(status: string): "ok" | "warn" | "stop" | "muted" {
  if (status === "succeeded") return "ok";
  if (status === "failed") return "stop";
  if (status === "running") return "warn";
  return "muted";
}

export default async function ForecastsPage() {
  const { runs, verifications, evaluations, products } = await loadForecastsAdmin();
  const computed = verifications.filter((row) => row.status === "computed");
  const withheld = verifications.filter((row) => row.status === "insufficient_sample");

  return (
    <div>
      <PageHeader
        eyebrow="Forecast and model governance"
        title="Forecast runs and verification"
        intro="Each run is stored independently with its model, label, issue and valid times. No run overwrites an earlier one. Verification metrics are withheld below the minimum sample."
        badges={
          <>
            <Badge tone="info">{runs.length} run(s)</Badge>
            <Badge tone={withheld.length > 0 ? "warn" : "ok"}>{withheld.length} withheld verification(s)</Badge>
          </>
        }
      />

      <section aria-label="Forecast statistics" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Forecast runs" value={String(runs.length)} note="Recent 200 runs ordered by generation time" />
        <Stat label="Forecast products" value={String(products.length)} note="Registered provider products" />
        <Stat label="Verified metrics" value={String(computed.length)} note="Rows with a sufficient paired sample" tone="positive" />
        <Stat label="Withheld" value={String(withheld.length)} note="Pair count below the minimum; no skill claimed" tone={withheld.length ? "warning" : undefined} />
      </section>

      <Panel title="Run history" note="Generated at is the retrieval/assembly time. A provider that does not expose its cycle issue time is not given a fabricated one." className="mt-6">
        {runs.length === 0 ? (
          <EmptyState
            title="No forecast run is stored"
            detail="Run `nci-forecast ingest` or the live worker to acquire a real model forecast. No placeholder run is shown."
          />
        ) : (
          <div className="overflow-auto">
            <table className="w-full min-w-[960px] border-collapse text-left text-[11.5px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                  <th className="px-2 py-2">Product / model</th>
                  <th className="px-2 py-2">Run label</th>
                  <th className="px-2 py-2">Generated</th>
                  <th className="px-2 py-2">Valid from</th>
                  <th className="px-2 py-2">Valid to</th>
                  <th className="px-2 py-2">Horizon</th>
                  <th className="px-2 py-2">Status</th>
                  <th className="px-2 py-2">Metadata</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => {
                  const product = productOf(run);
                  const metadata = (run.metadata ?? {}) as Record<string, unknown>;
                  return (
                    <tr key={run.id as string} className="border-b border-rule/60 align-top">
                      <td className="px-2 py-2">
                        <span className="block font-mono text-[10.5px] text-ink">{product?.slug ?? "unknown"}</span>
                        <span className="block text-[10px] text-ink-soft">{product?.model_name ?? "model not recorded"}</span>
                        {product?.is_experimental ? (
                          <span className="mt-1 block font-mono text-[9px] uppercase text-warning">experimental</span>
                        ) : null}
                      </td>
                      <td className="px-2 py-2 font-mono text-[10px] text-ink-soft">{String(run.run_label)}</td>
                      <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">{formatDateTime(run.generated_at as string)}</td>
                      <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">{formatDateTime(run.valid_from as string)}</td>
                      <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">{formatDateTime(run.valid_to as string)}</td>
                      <td className="px-2 py-2 font-mono text-[10px] text-ink-soft">
                        {run.horizon_hours ? `${run.horizon_hours} h` : "—"}
                      </td>
                      <td className="px-2 py-2"><Badge tone="muted">{String(run.status)}</Badge></td>
                      <td className="max-w-[220px] px-2 py-2 text-[10px] leading-snug text-ink-soft">
                        {typeof metadata.run_issue_at === "string" ? `issue ${formatDateTime(metadata.run_issue_at)}` : "issue time not exposed"}
                        {typeof metadata.retrieved_at === "string" ? (
                          <span className="mt-1 block font-mono text-[9px] text-ink-faint">
                            retrieved {formatDateTime(metadata.retrieved_at)}
                          </span>
                        ) : null}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <SourceLine>
          Agreement between two models is not proof that a forecast is correct. Each run keeps its own model identity; the
          console does not average incompatible forecasts.
        </SourceLine>
      </Panel>

      <section className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel title="Verification ledger" note="MAE, RMSE, bias and event scores only where the paired sample is adequate.">
          {verifications.length === 0 ? (
            <EmptyState
              title="No verification row is stored"
              detail="Run `nci-forecast verify` after the reference observation period overlaps the forecast. No accuracy is claimed before then."
            />
          ) : (
            <div className="max-h-[420px] overflow-auto">
              <table className="w-full min-w-[560px] border-collapse text-left text-[11px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[9px] uppercase tracking-[0.08em] text-ink-faint">
                    <th className="px-2 py-2">Model / variable</th>
                    <th className="px-2 py-2">Lead</th>
                    <th className="px-2 py-2 text-right">Pairs</th>
                    <th className="px-2 py-2 text-right">MAE</th>
                    <th className="px-2 py-2 text-right">RMSE</th>
                    <th className="px-2 py-2 text-right">Bias</th>
                    <th className="px-2 py-2">State</th>
                  </tr>
                </thead>
                <tbody>
                  {verifications.map((row) => (
                    <tr key={row.id as string} className="border-b border-rule/60">
                      <td className="px-2 py-2">
                        <span className="font-mono text-[10px]">{String(row.model_key ?? row.product_slug)}</span>
                        <span className="block text-[9.5px] text-ink-faint">{String(row.variable)} · {String(row.location_slug)}</span>
                      </td>
                      <td className="px-2 py-2 font-mono text-[10px]">{row.lead_hours ? `${row.lead_hours} h` : "—"}</td>
                      <td className="px-2 py-2 text-right font-mono">{String(row.pairs)}</td>
                      <td className="px-2 py-2 text-right font-mono">{row.mae === null ? "—" : formatNumber(row.mae as number, 2)}</td>
                      <td className="px-2 py-2 text-right font-mono">{row.rmse === null ? "—" : formatNumber(row.rmse as number, 2)}</td>
                      <td className="px-2 py-2 text-right font-mono">{row.bias === null ? "—" : formatNumber(row.bias as number, 2)}</td>
                      <td className="px-2 py-2">
                        <Badge tone={row.status === "computed" ? "ok" : "warn"}>{String(row.status)}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <SourceLine>Never treat a metric computed on a small sample as proof of forecast accuracy.</SourceLine>
        </Panel>

        <Panel title="Warning evaluation ledger" note="What each detection run evaluated and drafted.">
          {evaluations.length === 0 ? (
            <EmptyState title="No detection run is stored" detail="Run `nci-forecast detect` to evaluate the documented rules." />
          ) : (
            <div className="overflow-auto">
              <table className="w-full min-w-[520px] border-collapse text-left text-[11px]">
                <thead>
                  <tr className="border-b border-rule font-mono text-[9px] uppercase tracking-[0.08em] text-ink-faint">
                    <th className="px-2 py-2">Started</th>
                    <th className="px-2 py-2">Status</th>
                    <th className="px-2 py-2 text-right">Rules</th>
                    <th className="px-2 py-2 text-right">Candidates</th>
                    <th className="px-2 py-2 text-right">Drafted</th>
                    <th className="px-2 py-2 text-right">Reaffirmed</th>
                  </tr>
                </thead>
                <tbody>
                  {evaluations.map((row) => (
                    <tr key={row.id as string} className="border-b border-rule/60">
                      <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">{formatDateTime(row.started_at as string)}</td>
                      <td className="px-2 py-2"><Badge tone={statusTone(String(row.status))}>{String(row.status)}</Badge></td>
                      <td className="px-2 py-2 text-right font-mono">{String(row.rules_evaluated)}</td>
                      <td className="px-2 py-2 text-right font-mono">{String(row.candidates)}</td>
                      <td className="px-2 py-2 text-right font-mono">{String(row.alerts_created)}</td>
                      <td className="px-2 py-2 text-right font-mono">{String(row.alerts_reaffirmed)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </section>

      <Panel title="Forecast products" note="Registered products and their model identity." className="mt-5">
        {products.length === 0 ? (
          <EmptyState title="No forecast product is registered" detail="Products are created when a provider run is first stored." />
        ) : (
          <KeyValue
            rows={products.map((product) => [
              String(product.slug),
              `${String(product.name)} · ${String(product.model_name ?? "model not recorded")}${
                product.is_experimental ? " · experimental" : ""
              }`,
            ])}
          />
        )}
        <SourceLine>
          A model product is not an official forecast. NCI labels forecast-derived signals as experimental and requires
          review before publication.
        </SourceLine>
      </Panel>
    </div>
  );
}
