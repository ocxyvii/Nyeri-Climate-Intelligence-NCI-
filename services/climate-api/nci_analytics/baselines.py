"""Configurable climate baselines.

A baseline is a named, versioned reference period with an explicit statistical
method and completeness requirement. Nothing in the engine hard-codes 1991-2020;
callers pass a `Baseline` and every result records which one it used.

WMO guidance: a climate normal is a 30-year mean for a calendar month, currently
1991-2020. If the record cannot supply 30 complete years, the baseline is
reported as insufficient instead of being shortened silently.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from statistics import mean, median
from typing import Dict, Iterable, List, Optional, Sequence

MIN_YEARS_FOR_NORMAL = 30
MIN_YEARS_ACCEPTED = 20  # below this a normal is not offered at all
MIN_COMPLETENESS_PCT = 80.0


@dataclass(frozen=True)
class Baseline:
    key: str
    label: str
    start_year: int
    end_year: int
    method: str
    minimum_completeness_pct: float
    version: str
    note: str

    @property
    def years(self) -> int:
        return self.end_year - self.start_year + 1

    def as_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "start_year": self.start_year,
            "end_year": self.end_year,
            "years": self.years,
            "method": self.method,
            "minimum_completeness_pct": self.minimum_completeness_pct,
            "version": self.version,
            "note": self.note,
        }


# Registered baselines. Only one is currently computable from the acquired data.
BASELINES: Dict[str, Baseline] = {
    "wmo-1991-2020": Baseline(
        key="wmo-1991-2020",
        label="WMO normal 1991-2020",
        start_year=1991,
        end_year=2020,
        method="mean over 30 complete years per calendar month; median and percentiles also reported",
        minimum_completeness_pct=90.0,
        version="1",
        note="Current WMO standard normal period. Requires 30 complete years.",
    ),
    "wmo-1981-2010": Baseline(
        key="wmo-1981-2010",
        label="WMO normal 1981-2010",
        start_year=1981,
        end_year=2010,
        method="mean over 30 complete years per calendar month",
        minimum_completeness_pct=90.0,
        version="1",
        note="Previous WMO normal. The acquired POWER record starts in 1991, so this period is not computable.",
    ),
    "observed-full": Baseline(
        key="observed-full",
        label="Full observed record",
        start_year=1991,
        end_year=2025,
        method="mean over all complete years in the record; descriptive, not a WMO normal",
        minimum_completeness_pct=90.0,
        version="1",
        note="Descriptive reference only. Not a climate normal and not comparable across datasets with different records.",
    ),
}


def get_baseline(key: str) -> Baseline:
    try:
        return BASELINES[key]
    except KeyError:
        raise KeyError(f"unknown baseline {key!r}; registered: {sorted(BASELINES)}") from None


def percentile(values: Sequence[float], fraction: float) -> Optional[float]:
    """Linear-interpolation percentile (the definition numpy uses by default)."""
    if not values:
        return None
    if not 0 <= fraction <= 1:
        raise ValueError("fraction must be between 0 and 1")
    ordered = sorted(float(value) for value in values)
    if len(ordered) == 1:
        return ordered[0]
    position = fraction * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


@dataclass
class ClimatologyEntry:
    month: Optional[int]  # None for the annual entry
    years_available: int
    years_expected: int
    completeness_pct: float
    mean: Optional[float]
    median: Optional[float]
    stdev: Optional[float]
    p10: Optional[float]
    p90: Optional[float]
    sufficient: bool
    reason: Optional[str] = None

    def as_dict(self) -> dict:
        return {
            "month": self.month,
            "years_available": self.years_available,
            "years_expected": self.years_expected,
            "completeness_pct": round(self.completeness_pct, 2),
            "mean": None if self.mean is None else round(self.mean, 4),
            "median": None if self.median is None else round(self.median, 4),
            "stdev": None if self.stdev is None else round(self.stdev, 4),
            "p10": None if self.p10 is None else round(self.p10, 4),
            "p90": None if self.p90 is None else round(self.p90, 4),
            "sufficient": self.sufficient,
            "reason": self.reason,
        }


def _entry(month: Optional[int], values: Sequence[float], baseline: Baseline) -> ClimatologyEntry:
    expected = baseline.years
    available = len(values)
    completeness = 100.0 * available / expected if expected else 0.0
    sufficient = (
        available >= MIN_YEARS_ACCEPTED
        and completeness >= baseline.minimum_completeness_pct
    )
    if not values:
        return ClimatologyEntry(month, 0, expected, 0.0, None, None, None, None, None, False,
                                "no complete years in the baseline period")
    spread = 0.0
    if len(values) > 1:
        average = mean(values)
        spread = math.sqrt(sum((value - average) ** 2 for value in values) / (len(values) - 1))
    reason = None
    if not sufficient:
        reason = (
            f"{available} of {expected} baseline years available "
            f"({completeness:.1f}%); at least {MIN_YEARS_ACCEPTED} years and "
            f"{baseline.minimum_completeness_pct:.0f}% are required"
        )
    return ClimatologyEntry(
        month=month,
        years_available=available,
        years_expected=expected,
        completeness_pct=completeness,
        mean=mean(values),
        median=median(values),
        stdev=spread,
        p10=percentile(values, 0.10),
        p90=percentile(values, 0.90),
        sufficient=sufficient,
        reason=reason,
    )


def monthly_climatology(
    monthly_values: Sequence[tuple],
    baseline: Baseline,
    *,
    value_index: int = 2,
) -> dict:
    """Monthly climatology from `(year, month, value)` rows.

    A `None` value (incomplete month) is excluded and counted, never treated as
    zero. `sufficient` is False when the baseline cannot support a normal.
    """
    by_month: Dict[int, List[float]] = {month: [] for month in range(1, 13)}
    excluded = 0
    for row in monthly_values:
        year, month = int(row[0]), int(row[1])
        value = row[value_index]
        if not (baseline.start_year <= year <= baseline.end_year):
            continue
        if value is None:
            excluded += 1
            continue
        by_month.setdefault(month, []).append(float(value))

    entries = [_entry(month, by_month.get(month, []), baseline) for month in range(1, 13)]
    return {
        "baseline": baseline.as_dict(),
        "statistic": "calendar-month mean of complete years",
        "excluded_incomplete_months": excluded,
        "months": [entry.as_dict() for entry in entries],
        "sufficient": all(entry.sufficient for entry in entries),
        "note": (
            "A monthly normal is only comparable with an observed month that has the same "
            "completeness; partial months are reported as partial by the aggregator."
        ),
    }


def annual_climatology(annual_values: Sequence[tuple], baseline: Baseline) -> dict:
    """Annual climatology from `(year, value)` rows."""
    values = [
        float(row[1])
        for row in annual_values
        if baseline.start_year <= int(row[0]) <= baseline.end_year and row[1] is not None
    ]
    entry = _entry(None, values, baseline)
    return {
        "baseline": baseline.as_dict(),
        "statistic": "annual mean of complete years",
        "annual": entry.as_dict(),
        "sufficient": entry.sufficient,
    }


def coverage_check(
    years_present: Iterable[int], baseline: Baseline
) -> dict:
    """How much of the baseline period the record actually covers."""
    present = sorted({int(year) for year in years_present})
    inside = [year for year in present if baseline.start_year <= year <= baseline.end_year]
    return {
        "baseline": baseline.as_dict(),
        "years_present_in_period": len(inside),
        "years_expected": baseline.years,
        "coverage_pct": round(100.0 * len(inside) / baseline.years, 2) if baseline.years else 0.0,
        "sufficient_for_normal": len(inside) >= MIN_YEARS_FOR_NORMAL,
        "sufficient_for_analysis": len(inside) >= MIN_YEARS_ACCEPTED,
    }
