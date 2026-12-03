"""Summarise the existing forecast and warning verification ledgers.

Stage 12 owns forecast pairing and warning evaluation. This module does not
duplicate that calculation; it checks whether the ledgers contain a usable
sample and surfaces the result in the continuous verification record.
"""

from __future__ import annotations

from typing import Any, Dict, List

from .store import Store
from .types import Finding


def run_forecast_monitoring(store: Store, run_id: str) -> tuple[List[Finding], Dict[str, Any]]:
    with store.connection() as conn:
        verification = conn.execute(
            """
            select count(*) as total,
                   count(*) filter (where status = 'computed') as computed,
                   count(*) filter (where status = 'insufficient_sample') as insufficient,
                   max(computed_at) as latest
            from public.forecast_verifications
            """
        ).fetchone()
        warnings = conn.execute(
            """
            select status, rules_evaluated, candidates, alerts_created, finished_at, error
            from public.warning_evaluations
            order by started_at desc limit 5
            """
        ).fetchall()
        runs = conn.execute(
            """
            select count(*) as total,
                   count(*) filter (where run_issue_at is null) as issue_time_missing,
                   count(*) filter (where retrieval_at is null) as retrieval_missing
            from public.forecast_runs
            """
        ).fetchone()

    findings: List[Finding] = []
    if verification["total"] == 0:
        findings.append(
            Finding(
                "forecast", "verification.present", "missing", "medium",
                "No forecast verification row exists. Run `nci-forecast verify` once observations overlap stored forecasts.",
                "forecast_verification", None,
            )
        )
    elif verification["computed"] == 0:
        findings.append(
            Finding(
                "forecast", "verification.sample", "warning", "medium",
                f"{verification['total']} verification row(s) exist but none has a usable sample; "
                f"{verification['insufficient']} are withheld. No skill metric may be claimed.",
                "forecast_verification", None,
                {"latest": verification["latest"], "total": verification["total"]},
            )
        )
    else:
        findings.append(
            Finding(
                "forecast", "verification.sample", "pass", "info",
                f"{verification['computed']} verification row(s) have a usable sample; "
                f"{verification['insufficient']} remain withheld.",
                "forecast_verification", None,
                {"latest": verification["latest"]},
            )
        )

    if not warnings:
        findings.append(
            Finding(
                "forecast", "warnings.evaluated", "missing", "low",
                "No warning evaluation has run; alert drafting from forecast thresholds is unmeasured.",
                "warning_evaluation", None,
            )
        )
    else:
        latest = warnings[0]
        status = "fail" if latest["status"] == "failed" else "pass"
        findings.append(
            Finding(
                "forecast", "warnings.evaluated", status, "medium" if status == "fail" else "info",
                (
                    f"Latest warning evaluation is {latest['status']} with "
                    f"{latest['rules_evaluated']} rule(s), {latest['candidates']} candidate(s) and "
                    f"{latest['alerts_created']} alert(s) created."
                ),
                "warning_evaluation", None,
                {"finished_at": latest["finished_at"], "error": latest["error"]},
            )
        )

    if runs["total"] == 0:
        findings.append(
            Finding(
                "forecast", "runs.present", "missing", "high",
                "No forecast run is stored; no forecast performance can be evaluated.",
                "forecast_run", None,
            )
        )
    else:
        missing_issue = runs["issue_time_missing"]
        findings.append(
            Finding(
                "forecast", "runs.provenance", "warning" if missing_issue else "pass",
                "low" if missing_issue else "info",
                (
                    f"{missing_issue} of {runs['total']} run(s) lack a provider issue time; "
                    "lead time is therefore reported only where the retrieval time supports it."
                    if missing_issue
                    else "Every forecast run records its provider issue time."
                ),
                "forecast_run", None,
                {"runs": runs["total"], "issue_time_missing": missing_issue},
            )
        )

    return findings, {
        "verification_rows": verification["total"],
        "computed": verification["computed"],
        "insufficient": verification["insufficient"],
        "warning_evaluations": len(warnings),
        "runs": runs["total"],
    }
