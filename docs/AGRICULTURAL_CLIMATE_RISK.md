# Agricultural climate risk

NCI monitors rainfall and temperature conditions during Nyeri's two rainfall
seasons. It does not issue crop-specific assessments, yield estimates, food
shortage statements or planting recommendations, because the inputs those require
are not held.

## Seasons

| Season | Months | Convention |
| --- | --- | --- |
| MAM (long rains) | March–May | Kenyan rainfall-season convention |
| OND (short rains) | October–December | Kenyan rainfall-season convention |

Season boundaries are calendar months. They are **not** the actual onset and
cessation of rains, which vary by year and location.

## Implemented indicators

| Indicator | Method | Unit |
| --- | --- | --- |
| Seasonal rainfall total | Sum of valid daily rainfall in the season | mm |
| Departure from baseline | (total − 1991–2020 mean) / mean × 100 | % |
| Percentile rank | Rank of the season within the site's own baseline distribution | 0–100 |
| Comparison label | much below / below / near / above / much above normal, from percentile bands | category |
| Longest dry spell | Longest run of days < 1.0 mm inside the season (7-day minimum reported) | days |
| Wet days | Days ≥ 1.0 mm in the season | days |
| Seasonal mean TX | Mean daily maximum temperature in the season | °C |
| Seasonal reliability | Coefficient of variation of seasonal totals in the baseline | ratio |

Comparison bands are percentile ranks within the site's own 1991–2020
distribution: below the 20th percentile is "much below normal", 20–40 "below",
40–60 "near", 60–80 "above", above 80 "much above". This is an NCI application
convention, stated as such; it is not an agronomic threshold.

## Measured results (Kieni, 2025 season)

| Season | Total | 1991–2020 mean | Departure | Percentile | Comparison | Longest dry spell |
| --- | --- | --- | --- | --- | --- | --- |
| MAM 2025 | 523.2 mm | 407.9 mm | +28.3% | 86.7 | much above normal | 0 days |
| OND 2025 | 301.5 mm | 341.7 mm | −11.8% | 50.0 | near normal | 8 days |

Baseline seasonal variability is high: the MAM coefficient of variation is 0.417
and OND 0.419 across 1991–2020. A single season's departure is therefore within
the range of normal variability, which is why no impact statement follows from it.

These values come from one coarse reanalysis grid cell. Mathira, Mukurweni,
Nyeri Town, Othaya and Tetu share an identical rainfall series with each other, so
their seasonal figures are not independent locations.

## Why there is no crop-specific assessment

| Required input | Status | Consequence |
| --- | --- | --- |
| Verified crop calendar (planting and harvest windows) | not held | no crop-stage window |
| Crop distribution / area | not held | no crop-specific exposure |
| Crop climate requirements (cardinal temperatures, water demand) | not held | no crop stress threshold |
| Soil moisture | ERA5-Land not acquired | no soil-water deficit |
| Vegetation condition (NDVI/EVI) | no processed pixels | no vegetation stress |
| Soil properties at field scale | coarse SoilGrids only | no field water balance |
| Irrigation status | not held | no separation of rain-fed and irrigated |

Without a crop calendar there is no defensible window, and without crop
requirements there is no defensible threshold. Analysing MAM rainfall "for maize"
would be an assumption dressed as an assessment, so it is not done.

## Agricultural exposure

No agricultural-land or crop dataset is held. `exposure_status()` reports
`agricultural_land` as a missing asset class. NCI therefore cannot say how many
hectares or farms were exposed to a dry spell, and does not estimate it from land
cover.

## Farmer-facing output

`agriculture.farmer_summary()` produces a short statement from the stored values,
for example: "MAM 2025: 523.2 mm, +28.3% against the 1991–2020 mean (much above
normal), longest dry spell 0 days." It is always accompanied by:

* the grid-cell limitation;
* a statement that it is not a crop forecast;
* a direction to county agricultural extension officers and KMD for decisions.

No planting date, input recommendation, pest warning or yield expectation is
generated. Those require agronomic expertise and local validation, not a rainfall
percentile.

## Rules

1. Vegetation greenness is not yield. No NDVI value, if acquired, would be
   converted into a yield claim.
2. A dry spell is not a crop-loss estimate.
3. A seasonal rainfall departure is not a food-security statement.
4. No crop is named unless its calendar, distribution and requirements are held.
5. A farmer-facing summary must state its source resolution and its limitations.

## What would enable crop-specific analysis

1. A verified Nyeri crop calendar from KALRO or the county, with variety and
   elevation-zone distinctions.
2. Crop area and distribution, at least sub-county, ideally ward.
3. Documented crop water and temperature requirements from a recognised agronomic
   source.
4. Soil moisture and vegetation condition series at a compatible resolution.
5. Validation against extension-officer observations of crop stress.
6. Agronomic review of any threshold before publication.
