import { AdminAction } from "@/components/admin/action";
import { Badge, EmptyState, KeyValue, PageHeader, Panel, SourceLine, Stat } from "@/components/ui/kit";
import { loadDatasets } from "@/lib/admin/console";
import { formatDateTime, titleCase } from "@/lib/format";

export const dynamic = "force-dynamic";
export const revalidate = 0;

const TRANSITIONS: Record<string, string[]> = {
  draft: ["submitted", "archived"],
  submitted: ["under_review", "quarantined", "rejected", "archived"],
  under_review: ["approved", "rejected", "quarantined", "archived"],
  quarantined: ["under_review", "rejected", "archived"],
  approved: ["ingestion_pending", "restricted", "archived"],
  ingestion_pending: ["processing", "quarantined", "rejected", "archived"],
  processing: ["published", "restricted", "quarantined", "rejected", "archived"],
  restricted: ["published", "archived"],
  published: ["archived"],
  rejected: ["archived", "draft"],
  archived: [],
};

const DESTRUCTIVE = new Set(["rejected", "quarantined", "archived"]);

function statusTone(status: string): "ok" | "warn" | "stop" | "muted" {
  if (["published", "approved"].includes(status)) return "ok";
  if (["submitted", "under_review", "processing", "ingestion_pending"].includes(status)) return "warn";
  if (["rejected", "quarantined", "withdrawn"].includes(status)) return "stop";
  return "muted";
}

const CLASSIFICATIONS = [
  "public",
  "open_licensed",
  "restricted",
  "commercial",
  "institutional",
  "sensitive",
];

const LICENCE_STATES = ["unreviewed", "confirmed", "requires_review", "restricted"];

export default async function DatasetsPage() {
  const { datasets, submissions, quality } = await loadDatasets();
  const awaiting = submissions.filter((row) => ["submitted", "under_review"].includes(row.status));
  const unreviewed = datasets.filter((row) => row.license_review_status !== "confirmed");

  return (
    <div>
      <PageHeader
        eyebrow="Data governance"
        title="Datasets and submissions"
        intro="A submission is not a published dataset. Approval, ingestion and publication are separate recorded transitions, and a published dataset must keep a completed licence review."
        badges={
          <>
            <Badge tone="info">{datasets.length} dataset(s)</Badge>
            <Badge tone={awaiting.length > 0 ? "warn" : "ok"}>
              {awaiting.length} awaiting review
            </Badge>
            <Badge tone={unreviewed.length > 0 ? "warn" : "ok"}>
              {unreviewed.length} licence review(s) outstanding
            </Badge>
          </>
        }
      />

      <section aria-label="Dataset statistics" className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Datasets" value={String(datasets.length)} note={`${datasets.filter((row) => row.status === "published").length} published`} />
        <Stat label="Submissions" value={String(submissions.length)} note={`${awaiting.length} awaiting a reviewer`} tone={awaiting.length ? "warning" : undefined} />
        <Stat label="Restricted" value={String(datasets.filter((row) => !["public", "open_licensed"].includes(row.classification)).length)} note="Restricted, commercial, institutional or sensitive" />
        <Stat label="Failed quality checks" value={String(quality.filter((row) => row.status === "fail").length)} note="Stored quality checks across all versions" tone={quality.some((row) => row.status === "fail") ? "warning" : undefined} />
      </section>

      <Panel title="Catalogue" note="Metadata, provenance class, licence state and temporal coverage as stored." className="mt-6">
        {datasets.length === 0 ? (
          <EmptyState title="No dataset is stored" detail="The catalogue is empty; no example dataset is shown." />
        ) : (
          <div className="overflow-auto">
            <table className="w-full min-w-[980px] border-collapse text-left text-[11.5px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                  <th className="px-2 py-2">Dataset</th>
                  <th className="px-2 py-2">Provider</th>
                  <th className="px-2 py-2">Status</th>
                  <th className="px-2 py-2">Class</th>
                  <th className="px-2 py-2">Licence review</th>
                  <th className="px-2 py-2">Temporal coverage</th>
                  <th className="px-2 py-2">Versions</th>
                  <th className="px-2 py-2">Review</th>
                </tr>
              </thead>
              <tbody>
                {datasets.map((dataset) => {
                  const latestVersion = [...(dataset.dataset_versions ?? [])].sort((a, b) =>
                    String(b.temporal_end ?? "").localeCompare(String(a.temporal_end ?? "")),
                  )[0];
                  return (
                    <tr key={dataset.id} className="border-b border-rule/60 align-top">
                      <td className="px-2 py-2">
                        <span className="block text-[12px] font-medium text-ink">{dataset.name}</span>
                        <span className="block font-mono text-[9.5px] text-ink-faint">{dataset.slug}</span>
                        {dataset.data_custodian ? (
                          <span className="block text-[10px] text-ink-soft">custodian: {dataset.data_custodian}</span>
                        ) : null}
                      </td>
                      <td className="px-2 py-2 text-ink-soft">{dataset.data_providers?.name ?? "not linked"}</td>
                      <td className="px-2 py-2"><Badge tone={statusTone(dataset.status)}>{dataset.status}</Badge></td>
                      <td className="px-2 py-2 text-ink-soft">{dataset.classification.replaceAll("_", " ")}</td>
                      <td className="px-2 py-2">
                        <Badge tone={dataset.license_review_status === "confirmed" ? "ok" : "warn"}>
                          {dataset.license_review_status}
                        </Badge>
                      </td>
                      <td className="px-2 py-2 font-mono text-[10px] text-ink-faint">
                        {dataset.coverage_temporal_start ?? "—"} → {dataset.coverage_temporal_end ?? "—"}
                        {dataset.geographic_coverage ? (
                          <span className="mt-1 block font-sans text-[10px] text-ink-soft">{dataset.geographic_coverage}</span>
                        ) : null}
                      </td>
                      <td className="px-2 py-2 text-[10.5px] text-ink-soft">
                        {(dataset.dataset_versions ?? []).length} version(s)
                        {latestVersion ? (
                          <span className="mt-1 block font-mono text-[9px] text-ink-faint">
                            {latestVersion.version_label} · {latestVersion.status}
                            {latestVersion.record_count !== null ? ` · ${latestVersion.record_count} rows` : ""}
                          </span>
                        ) : null}
                      </td>
                      <td className="px-2 py-2">
                        <details>
                          <summary className="cursor-pointer font-mono text-[9.5px] uppercase tracking-[0.06em] text-brand">
                            Licence review
                          </summary>
                          <div className="mt-2 w-[260px]">
                            <AdminAction
                              label="Record decision"
                              action="dataset.license"
                              payload={{ id: dataset.id }}
                              noteLabel="Review evidence"
                              noteRequired
                              fields={[
                                {
                                  name: "classification",
                                  label: "Classification",
                                  defaultValue: dataset.classification,
                                  options: CLASSIFICATIONS.map((value) => ({ value, label: value.replaceAll("_", " ") })),
                                },
                                {
                                  name: "licenseReviewStatus",
                                  label: "Licence outcome",
                                  defaultValue: dataset.license_review_status,
                                  options: LICENCE_STATES.map((value) => ({ value, label: value })),
                                },
                              ]}
                            />
                          </div>
                        </details>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <SourceLine>
          A published dataset cannot be moved to a restricted classification without archiving or withdrawing it first.
          The console refuses that change; it does not silently unpublish.
        </SourceLine>
      </Panel>

      <Panel title="Submission review queue" note="Each transition is checked against the database state machine and written to the audit log." className="mt-5">
        {submissions.length === 0 ? (
          <EmptyState
            title="No submission is stored"
            detail="No organisation has submitted a dataset through the controlled intake queue."
          />
        ) : (
          <ul className="space-y-4">
            {submissions.map((submission) => {
              const next = TRANSITIONS[submission.status] ?? [];
              return (
                <li key={submission.id} className="border-t border-rule pt-4 first:border-0 first:pt-0">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="text-[13px] font-medium text-ink">{submission.name}</p>
                      <p className="mt-0.5 font-mono text-[9.5px] text-ink-faint">
                        {submission.slug} · {submission.provider_name}
                      </p>
                      <p className="mt-1 text-[11.5px] text-ink-soft">
                        {submission.classification.replaceAll("_", " ")} ·{" "}
                        {submission.licence ?? "licence not provided"} ·{" "}
                        {submission.geographic_coverage ?? "coverage not provided"}
                      </p>
                      {submission.decision_note ? (
                        <p className="mt-1 border-l-2 border-rule pl-2 text-[11px] text-ink-soft">
                          Decision: {submission.decision_note}
                        </p>
                      ) : null}
                    </div>
                    <div className="text-right">
                      <Badge tone={statusTone(submission.status)}>{submission.status}</Badge>
                      <p className="mt-1 font-mono text-[9px] text-ink-faint">
                        changed {formatDateTime(submission.state_changed_at)}
                      </p>
                      {submission.reviewed_by ? (
                        <p className="font-mono text-[9px] text-ink-faint">by {submission.reviewed_by}</p>
                      ) : null}
                    </div>
                  </div>
                  {next.length === 0 ? (
                    <p className="mt-2 text-[11px] text-ink-faint">No further transition is permitted.</p>
                  ) : (
                    <div className="mt-3 flex flex-wrap items-start gap-3">
                      {next.map((to) => (
                        <AdminAction
                          key={to}
                          label={titleCase(to)}
                          action="submission.review"
                          payload={{ id: submission.id, to }}
                          confirmText={`Move ${submission.name} from ${submission.status} to ${to}?`}
                          noteLabel={DESTRUCTIVE.has(to) ? "Decision note" : "Review note"}
                          noteRequired={DESTRUCTIVE.has(to)}
                          tone={to === "rejected" || to === "quarantined" ? "danger" : to === "published" || to === "approved" ? "primary" : "default"}
                          compact
                        />
                      ))}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Panel>

      <section className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel title="Quality reports" note="Stored validation checks. `missing` means the check could not run; it is not a pass.">
          {quality.length === 0 ? (
            <EmptyState title="No quality report is stored" detail="No ingestion run has written a validation result." />
          ) : (
            <ul className="max-h-[360px] space-y-2 overflow-auto text-[11px]">
              {quality.slice(0, 40).map((report) => (
                <li key={report.id} className="border-t border-rule pt-2 first:border-0 first:pt-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={report.status === "pass" ? "ok" : report.status === "fail" ? "stop" : "warn"}>
                      {report.status}
                    </Badge>
                    <span className="font-mono text-[9.5px] text-ink">{report.check_name}</span>
                    <span className="font-mono text-[9px] text-ink-faint">{formatDateTime(report.created_at)}</span>
                  </div>
                  {report.message ? <p className="mt-1 text-ink-soft">{report.message}</p> : null}
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel title="Archive and retention" note="No source data is deleted by an administrative control.">
          <KeyValue
            rows={[
              ["Archive transition", "A submission moves to archived; the source file and metadata are retained."],
              ["Dataset status", "Deprecated and withdrawn remain queryable for history; the console does not delete rows."],
              ["Licence evidence", "Every decision records the reviewer, timestamp and note."],
              ["Retention policy", "Stored in platform settings; no automatic deletion runs without an approved policy."],
            ]}
          />
          <SourceLine>
            Quarantine isolates a submission from publication; it does not destroy the uploaded file. Removal of a
            source asset requires a separate, documented data-owner decision.
          </SourceLine>
        </Panel>
      </section>
    </div>
  );
}
