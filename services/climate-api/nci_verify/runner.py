"""Orchestrate one verification run and persist its evidence."""

from __future__ import annotations

from typing import Any, Dict, List

from nci_live.config import load_settings

from . import ENGINE_VERSION
from .alert_verification import run_alert_verification
from .analytical import run_analytical
from .coverage import run_coverage
from .crosscheck import run_crosscheck
from .forecast_monitoring import run_forecast_monitoring
from .freshness import run_freshness
from .model_monitoring import run_model_monitoring
from .quality import run_quality
from .store import Store
from .types import Finding

KINDS = {
    "full", "quality", "freshness", "cross_source", "forecast",
    "alert", "model", "coverage", "analytical",
}

STEPS = {
    "quality": run_quality,
    "freshness": run_freshness,
    "cross_source": run_crosscheck,
    "forecast": run_forecast_monitoring,
    "alert": run_alert_verification,
    "model": run_model_monitoring,
    "coverage": run_coverage,
    "analytical": run_analytical,
}


def _status(findings: List[Finding]) -> str:
    if any(item.status == "fail" for item in findings):
        return "failed"
    if any(item.status in {"warning", "missing"} for item in findings):
        return "warning"
    return "passed"


def _summary(findings: List[Finding]) -> Dict[str, Any]:
    by_status: Dict[str, int] = {}
    by_severity: Dict[str, int] = {}
    by_domain: Dict[str, Dict[str, int]] = {}
    for item in findings:
        by_status[item.status] = by_status.get(item.status, 0) + 1
        by_severity[item.severity] = by_severity.get(item.severity, 0) + 1
        domain = by_domain.setdefault(item.domain, {})
        domain[item.status] = domain.get(item.status, 0) + 1
    return {
        "verification_status": _status(findings),
        "findings": len(findings),
        "by_status": by_status,
        "by_severity": by_severity,
        "by_domain": by_domain,
        "note": (
            "A missing check means evidence was unavailable. It is not a pass. "
            "Passing reference tests validate arithmetic, not real-world accuracy."
        ),
    }


def _propose_improvements(store: Store, findings: List[Finding]) -> int:
    created = 0
    for item in findings:
        if item.severity not in {"high", "critical"}:
            continue
        if item.status not in {"fail", "warning"}:
            continue
        title = f"Resolve {item.domain} finding: {item.check_name}"
        proposal = store.propose_improvement(
            title=title,
            description=item.message,
            source="verification",
            priority="critical" if item.severity == "critical" else "high",
            evidence={
                "domain": item.domain,
                "check_name": item.check_name,
                "entity_type": item.entity_type,
                "entity_id": item.entity_id,
                "details": item.details,
            },
            created_by="nci-verify",
        )
        if proposal:
            created += 1
    return created


def run(kind: str = "full", *, dsn: str | None = None) -> Dict[str, Any]:
    if kind not in KINDS:
        raise ValueError(f"unknown verification kind: {kind}")
    store = Store(dsn or load_settings().require_database())
    run_id = store.start_run(kind, ENGINE_VERSION)
    findings: List[Finding] = []
    step_summaries: Dict[str, Any] = {}

    selected = list(STEPS) if kind == "full" else [kind]
    try:
        for step in selected:
            step_findings, step_summary = STEPS[step](store, run_id)
            findings.extend(step_findings)
            step_summaries[step] = step_summary
        store.add_findings(run_id, findings)
        summary = _summary(findings)
        summary["steps"] = step_summaries
        summary["improvement_actions_created"] = _propose_improvements(store, findings)
        store.finish_run(run_id, status="succeeded", summary=summary)
    except Exception as exc:  # noqa: BLE001 - the run record must say it failed
        store.finish_run(
            run_id,
            status="failed",
            summary={"verification_status": "failed", "steps": step_summaries},
            error=f"{type(exc).__name__}: {exc}",
        )
        raise

    latest = store.latest_run() or {}
    return {
        "run": latest,
        "findings": [item.__dict__ for item in findings],
        "reports": store.reports(run_id),
        "summary": summary,
    }
