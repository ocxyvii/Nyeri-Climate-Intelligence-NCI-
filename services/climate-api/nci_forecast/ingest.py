"""Forecast ingestion per model.

Each model is fetched over the same documented Open-Meteo endpoint and stored as
its own `forecast_products` row and its own `forecast_runs` row. Nothing is
merged across models at ingestion time: comparison happens later, explicitly.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from nci_live.config import load_settings
from nci_live.http import fetch_json
from nci_live.providers import open_meteo
from nci_live.store import Store as LiveStore

from .specs import MODELS, MODELS_BY_KEY, ModelSpec
from .store import Store


def _bucket(now: datetime) -> datetime:
    epoch = int(now.timestamp())
    return datetime.fromtimestamp(epoch - epoch % 3600, tz=timezone.utc)


def _lead_hours(valid_at: datetime, retrieved_at: datetime) -> int:
    return max(0, int(round((valid_at - retrieved_at).total_seconds() / 3600)))


def _values(parsed: Dict[str, Any], retrieved_at: datetime) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []

    probability_hourly: Dict[tuple, float] = {}
    for row in parsed["hourly"]:
        if row["variable"] == "precipitation_probability":
            probability_hourly[(row["location_slug"], row["observed_at"])] = float(row["value"]) / 100.0

    for row in parsed["hourly"]:
        probability = None
        if row["variable"] == "precipitation":
            probability = probability_hourly.get((row["location_slug"], row["observed_at"]))
        rows.append(
            {
                "admin_area_id": row.get("admin_area_id"),
                "variable": row["variable"],
                "unit": row["unit"],
                "valid_at": row["observed_at"],
                "value": row["value"],
                "probability": probability,
                "lead_hours": _lead_hours(row["observed_at"], retrieved_at),
            }
        )

    probability_daily: Dict[tuple, float] = {}
    for row in parsed["daily"]:
        if row["variable"] == "precipitation_probability_max":
            probability_daily[(row["location_slug"], row["valid_at"])] = float(row["value"]) / 100.0

    for row in parsed["daily"]:
        probability = None
        if row["variable"] == "precipitation_sum":
            probability = probability_daily.get((row["location_slug"], row["valid_at"]))
        rows.append(
            {
                "admin_area_id": row.get("admin_area_id"),
                "variable": row["variable"],
                "unit": row["unit"],
                "valid_at": row["valid_at"],
                "value": row["value"],
                "probability": probability,
                "lead_hours": _lead_hours(row["valid_at"], retrieved_at),
            }
        )
    return rows


def ingest_model(model_key: str, *, force: bool = False) -> Dict[str, Any]:
    spec: Optional[ModelSpec] = MODELS_BY_KEY.get(model_key)
    if spec is None:
        return {"status": "error", "model": model_key, "error": "unknown model"}

    settings = load_settings()
    dsn = settings.require_database()
    live = LiveStore(dsn)
    store = Store(dsn)
    now = datetime.now(timezone.utc)
    run_bucket = _bucket(now)

    locations = live.locations(settings.county_code)
    if not locations:
        return {
            "status": "error",
            "model": model_key,
            "error": "No verified constituency centroid is loaded; refusing to guess coordinates.",
        }

    url = open_meteo.build_url(locations, spec.api_model)
    try:
        fetched = fetch_json(
            url,
            timeout=settings.http_timeout,
            retries=settings.http_retries,
            user_agent=settings.user_agent,
        )
        parsed = open_meteo.parse(
            fetched.payload,
            spec=spec,
            locations=locations,
            retrieved_at=fetched.retrieved_at,
            source_url=fetched.url,
        )
        provider_id = store.ensure_provider(spec)
        product_id = store.ensure_product(spec, provider_id)
        run_id, inserted = store.save_run(
            product_id,
            run_label=run_bucket.strftime("%Y-%m-%dT%HZ"),
            generated_at=fetched.retrieved_at,
            valid_from=parsed["valid_from"] or fetched.retrieved_at,
            valid_to=parsed["valid_to"] or (fetched.retrieved_at + timedelta(days=open_meteo.DAILY_HORIZON_DAYS)),
            horizon_hours=24 * open_meteo.DAILY_HORIZON_DAYS,
            model_key=spec.model_key,
            model_version=spec.model_version,
            run_issue_at=None,
            retrieval_at=fetched.retrieved_at,
            metadata={
                **parsed["meta"],
                "model_key": spec.model_key,
                "api_model": spec.api_model,
                "checksum": fetched.checksum,
                "run_issue_time_available": False,
                "run_issue_time_note": (
                    "Open-Meteo does not expose the underlying model cycle issue time. "
                    "generated_at is the retrieval time and is never relabelled as an issue time."
                ),
                "warnings": parsed["warnings"],
            },
        )
        values = _values(parsed, fetched.retrieved_at)
        written = store.replace_values(run_id, values)
        return {
            "status": "succeeded",
            "model": spec.model_key,
            "product": spec.product_slug,
            "run_id": run_id,
            "run_label": run_bucket.strftime("%Y-%m-%dT%HZ"),
            "new_run": inserted,
            "values_written": written,
            "valid_from": (parsed["valid_from"] or fetched.retrieved_at).isoformat(),
            "valid_to": (parsed["valid_to"] or fetched.retrieved_at).isoformat(),
            "warnings": parsed["warnings"],
        }
    except Exception as exc:  # noqa: BLE001 - reported, never hidden
        return {"status": "failed", "model": spec.model_key, "error": f"{type(exc).__name__}: {exc}"}


def ingest_all(*, force: bool = False) -> List[Dict[str, Any]]:
    return [ingest_model(spec.model_key, force=force) for spec in MODELS]
