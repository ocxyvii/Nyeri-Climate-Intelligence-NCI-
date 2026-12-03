# Statistical trend methods

Three methods are computed for every annual series, because they answer different
questions and disagreeing answers are informative.

## 1. Minimum record

A trend is only reported when at least **30 annual values** are available
(`trends.MIN_YEARS_FOR_TREND`). Below that, the result carries
`sufficient_data: false`, a reason, and no slope. A regression through a dozen
points is not a climate trend, and a significant p-value from a short series is
usually an artefact of autocorrelation and selection.

The current record is 1991–2025 (35 years), so the requirement is met — but only
just, and the interval widths reflect that.

## 2. Ordinary least squares

Slope of `y` on year index, with standard error from the residual variance:

```
slope = Σ(x−x̄)(y−ȳ) / Σ(x−x̄)²
SE    = sqrt( SSE/(n−2) / Σ(x−x̄)² )
```

The p-value uses the **normal approximation** to the t distribution, which is
adequate for n ≥ 30 and is stated in the result's notes rather than presented as
an exact t-test. R² is reported but is not used as evidence of a trend.

OLS assumes independent, homoscedastic, normally distributed residuals. Annual
climate series can violate all three, which is why it is not the primary method.

## 3. Mann-Kendall

Non-parametric test of monotonic trend:

```
S = Σ_{i<j} sign(y_j − y_i)
Var(S) = [n(n−1)(2n+5) − Σ t(t−1)(2t+5)] / 18      (tie correction)
z = (S − 1)/√Var  if S > 0 ;  (S + 1)/√Var  if S < 0 ;  0 if S = 0
p = 2(1 − Φ(|z|))
```

- The tie correction is applied; a series with repeated values has a smaller
  variance than the untied formula would give.
- The continuity correction (±1) is applied.
- No distributional assumption is made about the values, only about the ranks.
- No pre-whitening is applied. Serial correlation inflates the false-positive
  rate of the test; lag-1 autocorrelation is therefore reported with every trend
  so the reader can judge it, rather than having a correction applied silently.

## 4. Sen's slope

Median of all pairwise slopes `(y_j − y_i)/(j − i)`, with a 95 % confidence
interval from the ordered pairwise slopes (Gilbert 1987):

```
c = round(z_{1−α/2} · √Var(S))
interval = (slopes[(N−c)/2], slopes[(N+c)/2])
```

The slope is robust to outliers and does not assume normality. If the interval
crosses zero, the result is **not** reported as a trend, regardless of the
Mann-Kendall p-value.

## 5. How the three are reconciled

| Situation | Reported conclusion |
| --- | --- |
| Mann-Kendall significant **and** Sen interval excludes zero | `increasing` / `decreasing` at the stated magnitude, with p-value and interval |
| Only one of the two is significant | `methods disagree; treat as inconclusive` |
| Neither is significant | `no statistically significant monotonic trend` |
| Fewer than 30 values | `insufficient record length`; no slope |

This rule is what produced the Kieni result: rainfall slope +12.688 mm/year with
Mann-Kendall p = 0.050019 — significant by a hair — while the Sen 95 % interval
included zero, so the stored conclusion is *inconclusive*, not "increasing".

## 6. Multiple testing

Thirty-three indicators are computed per site. At α = 0.05, roughly one in twenty
tests is expected to be a false positive. NCI currently reports each test with its
own p-value and does **not** apply a family-wise or false-discovery correction.
That is a known limitation: where many correlated series are tested (for example
a future ward-level trend map), an FDR correction must be applied before any
"significant trends" map is published.

## 7. What a trend does not mean

1. It is not causation. No attribution to greenhouse gases, land use or any other
   forcing is made.
2. It is not a forecast. A trend in the observed record is not a prediction of
   next season, next year or 2050.
3. It is not separable from multi-decadal variability over 35 years.
4. Statistical significance is not practical importance: 0.01 °C/year is a
   statistically detectable slope and a negligible climate signal.
5. It is not a statement about a place. Each series describes one coarse grid
   cell, and five of the six Nyeri points share a single cell.

## 8. Validation performed

- Mann-Kendall against a hand calculation: n = 10 increasing gives S = 45,
  Var = 125, z = 3.9355, p = 8.3e-5.
- Decreasing series detected with the opposite sign.
- All-tied series returns the degenerate result (p = 1), not a spurious trend.
- Tie correction changes the p-value on a tied series.
- Sen's slope against a hand-computed median of pairwise slopes (1.25 on
  `[10, 12, 11, 15, 14]`).
- Sen's slope exact on a perfect line, with a zero-width interval.
- OLS recovers slope, intercept and R² exactly on a perfect line.
- Lag-1 autocorrelation near zero on a random series.
- Short-record refusal.
