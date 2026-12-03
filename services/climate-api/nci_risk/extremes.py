"""Extreme-event detection from validated daily series.

Events are detected with documented, reproducible definitions. Each event
records its start and end date, duration, peak value, the threshold applied, the
method, and a quality note. A missing day breaks a run: it is never assumed dry,
wet or hot.

Detection is not attribution and not forecasting. A detected historical event is
labelled `nci_analysis`; it is never an official warning.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Sequence


def percentile(values: Sequence[float], q: float) -> Optional[float]:
    """Linear-interpolation percentile (q in 0..100), or None for no values."""
    if not values:
        return None
    if not 0 <= q <= 100:
        raise ValueError("percentile must be between 0 and 100")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * q / 100.0
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return float(ordered[lower] + (ordered[upper] - ordered[lower]) * fraction)


def _series(daily: Sequence[dict]) -> List[dict]:
    rows = []
    for record in daily:
        flag = record.get("flag", "valid")
        value = record.get("value") if flag in {"valid", "suspect"} else None
        rows.append({"date": date.fromisoformat(record["date"]), "value": value})
    rows.sort(key=lambda row: row["date"])
    return rows


def wet_day_p95(rainfall: Sequence[dict], baseline_years: Iterable[int], *, wet_mm: float = 1.0,
                q: float = 95.0) -> Optional[float]:
    """Baseline 95th percentile of wet-day rainfall (ETCCDI R95p basis)."""
    years = set(baseline_years)
    values = [
        record["value"]
        for record in _series(rainfall)
        if record["date"].year in years and record["value"] is not None and record["value"] >= wet_mm
    ]
    return percentile(values, q)


def monthly_tmax_p90(tmax: Sequence[dict], baseline_years: Iterable[int], *, q: float = 90.0) -> Dict[int, float]:
    """Calendar-month high percentile of maximum temperature from the baseline."""
    years = set(baseline_years)
    buckets: Dict[int, List[float]] = {month: [] for month in range(1, 13)}
    for record in _series(tmax):
        if record["date"].year in years and record["value"] is not None:
            buckets[record["date"].month].append(record["value"])
    return {
        month: value
        for month, values in buckets.items()
        if values and (value := percentile(values, q)) is not None
    }


def monthly_tmin_p10(tmin: Sequence[dict], baseline_years: Iterable[int], *, q: float = 10.0) -> Dict[int, float]:
    years = set(baseline_years)
    buckets: Dict[int, List[float]] = {month: [] for month in range(1, 13)}
    for record in _series(tmin):
        if record["date"].year in years and record["value"] is not None:
            buckets[record["date"].month].append(record["value"])
    return {
        month: value
        for month, values in buckets.items()
        if values and (value := percentile(values, q)) is not None
    }


def detect_heavy_rain_days(rainfall: Sequence[dict], threshold_mm: float) -> List[dict]:
    events = []
    for record in _series(rainfall):
        if record["value"] is not None and record["value"] > threshold_mm:
            events.append({
                "hazard_id": "extreme_daily_rainfall",
                "event_type": "heavy_rainfall_day",
                "start_date": record["date"].isoformat(),
                "end_date": record["date"].isoformat(),
                "duration_days": 1,
                "peak_value": round(record["value"], 2),
                "threshold_value": round(threshold_mm, 2),
                "unit": "mm/day",
                "method": "Rx1day above the baseline 95th percentile of wet days (ETCCDI R95p basis)",
                "quality_note": "Daily reanalysis total at a coarse grid cell; not a sub-daily intensity or a flood observation.",
                "evidence": {"rainfall_mm": round(record["value"], 2), "threshold_mm": round(threshold_mm, 2)},
            })
    return events


def detect_runs(
    daily: Sequence[dict],
    *,
    predicate,
    hazard_id: str,
    event_type: str,
    min_days: int,
    unit: str,
    method: str,
    quality_note: str,
    threshold_value: Optional[float] = None,
    peak: str = "max",
) -> List[dict]:
    """Generic consecutive-day run detector over one daily series."""
    events: List[dict] = []
    run: List[dict] = []

    def close() -> None:
        if len(run) >= min_days:
            values = [row["value"] for row in run]
            peak_value = max(values) if peak == "max" else min(values)
            events.append({
                "hazard_id": hazard_id,
                "event_type": event_type,
                "start_date": run[0]["date"].isoformat(),
                "end_date": run[-1]["date"].isoformat(),
                "duration_days": len(run),
                "peak_value": round(float(peak_value), 2),
                "threshold_value": None if threshold_value is None else round(float(threshold_value), 2),
                "unit": unit,
                "method": method,
                "quality_note": quality_note,
                "evidence": {
                    "days": len(run),
                    "peak": round(float(peak_value), 2),
                    "threshold": threshold_value,
                },
            })

    for record in _series(daily):
        if record["value"] is None:
            close()
            run = []
            continue
        if predicate(record):
            run.append(record)
        else:
            close()
            run = []
    close()
    return events


def detect_heat_runs(tmax: Sequence[dict], thresholds: Dict[int, float], *, min_days: int = 3) -> List[dict]:
    def hot(record: dict) -> bool:
        limit = thresholds.get(record["date"].month)
        return limit is not None and record["value"] > limit

    threshold_value = max(thresholds.values()) if thresholds else None
    return detect_runs(
        tmax,
        predicate=hot,
        hazard_id="extreme_heat_event",
        event_type="heat_run",
        min_days=min_days,
        unit="degC",
        method="3+ consecutive days with TX above the calendar-month baseline P90",
        quality_note="Maximum temperature from a coarse reanalysis cell; not a KMD heatwave warning.",
        threshold_value=threshold_value,
    )


def detect_cold_runs(tmin: Sequence[dict], thresholds: Dict[int, float], *, min_days: int = 3) -> List[dict]:
    def cold(record: dict) -> bool:
        limit = thresholds.get(record["date"].month)
        return limit is not None and record["value"] < limit

    threshold_value = min(thresholds.values()) if thresholds else None
    return detect_runs(
        tmin,
        predicate=cold,
        hazard_id="cold_extreme",
        event_type="cold_run",
        min_days=min_days,
        unit="degC",
        method="3+ consecutive nights with TN below the calendar-month baseline P10",
        quality_note="Minimum temperature from a coarse reanalysis cell; not a frost diagnosis.",
        threshold_value=threshold_value,
        peak="min",
    )


def detect_dry_spells(
    rainfall: Sequence[dict],
    *,
    min_days: int = 10,
    dry_mm: float = 1.0,
    start: Optional[date] = None,
    end: Optional[date] = None,
) -> List[dict]:
    rows = _series(rainfall)
    if start:
        rows = [row for row in rows if row["date"] >= start]
    if end:
        rows = [row for row in rows if row["date"] <= end]

    def dry(record: dict) -> bool:
        return record["value"] < dry_mm

    return detect_runs(
        [{"date": row["date"].isoformat(), "value": row["value"], "flag": "valid" if row["value"] is not None else "missing"}
         for row in rows],
        predicate=dry,
        hazard_id="agricultural_dry_spell",
        event_type="dry_spell",
        min_days=min_days,
        unit="days",
        method=f"{min_days}+ consecutive days with rainfall < {dry_mm} mm",
        quality_note="A rainfall dry spell, not soil-moisture stress or a crop-loss estimate.",
        threshold_value=dry_mm,
        peak="max",
    )


def coverage(daily: Sequence[dict], start: date, end: date) -> dict:
    rows = [row for row in _series(daily) if start <= row["date"] <= end]
    expected = (end - start).days + 1
    present = sum(1 for row in rows if row["value"] is not None)
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "expected_days": expected,
        "valid_days": present,
        "completeness_pct": round(present / expected * 100, 2) if expected else 0.0,
    }


def five_day_windows(rainfall: Sequence[dict], threshold_mm: float) -> List[dict]:
    rows = _series(rainfall)
    events = []
    for index in range(len(rows) - 4):
        window = rows[index:index + 5]
        if any(row["value"] is None for row in window):
            continue
        if (window[-1]["date"] - window[0]["date"]).days != 4:
            continue
        total = sum(row["value"] for row in window)
        if total > threshold_mm:
            events.append({
                "hazard_id": "heavy_5day_rainfall",
                "event_type": "heavy_5day_rainfall",
                "start_date": window[0]["date"].isoformat(),
                "end_date": window[-1]["date"].isoformat(),
                "duration_days": 5,
                "peak_value": round(total, 2),
                "threshold_value": round(threshold_mm, 2),
                "unit": "mm/5 days",
                "method": "Rx5day above the baseline 95th percentile of five-day totals",
                "quality_note": "Five-day reanalysis accumulation; not evidence of runoff or flooding.",
                "evidence": {"total_mm": round(total, 2)},
            })
    return events


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())
