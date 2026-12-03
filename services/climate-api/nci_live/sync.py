"""Synchronisation orchestration.

One provider failing never prevents another from running: each provider is
attempted in isolation and its outcome is written to `data_sync_jobs` and
`source_health`.

The worker is the only scheduler. It is idempotent per run window, so a restart
or a repeated invocation within the same window updates the same job and the
same rows instead of duplicating them.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .config import PROVIDERS, Settings, load_settings
from .http import fetch_json
from .providers import PARSERS
from .providers import nasa_power, open_meteo
from .store import Store

DEFAULT_INTERVALS = {"open-meteo-forecast": 60, "nasa-power-daily": 720}
FAILURE_RETRY_MINUTES = 15
POWER_REQUEST_SPACING_SECONDS = 0.6


def _bucket(now: datetime, interval_minutes: int) -> datetime:
    minutes = interval_minutes or 60
    epoch = int(now.timestamp())
    return datetime.fromtimestamp(epoch - epoch % (minutes * 60), tz=timezone.utc)


def _summary(status: str, **extra: Any) -> Dict[str, Any]:
    payload = {"status": status}
    payload.update(extra)
    return payload


def run_provider(
    provider_slug: str,
    *,
    force: bool = False,
    settings: Optional[Settings] = None,
    trigger_source: str = "scheduled",
    requested_by: Optional[str] = None,
) -> Dict[str, Any]:
    settings = settings or load_settings()
    spec = PROVIDERS.get(provider_slug)
    if spec is None:
        return _summary("error", provider=provider_slug, error="unknown provider")

    dsn = settings.require_database()
    store = Store(dsn)
    now = datetime.now(timezone.utc)

    schedule = store.schedule(spec.product_slug)
    interval = int(schedule["interval_minutes"]) if schedule else DEFAULT_INTERVALS.get(spec.product_slug, 60)
    enabled = bool(schedule["enabled"]) if schedule else True

    health = store.health(spec.product_slug)
    if not enabled:
        return _summary("skipped", provider=provider_slug, reason="schedule disabled")
    if not force and health and health.get("last_attempt_at"):
        due_at = health["last_attempt_at"] + timedelta(minutes=interval)
        if due_at > now:
            return _summary(
                "skipped",
                provider=provider_slug,
                reason="not due",
                next_sync_at=due_at.isoformat(),
            )

    locations = store.locations(settings.county_code)
    if not locations:
        return _summary(
            "error",
            provider=provider_slug,
            error=(
                "No verified county or constituency centroid is loaded for county "
                f"{settings.county_code}; refusing to guess coordinates."
            ),
        )

    run_bucket = _bucket(now, interval)
    idempotency_key = f"{provider_slug}:{spec.product_slug}:{run_bucket.isoformat()}"

    request_url: Optional[str] = None
    job_id: Optional[str] = None
    warnings: List[str] = []
    observations_written = 0
    forecast_values_written = 0
    latest_data_at: Optional[datetime] = None
    checksum: Optional[str] = None

    try:
        if provider_slug == "open-meteo":
            request_url = open_meteo.build_url(locations, settings.open_meteo_model)
        elif provider_slug == "nasa-power":
            start, end = nasa_power.window(now)
            request_url = nasa_power.build_url(locations[0], start, end)
        else:  # pragma: no cover - guarded by PROVIDERS
            raise RuntimeError(f"{provider_slug} has no request builder")

        job_id, _ = store.start_job(
            provider_slug,
            spec.product_slug,
            idempotency_key,
            request_url=request_url,
            scheduled_for=run_bucket,
            trigger_source=trigger_source,
            requested_by=requested_by,
        )
        store.log(job_id, "info", f"{spec.provider_name} sync started", {"url": request_url})

        if provider_slug == "open-meteo":
            fetched = fetch_json(
                request_url,
                timeout=settings.http_timeout,
                retries=settings.http_retries,
                user_agent=settings.user_agent,
            )
            checksum = fetched.checksum
            parsed = open_meteo.parse(
                fetched.payload,
                spec=spec,
                locations=locations,
                retrieved_at=fetched.retrieved_at,
                source_url=fetched.url,
            )
            warnings.extend(parsed["warnings"])
            observations_written = store.upsert_observations(
                parsed["hourly"],
                provider_slug=spec.provider_slug,
                product_slug=spec.product_slug,
                value_kind="forecast",
                quality="reported",
                job_id=job_id,
                retrieved_at=fetched.retrieved_at,
                source_url=fetched.url,
            )
            # For a forecast the meaningful recency is when the run was issued, not
            # its furthest valid hour: a forecast always extends into the future.
            latest_data_at = fetched.retrieved_at

            provider_id = store.ensure_provider(spec)
            product_id = store.ensure_product(spec, provider_id)
            run_id = store.upsert_forecast_run(
                product_id,
                run_label=run_bucket.strftime("%Y-%m-%dT%H:%MZ"),
                generated_at=fetched.retrieved_at,
                valid_from=parsed["valid_from"] or fetched.retrieved_at,
                valid_to=parsed["valid_to"] or fetched.retrieved_at,
                horizon_hours=24 * open_meteo.DAILY_HORIZON_DAYS,
                metadata={
                    **parsed["meta"],
                    "checksum": fetched.checksum,
                    "retrieved_at": fetched.retrieved_at.isoformat(),
                    "job_id": job_id,
                },
            )
            forecast_values_written = store.replace_forecast_values(run_id, parsed["daily"])

        else:  # nasa-power
            provider_id = store.ensure_provider(spec)
            product_id = store.ensure_product(spec, provider_id)
            start, end = nasa_power.window(now)
            total_received = 0
            for index, location in enumerate(locations):
                url = nasa_power.build_url(location, start, end)
                fetched = fetch_json(
                    url,
                    timeout=settings.http_timeout,
                    retries=settings.http_retries,
                    user_agent=settings.user_agent,
                )
                checksum = fetched.checksum
                parsed = nasa_power.parse(
                    fetched.payload,
                    spec=spec,
                    location=location,
                    retrieved_at=fetched.retrieved_at,
                    source_url=fetched.url,
                )
                warnings.extend(f"{location['slug']}: {warning}" for warning in parsed["warnings"])
                total_received += int(parsed["meta"].get("values_received") or 0)
                observations_written += store.upsert_observations(
                    parsed["observations"],
                    provider_slug=spec.provider_slug,
                    product_slug=spec.product_slug,
                    value_kind="reanalysis",
                    quality="final",
                    job_id=job_id,
                    retrieved_at=fetched.retrieved_at,
                    source_url=fetched.url,
                )
                if parsed["observations"]:
                    point_latest = max(row["observed_at"] for row in parsed["observations"])
                    latest_data_at = max(latest_data_at, point_latest) if latest_data_at else point_latest
                if index < len(locations) - 1:
                    # POWER is a modest public service; space the point requests.
                    time.sleep(POWER_REQUEST_SPACING_SECONDS)
            store.finish_job(job_id, "running", records_received=total_received)

        store.finish_job(
            job_id,
            "succeeded",
            payload_checksum=checksum,
            records_received=observations_written,
            observations_written=observations_written,
            forecast_values_written=forecast_values_written,
            stats={"warnings": warnings, "locations": len(locations), "idempotency_key": idempotency_key},
        )
        store.record_health(
            spec,
            enabled=enabled,
            health="healthy" if not warnings else "degraded",
            attempted_at=now,
            succeeded=True,
            latest_data_at=latest_data_at,
            next_sync_at=now + timedelta(minutes=interval),
            error="; ".join(warnings)[:2000] if warnings else None,
        )
        store.log(job_id, "info", "sync complete", {"observations": observations_written,
                                                    "forecast_values": forecast_values_written})
        return _summary(
            "succeeded",
            provider=provider_slug,
            job_id=job_id,
            observations_written=observations_written,
            forecast_values_written=forecast_values_written,
            latest_data_at=latest_data_at.isoformat() if latest_data_at else None,
            warnings=warnings,
            checksum=checksum,
        )
    except Exception as exc:  # noqa: BLE001 - every failure is recorded, never hidden
        message = f"{type(exc).__name__}: {exc}"
        if job_id:
            try:
                store.log(job_id, "error", message, {})
                store.finish_job(job_id, "failed", error=message[:2000])
            except Exception:  # pragma: no cover - database failure while reporting
                pass
        try:
            store.record_health(
                spec,
                enabled=enabled,
                health="failing",
                attempted_at=now,
                succeeded=False,
                latest_data_at=None,
                next_sync_at=now + timedelta(minutes=FAILURE_RETRY_MINUTES),
                error=message,
            )
        except Exception:  # pragma: no cover
            pass
        return _summary("failed", provider=provider_slug, job_id=job_id, error=message)


def run_due(*, settings: Optional[Settings] = None) -> List[Dict[str, Any]]:
    settings = settings or load_settings()
    store = Store(settings.require_database())
    outcomes = []
    for provider_slug, _product in store.due_products(datetime.now(timezone.utc)):
        try:
            outcomes.append(run_provider(provider_slug, settings=settings))
        except Exception as exc:  # noqa: BLE001 - isolation between providers
            outcomes.append({"status": "failed", "provider": provider_slug, "error": str(exc)})
    return outcomes
