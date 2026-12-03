"""Variable-specific quality assessment.

One entry point, `assess_series`, produces per-observation flags and an
aggregate report. Rules are taken from the variable's own bounds in
`nci_process.variables`, so a rainfall threshold is never applied to a
temperature.

Principles
----------
* A value outside the physical range is `invalid` for aggregation but is kept in
  the record with its reason.
* A value inside the physical range but outside the normal range is `suspect`:
  it still contributes, and the product reports that suspect values were used.
  A genuine extreme event is not deleted by a threshold.
* The provider's own fill value is `missing`, never zero.
* Duplicate dates are flagged and only the first observation is used.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .temporal import find_duplicates
from .types import Observation, QualityReport
from .variables import Variable

# A series is failed outright when this share of the expected period is
# unusable. The threshold is a policy choice, stated here rather than hidden.
# It is only applied to a series long enough for a share to mean something: on a
# three-day window one bad day is 33% of the period, which says nothing about
# the dataset. Short series carry their completeness figure instead.
MAX_UNUSABLE_SHARE = 0.25
MIN_DAYS_FOR_SHARE_RULE = 10


def assess_value(variable: Variable, value: Optional[float], *, fill_value: Optional[float]) -> Tuple[str, tuple]:
    """Classify one source value. Returns (flag, reasons)."""
    if value is None:
        return "missing", ("no value present",)
    if fill_value is not None and value == fill_value:
        return "missing", (f"provider fill value {fill_value}",)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "invalid", ("value is not numeric",)
    if math.isnan(value) or math.isinf(value):
        return "invalid", ("value is NaN or infinite",)

    verdict = variable.bounds.classify(float(value))
    if verdict == "invalid":
        return "invalid", (
            f"{value} is outside the physical range "
            f"[{variable.bounds.valid_min}, {variable.bounds.valid_max}] {variable.unit}",
        )
    if verdict == "suspect":
        limiter = (
            f"suspect_min {variable.bounds.suspect_min}"
            if variable.bounds.suspect_min is not None and value < variable.bounds.suspect_min
            else f"suspect_max {variable.bounds.suspect_max}"
        )
        return "suspect", (f"{value} {variable.unit} exceeds the normal range ({limiter})",)
    return "valid", ()


def assess_series(
    variable: Variable,
    pairs: Sequence[Tuple[date, Optional[float]]],
    *,
    fill_value: Optional[float],
    expected_start: Optional[date] = None,
    expected_end: Optional[date] = None,
) -> Tuple[List[Observation], QualityReport]:
    """Flag every observation and build the run's quality report."""
    report = QualityReport(variable=variable.name)
    if not pairs:
        report.status = "failed"
        report.warnings.append("no observations were supplied")
        return [], report

    dates = [day for day, _ in pairs]
    report.first_date = min(dates)
    report.last_date = max(dates)
    report.expected_days = (
        (expected_end - expected_start).days + 1
        if expected_start and expected_end
        else (max(dates) - min(dates)).days + 1
    )

    duplicate_dates = set(find_duplicates(Observation(day, None, "missing") for day, _ in pairs))
    seen: Dict[date, int] = {}
    observations: List[Observation] = []
    for day, value in pairs:
        flag, reasons = assess_value(variable, value, fill_value=fill_value)
        if day in seen:
            flag = "invalid"
            reasons = reasons + (f"duplicate timestamp {day.isoformat()}; the first value is retained",)
        else:
            seen[day] = 1
        observations.append(Observation(day, value, flag, reasons))

    report.records_examined = len(observations)
    report.valid = sum(1 for obs in observations if obs.flag == "valid")
    report.suspect = sum(1 for obs in observations if obs.flag == "suspect")
    report.invalid = sum(1 for obs in observations if obs.flag == "invalid")
    report.missing = sum(1 for obs in observations if obs.flag == "missing")
    report.duplicates = len(duplicate_dates)

    covered = {obs.date for obs in observations}
    calendar_gap = report.expected_days - len(covered)
    if calendar_gap > 0:
        report.warnings.append(
            f"{calendar_gap} calendar day(s) in the expected range have no record at all"
        )
    if report.duplicates:
        report.warnings.append(f"{report.duplicates} duplicate timestamp(s) flagged and excluded")
    if report.invalid:
        report.warnings.append(f"{report.invalid} value(s) outside the physical range were excluded")
    if report.suspect:
        report.warnings.append(
            f"{report.suspect} value(s) are within physical bounds but outside the normal range; "
            "they contribute and are reported"
        )
    if report.missing:
        report.warnings.append(f"{report.missing} value(s) use the provider fill value")

    usable = report.valid + report.suspect
    if usable == 0:
        report.status = "failed"
        report.warnings.append("no usable value remains after quality assessment")
    elif (
        report.expected_days >= MIN_DAYS_FOR_SHARE_RULE
        and (report.expected_days - usable) / report.expected_days > MAX_UNUSABLE_SHARE
    ):
        report.status = "failed"
        report.warnings.append(
            f"more than {int(MAX_UNUSABLE_SHARE * 100)}% of the expected period is unusable"
        )
    elif report.valid == report.records_examined and report.expected_days == len(covered) and not report.duplicates:
        report.status = "passed"
    else:
        report.status = "passed_with_warnings"

    return observations, report


def summarise_reports(reports: Iterable[QualityReport]) -> dict:
    reports = list(reports)
    order = {"failed": 3, "passed_with_warnings": 2, "unknown": 1, "passed": 0}
    worst = max(reports, key=lambda report: order.get(report.status, 0)) if reports else None
    return {
        "variables": len(reports),
        "status": worst.status if worst else "unknown",
        "failed": [report.variable for report in reports if report.status == "failed"],
        "warnings": [report.variable for report in reports if report.status == "passed_with_warnings"],
        "reports": [report.as_dict() for report in reports],
    }
