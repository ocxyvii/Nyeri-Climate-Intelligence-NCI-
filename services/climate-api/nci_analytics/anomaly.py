"""Anomalies and departures against a declared baseline.

Three quantities, each with a rule about when it may be reported:

* absolute anomaly      — observed minus baseline mean, in the variable's unit;
* percentage departure  — only when the baseline is far enough from zero to make
                          a ratio meaningful;
* standardised anomaly  — (observed − mean) / standard deviation, only when the
                          baseline spread is non-zero and the sample is adequate.

A category label ("above normal", "below normal") is descriptive. It is not a
drought classification and cannot be turned into one.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

# A percentage departure is refused when the baseline mean is within 5% of the
# baseline standard deviation of zero, or below this absolute floor for rainfall
# (mm) — dividing by a near-zero denominator produces a number, not information.
MIN_ABSOLUTE_BASELINE = 1.0
MIN_RELATIVE_TO_SPREAD = 0.05
MIN_BASELINE_YEARS_FOR_Z = 20

# Descriptive bands for standardised anomalies. Symmetric, documented, and
# deliberately wider than the SPI bands because they are not the same index.
Z_BANDS = (
    (1.5, "much above normal"),
    (0.5, "above normal"),
    (-0.5, "near normal"),
    (-1.5, "below normal"),
    (float("-inf"), "much below normal"),
)


@dataclass
class Anomaly:
    observed: Optional[float]
    baseline_mean: Optional[float]
    baseline_stdev: Optional[float]
    baseline_years: int
    absolute: Optional[float]
    percent_departure: Optional[float]
    standardised: Optional[float]
    category: Optional[str]
    reasons: tuple
    unit: str

    def as_dict(self) -> dict:
        return {
            "observed": None if self.observed is None else round(self.observed, 4),
            "baseline_mean": None if self.baseline_mean is None else round(self.baseline_mean, 4),
            "baseline_stdev": None if self.baseline_stdev is None else round(self.baseline_stdev, 4),
            "baseline_years": self.baseline_years,
            "absolute_anomaly": None if self.absolute is None else round(self.absolute, 4),
            "percent_departure": None
            if self.percent_departure is None
            else round(self.percent_departure, 2),
            "standardised_anomaly": None
            if self.standardised is None
            else round(self.standardised, 4),
            "category": self.category,
            "unit": self.unit,
            "reasons": list(self.reasons),
        }


def categorise(z: Optional[float]) -> Optional[str]:
    if z is None:
        return None
    for threshold, label in Z_BANDS:
        if z >= threshold:
            return label
    return "much below normal"


def compute_anomaly(
    observed: Optional[float],
    baseline_mean: Optional[float],
    baseline_stdev: Optional[float],
    *,
    baseline_years: int,
    unit: str,
    allow_percentage: bool = True,
    allow_standardised: bool = True,
) -> Anomaly:
    reasons = []
    if observed is None:
        return Anomaly(None, baseline_mean, baseline_stdev, baseline_years, None, None, None, None,
                       ("observed value is missing",), unit)
    if baseline_mean is None:
        return Anomaly(observed, None, None, baseline_years, None, None, None, None,
                       ("baseline is not available for this period",), unit)

    absolute = observed - baseline_mean

    percent = None
    if not allow_percentage:
        reasons.append("percentage departure not requested for this variable")
    elif baseline_years < MIN_BASELINE_YEARS_FOR_Z:
        reasons.append(
            f"percentage departure needs at least {MIN_BASELINE_YEARS_FOR_Z} baseline years; "
            f"{baseline_years} available"
        )
    elif abs(baseline_mean) < MIN_ABSOLUTE_BASELINE:
        reasons.append(
            f"baseline mean {baseline_mean:.3f} {unit} is too close to zero for a ratio"
        )
    elif baseline_stdev and abs(baseline_mean) < MIN_RELATIVE_TO_SPREAD * baseline_stdev:
        reasons.append("baseline mean is small relative to its spread; a ratio would be unstable")
    else:
        percent = absolute / baseline_mean * 100.0

    standardised = None
    if not allow_standardised:
        reasons.append("standardised anomaly not requested")
    elif baseline_years < MIN_BASELINE_YEARS_FOR_Z:
        reasons.append(
            f"standardised anomaly needs at least {MIN_BASELINE_YEARS_FOR_Z} baseline years; "
            f"{baseline_years} available"
        )
    elif not baseline_stdev or baseline_stdev <= 0:
        reasons.append("baseline standard deviation is zero; no standardised anomaly is defined")
    else:
        standardised = absolute / baseline_stdev

    return Anomaly(
        observed=observed,
        baseline_mean=baseline_mean,
        baseline_stdev=baseline_stdev,
        baseline_years=baseline_years,
        absolute=absolute,
        percent_departure=percent,
        standardised=standardised,
        category=categorise(standardised),
        reasons=tuple(reasons),
        unit=unit,
    )


def aggregator_supports_percentage(variable: str) -> bool:
    """A ratio of a temperature in degC is meaningless; a ratio of rainfall is not."""
    return variable in {"rainfall_depth"}


def aggregator_supports_standardised(variable: str) -> bool:
    return variable in {
        "rainfall_depth",
        "air_temperature_mean",
        "air_temperature_min",
        "air_temperature_max",
    }


def z_band_documentation() -> dict:
    return {
        "bands": [
            {"lower": threshold, "label": label}
            for threshold, label in Z_BANDS
        ],
        "note": (
            "Bands are descriptive standard-deviation classes, not SPI categories and not a "
            "drought classification. They assume an approximately symmetric baseline "
            "distribution, which is checked by reporting the baseline standard deviation "
            "alongside every value."
        ),
        "minimum_baseline_years": MIN_BASELINE_YEARS_FOR_Z,
        "percentage_guard": {
            "absolute_floor": MIN_ABSOLUTE_BASELINE,
            "relative_to_spread": MIN_RELATIVE_TO_SPREAD,
        },
    }
