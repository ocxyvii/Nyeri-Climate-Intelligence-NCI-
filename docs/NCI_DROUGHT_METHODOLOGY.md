# NCI drought methodology

Stage 11 · written 2026-12-01.

NCI monitors **meteorological** drought and states explicitly that it does not
declare agricultural or hydrological drought. This document records the
indicators, the fitting, the classification, and the evidence that is missing for
the other two drought types.

## 1. Three drought types, three evidence bases

| Type | What it needs | What NCI holds | Status |
| --- | --- | --- | --- |
| Meteorological | Precipitation deficit over 1–12 months, with a fitted historical distribution | Daily reanalysis rainfall 1991–2025 at six points | Implemented (SPI-3/6/12, rainfall anomaly) |
| Agricultural | Soil moisture, crop water demand, crop calendar, and vegetation condition | None of these | **Not assessed** |
| Hydrological | Streamflow, reservoir level or groundwater observations | None | **Not assessed** |

Rainfall is an input to agricultural and hydrological drought. It is not
evidence of either. A dry month does not imply dry soil, and it certainly does
not imply low streamflow; both depend on temperature, evapotranspiration, soils,
abstraction and catchment storage, none of which NCI observes.

The four rules that would need those inputs are declared unavailable in
`UNAVAILABLE_RULES` and served by `/insights/coverage`:
`soil_moisture_trend`, `vegetation_anomaly`, `spei_status`,
`hydrological_drought`.

## 2. SPI (Standardised Precipitation Index)

**Input.** Monthly rainfall totals from the validated Stage 04 daily series, six
points, 1991-01 → 2025-12 (420 months per point).

**Fitting.** For each calendar month and accumulation window (3, 6, 12 months),
the accumulation series is fitted with a gamma distribution (maximum-likelihood
shape and rate), transformed to the standard normal distribution. Zero-rainfall
months are handled with the standard mixed (zero-inflated) treatment. The stored
value is the standard normal quantile of the fitted cumulative probability.

**Classification** (McKee et al., 1993):

| SPI | Category | Insight severity |
| --- | --- | --- |
| ≥ 0.0 | near normal / wet | — |
| −0.5 to 0.0 | mildly dry | not published |
| −1.0 to −0.5 | mildly dry (low) | low |
| −1.5 to −1.0 | moderately dry | moderate |
| −2.0 to −1.5 | severely dry | high |
| ≤ −2.0 | extremely dry | severe |

**Stored coverage.** `spi_3` 5,016 rows (1991-03 → 2025-12), `spi_6` 4,980,
`spi_12` 4,908. The first months of the record are short because the window has
no prior data; they were not back-filled.

**Requirements met.** The fit uses the 1991–2020 baseline (30 years, 360
months of accumulation input) and SPI values are then computed through
2025-12. Each calendar month has 30 baseline samples, the practical minimum for
a gamma fit; this is why SPI is marked **experimental** in the NCI registry and
why every SPI insight carries `confidence = medium` with that note.

A fit that does not converge yields no SPI. The engine never falls back to a
pooled or assumed distribution.

## 3. What SPI is not

- It is precipitation-only. It says nothing about temperature, evaporation,
  soil water or streamflow.
- It is a probability statement relative to the fitted historical distribution,
  not an impact statement.
- A 3-month SPI at −1.0 does not mean "drought declared"; it means the last three
  months were about one standard deviation below the fitted normal for that
  window.
- The value is a reanalysis grid-cell estimate at a constituency centroid.

## 4. Latest stored SPI-3 (December 2025)

| Point | SPI-3 | Category |
| --- | --- | --- |
| Kieni | −0.20 | near normal |
| Mathira, Mukurweni, Nyeri Town, Othaya, Tetu | −0.25 | near normal |

No SPI insight is active. This is a genuine near-normal result, not missing data:
the rule evaluated the value and skipped publication because it is above −0.5.
The skip is recorded in `insight_runs.notes` and shown on `/insights`.

## 5. SPEI — why it is not computed

SPEI needs a water-balance series: precipitation minus potential
evapotranspiration, fitted the same way as SPI. NCI holds no historical
reference evapotranspiration series for 1991–2025. The live forecast product
includes `et0_fao_evapotranspiration` for the next 72 hours only; a 3-day
forecast window cannot support a 30-year distribution fit, and splicing it onto
reanalysis rainfall would create a hybrid series whose statistics are not
interpretable. SPEI is therefore unavailable, with that reason served by the API.

## 6. Consecutive dry days

`rainfall_consecutive_dry_days` stores the longest annual run of days with
< 1.0 mm. It is an annual historical extreme, not the current spell, because no
daily aggregate is materialised for the current period. It is available on the
drought dashboard as context; it is not used to classify a drought stage.

## 7. Composite agricultural signal

`agricultural_rainfall_deficit` fires when monthly rainfall departure ≤ −25 %
**and** SPI-3 ≤ −1.0 at the same point and month. The insight states in its own
text and evidence that the two indicators are **not independent** (SPI is derived
from the same rainfall series), that no soil-moisture, vegetation or crop data is
held, and it carries `confidence = low`. It is a rainfall-deficit signal for
agricultural attention, not an agricultural-drought classification.

## 8. Limitations

1. Reanalysis grid cells, not gauges; five points share one cell.
2. 35 samples per calendar month is at the low end for a gamma fit.
3. SPI is experimental: not validated against an operational SPI product.
4. No SPEI, soil moisture, vegetation or hydrological observations.
5. Record ends 2025-12-31; no current drought status is implied by an old month.
6. Severity bands describe indicator departure, not impact or official status.
