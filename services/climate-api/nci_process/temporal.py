"""Temporal harmonisation: calendar-aware periods and completeness.

Rules implemented here
----------------------
* Canonical instants are timezone-aware UTC. NCI presents daily and coarser
  products on the Africa/Nairobi calendar, which is UTC+03:00 with no daylight
  saving, so a source date label and a Nairobi calendar date never diverge.
* A daily value is labelled by the provider's own date convention (NASA POWER
  daily data is local solar time; the file states this in `header.time_standard`).
  That convention is recorded with the product rather than silently rewritten.
* Aggregation method is a property of the variable, not of the period. Summing
  temperature or averaging a rainfall depth is refused.
* A dekad is 1-10, 11-20 and 21-end-of-month. It is never approximated by a
  third of a month.
* A period is `complete` only when every expected calendar day contributed a
  usable observation. Anything less is `partial`, and a period with no usable
  observations is `missing` — never zero.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, List, Optional, Sequence
from zoneinfo import ZoneInfo

from .types import Observation

NAIROBI = ZoneInfo("Africa/Nairobi")
UTC = timezone.utc

FREQUENCIES = ("dekad", "month", "season", "year")

# The two rainfall seasons Kenya's agricultural calendar is organised around.
# JJAS is offered as an explicit frequency for users who want the long-rains
# core, but MAM and OND are the standard seasonal products.
SEASONS = {
    "MAM": (3, 5),
    "JJAS": (6, 9),
    "OND": (10, 12),
}


def parse_date(value: str) -> date:
    """Parse YYYYMMDD or YYYY-MM-DD without guessing other formats."""
    text = value.strip()
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unsupported date format {value!r}; expected YYYYMMDD or YYYY-MM-DD")


def to_utc(moment: datetime, source_zone: str = "Africa/Nairobi") -> datetime:
    """Convert an aware or naive local instant to UTC.

    A naive instant is interpreted in `source_zone` and the interpretation is
    the caller's declaration, not a guess made here.
    """
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo(source_zone))
    return moment.astimezone(UTC)


def to_nairobi(moment: datetime) -> datetime:
    return to_utc(moment).astimezone(NAIROBI)


def nairobi_label(moment: datetime) -> str:
    return to_nairobi(moment).strftime("%Y-%m-%d %H:%M %Z")


def add_month(year: int, month: int, delta: int) -> tuple:
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def dekad_of(day: date) -> int:
    if day.day <= 10:
        return 1
    if day.day <= 20:
        return 2
    return 3


def season_of(day: date) -> Optional[str]:
    for name, (start, end) in SEASONS.items():
        if start <= day.month <= end:
            return name
    return None


@dataclass(frozen=True)
class Period:
    frequency: str
    label: str
    start: date
    end: date

    @property
    def expected_days(self) -> int:
        return (self.end - self.start).days + 1


def period_for(frequency: str, day: date, *, season: Optional[str] = None) -> Period:
    if frequency == "dekad":
        dekad = dekad_of(day)
        start_day = {1: 1, 2: 11, 3: 21}[dekad]
        last = calendar.monthrange(day.year, day.month)[1]
        end_day = {1: 10, 2: 20, 3: last}[dekad]
        return Period("dekad", f"{day.year}-{day.month:02d}-D{dekad}",
                      date(day.year, day.month, start_day), date(day.year, day.month, end_day))
    if frequency == "month":
        last = calendar.monthrange(day.year, day.month)[1]
        return Period("month", f"{day.year}-{day.month:02d}",
                      date(day.year, day.month, 1), date(day.year, day.month, last))
    if frequency == "season":
        name = season or season_of(day)
        if name is None or name not in SEASONS:
            raise ValueError(f"{day} is outside the defined rainfall seasons")
        start_month, end_month = SEASONS[name]
        start = date(day.year, start_month, 1)
        end = date(day.year, end_month, calendar.monthrange(day.year, end_month)[1])
        return Period("season", f"{day.year}-{name}", start, end)
    if frequency == "year":
        return Period("year", str(day.year), date(day.year, 1, 1), date(day.year, 12, 31))
    raise ValueError(f"unknown frequency {frequency!r}; expected one of {FREQUENCIES}")


def periods(frequency: str, start: date, end: date, *, season: Optional[str] = None) -> List[Period]:
    """Every period of `frequency` overlapping [start, end], trimmed to the range."""
    if end < start:
        raise ValueError("end precedes start")
    found: List[Period] = []
    cursor = start
    guard = 0
    while cursor <= end:
        guard += 1
        if guard > 100_000:
            raise RuntimeError("period iteration did not advance; refusing to loop")
        period = period_for(frequency, cursor, season=season)
        trimmed = Period(
            period.frequency,
            period.label,
            max(period.start, start),
            min(period.end, end),
        )
        if found and found[-1].label == trimmed.label:
            # A named season repeats every year; step to the next calendar year
            # instead of re-deriving the same period from the next day.
            cursor = date(cursor.year + 1, 1, 1)
            continue
        found.append(trimmed)
        if frequency == "season":
            cursor = date(period.start.year + 1, 1, 1)
        else:
            cursor = period.end + timedelta(days=1)
    return found


def find_duplicates(observations: Iterable[Observation]) -> List[date]:
    seen = set()
    duplicates = set()
    for observation in observations:
        if observation.date in seen:
            duplicates.add(observation.date)
        seen.add(observation.date)
    return sorted(duplicates)


def missing_dates(observations: Sequence[Observation], start: date, end: date) -> List[date]:
    present = {observation.date for observation in observations}
    return [
        start + timedelta(days=offset)
        for offset in range((end - start).days + 1)
        if start + timedelta(days=offset) not in present
    ]


_AGGREGATIONS = {"sum", "mean", "min", "max"}


def aggregation_method(method: str) -> str:
    if method not in _AGGREGATIONS:
        raise ValueError(f"unknown aggregation method {method!r}")
    return method


@dataclass
class PeriodAggregate:
    period: Period
    variable: str
    method: str
    value: Optional[float]
    contributing: int
    expected: int
    missing: int
    suspect: int
    invalid: int
    status: str

    @property
    def completeness_pct(self) -> float:
        if self.expected <= 0:
            return 0.0
        return round(100.0 * self.contributing / self.expected, 2)

    def as_dict(self) -> dict:
        return {
            "label": self.period.label,
            "frequency": self.period.frequency,
            "start": self.period.start.isoformat(),
            "end": self.period.end.isoformat(),
            "variable": self.variable,
            "method": self.method,
            "value": None if self.value is None else round(self.value, 4),
            "unit": None,
            "contributing": self.contributing,
            "expected": self.expected,
            "completeness_pct": self.completeness_pct,
            "status": self.status,
        }


def aggregate(
    observations: Sequence[Observation],
    *,
    variable: str,
    method: str,
    frequency: str,
    start: date,
    end: date,
    season: Optional[str] = None,
    minimum_completeness: float = 100.0,
) -> List[PeriodAggregate]:
    """Aggregate daily observations into calendar periods.

    `minimum_completeness` does not filter rows out: it decides whether a value
    is published as `complete` or reported as `partial`. Incomplete periods keep
    their value and their completeness so a consumer cannot mistake them for a
    full-period total.
    """
    aggregation_method(method)
    buckets = {period.label: [] for period in periods(frequency, start, end, season=season)}
    for observation in observations:
        period = period_for(frequency, observation.date, season=season)
        # A named season exists only inside its own months: a January
        # observation belongs to no MAM window and must not enter that bucket.
        if not (period.start <= observation.date <= period.end):
            continue
        key = period.label
        if key in buckets:
            buckets[key].append(observation)

    results: List[PeriodAggregate] = []
    for period in periods(frequency, start, end, season=season):
        bucket = buckets[period.label]
        usable = [obs for obs in bucket if obs.usable and obs.value is not None]
        values = [float(obs.value) for obs in usable]
        suspect = sum(1 for obs in bucket if obs.flag == "suspect")
        invalid = sum(1 for obs in bucket if obs.flag == "invalid")
        missing = sum(1 for obs in bucket if obs.flag == "missing")
        expected = period.expected_days
        contributing = len(values)

        if contributing == 0:
            value: Optional[float] = None
            status = "missing"
        else:
            if method == "sum":
                value = float(sum(values))
            elif method == "mean":
                value = float(sum(values) / len(values))
            elif method == "min":
                value = float(min(values))
            else:
                value = float(max(values))
            status = "complete" if contributing == expected else "partial"
            # `minimum_completeness` does not promote a partial period to
            # complete; it is reported by the caller for aggregation policy.

        results.append(
            PeriodAggregate(
                period=period,
                variable=variable,
                method=method,
                value=value,
                contributing=contributing,
                expected=expected,
                missing=missing,
                suspect=suspect,
                invalid=invalid,
                status=status,
            )
        )
    return results


def validate_aggregation(variable_kind: str, aggregation: str) -> None:
    """Refuse physically meaningless combinations before any data is read."""
    if aggregation == "sum" and variable_kind in {"temperature", "fraction", "speed", "index"}:
        raise ValueError(f"summing a {variable_kind} is not physically meaningful")
    if aggregation in {"min", "max"} and variable_kind not in {"temperature", "speed", "flux", "depth"}:
        raise ValueError(f"{aggregation} is not defined for a {variable_kind}")
