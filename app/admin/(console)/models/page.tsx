import { AdminAction } from "@/components/admin/action";
import { Badge, EmptyState, KeyValue, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { loadModelsAdmin } from "@/lib/admin/console";
import { formatDateTime, formatNumber, titleCase } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

function statusTone(status: string): "ok" | "warn" | "stop" | "muted" {
  if (status === "deployed") return "ok";
  if (status === "approved" || status === "evaluating") return "warn";
  if (status === "rejected") return "stop";
  return "muted";
}

const PROMOTION_TARGETS = ["approved", "deployed", "retired", "rejected"];

export default async function ModelsPage() {
  const { models, evaluations, promotions } = await loadModelsAdmin();
  const deployed = models.filter((model) => model.status === "deployed");
  const evaluating = models.filter((model) => ["evaluating", "training"].includes(model.status));

  return (
    <div>
      <PageHeader
        eyebrow="Model governance"
        title="Model registry and deployment"
        intro="A model version is promoted only through the governed database function, with stored evaluations and a written rationale. Training or evaluation never deploys a model automatically."
        badges={
          <>
            <Badge tone={deployed.length ? "ok" : "muted"}>{deployed.length} deployed</Badge>
            <Badge tone={evaluating.length ? "warn" : "muted"}>{evaluating.length} not yet approved</Badge>
          </>
        }
      />

      <section aria-label="Model statistics" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Model versions" value={String(models.length)} note="Every version retained, including retired" />
        <Stat label="Deployed" value={String(deployed.length)} note="Operational after approval" tone={deployed.length ? "positive" : undefined} />
        <Stat label="Evaluations" value={String(evaluations.length)} note="Stored metric rows; deployment requires at least one" />
        <Stat label="Promotions" value={String(promotions.length)} note="Append-only lifecycle history" />
      </section>

      <div className="mt-6 space-y-4">
        {models.length === 0 ? (
          <EmptyState
            title="No model version is stored"
            detail="The registry is empty. No model is operational because none has been registered."
          />
        ) : (
          models.map((model) => {
            const modelEvaluations = evaluations.filter((row) => row.model_version_id === model.id);
            const modelPromotions = promotions.filter((row) => row.model_version_id === model.id);
            return (
              <Panel
                key={model.id}
                title={`${model.model_key} · ${model.version}`}
                note={`${model.name ?? "model"} · ${model.framework ?? "framework not recorded"}`}
                action={
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={statusTone(model.status)}>{model.status}</Badge>
                    <Badge tone="muted">{modelEvaluations.length} evaluation(s)</Badge>
                  </div>
                }
              >
                <div className="grid gap-4 lg:grid-cols-2">
                  <KeyValue
                    rows={[
                      ["Maintainer", model.maintainer ?? "not recorded"],
                      ["Training period", model.training_period ?? "not recorded"],
                      ["Validation period", model.validation_period ?? "not recorded"],
                      ["Approved", model.approved_at ? formatDateTime(model.approved_at) : "not approved"],
                      ["Deployed", model.deployed_at ? formatDateTime(model.deployed_at) : "not deployed"],
                      ["Retired", model.retired_at ? formatDateTime(model.retired_at) : "not retired"],
                      ["Last evaluated", model.last_evaluated_at ? formatDateTime(model.last_evaluated_at) : "not evaluated"],
                      ["Rollback of", model.rollback_of ?? "not a rollback"],
                    ]}
                  />
                  <div className="space-y-3 text-[11.5px] leading-relaxed text-ink-soft">
                    <div>
                      <p className="data-label">Validation summary</p>
                      <pre className="mt-1 max-h-[140px] overflow-auto border border-rule bg-paper p-2 font-mono text-[10px]">
                        {JSON.stringify(model.validation_summary ?? {}, null, 2)}
                      </pre>
                    </div>
                    <div>
                      <p className="data-label">Limitations</p>
                      <p className="mt-1">{model.limitations ?? "Not recorded."}</p>
                    </div>
                    <div>
                      <p className="data-label">Uncertainty</p>
                      <p className="mt-1">{model.uncertainty_note ?? "Not recorded."}</p>
                    </div>
                  </div>
                </div>

                {modelEvaluations.length > 0 ? (
                  <div className="mt-4 overflow-auto">
                    <table className="w-full min-w-[520px] border-collapse text-left text-[11px]">
                      <thead>
                        <tr className="border-b border-rule font-mono text-[9px] uppercase tracking-[0.08em] text-ink-faint">
                          <th className="px-2 py-2">Metric</th>
                          <th className="px-2 py-2 text-right">Value</th>
                          <th className="px-2 py-2 text-right">Baseline</th>
                          <th className="px-2 py-2 text-right">Sample</th>
                          <th className="px-2 py-2">Scope</th>
                          <th className="px-2 py-2">Computed</th>
                        </tr>
                      </thead>
                      <tbody>
                        {modelEvaluations.slice(0, 8).map((evaluation) => (
                          <tr key={evaluation.id} className="border-b border-rule/60">
                            <td className="px-2 py-1.5 font-mono text-[10px]">{evaluation.metric}</td>
                            <td className="px-2 py-1.5 text-right font-mono">
                              {evaluation.value === null ? "—" : formatNumber(Number(evaluation.value), 3)}
                            </td>
                            <td className="px-2 py-1.5 text-right font-mono">
                              {evaluation.baseline_value === null ? "—" : formatNumber(Number(evaluation.baseline_value), 3)}
                            </td>
                            <td className="px-2 py-1.5 text-right font-mono">{evaluation.sample_size ?? "—"}</td>
                            <td className="px-2 py-1.5 text-ink-soft">{evaluation.spatial_scope ?? "—"}</td>
                            <td className="px-2 py-1.5 font-mono text-[9.5px] text-ink-faint">
                              {formatDateTime(evaluation.computed_at)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="mt-4 border border-warning/40 bg-warning/10 px-3 py-2 text-[11.5px] text-warning">
                    This version has no stored evaluation row. The database refuses approval or deployment until one exists.
                  </p>
                )}

                <div className="mt-4 flex flex-wrap items-start gap-4 border-t border-rule pt-3">
                  <AdminAction
                    label="Promote version"
                    action="model.promote"
                    payload={{ id: model.id }}
                    noteLabel="Rationale"
                    noteRequired
                    fields={[
                      {
                        name: "toStatus",
                        label: "Target status",
                        defaultValue: model.status === "approved" ? "deployed" : "approved",
                        options: PROMOTION_TARGETS.map((value) => ({ value, label: titleCase(value) })),
                      },
                    ]}
                  />
                  <AdminAction
                    label="Retire"
                    action="model.promote"
                    payload={{ id: model.id, toStatus: "retired" }}
                    noteLabel="Rationale"
                    noteRequired
                    confirmText="Retire this model version? A deployed model will stop being operational."
                    tone="danger"
                  />
                </div>

                {modelPromotions.length > 0 ? (
                  <details className="mt-3">
                    <summary className="cursor-pointer font-mono text-[9.5px] uppercase tracking-[0.08em] text-brand">
                      Promotion history
                    </summary>
                    <ul className="mt-2 space-y-1.5 text-[11px]">
                      {modelPromotions.map((promotion) => (
                        <li key={promotion.id} className="border-t border-rule pt-1.5 first:border-0 first:pt-0">
                          <span className="font-mono text-[10px] text-ink">
                            {promotion.from_status} → {promotion.to_status}
                          </span>{" "}
                          <span className="text-ink-soft">by {promotion.actor}</span>{" "}
                          <span className="font-mono text-[9.5px] text-ink-faint">
                            {formatDateTime(promotion.occurred_at)}
                          </span>
                          <p className="text-ink-soft">{promotion.rationale}</p>
                        </li>
                      ))}
                    </ul>
                  </details>
                ) : null}
              </Panel>
            );
          })
        )}
      </div>

      <SourceLine>
        Deployment is a database-enforced lifecycle: a version must be approved, and every version must have stored
        evaluation evidence before approval. A rollback is a new version linked to the one it replaces; history is never
        rewritten.
      </SourceLine>
    </div>
  );
}
