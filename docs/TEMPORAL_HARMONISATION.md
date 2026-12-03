# Temporal harmonisation

Every product states its period, its expected observation count and how many
observations contributed. A number without that context is not publishable.

## 1. Timestamp standards

| Concern | Rule |
| --- | --- |
| Canonical instant | timezone-aware UTC (`nci_process.temporal.UTC`) |
| Local presentation | `Africa/Nairobi` (UTC+03:00, no daylight saving) |
| Daily source labels | kept in the provider's convention, which is recorded |
| Naive input | interpreted in `Africa/Nairobi` **by explicit declaration**, never guessed |

NASA POWER daily values are labelled by local solar time and say so in
`header.time_standard`. NCI preserves that label and records it in
`source.time_standard`; it does not rewrite dates to UTC and thereby shift a
rainy day into the previous one. Because Kenya has no daylight saving, the
calendar date and the Nairobi date never disagree.

## 2. Periods

| Frequency | Definition | Expected days |
| --- | --- | --- |
| `dekad` | 1–10, 11–20, 21–month end | 10, 10, 8–11 |
| `month` | calendar month | 28–31 |
| `season` | MAM (Mar–May), OND (Oct–Dec), JJAS (Jun–Sep) | 92, 92, 122 |
| `year` | calendar year | 365 or 366 |

A dekad is **not** a third of a month: the third dekad of January has 11 days
and of February 8 or 9. Seasons are calendar months, not fixed day counts.

The two standard rainfall seasons are MAM (long rains) and OND (short rains).
JJAS is available for the long-rains core but is not published as a default
season. A January observation belongs to no MAM window; the aggregator checks
that each observation falls inside the period it is assigned to.

## 3. Aggregation methods

The method is a property of the variable:

| Variable class | Method | Note |
| --- | --- | --- |
| rainfall depth | sum | daily depths sum to a period total |
| solar radiation (daily energy) | sum | a daily energy total sums |
| temperature mean | mean | never summed |
| temperature min | min | minimum of valid daily minima |
| temperature max | max | maximum of valid daily maxima |
| humidity, wind, NDVI | mean | with completeness reported |
| land-cover class | count | never averaged |

`validate_aggregation` refuses a meaningless combination before any data is
read. There is no global default: a caller must name the method, and the
variable's own definition supplies it.

## 4. Completeness

For every period:

- `expected` — calendar days in the period (trimmed at the series boundary);
- `contributing` — observations flagged `valid` or `suspect` and carrying a value;
- `completeness_pct` — `contributing / expected × 100`;
- `status` — `complete` when equal, `partial` when short, `missing` when zero.

A partial period keeps its value and its completeness; it is never scaled up to
look complete. A monthly total of 20 mm from 10 of 31 days is published as
20 mm with 32.26 % completeness, not as 62 mm.

A missing period stores `NULL` and status `missing`. The database enforces this
pairing (`climate_aggregates_missing_has_no_value`), so a zero can never stand
in for absent data.

## 5. Duplicates, gaps and leap years

- **Duplicates**: a repeated timestamp is flagged `invalid` with the reason, the
  first value is retained, and the count appears in the quality report.
- **Gaps**: calendar days absent from the source are counted and reported. They
  are not inserted as rows and not treated as zero.
- **Leap years**: expected days come from `calendar.monthrange`, so February
  2024 has 29 days and February 2023 has 28. Verified by test.

## 6. What is not done

- No timezone shifting of source dates.
- No resampling to a "standard" dekad or a 30-day month.
- No interpolation across a gap.
- No aggregation across a source change: a revised edition is a new run with a
  new hash, not an adjustment to an old row.
