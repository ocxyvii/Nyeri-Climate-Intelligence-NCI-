# NCI Scientific Validation Report — Stage 9

Date: 2026-11-29. This review reads the implementation, not the design documents.
Method references below are the ones the code actually implements.

## 1. Variable and unit handling

`nci_process/units.py` normalises provider spellings to canonical units and
returns a `ConversionRecord` naming variable, source unit, target unit, formula,
factor, offset and documentation for every conversion.

| Conversion | Implementation | Guard |
| --- | --- | --- |
| K ↔ degC | `±273.15` | explicit |
| m → mm | `×1000` | explicit |
| mm h⁻¹ → mm | refused | requires `rate_to_depth(rate, hours)` |
| mm d⁻¹ → mm | refused | "aggregate the daily values instead" |
| W m⁻² → MJ m⁻² day⁻¹ | `×86400/1e6` (0.0864) | rejects negative flux |
| Unknown unit | raises | must be added after checking provider docs |

**Assessment.** Precipitation depth, rate and accumulation are kept distinct, and
the code refuses the conversion that most often corrupts climate products
(rate treated as depth). Unit identity is never inferred from magnitude.

## 2. Temporal handling

`nci_process/temporal.py` implements:

- Canonical storage instants in UTC; presentation in `Africa/Nairobi` (UTC+3, no
  DST), so a source date label and a Nairobi calendar date cannot diverge.
- Dekads as 1–10, 11–20, 21–end of month; never a third of a month.
- Seasons MAM, JJAS, OND defined by month ranges; a January observation cannot
  enter a MAM bucket (explicit range check).
- `expected_days` per period, `contributing`, `missing`, `suspect`, `invalid`,
  `completeness_pct` and `status` of `complete | partial | missing`.
- A period with no usable observation returns `null`, **not zero**.
- Aggregation is validated per variable: summing temperature/fraction/speed/index
  raises; `min`/`max` are only defined for temperature, speed, flux and depth.

**Assessment.** The failure modes the brief warns about (silent gap filling,
partial months presented as totals, averaged rainfall depth) are actively
prevented rather than merely undocumented. Verified by
`test_process_temporal.py` inside the 435-test suite.

## 3. Anomalies and baselines

`nci_analytics/anomaly.py`:

| Quantity | Condition to be reported |
| --- | --- |
| Absolute anomaly | observed and baseline mean present |
| Percentage departure | baseline ≥20 years, `|mean| ≥ 1.0` in the variable's unit, and `|mean| ≥ 5%` of the baseline standard deviation |
| Standardised anomaly | baseline ≥20 years and standard deviation > 0 |
| Category label | descriptive z-bands, explicitly *not* SPI classes and *not* a drought classification |

Baseline in the stored products is **1991–2020**, supplied by the analytics
engine and recorded with each result (`baseline_key`, `baseline_version`).

**Assessment.** The guards are stricter than typical practice: a percentage
departure for a near-zero denominator is reported as unavailable with a reason
string rather than as a large number.

## 4. Standardised Precipitation Index

`nci_analytics/spi.py` implements McKee et al. (1993): per-calendar-month gamma
fit by maximum likelihood (Newton–Raphson on the shape using digamma/trigamma),
mixed distribution for zero rainfall, and the standard-normal quantile.

Enforced constraints:

- ≥20 complete years per calendar month, otherwise `available: false`.
- Accumulation windows containing an incomplete month are `null` with a reason.
- Non-converged fits yield no SPI.
- Category labels are McKee's; the module states they are indicator classes, not
  a county drought declaration.

**Assessment.** Methodologically correct for the stated reference. It is
**software-validated only**: no comparison against an operational SPI product has
been performed, and the module says so in its own `limitations` list.

## 5. Spatial handling

`nci_geo` separates CRS definitions, boundary validation, hierarchy, raster
metadata and zonal statistics. Stored raster metadata carries CRS, transform and
no-data; zonal work runs server-side. Ward-level claims are not made: every
product reports the source spatial resolution and the UI states that values come
from a NASA POWER point extraction of a MERRA-2 grid cell, not a gauge in a ward.

**Assessment.** No resampling or interpolation was found that would imply
independent ward measurements.

## 6. Indicator registry

33 indicators are registered: 22 `implemented_with_limitations`, 4 `experimental`,
2 `planned`, 5 `unavailable`. 48,552 results are stored. Categories: rainfall 13,
temperature 7, drought 5, variability 3, agricultural 2, vegetation 1,
environmental 1, risk 1.

An indicator marked `unavailable` or `planned` returns no series; the frontend
shows an unavailable state rather than a substitute value. This is the correct
behaviour and was observed for the missing-series path.

## 7. What this report does not establish

- **No station validation.** There is no KMD station series in the repository, so
  the reanalysis products are not bias-corrected or validated against gauges.
- **No independent SPI/SPEI validation.** SPEI is not computed; no PET input
  series exists.
- **No peer review.** Methodology follows published references but has not been
  reviewed by a climatologist.
- **No uncertainty propagation.** Indicator values carry quality status and
  completeness, not confidence intervals derived from input uncertainty.

## 8. Findings

| # | Finding | Severity |
| --- | --- | --- |
| S1 | Products are reanalysis at coarse resolution, disclosed but not validated against local observations | High (scientific) |
| S2 | SPI is not validated against an operational product | Medium |
| S3 | No SPEI, no PET-based aridity indicator; correctly marked unavailable rather than approximated | Informational |
| S4 | `quality_reports` table is empty although QC is computed during processing, so QC evidence is not queryable per product | Medium |

## 9. Conclusion

The climate pipeline is scientifically defensible **within its stated scope**:
explicit units, calendar-correct aggregation, no gap filling, guarded anomalies
and a correctly constrained SPI. It is not validated against local observations,
and nothing in the platform should be read as an official forecast, drought
declaration or ward-level measurement.
