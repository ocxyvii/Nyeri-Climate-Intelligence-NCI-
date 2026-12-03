import { AdminAction } from "@/components/admin/action";
import { Badge, EmptyState, KeyValue, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { loadVerificationConsole } from "@/lib/admin/verification";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

function statusTone(status: string): "ok" | "warn" | "stop" | "muted" | "info" {
  if (status === "pass" || status === "ok" || status === "computed" || status === "succeeded") return "ok";
  if (status === "warning" || status === "insufficient_sample" || status === "in_progress") return "warn";
  if (status === "fail" || status === "critical") return "stop";
  if (status === "missing" || status === "not_applicable" || status === "not_comparable") return "muted";
  return "info";
}

function severityTone(severity: string): "ok" | "warn" | "stop" | "muted" | "info" {
  if (severity === "critical" || severity === "high") return "stop";
  if (severity === "medium") return "warn";
  if (severity === "low") return "info";
  return "muted";
}

export default async function VerificationPage() {
  const data = await loadVerificationConsole();
  const run = data.summary.run;
  const summary = run?.summary;
  const counts = summary?.by_status ?? {};
  const findings = data.findings;
  const openNotifications = data.notifications.filter((item) => !item.acknowledged_at);
  const openImprovements = data.improvements.filter((item) =>
    ["proposed", "accepted", "in_progress"].includes(item.status),
  );
  const coverage = data.summary.coverage;

  return (
    <div>
      <PageHeader
        eyebrow="Scientific assurance"
        title="Continuous verification and data quality"
        intro="Each run checks stored data, source overlap, forecast evidence, alert verification, model monitoring and coverage. Missing evidence is recorded as missing. Software reference tests validate arithmetic, not real-world accuracy, and no check makes NCI scientifically validated."
        badges={
          <>
            <Badge tone={run ? statusTone(run.status) : "muted"}>
              {run ? `${run.kind} run · ${run.status}` : "No run stored"}
            </Badge>
            <Badge tone="muted">Engine {run?.engine_version ?? "1.0.0"}</Badge>
            {summary?.verification_status ? (
              <Badge tone={statusTone(summary.verification_status)}>{summary.verification_status}</Badge>
            ) : null}
          </>
        }
        actions={
          <AdminAction
            label="Run full verification"
            action="verification.run"
            fields={[
              {
                name: "kind",
                label: "Scope",
                defaultValue: "full",
                options: [
                  { value: "full", label: "Full framework" },
                  { value: "quality", label: "Data quality" },
                  { value: "crosscheck", label: "Source cross-check" },
                  { value: "freshness", label: "Freshness" },
                  { value: "coverage", label: "Coverage" },
                  { value: "analytical", label: "Analytical reference tests" },
                  { value: "alerts", label: "Alert verification" },
                  { value: "models", label: "Model monitoring" },
                  { value: "forecast", label: "Forecast verification" },
                ],
              },
            ]}
            tone="primary"
            confirmText="Run the selected verification checks against stored data now? A full run can take about two minutes."
          />
        }
      />

      {data.errors.length > 0 ? (
        <div className="mt-5 border border-warning/40 bg-warning/5 px-4 py-3">
          <p className="data-label">Partial load</p>
          <ul className="mt-1 space-y-1 text-[11.5px] leading-relaxed text-ink-soft">
            {data.errors.map((error) => (
              <li key={error}>{error}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <section aria-label="Verification summary" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="Last run"
          value={run ? formatDateTime(run.started_at) : "None"}
          note={run ? `${run.kind} · ${run.engine_version}` : "Run the framework to create evidence."}
        />
        <Stat
          label="Findings"
          value={String(summary?.findings ?? 0)}
          note={`${counts.pass ?? 0} pass · ${counts.warning ?? 0} warning · ${counts.missing ?? 0} missing`}
        />
        <Stat
          label="Failing checks"
          value={String(counts.fail ?? 0)}
          tone={(counts.fail ?? 0) > 0 ? "warning" : "positive"}
          note={(counts.fail ?? 0) > 0 ? "Inspect the findings below before publishing." : "No check failed in this run."}
        />
        <Stat
          label="Open follow-up"
          value={String(openNotifications.length + openImprovements.length)}
          note={`${openNotifications.length} notification(s) · ${openImprovements.length} improvement action(s)`}
        />
      </section>

      <section className="mt-6 grid gap-5 lg:grid-cols-[1.35fr_1fr]">
        <Panel
          title="Coverage is not uniform"
          note="Measured from stored rows at constituency centroids; it does not describe wards, farms or residents."
        >
          {coverage ? (
            <>
              <KeyValue
                rows={[
                  ["Areas observed", `${coverage.areas_observed ?? 0} of ${coverage.areas_total ?? 0}`],
                  ["Stored cells", String(coverage.cells ?? 0)],
                  ["Sources represented", (coverage.sources ?? []).join(", ") || "none"],
                  ["Areas missing", (coverage.areas_missing ?? []).join(", ") || "none in the stored set"],
                  ["Limited coverage", (coverage.areas_limited ?? []).join(", ") || "none"],
                  ["Poor coverage", (coverage.areas_poor ?? []).join(", ") || "none"],
                  ["Generated", data.summary.coverage_generated_at ? formatDateTime(data.summary.coverage_generated_at) : "unknown"],
                ]}
              />
              <div className="mt-3 max-h-48 overflow-auto">
                <table className="w-full text-left text-[11px]">
                  <thead className="sticky top-0 bg-paper">
                    <tr className="border-b border-rule">
                      <th className="py-1.5 pr-2 font-medium text-ink">Variable</th>
                      <th className="py-1.5 pr-2 text-right font-medium text-ink">Areas</th>
                      <th className="py-1.5 pr-2 text-right font-medium text-ink">Cells</th>
                      <th className="py-1.5 text-right font-medium text-ink">Records</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(coverage.variables ?? {}).map(([variable, value]) => (
                      <tr key={variable} className="border-b border-rule/60">
                        <td className="py-1.5 pr-2 font-mono text-[10px] text-ink-soft">{variable}</td>
                        <td className="py-1.5 pr-2 text-right">{value.areas}</td>
                        <td className="py-1.5 pr-2 text-right">{value.cells}</td>
                        <td className="py-1.5 text-right">{value.records.toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : (
            <EmptyState
              title="No coverage report is stored"
              detail="Coverage is reported as unavailable rather than assumed complete. Run the coverage check."
            />
          )}
          <SourceLine>{coverage?.note ?? data.summary.note}</SourceLine>
        </Panel>

        <Panel title="Cross-source comparison" note="Independent sources are compared only where definitions, units and periods are comparable.">
          {data.crossValidation.length === 0 ? (
            <EmptyState
              title="No cross-source report"
              detail="No comparable independent pair is stored. NCI does not compare a product with itself."
            />
          ) : (
            <ul className="space-y-3">
              {data.crossValidation.map((row) => (
                <li key={row.variable} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-[10.5px] text-ink">{row.variable}</span>
                    <Badge tone={statusTone(row.status)}>{row.status.replaceAll("_", " ")}</Badge>
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-ink-soft">{row.explanation}</p>
                  <p className="mt-1 font-mono text-[9.5px] text-ink-faint">
                    {row.source_a} vs {row.source_b} · {row.pairs} paired day(s)
                  </p>
                </li>
              ))}
            </ul>
          )}
          <SourceLine>
            Disagreement is not treated as one source being wrong. Resolution, methodology and processing version
            are reported with the comparison.
          </SourceLine>
        </Panel>
      </section>

      <Panel
        title="Findings from the latest run"
        note="Every check the run performed, including unavailable evidence. A missing check is not a pass."
        className="mt-5"
      >
        {findings.length === 0 ? (
          <EmptyState title="No findings" detail="No verification run has stored findings." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-[11.5px]">
              <thead>
                <tr className="border-b border-rule">
                  <th className="py-2 pr-3 font-medium text-ink">Domain</th>
                  <th className="py-2 pr-3 font-medium text-ink">Check</th>
                  <th className="py-2 pr-3 font-medium text-ink">Status</th>
                  <th className="py-2 pr-3 font-medium text-ink">Severity</th>
                  <th className="py-2 font-medium text-ink">What the evidence shows</th>
                </tr>
              </thead>
              <tbody>
                {findings.map((finding) => (
                  <tr key={`${finding.domain}-${finding.check_name}`} className="border-b border-rule/60 align-top">
                    <td className="py-2 pr-3 font-mono text-[10px] text-ink-soft">{finding.domain}</td>
                    <td className="py-2 pr-3 font-mono text-[10px] text-ink">{finding.check_name}</td>
                    <td className="py-2 pr-3">
                      <Badge tone={statusTone(finding.status)}>{finding.status}</Badge>
                    </td>
                    <td className="py-2 pr-3">
                      <Badge tone={severityTone(finding.severity)}>{finding.severity}</Badge>
                    </td>
                    <td className="py-2 leading-relaxed text-ink-soft">{finding.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <SourceLine>
          Extreme values are flagged, not deleted. A value inside its physical range remains stored even when it is
          unusual, so a genuine extreme event is not silently removed.
        </SourceLine>
      </Panel>

      <section className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel title="Analytical reference tests" note="Arithmetic and definition checks with a named reference. Passing them does not prove Nyeri accuracy.">
          {data.analytical.length === 0 ? (
            <EmptyState title="No reference results" detail="Run the analytical verification step." />
          ) : (
            <ul className="space-y-2">
              {data.analytical.map((test) => (
                <li key={test.test_key} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[12px] text-ink">{test.description}</span>
                    <Badge tone={statusTone(test.status)}>{test.status}</Badge>
                  </div>
                  <p className="mt-1 text-[10.5px] leading-relaxed text-ink-faint">
                    {test.test_key} · {test.reference}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel title="Model monitoring" note="Evidence only. NCI never retrains or replaces an operational model from this page.">
          {data.models.length === 0 ? (
            <EmptyState
              title="No model is registered"
              detail="Prediction distribution, input drift and model performance cannot be monitored until a version exists. This is a gap, not a passed check."
            />
          ) : (
            <ul className="space-y-2">
              {data.models.map((model) => (
                <li key={model.model_key} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-[10.5px] text-ink">{model.model_key}</span>
                    <Badge tone={statusTone(model.status)}>{model.status}</Badge>
                  </div>
                  {model.recommendation ? (
                    <p className="mt-1 text-[11px] leading-relaxed text-ink-soft">{model.recommendation}</p>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
          <SourceLine>A review notification is advisory. Promotion still requires stored validation and human approval.</SourceLine>
        </Panel>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel title="Monitoring notifications" note="Critical staleness and model review requests. Acknowledgement is recorded and audited.">
          {data.notifications.length === 0 ? (
            <EmptyState title="No notification is stored" detail="No critical condition has been raised by a verification run." />
          ) : (
            <ul className="space-y-3">
              {data.notifications.map((item) => (
                <li key={item.id} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={severityTone(item.severity)}>{item.severity}</Badge>
                    <span className="text-[12px] font-medium text-ink">{item.title}</span>
                    <Badge tone={item.acknowledged_at ? "ok" : "warn"}>
                      {item.acknowledged_at ? "acknowledged" : "open"}
                    </Badge>
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-ink-soft">{item.detail}</p>
                  <p className="mt-1 font-mono text-[9.5px] text-ink-faint">
                    {item.domain} · {formatDateTime(item.created_at)}
                  </p>
                  {!item.acknowledged_at ? (
                    <div className="mt-2">
                      <AdminAction
                        label="Acknowledge"
                        action="verification.acknowledge"
                        payload={{ id: item.id }}
                        noteLabel="Acknowledgement note"
                        compact
                      />
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel title="Continuous improvement register" note="Proposed from actual findings. A decision and note are required before closure.">
          {data.improvements.length === 0 ? (
            <EmptyState
              title="No improvement action is recorded"
              detail="High and critical findings create proposals automatically. Medium findings remain in the register for review."
            />
          ) : (
            <ul className="space-y-3">
              {data.improvements.map((item) => (
                <li key={item.id} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={severityTone(item.priority)}>{item.priority}</Badge>
                    <span className="text-[12px] font-medium text-ink">{item.title}</span>
                    <Badge tone={item.status === "done" ? "ok" : item.status === "rejected" ? "muted" : "warn"}>
                      {item.status.replaceAll("_", " ")}
                    </Badge>
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-ink-soft">{item.description}</p>
                  <p className="mt-1 font-mono text-[9.5px] text-ink-faint">
                    {item.source} · opened {formatDateTime(item.created_at)}
                  </p>
                  {item.status !== "done" && item.status !== "rejected" ? (
                    <div className="mt-2">
                      <AdminAction
                        label="Record decision"
                        action="verification.improvement"
                        payload={{ id: item.id }}
                        fields={[
                          {
                            name: "status",
                            label: "Decision",
                            defaultValue: "accepted",
                            options: [
                              { value: "accepted", label: "Accept" },
                              { value: "in_progress", label: "Start work" },
                              { value: "done", label: "Complete" },
                              { value: "rejected", label: "Reject" },
                            ],
                          },
                        ]}
                        noteLabel="Decision note"
                        compact
                      />
                    </div>
                  ) : item.decision_note ? (
                    <p className="mt-1 text-[10.5px] text-ink-faint">{item.decision_note}</p>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </section>

      <Panel title="What this page does not establish" note="Evidence boundaries are part of the result." className="mt-5">
        <ul className="space-y-2 text-[12px] leading-relaxed text-ink-soft">
          <li>· No station observations are stored, so forecast and alert accuracy against ground truth is unmeasured.</li>
          <li>· One forecast source is stored, so no independent cross-source statistic can be computed.</li>
          <li>· One alert exists and it has insufficient evidence for a correct/false/missed classification.</li>
          <li>· Reference tests check arithmetic and definitions, not the scientific validity of the Nyeri product.</li>
          <li>· Coverage describes stored constituency cells, not uniform county, ward or farm coverage.</li>
        </ul>
        <SourceLine>
          A successful run means the checks that could execute did execute. It is not a certification. Engine{" "}
          {run?.engine_version ?? "1.0.0"} · methodology {data.summary.methodology_version ?? "1.0.0"}.
        </SourceLine>
      </Panel>
    </div>
  );
}
