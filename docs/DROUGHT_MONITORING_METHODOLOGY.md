# Drought monitoring methodology

Drought is not one variable. NCI distinguishes meteorological, agricultural and
hydrological drought, implements only the first, and says so wherever a drought
indicator appears.

## 1. What is implemented

### SPI (experimental)

Standardised Precipitation Index at 3, 6 and 12 months, following McKee, Doesken
& Kleist (1993):

```
G(x) = q + (1 − q) · P(k, x/θ)      q = P(rainfall = 0)
SPI  = Φ⁻¹(G(x))
```

- `P(k, ·)` is the regularised lower incomplete gamma function (series expansion
  for `x < k+1`, continued fraction otherwise).
- `k` (shape) and `θ` (scale) are fitted by maximum likelihood **per calendar
  month**, because a pooled fit across a strongly seasonal regime is meaningless.
- Zeros are handled by the mixed distribution: `q` is the observed zero
  probability, and a zero-rainfall window is mapped to the midpoint of that point
  mass so the result is finite rather than `−∞`.
- Fits must converge. A non-converged fit produces no SPI for that month.

Preconditions, all enforced:

| Requirement | Threshold | Behaviour if unmet |
| --- | --- | --- |
| Baseline years per calendar month | ≥ 20 complete years | SPI unavailable for that month, with a reason |
| Accumulation window | every month present and complete | value `null` with `reason: accumulation window incomplete` |
| Gamma fit | converged | value `null` for that calendar month |
| Record | 1991–2025, 100 % complete daily coverage | satisfied in the current data |

Category labels follow McKee et al.: `≥ 2.0` extremely wet … `−1.0 to 1.0` near
normal … `≤ −2.0` extremely dry. These are **indicator classes**, not a county or
ward drought declaration.

Status: `experimental`. It is validated by software tests (gamma CDF against a
closed form, the exact Poisson identity, and numerical integration; SPI against
an independent numerical inversion), but it has **not** been validated against an
operational SPI product or a gauge record, so it is not operational.

### Precipitation deficits and dry spells

- Consecutive dry days (CDD) and dry-day counts, with a missing day breaking a
  run rather than being assumed dry.
- Rainfall anomalies and standardised anomalies against the declared baseline,
  with the suppression rules in `CLIMATE_BASELINES_AND_ANOMALIES.md`.

These are **inputs to** a drought assessment, not a classification.

## 2. What is not implemented, and why

| Indicator | Status | Reason |
| --- | --- | --- |
| SPEI | unavailable | Requires potential evapotranspiration. No PET series has been acquired or computed, and no other variable is substituted for it. |
| Agricultural drought (soil moisture, vegetation condition) | unavailable | No soil-moisture product (ERA5-Land not acquired) and no NDVI/EVI product (no Sentinel-2 pixels). No verified Nyeri crop calendar either. |
| Hydrological drought | unavailable | No streamflow, groundwater or reservoir data for Nyeri exists in the platform. Rainfall deficit is not hydrological drought. |
| Drought classification by ward or county | not produced | Requires a validated threshold, area aggregation and a monitoring threshold agreed with the county. None exists. |
| Drought early warning | not produced | Requires forecasting and a formal warning mandate. NCI does not issue warnings. |

## 3. Interpretation rules

1. SPI here is **meteorological** only. It says nothing about soil water, crops,
   streamflow or water supply.
2. A negative SPI is not a drought declaration. A single month below −1.0 in one
   coarse grid cell is a statistical statement about precipitation at that cell.
3. SPI computed for two points inside one MERRA-2 cell is the same series twice;
   the spatial module reports how many distinct series underlie a comparison.
4. No drought indicator is combined into a composite index. Combining indicators
   without a validated weighting scheme would manufacture precision.
5. Every stored SPI row carries its baseline key, the accumulation scale, the
   accumulated total, the category and the reason when no value could be produced.

## 4. Validation performed

- Gamma CDF vs closed form for integer shape: agreement to 1e-10.
- Gamma CDF vs the exact Poisson identity: agreement to 1e-12.
- Gamma CDF vs numerical integration of the density (Simpson, with the
  singularity at zero removed by substitution): agreement within 2e-6.
- SPI vs an independent numerical inversion of the fitted distribution:
  agreement within 5e-4.
- Monotonicity in rainfall, finiteness for a zero-rainfall window, null handling
  for incomplete windows, refusal of short baselines.

Not performed: comparison against an operational SPI product, sensitivity to
distribution choice, or validation against gauge observations. Until those exist,
`experimental` is the correct status.
