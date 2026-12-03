"""Statistical core: gamma/SPI, Mann-Kendall, Sen's slope, OLS.

Where a closed form exists it is used as the independent reference; where it does
not, the reference is numerical integration of the probability density written
here, not the production code path.
"""

from __future__ import annotations

import math
import random
from statistics import NormalDist

import pytest

from nci_analytics.spi import (
    _lower_regularised_gamma,
    compute_spi,
    fit_gamma,
    spi_category,
    spi_for_window,
)
from nci_analytics.trends import (
    analyse_trend,
    lag1_autocorrelation,
    mann_kendall,
    ols_slope,
    sens_slope,
)


# -- gamma ------------------------------------------------------------------

def gamma_pdf(x: float, shape: float, scale: float) -> float:
    if x <= 0:
        return 0.0
    return (x ** (shape - 1) * math.exp(-x / scale)) / (math.gamma(shape) * scale ** shape)


def integrate_gamma(shape: float, scale: float, upper: float, steps: int = 200000) -> float:
    """Independent CDF by numerical integration of the density (Simpson's rule).

    For shape < 1 the density is unbounded at zero, so the integral runs in
    v = x**shape, where x**(shape-1) dx becomes smooth. For shape >= 1 a uniform
    grid in x is accurate and cheaper.
    """
    if upper <= 0:
        return 0.0
    normaliser = math.gamma(shape) * scale ** shape

    if shape < 1:
        v_upper = upper ** shape
        h = v_upper / steps

        def g(v: float) -> float:
            if v <= 0:
                return 0.0
            x = v ** (1.0 / shape)
            # Density times the Jacobian dx/dv.
            return (x ** (shape - 1) * math.exp(-x / scale) / normaliser) * (
                (1.0 / shape) * v ** (1.0 / shape - 1)
            )

        total = g(0.0) + g(v_upper)
        for index in range(1, steps):
            total += (4 if index % 2 else 2) * g(index * h)
        return total * h / 3

    h = upper / steps

    def f(x: float) -> float:
        if x <= 0:
            return 0.0
        return x ** (shape - 1) * math.exp(-x / scale) / normaliser

    total = f(0.0) + f(upper)
    for index in range(1, steps):
        total += (4 if index % 2 else 2) * f(index * h)
    return total * h / 3


@pytest.mark.parametrize(
    "shape,upper,expected",
    [
        (1, 0.5, 1 - math.exp(-0.5)),
        (2, 1.0, 1 - 2 * math.exp(-1)),
        (3, 2.0, 1 - 5 * math.exp(-2)),
        (5, 3.0, 1 - math.exp(-3) * (1 + 3 + 4.5 + 4.5 + 3.375)),
    ],
)
def test_gamma_cdf_matches_the_closed_form_for_integer_shape(shape, upper, expected):
    assert _lower_regularised_gamma(shape, upper) == pytest.approx(expected, rel=1e-10)


@pytest.mark.parametrize("shape,scale,upper", [(0.7, 4.0, 3.0), (2.5, 8.0, 11.0), (12.0, 0.5, 7.0)])
def test_gamma_cdf_matches_numerical_integration(shape, scale, upper):
    assert _lower_regularised_gamma(shape, upper / scale) == pytest.approx(
        integrate_gamma(shape, scale, upper), abs=2e-6
    )


def poisson_identity_cdf(shape: int, x: float) -> float:
    """Exact identity for integer shape: P(a,x) = 1 - e^-x * sum(x^k/k!, k<a)."""
    return 1 - math.exp(-x) * sum(x ** k / math.factorial(k) for k in range(int(shape)))


@pytest.mark.parametrize("shape,x", [(1, 0.5), (2, 1.0), (5, 3.0), (12, 14.0), (30, 25.0)])
def test_gamma_cdf_matches_the_exact_poisson_identity(shape, x):
    assert _lower_regularised_gamma(shape, x) == pytest.approx(
        poisson_identity_cdf(shape, x), abs=1e-12
    )


def test_gamma_mle_recovers_the_shape_of_exponential_data():
    random.seed(11)
    scale = 9.0
    sample = [-scale * math.log(random.random()) for _ in range(5000)]
    fit = fit_gamma(sample)
    assert fit.converged
    assert fit.shape == pytest.approx(1.0, abs=0.12)
    assert fit.scale == pytest.approx(scale, rel=0.12)


def test_gamma_fit_records_zero_probability_separately():
    fit = fit_gamma([0.0, 0.0, 4.0, 6.0, 8.0])
    assert fit.zero_count == 2
    assert fit.n == 5
    assert fit.converged


# -- SPI --------------------------------------------------------------------

def _monthly_from(values):
    """30 years of one calendar month, January, with the supplied totals."""
    return [(1991 + index, 1, value) for index, value in enumerate(values)]


def test_spi_matches_an_independent_numerical_inversion():
    totals = [5, 8, 9, 12, 14, 16, 18, 20, 22, 24, 25, 27, 29, 31, 33,
              35, 37, 39, 42, 45, 48, 52, 56, 61, 66, 72, 80, 90, 105, 125]
    result = compute_spi(_monthly_from(totals), scale=1, baseline_start=1991, baseline_end=2020)
    assert result["available"]
    fit = fit_gamma([float(value) for value in totals])
    assert fit.converged

    for observed in (18.0, 35.0, 72.0):
        ours = spi_for_window(observed, fit, samples=totals)
        probability = integrate_gamma(fit.shape, fit.scale, observed)
        expected = NormalDist().inv_cdf(probability)
        assert ours == pytest.approx(expected, abs=5e-4)


def test_spi_is_monotonic_in_rainfall():
    totals = [5, 9, 12, 15, 18, 21, 24, 27, 30, 33, 36, 39, 42, 45, 48,
              52, 56, 60, 65, 70, 76, 82, 90, 99, 110, 122, 136, 152, 170, 190]
    result = compute_spi(_monthly_from(totals), scale=1, baseline_start=1991, baseline_end=2020)
    fit = fit_gamma([float(value) for value in totals])
    values = [spi_for_window(value, fit, samples=totals) for value in (10, 40, 100)]
    assert values[0] < values[1] < values[2]


def test_spi_of_a_zero_rainfall_window_is_finite_and_negative():
    totals = [0, 0, 3, 5, 7, 9, 11, 13, 15, 17, 19, 22, 25, 28, 31,
              35, 39, 44, 49, 55, 62, 70, 80, 92, 106, 122, 140, 160, 185, 215]
    fit = fit_gamma([float(value) for value in totals])
    value = spi_for_window(0.0, fit, samples=totals)
    assert value is not None
    assert math.isfinite(value)
    assert value < 0


def test_spi_refuses_a_baseline_that_is_too_short():
    totals = [10 + 2 * index for index in range(10)]
    result = compute_spi(_monthly_from(totals), scale=1, baseline_start=1991, baseline_end=2000)
    assert result["available"] is False
    assert "fewer than 20 complete years" in result["reason"]


def test_spi_leaves_a_window_with_a_missing_month_null():
    pairs = [
        (1991 + index, month, 20.0 + (index % 7) + month)
        for index in range(30)
        for month in range(1, 13)
    ]
    pairs = [(year, month, None if (year, month) == (2001, 2) else value) for year, month, value in pairs]
    result = compute_spi(pairs, scale=3, baseline_start=1991, baseline_end=2020)
    by_label = {item["label"]: item for item in result["values"]}
    for label in ("2001-02", "2001-03", "2001-04"):
        assert by_label[label]["spi"] is None
        assert by_label[label]["reason"] == "accumulation window incomplete"
    assert by_label["2001-05"]["spi"] is not None


def test_spi_scale_must_be_at_least_one_month():
    with pytest.raises(ValueError):
        compute_spi([(2000, 1, 10.0)], scale=0, baseline_start=1991, baseline_end=2020)


@pytest.mark.parametrize(
    "value,category",
    [(2.1, "extremely wet"), (1.6, "very wet"), (1.0, "moderately wet"),
     (0.0, "near normal"), (-1.0, "near normal"), (-1.2, "moderately dry"),
     (-1.6, "severely dry"), (-2.5, "extremely dry")],
)
def test_spi_categories_follow_mckee_thresholds(value, category):
    assert spi_category(value) == category


# -- Mann-Kendall -----------------------------------------------------------

def test_mann_kendall_matches_a_hand_calculation():
    # n=10 increasing: S = 45, Var = 10*9*25/18 = 125, z = 44/sqrt(125) = 3.9355
    result = mann_kendall(list(range(1, 11)))
    assert result.n == 10
    assert result.notes[0] == "S=45"
    assert result.p_value == pytest.approx(2 * (1 - NormalDist().cdf(3.9355)), abs=1e-6)
    assert result.direction == "increasing"
    assert result.significant


def test_mann_kendall_detects_a_decreasing_series():
    result = mann_kendall(list(range(20, 0, -1)))
    assert result.direction == "decreasing"
    assert result.significant


def test_mann_kendall_is_degenerate_when_every_value_is_tied():
    result = mann_kendall([5.0] * 10)
    assert result.p_value == 1.0
    assert result.significant is False
    assert "degenerate" in result.notes[0]


def test_mann_kendall_applies_the_tie_correction():
    # One repeated value reduces the variance, raising |z| for the same S.
    untied = mann_kendall([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    tied = mann_kendall([1, 2, 3, 4, 5, 6, 7, 8, 9, 9])
    assert tied.p_value != untied.p_value


def test_mann_kendall_requires_four_values():
    result = mann_kendall([1, 2, 3])
    assert result.p_value is None
    assert result.direction == "undetermined"


# -- Sen and OLS ------------------------------------------------------------

def test_sens_slope_is_the_median_of_pairwise_slopes():
    # Pairwise slopes: -1, -1, 0.5, 0.667, 1, 1.5, 1.5, 1.667, 2, 4
    # -> median = (1 + 1.5) / 2 = 1.25
    result = sens_slope([10, 12, 11, 15, 14])
    assert result.slope == pytest.approx(1.25)


def test_sens_slope_is_exact_on_a_perfect_line():
    result = sens_slope([2 * index + 5 for index in range(20)])
    assert result.slope == pytest.approx(2.0)
    assert result.confidence_interval == pytest.approx((2.0, 2.0))
    assert result.significant


def test_ols_matches_the_exact_line():
    result = ols_slope([3 * index + 1 for index in range(15)])
    assert result.slope == pytest.approx(3.0)
    assert result.intercept == pytest.approx(1.0)
    assert result.r_squared == pytest.approx(1.0)


def test_lag1_autocorrelation_of_a_random_series_is_near_zero():
    random.seed(3)
    values = [random.random() for _ in range(400)]
    assert abs(lag1_autocorrelation(values)) < 0.15


# -- combined ---------------------------------------------------------------

def test_trend_analysis_refuses_a_short_record():
    result = analyse_trend([1.0] * 12, unit="mm/year", label="test")
    assert result["sufficient_data"] is False
    assert result["ols"] is None and result["mann_kendall"] is None
    assert "at least 30" in result["reason"]


def test_trend_analysis_reports_three_methods_on_a_long_record():
    random.seed(5)
    values = [0.4 * index + random.gauss(0, 1) for index in range(40)]
    result = analyse_trend(values, unit="mm/year", label="test")
    assert result["sufficient_data"]
    assert result["ols"]["slope"] > 0.2
    assert result["mann_kendall"]["p_value"] < 0.01
    assert result["sens_slope"]["confidence_interval"][0] > 0
    assert any("not practical importance" in note for note in result["notes"])
