# Temperature analytics methods

Input: `air_temperature_mean`, `air_temperature_min` and `air_temperature_max`
in °C from the Stage 04 NASA POWER products (`T2M`, `T2M_MIN`, `T2M_MAX`),
1991–2025 at six points. Relative humidity (`RH2M`) is also present.

## 1. Aggregation

| Quantity | Method |
| --- | --- |
| Monthly mean / min / max | Mean of the validated daily values for the calendar month |
| Annual mean / min / max | Mean over the calendar year |

The monthly maximum temperature is the mean of daily maxima, **not** the highest
daily value in the month. Conflating the two is a common source of wrong extreme
statements, so the indicator names say "mean of daily maximum".

Daily extremes are never derived from monthly data, and sub-daily extremes are
not attempted: the source resolution is daily.

## 2. Anomalies

```
A = T_obs − T_base      (°C)
z = (T_obs − T_base) / sd_base
```

Percentage departure is **never** computed for temperature. A ratio of Celsius
temperatures depends on the arbitrary zero point (17 °C is not "13 % warmer" than
15 °C), so the option is disabled in `anomaly.aggregator_supports_percentage`.

Standardised anomalies require a non-zero baseline spread and ≥ 20 baseline
years. Categories are the descriptive bands documented in
`CLIMATE_BASELINES_AND_ANOMALIES.md`; they are not heat-health thresholds.

## 3. Percentile extremes

Thresholds are computed **per calendar month** from the baseline years
(1991–2020), because Nyeri's temperature has a clear annual cycle and a single
annual threshold would classify ordinary seasonal warmth as extreme:

- high threshold: 90th percentile of daily maximum temperature in that month;
- low threshold: 10th percentile of daily minimum temperature in that month;
- a month needs at least 100 baseline days to contribute a threshold.

| Index | Definition |
| --- | --- |
| Warm days | Count of days with Tmax above the calendar-month P90 |
| Cold nights | Count of days with Tmin below the calendar-month P10 |
| Heat events | Count of runs of ≥ 3 consecutive days above the calendar-month P90 |

The heat-event definition is stated in full (variable, threshold, reference
climatology, consecutive duration, spatial coverage, completeness gate). It is a
**percentile definition documented by NCI**, not a Kenya Meteorological
Department heatwave warning, and not a heat-health risk assessment.

Years below 90 % daily coverage produce no warm-day, cold-night or heat-event
count. Tmax and Tmin completeness are checked separately, so a complete maximum
series does not license a cold-night statement from a gappy minimum series.

## 4. Heat stress

Relative humidity is available, so a heat-stress indicator *could* be built, but
none is implemented. Heat index and wet-bulb temperature are not computed from
temperature alone; that would be a fabricated physical quantity. Any future
implementation must state the formulation, its validity range and its
limitations, and would still be an environmental indicator rather than a health
warning.

## 5. Trends

Annual mean, minimum and maximum series are tested with Mann-Kendall, Sen's slope
and OLS (see `STATISTICAL_TREND_METHODS.md`). A 35-year record supports a
statement about the observed record; it does not separate long-term change from
multi-decadal variability, and it says nothing about cause.

## 6. Measured values

Annual mean temperature trend 1991–2025: Kieni +0.0134 °C/year (Mann-Kendall
p = 0.125), the shared cell +0.0124 °C/year (p = 0.118). Neither is statistically
significant at the 5 % level, and neither is reported as a warming trend.

At Kieni in 2024: 3 warm days above the monthly P90, 16 cold nights below the
monthly P10, 0 heat events (longest run 2 days). Those counts are direct
consequences of the percentile thresholds and the year's daily series; they are
not a statement that 2024 was unusual in any policy sense.
