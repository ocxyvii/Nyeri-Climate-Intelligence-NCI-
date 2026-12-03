# Drought risk methodology

NCI monitors **meteorological drought** with SPI. It does not declare
agricultural, hydrological or socioeconomic drought, and it does not convert an
SPI value into an impact statement.

## Inputs

| Input | Source | Status |
| --- | --- | --- |
| Monthly rainfall | NASA POWER daily, validated in Stage 04 | available, 1991–2025, point grid cell |
| SPI-3 / SPI-6 / SPI-12 | Stage 05 `nci_analytics.spi` | available, experimental |
| Rainfall anomaly | Stage 05 | available |
| Soil moisture | ERA5-Land | unavailable (CDS token missing) |
| Vegetation condition | Sentinel-2 / MODIS | unavailable (no pixels) |
| SPEI | requires PET | unavailable |
| Crop calendar | KALRO / county | unavailable |
| Streamflow / groundwater | not held | unavailable |

## Classification

SPI is fitted per calendar month on the 1991–2020 baseline using a gamma
distribution with a mixed distribution for zero rainfall, then mapped to a
standard normal. Categories follow McKee, Doesken & Kleist (1993):

| SPI | Category |
| --- | --- |
| ≥ 2.00 | extremely wet |
| 1.50 to 1.99 | severely wet |
| 1.00 to 1.49 | moderately wet |
| −0.99 to 0.99 | near normal |
| −1.00 to −1.49 | moderately dry |
| −1.50 to −1.99 | severely dry |
| ≤ −2.00 | extremely dry |

No county-specific band is invented. The bands are published and fixed, so a
classification does not change when another area is added.

## Persistence

Persistence is the number of consecutive months, ending at the latest month,
whose SPI-3 is at or below −1.00.

* A month above the threshold ends the run.
* A missing month ends the run. Persistence is never inferred across a gap.
* The start month and the minimum SPI in the run are stored with the count.

This is what distinguishes a one-month deficit from a developing drought. It is
also the input to escalation.

## Monitoring status

The rule engine derives a monitoring status, not an official declaration:

| Condition | Status |
| --- | --- |
| SPI-3 ≤ −1.00 | watch |
| SPI-3 ≤ −1.50 | warning |
| deficit persists ≥ 3 consecutive months | warning |
| SPI-12 ≤ −2.00 | warning |
| none of the above | normal |

`emergency` is never produced by the engine. It is reserved for an authorised
institution, and the database constraint rejects it for non-official evidence.

Every assessment carries:

* SPI-3, SPI-6 and SPI-12 with their categories;
* persistence months, start and severity;
* the 3-month SPI change;
* the reasons for the status;
* `meteorological_only: true`;
* `agricultural_status` and `hydrological_status`, both `not_assessed` with the
  missing input named;
* `review_required: true`;
* confidence `limited` with the reason (coarse reanalysis, experimental SPI,
  no validation against an operational product).

## From monitoring to a public alert

1. The engine produces an alert **candidate** when status is watch or warning.
2. The **alert gate** checks data age. A warning about current conditions cannot
   be issued from a stale record: if the latest observation is more than 35 days
   old, no candidate is created and the gate reason is stored.
3. A candidate is stored as `draft` with its evidence, triggering indicator,
   threshold, confidence note and issuing authority.
4. A reviewer submits and approves; an approver publishes. The creator cannot
   approve their own alert.
5. A continuing deficit keeps one `alert_key`; it escalates or de-escalates
   rather than creating duplicates.

### Current state (2026-11-29)

The latest observation is 2025-12-31, 332 days before the run. Kieni SPI-3 is
−0.20 (near normal), SPI-6 +2.07 (extremely wet) and SPI-12 +1.47 (moderately
wet). No drought status is active and the alert gate is **closed** because the
data are stale. The correct output is an explicit "no alert issued: data are
stale", not a historical warning presented as current.

## What is not claimed

* An SPI value is not an agricultural impact, a crop-loss estimate, a water
  shortage or a food-security statement.
* Meteorological drought is not hydrological drought. No streamflow, groundwater
  or reservoir data exists.
* A single grid cell is not a ward. Six requested Nyeri points resolve to two
  distinct daily series; sites sharing a series are not independent observations.
* SPI here has not been validated against KMD gauge SPI or an operational
  gridded product.

## Validation still required

1. Gauge-based SPI at the same locations, with a documented comparison.
2. Comparison with an operational product (for example a national or regional
   SPI service) over a common period.
3. County agricultural records for onset, cessation and reported drought impacts.
4. Institutional review of the watch/warning thresholds before any public use.

## Hindcasting

Detection is reproducible on the historical record: it is a deterministic
function of the daily series and the fixed thresholds. That is a software
property, not scientific validation. A true hindcast of drought impacts requires
an independent impact record, which NCI does not hold.
