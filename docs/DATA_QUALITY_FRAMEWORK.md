# Data quality framework

Quality is assessed per variable, not against one universal threshold, and the
result is stored with the product rather than summarised away.

## 1. Observation states

| State | Meaning | Effect on aggregation |
| --- | --- | --- |
| `valid` | inside the normal range | contributes |
| `suspect` | inside physical bounds, outside the normal range | contributes, counted, reported |
| `missing` | no value, or the provider fill value (`-999` in POWER) | excluded, counted |
| `invalid` | outside physical bounds, NaN/infinite, non-numeric, duplicate timestamp | excluded, counted, reason recorded |

A genuine extreme event is `suspect`, not deleted. A negative rainfall depth is
`invalid`, because it is not a measurement.

The provider's fill value comes from the file (`header.fill_value`), never from a
hard-coded guess.

## 2. Checks performed

**Structural** — file readable, JSON shape expected, parameter present, unit
declared (an undeclared unit is refused, not assumed), fill value declared.

**Temporal** — timestamps parse in a supported format, no duplicate dates, no
unexpected gap inside the declared range, period expected-days from the calendar.

**Spatial** — CRS present on rasters, polygon inside the raster window, coverage
percentage computed, resolution recorded.

**Scientific** — physical bounds per variable, suspect band per variable,
duplicate and missing accounting, series-level unusable share.

## 3. Series verdict

`assess_series` returns a report with `records_examined`, `valid`, `suspect`,
`invalid`, `missing`, `duplicates`, `expected_days`, `completeness_pct`,
`first_date`, `last_date`, `warnings` and `status`.

| Status | Rule |
| --- | --- |
| `passed` | every record valid, no duplicates, full calendar coverage |
| `passed_with_warnings` | some suspect/missing/invalid records or a calendar gap, but the series is usable |
| `failed` | no usable value, or more than 25 % of the expected period unusable when the series spans at least 10 days |

The 25 % rule is deliberately not applied to short windows: on a three-day
window one bad day is 33 % and says nothing about the dataset. Short series carry
their completeness figure instead.

A failed run writes no product.

## 4. Run report

Every run stores `quality_summary` in `processing_runs` and the per-variable
reports in the products file. `summarise_reports` reports the worst status, the
failed variables and the ones with warnings, plus each report.

Observed on the acquired data (six NASA POWER sites, 1991-01-01 → 2025-12-31):

| Site | Records per variable | Valid | Missing | Status |
| --- | ---: | ---: | ---: | --- |
| Kieni, Mathira, Mukurweni, Nyeri Town, Othaya, Tetu | 12 784 | 12 784 | 0 | passed |

That is a statement about the delivered files, not about the physical world: a
complete reanalysis series contains no gaps by construction, which is exactly why
it must not be presented as gauge truth.

## 5. What quality work is not done

- No automatic outlier removal.
- No cross-source comparison (no gauge series was acquired).
- No homogeneity testing or breakpoint detection.
- No spatial consistency test between the six POWER sites: they are independent
  grid cells and disagreement between them is expected, not an error.
- No quality flag is ever promoted to `valid` without a documented reason.
