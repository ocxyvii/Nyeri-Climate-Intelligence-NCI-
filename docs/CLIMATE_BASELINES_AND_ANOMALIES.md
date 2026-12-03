# Climate baselines and anomalies

No reference period is implicit anywhere in the engine. A baseline is a named,
versioned object passed into every calculation and recorded on every result.

## 1. Registered baselines

| Key | Period | Method | Computable here |
| --- | --- | --- | --- |
| `wmo-1991-2020` | 1991–2020 (30 years) | Calendar-month mean over 30 complete years; median, standard deviation, P10 and P90 also reported | Yes — the acquired record covers it fully |
| `wmo-1981-2010` | 1981–2010 (30 years) | Same | No — the record begins in 1991 |
| `observed-full` | 1991–2025 (35 years) | Descriptive mean over all complete years | Yes, but explicitly **not** a WMO normal |

`observed-full` exists so a user can compare against the whole record, and its
own note says it is descriptive and not comparable across datasets with different
records. It is not offered as a normal.

Why 1991–2020: WMO guidance defines the climate normal as a 30-year average, and
1991–2020 is the current standard period. A shorter period is not presented as a
normal: `baselines` refuses to compute one below 20 years and flags anything below
30 years or below the baseline's completeness requirement (90 %) as insufficient.

## 2. Climatology

For each calendar month the engine reports:

- number of baseline years available and the completeness percentage;
- mean and median;
- sample standard deviation;
- 10th and 90th percentiles (linear interpolation, matching the common numpy
  default);
- `sufficient` and, when false, the reason.

A month with no complete baseline years yields `mean = null`, never `0`. A
`sufficient: false` result is still returned — the caller can see that a normal
was attempted and why it failed, rather than seeing a missing row.

Annual climatology follows the same rules over annual totals.

## 3. Anomalies

| Component | Formula | Suppression rule |
| --- | --- | --- |
| Absolute | `observed − baseline_mean` | Requires an observed value and a baseline mean |
| Percentage | `(observed − baseline) / baseline × 100` | Baseline mean ≥ 1.0 mm, ≥ 5 % of its own SD, ≥ 20 baseline years, and only for rainfall |
| Standardised | `(observed − baseline) / baseline_sd` | Non-zero SD and ≥ 20 baseline years |

Suppression reasons are stored with the result rather than being silently absent,
so a UI can explain why a departure has no percentage.

Standardised bands:

| z | Label |
| --- | --- |
| ≥ 1.5 | much above normal |
| 0.5 to 1.5 | above normal |
| −0.5 to 0.5 | near normal |
| −1.5 to −0.5 | below normal |
| ≤ −1.5 | much below normal |

These bands are **descriptive**, assume an approximately symmetric distribution,
and are not SPI categories. They are not a drought classification and must not be
used as one.

## 4. Comparing across baselines

Because the baseline key and version are attributes of each result and of each
run, two results computed against different baselines can coexist in the database
and be compared without ambiguity. The API returns `baseline_key` on every row.
Changing the baseline creates a new run (`config_hash` includes it) and preserves
the earlier results.

## 5. Incomplete-period handling

An observed month that is not complete never enters an anomaly calculation; the
anomaly row is stored as `null` with `quality_status = 'incomplete'`. Comparing a
partial month against a complete baseline is exactly the error this rule exists
to prevent.
