"""Trend estimation and significance testing.

Three methods, all implemented here without external statistics packages so the
arithmetic is inspectable and testable:

* ordinary least squares (slope, standard error, R²),
* Mann-Kendall (tie-corrected, continuity-corrected, normal approximation),
* Sen's slope with a rank-based confidence interval.

Interpretation rules enforced by the caller, not hidden here: a trend is only
reported when the sample is long enough, and a p-value is not a statement about
cause. The functions return the numbers and the caveats they imply.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist
from typing import List, Optional, Sequence

# Below this many annual values a linear slope is not a climate trend; it is a
# few points with a line through them. 30 years is the conventional minimum for
# climate normals and trend statements.
MIN_YEARS_FOR_TREND = 30


@dataclass
class TrendResult:
    method: str
    n: int
    slope: float
    unit: str
    p_value: Optional[float]
    direction: str
    significant: bool
    confidence_interval: Optional[tuple]
    intercept: Optional[float] = None
    r_squared: Optional[float] = None
    standard_error: Optional[float] = None
    lag1_autocorrelation: Optional[float] = None
    notes: tuple = ()

    def as_dict(self) -> dict:
        return {
            "method": self.method,
            "n": self.n,
            "slope": None if self.slope is None else round(self.slope, 6),
            "unit": self.unit,
            "p_value": None if self.p_value is None else round(self.p_value, 6),
            "direction": self.direction,
            "significant": self.significant,
            "confidence_interval": None
            if self.confidence_interval is None
            else [round(self.confidence_interval[0], 6), round(self.confidence_interval[1], 6)],
            "intercept": None if self.intercept is None else round(self.intercept, 6),
            "r_squared": None if self.r_squared is None else round(self.r_squared, 4),
            "standard_error": None if self.standard_error is None else round(self.standard_error, 6),
            "lag1_autocorrelation": None
            if self.lag1_autocorrelation is None
            else round(self.lag1_autocorrelation, 4),
            "notes": list(self.notes),
        }


def _clean(values: Sequence[Optional[float]]) -> List[float]:
    return [float(value) for value in values if value is not None]


def direction_of(slope: float, significant: bool, alpha: float = 0.05) -> str:
    if slope is None:
        return "undetermined"
    if not significant:
        return "no significant trend"
    if slope > 0:
        return "increasing"
    if slope < 0:
        return "decreasing"
    return "no significant trend"


def ols_slope(values: Sequence[Optional[float]], *, alpha: float = 0.05) -> TrendResult:
    """Ordinary least squares against year index 0..n-1.

    The p-value uses the normal approximation to the t distribution, which is
    adequate for the 30+ point annual series this engine accepts and is stated
    rather than presented as an exact t-test.
    """
    series = _clean(values)
    n = len(series)
    if n < 3:
        return TrendResult(
            method="ols", n=n, slope=0.0, unit="", p_value=None,
            direction="undetermined", significant=False, confidence_interval=None,
            notes=("fewer than three values; no slope is defined",),
        )
    xs = list(range(n))
    mean_x = sum(xs) / n
    mean_y = sum(series) / n
    sxx = sum((x - mean_x) ** 2 for x in xs)
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, series))
    slope = sxy / sxx
    intercept = mean_y - slope * mean_x
    residuals = [y - (intercept + slope * x) for x, y in zip(xs, series)]
    sse = sum(r * r for r in residuals)
    if n > 2:
        variance = sse / (n - 2)
        standard_error = math.sqrt(variance / sxx) if variance > 0 else 0.0
    else:
        standard_error = None
    r_squared = None
    sst = sum((y - mean_y) ** 2 for y in series)
    if sst > 0:
        r_squared = 1 - sse / sst

    p_value = None
    if standard_error and standard_error > 0:
        z = slope / standard_error
        p_value = 2 * (1 - NormalDist().cdf(abs(z)))
    significant = p_value is not None and p_value < alpha
    confidence = None
    if standard_error:
        z = NormalDist().inv_cdf(1 - alpha / 2)
        confidence = (slope - z * standard_error, slope + z * standard_error)

    return TrendResult(
        method="ols",
        n=n,
        slope=slope,
        unit="",
        p_value=p_value,
        direction=direction_of(slope, significant, alpha),
        significant=significant,
        confidence_interval=confidence,
        intercept=intercept,
        r_squared=r_squared,
        standard_error=standard_error,
        notes=(
            "normal approximation used for the p-value",
            "autocorrelation in annual series is usually small; lag-1 is reported for inspection",
        ),
    )


def mann_kendall(values: Sequence[Optional[float]], *, alpha: float = 0.05) -> TrendResult:
    """Tie-corrected Mann-Kendall test with continuity correction."""
    series = _clean(values)
    n = len(series)
    if n < 4:
        return TrendResult(
            method="mann-kendall", n=n, slope=0.0, unit="", p_value=None,
            direction="undetermined", significant=False, confidence_interval=None,
            notes=("fewer than four values; the test is not defined",),
        )

    s = 0
    for i in range(n - 1):
        for j in range(i + 1, n):
            s += (series[j] > series[i]) - (series[j] < series[i])

    # Tie correction.
    counts = {}
    for value in series:
        counts[value] = counts.get(value, 0) + 1
    tie_term = sum(count * (count - 1) * (2 * count + 5) for count in counts.values())
    variance = (n * (n - 1) * (2 * n + 5) - tie_term) / 18.0

    if variance <= 0:
        return TrendResult(
            method="mann-kendall", n=n, slope=0.0, unit="", p_value=1.0,
            direction="no significant trend", significant=False, confidence_interval=None,
            notes=("all values are tied; the test is degenerate",),
        )

    if s > 0:
        z = (s - 1) / math.sqrt(variance)
    elif s < 0:
        z = (s + 1) / math.sqrt(variance)
    else:
        z = 0.0
    p_value = 2 * (1 - NormalDist().cdf(abs(z)))

    return TrendResult(
        method="mann-kendall",
        n=n,
        slope=0.0,
        unit="",
        p_value=p_value,
        direction="increasing" if (z > 0 and p_value < alpha)
        else "decreasing" if (z < 0 and p_value < alpha)
        else "no significant trend",
        significant=p_value < alpha,
        confidence_interval=None,
        notes=(f"S={s}", f"z={round(z, 4)}"),
    )


def sens_slope(values: Sequence[Optional[float]], *, alpha: float = 0.05) -> TrendResult:
    """Sen's slope: median of all pairwise slopes, with a rank-based interval."""
    series = _clean(values)
    n = len(series)
    if n < 3:
        return TrendResult(
            method="sens-slope", n=n, slope=0.0, unit="", p_value=None,
            direction="undetermined", significant=False, confidence_interval=None,
            notes=("fewer than three values; no slope is defined",),
        )

    slopes = []
    for i in range(n - 1):
        for j in range(i + 1, n):
            slopes.append((series[j] - series[i]) / (j - i))
    slopes.sort()
    median = _median(slopes)

    # Confidence interval from the ordered pairwise slopes (Gilbert 1987).
    var_s = n * (n - 1) * (2 * n + 5) / 18.0
    z = NormalDist().inv_cdf(1 - alpha / 2)
    c = int(round(z * math.sqrt(var_s)))
    lower_index = max(0, (len(slopes) - c) // 2)
    upper_index = min(len(slopes) - 1, (len(slopes) + c) // 2)
    confidence = (slopes[lower_index], slopes[upper_index])

    crosses_zero = confidence[0] <= 0 <= confidence[1]
    return TrendResult(
        method="sens-slope",
        n=n,
        slope=median,
        unit="",
        p_value=None,
        direction="no significant trend" if crosses_zero else direction_of(median, True),
        significant=not crosses_zero,
        confidence_interval=confidence,
        notes=(
            "slope is the median of pairwise slopes (robust to outliers)",
            f"confidence interval from the rank-based procedure at alpha={alpha}",
        ),
    )


def _median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def lag1_autocorrelation(values: Sequence[Optional[float]]) -> Optional[float]:
    series = _clean(values)
    if len(series) < 3:
        return None
    mean = sum(series) / len(series)
    denominator = sum((value - mean) ** 2 for value in series)
    if denominator == 0:
        return None
    numerator = sum((series[i] - mean) * (series[i + 1] - mean) for i in range(len(series) - 1))
    return numerator / denominator


def analyse_trend(
    values: Sequence[Optional[float]],
    *,
    unit: str,
    label: str,
    alpha: float = 0.05,
    minimum_years: int = MIN_YEARS_FOR_TREND,
) -> dict:
    """Combine the three methods into one reportable result.

    Returns `sufficient_data: False` with a reason when the record is too short;
    no slope is then presented as a trend.
    """
    series = _clean(values)
    n = len(series)
    lag1 = lag1_autocorrelation(series)
    base = {
        "label": label,
        "unit": unit,
        "n": n,
        "period_years": n,
        "minimum_years": minimum_years,
        "lag1_autocorrelation": None if lag1 is None else round(lag1, 4),
    }
    if n < minimum_years:
        base.update(
            {
                "sufficient_data": False,
                "reason": f"{n} values available; at least {minimum_years} are required for a trend statement",
                "ols": None,
                "mann_kendall": None,
                "sens_slope": None,
                "conclusion": "insufficient record length",
            }
        )
        return base

    ols = ols_slope(series, alpha=alpha)
    mk = mann_kendall(series, alpha=alpha)
    sen = sens_slope(series, alpha=alpha)
    ols.unit = unit
    mk.slope = sen.slope
    mk.unit = unit
    sen.unit = unit

    if mk.significant and sen.significant:
        conclusion = (
            f"{'increasing' if sen.slope > 0 else 'decreasing'} at "
            f"{abs(sen.slope):.4g} {unit} per year (Mann-Kendall p={mk.p_value:.4g}, "
            f"Sen slope 95% CI {sen.confidence_interval[0]:.4g} to {sen.confidence_interval[1]:.4g})"
        )
    elif mk.significant or sen.significant:
        conclusion = "methods disagree; treat as inconclusive"
    else:
        conclusion = "no statistically significant monotonic trend"

    base.update(
        {
            "sufficient_data": True,
            "ols": ols.as_dict(),
            "mann_kendall": mk.as_dict(),
            "sens_slope": sen.as_dict(),
            "conclusion": conclusion,
            "notes": [
                "statistical significance is not practical importance",
                "a trend in the observed record is not attribution to a cause",
                "short-term variability is not separated from long-term change",
                "no multiple-testing correction is applied to a single series",
            ],
        }
    )
    return base
