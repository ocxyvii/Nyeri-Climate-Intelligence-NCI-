"""Model monitoring without automatic action.

Checks are evidence for a human review. No function here trains, promotes,
replaces or retires a model.
"""

from __future__ import annotations

from typing import Any, Dict, List

from .store import Store
from .types import Finding


def run_model_monitoring(store: Store, run_id: str) -> tuple[List[Finding], Dict[str, Any]]:
    with store.connection() as conn:
        models = conn.execute(
            """
            select v.id::text, v.model_key, v.version, v.status::text as status,
                   v.approved_at, v.deployed_at, v.retired_at,
                   (select count(*) from public.model_evaluations e
                     where e.model_version_id = v.id) as evaluations,
                   (select count(*) from public.model_experiments x
                     where x.model_version_id = v.id and x.status = 'failed') as failed_experiments,
                   (select max(e.computed_at) from public.model_evaluations e
                     where e.model_version_id = v.id) as last_evaluation_at
            from public.model_versions v
            order by v.model_key, v.version
            """
        ).fetchall()

    findings: List[Finding] = []
    if not models:
        store.add_model_report(
            run_id,
            model_version_id=None,
            model_key=None,
            version=None,
            status="not_monitored",
            review_required=False,
            checks=[{
                "check": "model.registry",
                "status": "missing",
                "message": "No model version is registered; there is no model to monitor.",
            }],
            metrics={},
        )
        findings.append(
            Finding(
                "model", "model.registry", "missing", "medium",
                "No model version is registered. Prediction distribution, input drift and model performance cannot be monitored yet.",
                "model_registry", None,
            )
        )
        return findings, {"models": 0, "review_required": 0}

    review_required = 0
    for model in models:
        checks: List[Dict[str, Any]] = []
        needs_review = False
        if model["evaluations"] == 0:
            checks.append({
                "check": "model.evaluations",
                "status": "missing",
                "message": "No stored evaluation. A model cannot be considered validated or operationally reliable.",
            })
            if model["status"] in {"approved", "deployed"}:
                needs_review = True
        else:
            checks.append({
                "check": "model.evaluations",
                "status": "pass",
                "message": f"{model['evaluations']} evaluation row(s) stored; last {model['last_evaluation_at']}.",
            })
        if model["failed_experiments"]:
            checks.append({
                "check": "model.experiments",
                "status": "warning",
                "message": f"{model['failed_experiments']} failed experiment(s) are stored.",
            })
            needs_review = True
        else:
            checks.append({
                "check": "model.experiments",
                "status": "pass",
                "message": "No failed model experiment is stored.",
            })
        checks.append({
            "check": "model.prediction_distribution",
            "status": "not_applicable",
            "message": "No prediction log table exists, so a prediction-distribution drift metric cannot be computed.",
        })
        checks.append({
            "check": "model.input_drift",
            "status": "not_applicable",
            "message": "No versioned model-input snapshots exist; input drift is not measurable.",
        })
        status = "review_required" if needs_review else "healthy"
        if needs_review:
            review_required += 1
        store.add_model_report(
            run_id,
            model_version_id=model["id"],
            model_key=model["model_key"],
            version=model["version"],
            status=status,
            review_required=needs_review,
            checks=checks,
            metrics={
                "evaluations": model["evaluations"],
                "failed_experiments": model["failed_experiments"],
                "last_evaluation_at": model["last_evaluation_at"],
            },
        )
        if needs_review:
            store.notify(
                severity="high",
                domain="model",
                title=f"Model review required: {model['model_key']} {model['version']}",
                body="A model has missing evaluations or failed experiments. It must not be promoted or treated as operational until reviewed.",
                entity_type="model_version",
                entity_id=model["id"],
                dedupe_key=f"model:review:{model['id']}",
            )
        findings.append(
            Finding(
                "model", "model.monitoring", "warning" if needs_review else "pass",
                "high" if needs_review else "info",
                (
                    f"{model['model_key']} {model['version']} requires review before operational use."
                    if needs_review
                    else f"{model['model_key']} {model['version']} has stored evaluation evidence and no failed experiment."
                ),
                "model_version", model["id"],
                {"status": model["status"], "checks": checks},
            )
        )

    return findings, {"models": len(models), "review_required": review_required}
