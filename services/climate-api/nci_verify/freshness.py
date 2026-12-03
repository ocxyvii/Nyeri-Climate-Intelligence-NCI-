"""Freshness and availability monitoring.

A freshness state is derived from the stored schedule, the last successful
delivery and the product's declared cadence. It never treats a stale row as
current and never invents an update that did not arrive.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from nci_live.config import PROVIDERS

from .store import Store
from .types import Finding

FORECAST_STALE_HOURS = 24
FORECAST_DELAYED_HOURS = 6
ANALYTICS_STALE_DAYS = 7


def _age_minutes(moment: datetime | None, now: datetime) -> float | None:
    if moment is None:
        return None
    return (now - moment).total_seconds() / 60


def run_freshness(store: Store, run_id: str) -> tuple[List[Finding], Dict[str, Any]]:
    now = datetime.now(timezone.utc)
    findings: List[Finding] = []
    notifications = 0

    with store.connection() as conn:
        providers = conn.execute(
            """
            select s.provider_slug, s.product_slug, s.interval_minutes, s.enabled,
                   h.health, h.last_attempt_at, h.last_success_at, h.latest_data_at,
                   h.next_sync_at, h.failure_count, h.last_error
            from public.live_sync_schedule s
            left join public.source_health h
              on h.provider_slug = s.provider_slug and h.product_slug = s.product_slug
            order by s.provider_slug
            """
        ).fetchall()

        forecast = conn.execute(
            """
            select max(generated_at) as latest, max(retrieval_at) as latest_retrieval
            from public.forecast_runs
            where status in ('automated', 'published', 'superseded')
            """
        ).fetchone()

        failed_jobs = conn.execute(
            """
            select id::text, provider_slug, product_slug, finished_at, error
            from public.data_sync_jobs
            where status = 'failed' and started_at > now() - interval '24 hours'
            order by started_at desc limit 20
            """
        ).fetchall()

        analytics = conn.execute(
            """
            select id::text, status, site, finished_at
            from public.analytics_runs
            order by started_at desc limit 10
            """
        ).fetchall()

    for row in providers:
        spec = PROVIDERS.get(row["provider_slug"])
        product = row["product_slug"]
        entity = f"{row['provider_slug']}/{product}"
        if not row["enabled"]:
            findings.append(
                Finding(
                    "freshness", "provider.enabled", "not_applicable", "info",
                    f"{entity} is disabled. No update is expected; stored data is retained and labelled.",
                    "provider_product", entity,
                )
            )
            continue
        if row["health"] is None:
            findings.append(
                Finding(
                    "freshness", "provider.attempted", "missing", "medium",
                    f"{entity} is enabled but has never reported an attempt.",
                    "provider_product", entity,
                )
            )
            continue
        if row["health"] == "failing":
            findings.append(
                Finding(
                    "freshness", "provider.health", "fail", "critical",
                    f"{entity} last failed: {(row['last_error'] or 'no safe error text')[:400]}",
                    "provider_product", entity,
                    {"failure_count": row["failure_count"], "last_attempt_at": row["last_attempt_at"]},
                )
            )
            notifications += store.notify(
                severity="critical",
                domain="freshness",
                title=f"Provider failing: {entity}",
                body="The latest recorded provider attempt failed. Stored data is not being presented as current.",
                entity_type="provider_product",
                entity_id=entity,
                dedupe_key=f"freshness:failing:{entity}",
            )
            continue

        age = _age_minutes(row["latest_data_at"], now)
        thresholds = spec.freshness_minutes if spec else {"recent": 120, "delayed": 360, "stale": 1440}
        if age is None:
            status, severity, message = "missing", "medium", f"{entity} has no recorded latest-data time."
        elif age > thresholds["stale"]:
            status, severity = "fail", "critical"
            message = (
                f"{entity} data is {age / 60:.1f} h old, beyond the {thresholds['stale'] / 60:.1f} h "
                "stale threshold. It must not be presented as current."
            )
        elif age > thresholds["delayed"]:
            status, severity = "warning", "high"
            message = (
                f"{entity} data is {age / 60:.1f} h old, beyond the {thresholds['delayed'] / 60:.1f} h "
                "delayed threshold but inside the stale threshold."
            )
        else:
            status, severity = "pass", "info"
            message = f"{entity} latest data is {age:.0f} minutes old and inside its freshness threshold."
        findings.append(
            Finding(
                "freshness", "data.age", status, severity, message,
                "provider_product", entity,
                {"age_minutes": round(age, 1) if age is not None else None, "thresholds": thresholds},
            )
        )
        if status in {"fail", "warning"}:
            notifications += store.notify(
                severity=severity,
                domain="freshness",
                title=("Stale data" if status == "fail" else "Delayed data") + f": {entity}",
                body=message,
                entity_type="provider_product",
                entity_id=entity,
                dedupe_key=f"freshness:age:{entity}:{status}",
            )

        if row["next_sync_at"] and row["next_sync_at"] < now:
            overdue_minutes = (now - row["next_sync_at"]).total_seconds() / 60
            findings.append(
                Finding(
                    "freshness", "schedule.overdue", "warning", "high" if overdue_minutes > 30 else "medium",
                    f"{entity} next run was due {overdue_minutes:.0f} minute(s) ago.",
                    "provider_product", entity,
                    {"next_sync_at": row["next_sync_at"], "overdue_minutes": round(overdue_minutes, 1)},
                )
            )
        else:
            findings.append(
                Finding(
                    "freshness", "schedule.overdue", "pass", "info",
                    f"{entity} is not past its next recorded run.",
                    "provider_product", entity,
                )
            )

    latest_forecast = forecast["latest"] if forecast else None
    forecast_age = _age_minutes(latest_forecast, now)
    if latest_forecast is None:
        findings.append(
            Finding(
                "freshness", "forecast.present", "missing", "high",
                "No forecast run is stored, so forecast freshness cannot be assessed.",
                "forecast", None,
            )
        )
        notifications += store.notify(
            severity="high", domain="freshness", title="No forecast run stored",
            body="Forecast-dependent products cannot claim current availability.",
            entity_type="forecast", entity_id=None, dedupe_key="freshness:forecast:missing",
        )
    else:
        hours = forecast_age / 60
        status = "fail" if hours > FORECAST_STALE_HOURS else "warning" if hours > FORECAST_DELAYED_HOURS else "pass"
        severity = "high" if status == "fail" else "medium" if status == "warning" else "info"
        findings.append(
            Finding(
                "freshness", "forecast.age", status, severity,
                f"Latest forecast run was generated {hours:.1f} h ago.",
                "forecast", None,
                {"latest_generated_at": latest_forecast, "stale_hours": FORECAST_STALE_HOURS},
            )
        )
        if status != "pass":
            notifications += store.notify(
                severity="high" if status == "fail" else "medium",
                domain="freshness",
                title="Forecast run delayed" if status == "warning" else "Forecast run stale",
                body=f"The latest stored forecast run is {hours:.1f} hours old.",
                entity_type="forecast", entity_id=None,
                dedupe_key=f"freshness:forecast:{status}",
            )

    if failed_jobs:
        findings.append(
            Finding(
                "freshness", "sync.failures", "fail", "high",
                f"{len(failed_jobs)} synchronisation job(s) failed in the last 24 hours.",
                "data_sync_job", None,
                {"jobs": [
                    {"id": row["id"], "provider": row["provider_slug"], "product": row["product_slug"],
                     "finished_at": row["finished_at"], "error": (row["error"] or "")[:300]}
                    for row in failed_jobs
                ]},
            )
        )
    else:
        findings.append(
            Finding(
                "freshness", "sync.failures", "pass", "info",
                "No synchronisation job failed in the last 24 hours.",
                "data_sync_job", None,
            )
        )

    if not analytics:
        findings.append(
            Finding(
                "freshness", "analytics.present", "missing", "medium",
                "No analytics run is stored; indicator freshness cannot be assessed.",
                "analytics", None,
            )
        )
    else:
        latest = analytics[0]
        age_days = _age_minutes(latest["finished_at"], now) / 1440 if latest["finished_at"] else None
        status = "fail" if latest["status"] == "failed" else (
            "warning" if age_days is None or age_days > ANALYTICS_STALE_DAYS else "pass"
        )
        severity = "high" if status == "fail" else "medium" if status == "warning" else "info"
        findings.append(
            Finding(
                "freshness", "analytics.age", status, severity,
                (
                    f"Latest analytics run for {latest['site']} is {latest['status']}"
                    + (f", finished {age_days:.1f} days ago." if age_days is not None else " with no finish time.")
                ),
                "analytics_run", latest["id"],
                {"status": latest["status"], "finished_at": latest["finished_at"]},
            )
        )

    failing = sum(1 for item in findings if item.status == "fail")
    warning = sum(1 for item in findings if item.status == "warning")
    missing = sum(1 for item in findings if item.status == "missing")
    return findings, {
        "providers": len(providers),
        "failed_jobs_24h": len(failed_jobs),
        "forecast_age_hours": round(forecast_age / 60, 1) if forecast_age is not None else None,
        "analytics_runs": len(analytics),
        "notifications_created": notifications,
        "fail": failing,
        "warning": warning,
        "missing": missing,
    }
