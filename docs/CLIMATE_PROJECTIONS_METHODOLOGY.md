# Climate projections methodology

NCI holds **no** climate projection data. This document defines the framework, the
source requirements and the rules that prevent a coarse global model from being
presented as a ward-level future.

A climate projection is not a weather forecast, not a seasonal outlook and not an
observed trend.

## Registered sources (none acquired)

| ID | Product | Scenarios | Reference | Projection | Resolution | Status |
| --- | --- | --- | --- | --- | --- | --- |
| `cmip6-esgf` | CMIP6 global models | SSP1-2.6, SSP2-4.5, SSP5-8.5 | 1995–2014 | 2021–2100 | ~100–250 km native | not acquired |
| `cordex-africa` | CORDEX-Africa regional downscaling | RCP2.6/4.5/8.5, CORDEX-CORE SSPs | 1981–2010 | 2021–2100 | ~25–50 km | not acquired |

Variables of interest: precipitation, mean, maximum and minimum temperature.

## Required metadata per projection product

If data is acquired, each record must preserve:

* climate model and version;
* scenario or SSP;
* reference period;
* projection period;
* variable and units;
* native spatial resolution;
* downscaling method;
* bias-correction method;
* ensemble member and ensemble size;
* provenance and licence.

Without these, a projection value is not interpretable.

## Rules

1. **No single-model certainty.** A projection is presented as a range across
   models and, where available, ensemble members. One model is not "the future".
2. **No false resolution.** A 100 km global model is not resampled to a 30 m ward
   and labelled a ward projection. Any local projection must come from a documented
   downscaling method with its own validation.
3. **Bias assessment first.** Model bias over Nyeri's complex highland terrain must
   be assessed against the observed record before any local statement.
4. **Reference period stated.** "Warmer by 2050" is meaningless without the
   baseline and the scenario.
5. **Separation from observations.** Projections are stored and displayed
   separately from historical analysis, forecasts and NCI predictions.
6. **Uncertainty is shown.** Ensemble spread is reported; a single line is not.

## What would be needed

1. Acquire a multi-model CMIP6 ensemble for at least two SSPs, with documented
   provenance and licence.
2. Acquire a regional downscaling product (CORDEX-Africa) and record its bias
   correction.
3. Evaluate historical simulations against the 1991–2025 observed record at the
   Nyeri points; report bias and rank models, without discarding inconvenient ones
   silently.
4. Define the projection period and the reference period explicitly.
5. Compute ensemble statistics and spread per variable and season.
6. Have the method reviewed before any public display.

## What is not done

* No projection values, trends or scenario statements are produced.
* No coarse model has been resampled to Nyeri wards.
* No CMIP6 or CORDEX file is held.
* No downscaling or bias correction has been applied.

`GET /risk/projections` returns this status, including the distinction between
historical analysis, weather forecast (unavailable), NCI prediction (experimental)
and climate projection (unavailable).
