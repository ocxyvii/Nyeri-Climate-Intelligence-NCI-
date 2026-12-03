"""Standardised Precipitation Index (SPI).

Method
------
SPI (McKee, Doesken & Kleist, 1993) maps the precipitation total of an
accumulation period onto a standard normal deviate through a fitted gamma
distribution:

    G(x) = q + (1 - q) * P(k, x/theta)        q = P(rainfall = 0)
    SPI  = Phi^-1(G(x))

where `P(k, x/theta)` is the regularised lower incomplete gamma function, `k` the
shape, `theta` the scale (both fitted by maximum likelihood on the baseline
sample for the same calendar month), and `Phi^-1` the inverse standard normal.

Implementation constraints, all enforced rather than assumed
------------------------------------------------------------
* A rolling accumulation window is only used when every month in it is present
  and complete; otherwise the SPI value is `None` with a reason.
* The gamma fit is per calendar month, because rainfall seasonality makes a
  pooled fit meaningless.
* A baseline needs at least 20 complete years for the calendar month; below that
  no SPI is produced (returned as `available: False`).
* The fit is checked for convergence. A non-converged fit yields no SPI.
* The method is software-validated (see tests) but is **not** validated against
  an operational SPI product, and no SPI value here is a drought declaration.

References
----------
McKee, T.B., Doesken, N.J., Kleist, J. (1993). The relationship of drought
frequency and duration to time scales. 8th Conference on Applied Climatology.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist
from typing import Dict, List, Optional, Sequence, Tuple

MIN_BASELINE_YEARS = 20
DEFAULT_SCALES = (3, 6, 12)

# McKee et al. (1993) categories, unchanged.
CATEGORIES = (
    (2.0, "extremely wet"),
    (1.5, "very wet"),
    (1.0, "moderately wet"),
    (-1.0, "near normal"),
    (-1.5, "moderately dry"),
    (-2.0, "severely dry"),
    (float("-inf"), "extremely dry"),
)


def spi_category(value: Optional[float]) -> Optional[str]:
    if value is None:
        return None
    for threshold, label in CATEGORIES:
        if value >= threshold:
            return label
    return "extremely dry"


def _digamma(x: float) -> float:
    result = 0.0
    while x < 6.0:
        result -= 1.0 / x
        x += 1.0
    inverse = 1.0 / x
    inverse2 = inverse * inverse
    return (
        result
        + math.log(x)
        - 0.5 * inverse
        - inverse2 * (1.0 / 12 - inverse2 * (1.0 / 120 - inverse2 * (1.0 / 252)))
    )


def _trigamma(x: float) -> float:
    result = 0.0
    while x < 6.0:
        result += 1.0 / (x * x)
        x += 1.0
    inverse = 1.0 / x
    inverse2 = inverse * inverse
    return (
        result
        + inverse
        + 0.5 * inverse2
        + inverse * inverse2 * (1.0 / 6 - inverse2 * (1.0 / 30 - inverse2 / 42))
    )


def _lower_regularised_gamma(shape: float, x: float) -> float:
    """P(shape, x) by series expansion then continued fraction (Numerical Recipes)."""
    if x <= 0:
        return 0.0
    if x < shape + 1.0:
        term = 1.0 / shape
        total = term
        ap = shape
        for _ in range(1000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        return total * math.exp(-x + shape * math.log(x) - math.lgamma(shape))
    # Continued fraction for Q, then 1 - Q.
    tiny = 1e-300
    b = x + 1.0 - shape
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - shape)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    q = math.exp(-x + shape * math.log(x) - math.lgamma(shape)) * h
    return 1.0 - q


@dataclass
class GammaFit:
    shape: float
    scale: float
    n: int
    zero_count: int
    converged: bool
    iterations: int

    def as_dict(self) -> dict:
        return {
            "shape": round(self.shape, 6),
            "scale": round(self.scale, 6),
            "n": self.n,
            "zero_count": self.zero_count,
            "zero_probability": round(self.zero_count / self.n, 6) if self.n else None,
            "converged": self.converged,
            "iterations": self.iterations,
        }


def fit_gamma(values: Sequence[float], *, max_iterations: int = 200, tolerance: float = 1e-10) -> GammaFit:
    """Maximum-likelihood gamma fit with zeros excluded.

    The zero probability is handled by the mixed distribution in `spi_for_window`,
    not by adding a small constant to the data.
    """
    if not values:
        raise ValueError("gamma fit requires at least one value")
    zeros = sum(1 for value in values if value <= 0)
    positive = [float(value) for value in values if value > 0]
    if len(positive) < 2:
        return GammaFit(shape=0.0, scale=0.0, n=len(values), zero_count=zeros, converged=False, iterations=0)

    mean = sum(positive) / len(positive)
    log_mean = sum(math.log(value) for value in positive) / len(positive)
    if mean <= 0:
        return GammaFit(0.0, 0.0, len(values), zeros, False, 0)

    # Initial estimate from the mean and the mean of logs (Thom 1958), then
    # Newton-Raphson on the shape using digamma and trigamma.
    shape = 0.5 / (math.log(mean) - log_mean)
    shape = max(shape, 1e-3)
    converged = False
    iterations = 0
    for iterations in range(1, max_iterations + 1):
        f = math.log(shape) - _digamma(shape) - (math.log(mean) - log_mean)
        f_prime = 1.0 / shape - _trigamma(shape)
        if f_prime == 0:
            break
        step = f / f_prime
        new_shape = shape - step
        if new_shape <= 0:
            new_shape = shape / 2
        if abs(new_shape - shape) < tolerance:
            shape = new_shape
            converged = True
            break
        shape = new_shape

    scale = mean / shape if shape > 0 else 0.0
    if not (shape > 0 and scale > 0 and math.isfinite(shape) and math.isfinite(scale)):
        converged = False
    return GammaFit(shape, scale, len(values), zeros, converged, iterations)


def spi_for_window(
    total: float,
    fit: GammaFit,
    *,
    samples: Sequence[float],
) -> Optional[float]:
    """Map an accumulation total to SPI using a fitted mixed gamma."""
    if not fit.converged or fit.scale <= 0:
        return None
    zero_probability = fit.zero_count / fit.n if fit.n else 0.0
    if total <= 0:
        # Point mass at zero: use the midpoint of the zero probability, the
        # convention that avoids -infinity for a genuinely dry window.
        probability = zero_probability / 2 if zero_probability > 0 else 1e-6
    else:
        gamma_probability = _lower_regularised_gamma(fit.shape, total / fit.scale)
        probability = zero_probability + (1 - zero_probability) * gamma_probability
    probability = min(max(probability, 1e-6), 1 - 1e-6)
    return NormalDist().inv_cdf(probability)


@dataclass
class SpiWindow:
    label: str
    year: int
    month: int
    total: Optional[float]
    spi: Optional[float]
    category: Optional[str]
    complete: bool
    reason: Optional[str] = None

    def as_dict(self) -> dict:
        return {
            "label": self.label,
            "year": self.year,
            "month": self.month,
            "total_mm": None if self.total is None else round(self.total, 2),
            "spi": None if self.spi is None else round(self.spi, 4),
            "category": self.category,
            "complete": self.complete,
            "reason": self.reason,
        }


def _month_index(year: int, month: int) -> int:
    return year * 12 + (month - 1)


def monthly_totals(pairs: Sequence[Tuple[int, int, Optional[float]]]) -> Dict[int, Dict]:
    """Index monthly totals by absolute month number, keeping completeness."""
    indexed: Dict[int, Dict] = {}
    for year, month, value in pairs:
        indexed[_month_index(year, month)] = {"year": year, "month": month, "value": value}
    return indexed


def compute_spi(
    pairs: Sequence[Tuple[int, int, Optional[float]]],
    *,
    scale: int,
    baseline_start: int,
    baseline_end: int,
    minimum_baseline_years: int = MIN_BASELINE_YEARS,
) -> dict:
    """SPI for one accumulation scale.

    `pairs` are monthly rainfall totals `(year, month, value_mm)`; a month that
    is incomplete must be passed as `None` rather than a partial total, and it
    then breaks any window that contains it.
    """
    if scale < 1:
        raise ValueError("accumulation scale must be at least one month")
    indexed = monthly_totals(pairs)
    if not indexed:
        return {
            "scale": scale, "available": False,
            "reason": "no monthly totals supplied", "values": [], "fits": {},
        }

    keys = sorted(indexed)
    first, last = keys[0], keys[-1]

    windows: List[SpiWindow] = []
    accumulation: Dict[int, Optional[float]] = {}
    for key in keys:
        if key - scale + 1 < first:
            accumulation[key] = None
            continue
        window = [indexed.get(key - offset) for offset in range(scale)]
        if any(month is None or month["value"] is None for month in window):
            accumulation[key] = None
        else:
            accumulation[key] = float(sum(month["value"] for month in window))

    # Baseline samples per calendar month.
    baseline_years: Dict[int, List[float]] = {month: [] for month in range(1, 13)}
    for key, total in accumulation.items():
        entry = indexed[key]
        if total is None:
            continue
        if baseline_start <= entry["year"] <= baseline_end:
            baseline_years[entry["month"]].append(total)

    fits: Dict[int, GammaFit] = {}
    unavailable_months: List[int] = []
    for month, samples in baseline_years.items():
        years_available = len(samples)
        if years_available < minimum_baseline_years:
            unavailable_months.append(month)
            continue
        fit = fit_gamma(samples)
        if not fit.converged:
            unavailable_months.append(month)
            continue
        fits[month] = fit

    if not fits:
        return {
            "scale": scale,
            "available": False,
            "reason": (
                f"baseline {baseline_start}-{baseline_end} has fewer than "
                f"{minimum_baseline_years} complete years for every calendar month"
            ),
            "baseline": {"start": baseline_start, "end": baseline_end},
            "values": [],
            "fits": {},
            "unavailable_months": unavailable_months,
        }

    for key in keys:
        entry = indexed[key]
        total = accumulation[key]
        fit = fits.get(entry["month"])
        if total is None:
            value, category, reason, complete = None, None, "accumulation window incomplete", False
        elif fit is None:
            value, category, reason, complete = None, None, "no valid gamma fit for this calendar month", True
        else:
            value = spi_for_window(total, fit, samples=baseline_years[entry["month"]])
            category = spi_category(value)
            reason = None
            complete = True
        windows.append(
            SpiWindow(
                label=f"{entry['year']}-{entry['month']:02d}",
                year=entry["year"],
                month=entry["month"],
                total=total,
                spi=value,
                category=category,
                complete=complete,
                reason=reason,
            )
        )

    return {
        "scale": scale,
        "available": True,
        "baseline": {"start": baseline_start, "end": baseline_end},
        "minimum_baseline_years": minimum_baseline_years,
        "method": "gamma MLE per calendar month, mixed distribution for zero rainfall, "
                  "standard normal quantile (McKee et al. 1993)",
        "fits": {str(month): fits[month].as_dict() for month in sorted(fits)},
        "unavailable_months": unavailable_months,
        "values": [window.as_dict() for window in windows],
        "limitations": [
            "SPI is a precipitation-only meteorological index; it is not an agricultural, "
            "hydrological or socio-economic drought statement.",
            "The gamma fit is estimated from this point's own record; it is not an official "
            "SPI product and has not been validated against one.",
            "Accumulation windows containing an incomplete month are left null rather than filled.",
            "Category labels follow McKee et al. (1993); they are indicator classes, not a "
            "county drought declaration.",
        ],
    }
