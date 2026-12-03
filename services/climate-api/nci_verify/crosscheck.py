"""Cross-source comparison where sources are genuinely comparable.

The comparison does not assume two products should agree. A model grid forecast,
a reanalysis grid and a gauge observation answer different questions at different
scales. This module reports overlap, sample size, difference statistics and an
explicit explanation; it withholds metrics when the sample is thin.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from .store import Store
from .types import Finding

MIN_PAIRS = 10

# label, forecast variable, independent observation variable, unit
COMPARISONS: Tuple[Tuple[str, str, str, str], ...] = (
    ("precipitation_daily", "precipitation_sum", "PRECTOTCORR", "mm"),
    ("temperature_max", "temperature_2m_max", "T2M_MAX", "°C"),
    ("temperature_min", "temperature_2m_min", "T2M_MIN", "°C"),
)


def _stats(pairs: List[Tuple[float, float]]) -> Dict[str, Any]:
    if not pairs:
        return {"pairs": 0, "mae": None, "rmse": None, "bias": None, "correlation": None}
    errors = [forecast - observed for forecast, observed in pairs]
    count = len(errors)
    forecast_mean = sum(item[0] for item in pairs) / count
    observed_mean = sum(item[1] for item in pairs) / count
    covariance = sum(
        (forecast - forecast_mean) * (observed - observed_mean)
        for forecast, observed in pairs
    )
    forecast_variance = sum((forecast - forecast_mean) ** 2 for forecast, _ in pairs)
    observed_variance = sum((observed - observed_mean) ** 2 for _, observed in pairs)
    correlation = (
        covariance / math.sqrt(forecast_variance * observed_variance)
        if forecast_variance > 0 and observed_variance > 0
        else None
    )
    return {
        "pairs": count,
        "mae": round(sum(abs(error) for error in errors) / count, 3),
        "rmse": round(math.sqrt(sum(error * error for error in errors) / count), 3),
        "bias": round(sum(errors) / count, 3),
        "mean_forecast": round(forecast_mean, 3),
        "mean_observed": round(observed_mean, 3),
        "correlation": round(correlation, 3) if correlation is not None else None,
    }


def _date_range(store: Store, variable: str, *, forecast: bool) -> Tuple[Optional[date], Optional[date]]:
    with store.connection() as conn:
        if forecast:
            row = conn.execute(
                """
                select min(valid_at)::date as start, max(valid_at)::date as end
                from public.forecast_values where variable = %s
                """,
                (variable,),
            ).fetchone()
        else:
            row = conn.execute(
                """
                select min(observed_at)::date as start, max(observed_at)::date as end
                from public.data_observations
                where variable = %s and value_kind in ('reanalysis', 'observation')
                """,
                (variable,),
            ).fetchone()
    return (row["start"], row["end"]) if row else (None, None)


def _pairs(store: Store, forecast_variable: str, observed_variable: str) -> List[Tuple[float, float]]:
    with store.connection() as conn:
        rows = conn.execute(
            """
            select a.name as area, f.valid_at::date as day,
                   avg(f.value) as forecast_value,
                   avg(o.value) as observed_value
            from public.forecast_values f
            join public.forecast_runs r on r.id = f.run_id
            join public.admin_areas a on a.id = f.admin_area_id
            join public.data_observations o
              on o.location_slug = lower(replace(a.name, ' ', '-'))
             and o.variable = %s
             and o.observed_at::date = f.valid_at::date
             and o.value_kind in ('reanalysis', 'observation')
            where f.variable = %s
            group by a.name, f.valid_at::date
            order by a.name, f.valid_at::date
            """,
            (observed_variable, forecast_variable),
        ).fetchall()
    return [(float(row["forecast_value"]), float(row["observed_value"])) for row in rows]


def run_crosscheck(store: Store, run_id: str) -> Tuple[List[Finding], Dict[str, Any]]:
    findings: List[Finding] = []
    reports = 0

    for label, forecast_variable, observed_variable, unit in COMPARISONS:
        forecast_start, forecast_end = _date_range(store, forecast_variable, forecast=True)
        observed_start, observed_end = _date_range(store, observed_variable, forecast=False)
        pairs = _pairs(store, forecast_variable, observed_variable)
        stats = _stats(pairs)
        overlap_start = max(forecast_start, observed_start) if forecast_start and observed_start else None
        overlap_end = min(forecast_end, observed_end) if forecast_end and observed_end else None
        overlap = (
            overlap_start is not None and overlap_end is not None
            and overlap_start <= overlap_end
        )

        if not forecast_start:
            status = "not_comparable"
            explanation = (
                f"No stored forecast for {forecast_variable}; nothing to compare. "
                "A forecast may be absent because no provider run has been ingested."
            )
            severity, finding_status = "low", "missing"
        elif not observed_start:
            status = "not_comparable"
            explanation = (
                f"No independent reanalysis observation for {observed_variable}. "
                "NCI does not compare a product with itself, so no statistics are produced."
            )
            severity, finding_status = "low", "missing"
        elif not overlap:
            status = "no_overlap"
            explanation = (
                f"Forecast covers {forecast_start} to {forecast_end}; observations cover "
                f"{observed_start} to {observed_end}. There is no common day, so no pair exists. "
                "This is an availability result, not a model failure."
            )
            severity, finding_status = "low", "warning"
        elif len(pairs) < MIN_PAIRS:
            status = "insufficient_sample"
            explanation = (
                f"{len(pairs)} matched day(s) across the overlap. At least {MIN_PAIRS} are required "
                "before publishing MAE, RMSE, bias or correlation."
            )
            severity, finding_status = "low", "warning"
        else:
            status = "computed"
            explanation = (
                f"{len(pairs)} matched days. Differences are expected: {forecast_variable} is a "
                "numerical model grid forecast, while the reference is a coarser reanalysis grid "
                "with its own error. Agreement is not proof that either is correct."
            )
            severity, finding_status = "info", "pass"

        store.add_cross_validation(
            run_id,
            variable=label,
            source_a="open-meteo-forecast (numerical model grid)",
            source_b=f"NASA POWER {observed_variable} (MERRA-2 reanalysis)",
            overlap_start=overlap_start,
            overlap_end=overlap_end,
            pairs=len(pairs),
            status=status,
            statistics={**stats, "unit": unit},
            explanation=explanation,
        )
        reports += 1
        findings.append(
            Finding(
                "cross_source",
                f"compare.{label}",
                finding_status,
                severity,
                explanation,
                "cross_validation",
                label,
                {
                    "status": status,
                    "pairs": len(pairs),
                    "forecast_range": [str(forecast_start), str(forecast_end)],
                    "observed_range": [str(observed_start), str(observed_end)],
                },
            )
        )

    return findings, {"reports": reports, "comparisons": len(COMPARISONS)}
