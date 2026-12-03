"""Daily-resolution climate extremes.

Thresholds are stated, not implied:

* A **wet day** is at least 1.0 mm of precipitation and a **dry day** is less than
  1.0 mm. This is the threshold used by the ETCCDI precipitation indices
  (PRCPTOT, CDD, CWD, R95p) and by WMO guidance for daily statistics; it is
  configurable but every result records the value used.
* A **very wet day** exceeds the 95th percentile of wet-day totals in the
  baseline period; the percentile is estimated from the baseline, never from the
  period being assessed (otherwise the period defines its own extremeness).
* Temperature extremes use the 90th percentile of daily maximum and the 10th
  percentile of daily minimum, computed per calendar month from the baseline
  years, because Nyeri's temperature has a strong annual cycle.
* A **heat event** is at least three consecutive days with maximum temperature
  above the calendar-month 90th percentile. This is a percentile definition
  documented here; it is not an official KMD heatwave warning.

Counts are only produced for periods with adequate daily completeness. A count
from a half-missing year is not an extreme statistic.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

WET_DAY_MM = 1.0
HEAT_EVENT_DAYS = 3
MIN_DAILY_COMPLETENESS_PCT = 90.0


@dataclass
class DailyPoint:
    day: date
    value: Optional[float]

    @property
    def usable(self) -> bool:
        return self.value is not None


def _series(points: Sequence[DailyPoint]) -> List[DailyPoint]:
    return sorted(points, key=lambda point: point.day)


def wet_days(points: Sequence[DailyPoint], *, threshold_mm: float = WET_DAY_MM) -> int:
    return sum(1 for point in points if point.value is not None and point.value >= threshold_mm)


def dry_days(points: Sequence[DailyPoint], *, threshold_mm: float = WET_DAY_MM) -> int:
    return sum(1 for point in points if point.value is not None and point.value < threshold_mm)


def max_consecutive(
    points: Sequence[DailyPoint],
    *,
    predicate,
    require_complete: bool = True,
) -> Optional[int]:
    """Longest run of consecutive days satisfying `predicate`.

    A run is broken by a missing value when `require_complete` is True: a gap
    cannot be assumed dry or wet.
    """
    longest = 0
    current = 0
    for point in _series(points):
        if point.value is None:
            current = 0
            continue
        if predicate(point.value):
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return longest if points else None


def max_rolling_sum(
    points: Sequence[DailyPoint], *, window: int
) -> Optional[float]:
    """Maximum total over a run of `window` consecutive days with no gaps."""
    ordered = _series(points)
    if len(ordered) < window:
        return None
    best: Optional[float] = None
    for start in range(len(ordered) - window + 1):
        chunk = ordered[start : start + window]
        if any(point.value is None for point in chunk):
            continue
        for offset in range(1, window):
            if chunk[offset].day != chunk[offset - 1].day + timedelta(days=1):
                break
        else:
            total = sum(float(point.value) for point in chunk)
            best = total if best is None else max(best, total)
    return best


def percentile(values: Sequence[float], fraction: float) -> Optional[float]:
    ordered = sorted(float(value) for value in values)
    if not ordered:
        return None
    if len(ordered) == 1:
        return ordered[0]
    position = fraction * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def annual_rainfall_extremes(
    points: Sequence[DailyPoint],
    *,
    year: int,
    threshold_mm: float = WET_DAY_MM,
    minimum_completeness_pct: float = MIN_DAILY_COMPLETENESS_PCT,
) -> dict:
    """Extreme indices for one year of daily rainfall.

    Returns `computable: False` with a reason when the year's daily coverage is
    below the requirement, so a partial year cannot enter an extreme statistic.
    """
    in_year = [point for point in points if point.day.year == year]
    expected = 366 if _is_leap(year) else 365
    available = sum(1 for point in in_year if point.value is not None)
    completeness = 100.0 * available / expected
    base = {
        "year": year,
        "days_available": available,
        "days_expected": expected,
        "completeness_pct": round(completeness, 2),
        "wet_day_threshold_mm": threshold_mm,
    }
    if completeness < minimum_completeness_pct:
        base.update(
            {
                "computable": False,
                "reason": f"{completeness:.1f}% daily coverage; {minimum_completeness_pct:.0f}% required",
            }
        )
        return base

    total = sum(float(point.value) for point in in_year if point.value is not None)
    wet = wet_days(in_year, threshold_mm=threshold_mm)
    base.update(
        {
            "computable": True,
            "annual_total_mm": round(total, 2),
            "wet_days": wet,
            "dry_days": dry_days(in_year, threshold_mm=threshold_mm),
            "max_1day_mm": round(max((point.value for point in in_year if point.value is not None), default=0.0), 2),
            "max_5day_mm": None
            if (value := max_rolling_sum(in_year, window=5)) is None
            else round(value, 2),
            "consecutive_dry_days": max_consecutive(in_year, predicate=lambda value: value < threshold_mm),
            "consecutive_wet_days": max_consecutive(in_year, predicate=lambda value: value >= threshold_mm),
            "simple_daily_intensity_mm": None if not wet else round(total / wet, 3),
        }
    )
    return base


def very_wet_day_indices(
    points: Sequence[DailyPoint],
    *,
    baseline_years: Sequence[int],
    threshold_mm: float = WET_DAY_MM,
) -> dict:
    """R95p-style indices using a baseline-defined 95th percentile of wet days."""
    baseline_wet = [
        float(point.value)
        for point in points
        if point.day.year in set(baseline_years) and point.value is not None and point.value >= threshold_mm
    ]
    if len(baseline_wet) < 100:
        return {
            "available": False,
            "reason": f"{len(baseline_wet)} baseline wet days; at least 100 are required for a stable 95th percentile",
        }
    p95 = percentile(baseline_wet, 0.95)
    by_year: Dict[int, dict] = {}
    for year in sorted({point.day.year for point in points}):
        in_year = [
            float(point.value)
            for point in points
            if point.day.year == year and point.value is not None
        ]
        if not in_year:
            continue
        very_wet = [value for value in in_year if value > p95]
        by_year[year] = {
            "very_wet_day_count": len(very_wet),
            "very_wet_day_total_mm": round(sum(very_wet), 2),
            "annual_total_mm": round(sum(in_year), 2),
            "share_of_annual_total_pct": round(100.0 * sum(very_wet) / sum(in_year), 2) if sum(in_year) else None,
        }
    return {
        "available": True,
        "threshold_mm": round(p95, 2),
        "baseline_years": [min(baseline_years), max(baseline_years)],
        "baseline_wet_days": len(baseline_wet),
        "definition": "days above the 95th percentile of baseline wet-day totals (ETCCDI R95p convention)",
        "by_year": by_year,
        "limitations": [
            "The percentile is estimated from this point's own baseline record, not from a regional reference.",
            "A very wet day is not a flood, and this index is not a flood indicator.",
        ],
    }


def monthly_temperature_thresholds(
    points: Sequence[DailyPoint],
    *,
    baseline_years: Sequence[int],
    fraction_high: float = 0.90,
    fraction_low: float = 0.10,
) -> dict:
    """Per-calendar-month high and low thresholds from the baseline years."""
    years = set(baseline_years)
    buckets: Dict[int, List[float]] = {month: [] for month in range(1, 13)}
    for point in points:
        if point.day.year in years and point.value is not None:
            buckets[point.day.month].append(float(point.value))
    thresholds = {}
    insufficient = []
    for month, values in buckets.items():
        if len(values) < 100:
            insufficient.append(month)
            continue
        thresholds[month] = {
            "high": percentile(values, fraction_high),
            "low": percentile(values, fraction_low),
            "n": len(values),
        }
    return {"thresholds": thresholds, "insufficient_months": insufficient, "baseline_years": [min(baseline_years), max(baseline_years)]}


def temperature_extremes(
    tmax: Sequence[DailyPoint],
    tmin: Sequence[DailyPoint],
    *,
    baseline_years: Sequence[int],
    year: int,
    minimum_completeness_pct: float = MIN_DAILY_COMPLETENESS_PCT,
) -> dict:
    """Warm-day, cold-night and heat-event indices for one year."""
    high = monthly_temperature_thresholds(tmax, baseline_years=baseline_years, fraction_high=0.90)
    low = monthly_temperature_thresholds(tmin, baseline_years=baseline_years, fraction_low=0.10)

    in_year_max = [point for point in tmax if point.day.year == year]
    in_year_min = [point for point in tmin if point.day.year == year]
    expected = 366 if _is_leap(year) else 365
    completeness_max = 100.0 * sum(1 for p in in_year_max if p.value is not None) / expected
    completeness_min = 100.0 * sum(1 for p in in_year_min if p.value is not None) / expected

    result = {
        "year": year,
        "tmax_completeness_pct": round(completeness_max, 2),
        "tmin_completeness_pct": round(completeness_min, 2),
        "threshold_source": "90th percentile of daily maximum and 10th percentile of daily minimum, "
                            "per calendar month, baseline years",
        "baseline_years": [min(baseline_years), max(baseline_years)],
    }
    if completeness_max < minimum_completeness_pct:
        result.update({"computable": False, "reason": "insufficient daily maximum temperature coverage"})
        return result

    warm_days = 0
    for point in in_year_max:
        if point.value is None:
            continue
        threshold = high["thresholds"].get(point.day.month, {}).get("high")
        if threshold is not None and point.value > threshold:
            warm_days += 1
    cold_nights = 0
    for point in in_year_min:
        if point.value is None:
            continue
        threshold = low["thresholds"].get(point.day.month, {}).get("low")
        if threshold is not None and point.value < threshold:
            cold_nights += 1

    events, longest = _heat_events(in_year_max, high["thresholds"])
    result.update(
        {
            "computable": True,
            "warm_days": warm_days if completeness_max >= minimum_completeness_pct else None,
            "cold_nights": cold_nights if completeness_min >= minimum_completeness_pct else None,
            "heat_events": events,
            "longest_heat_event_days": longest,
            "heat_event_definition": (
                f"at least {HEAT_EVENT_DAYS} consecutive days with maximum temperature above the "
                "calendar-month 90th percentile of the baseline"
            ),
        }
    )
    return result


def _heat_events(points: Sequence[DailyPoint], thresholds: Dict[int, dict]) -> Tuple[int, int]:
    events = 0
    run = 0
    longest = 0
    previous: Optional[date] = None
    for point in sorted(points, key=lambda item: item.day):
        threshold = thresholds.get(point.day.month, {}).get("high")
        consecutive = previous is not None and point.day == previous + timedelta(days=1)
        if not consecutive:
            run = 0
        if point.value is not None and threshold is not None and point.value > threshold:
            run += 1
            longest = max(longest, run)
            if run == HEAT_EVENT_DAYS:
                events += 1
        else:
            run = 0
        previous = point.day
    return events, longest


def _is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def points_from_pairs(pairs: Iterable[tuple]) -> List[DailyPoint]:
    """`(date, value_or_None)` pairs to DailyPoint objects."""
    return [DailyPoint(day, None if value is None else float(value)) for day, value in pairs]
