# Flood assessment methodology

NCI has a flood framework and **no flood assessment**. This document explains the
distinction, what is held, what is missing and what would be required before any
flood layer could be published.

## Current status

| Capability | Status |
| --- | --- |
| Extreme rainfall monitoring | implemented (meteorological only) |
| Five-day rainfall accumulation | implemented (meteorological only) |
| Terrain susceptibility screening | designed, not computed |
| Catchment rainfall summary | not implemented (no verified catchments) |
| Runoff indicator | not implemented (no soil moisture, land cover or hydrology) |
| Historical flood-event analysis | not implemented (no flood inventory) |
| Flood depth / inundation extent | not produced and will not be produced without a calibrated hydraulic model |
| Public flood-risk classification | none published |

The hazard registry records `riverine_flood` as **unavailable** and
`flood_terrain_susceptibility` as **planned**.

## Data held

| Dataset | What it supports | What it cannot do |
| --- | --- | --- |
| Copernicus DEM GLO-30 (30 m) | slope, relative elevation, terrain position | establish where water flows, accumulates or overtops a bank |
| SoilGrids 2.0 (clay, SOC, pH, water content) | soil context | provide infiltration or runoff without land cover and calibration |
| geoBoundaries ADM1–ADM3 | administrative reference | define a catchment |
| NASA POWER daily rainfall | rainfall intensity and accumulation at a coarse point | observe flooding |

## Data missing

1. **Hydrologically conditioned DEM** — sinks filled, flow direction and
   accumulation derived for the Nyeri drainage network.
2. **River and stream network** with channel geometry.
3. **Historical flood inventory** — dated locations and extents, for calibration
   and validation.
4. **Streamflow or stage records and rating curves.**
5. **Land cover and impervious surface** at a usable resolution (ESA WorldCover
   was not acquired).
6. **Soil hydraulic properties** suitable for infiltration and runoff.
7. **A calibrated hydrological and hydraulic model**, reviewed by a qualified
   hydrologist.

## Why a DEM is not enough

A DEM describes elevation. Flooding depends on rainfall intensity and duration,
antecedent soil moisture, infiltration, catchment area and shape, channel
capacity, drainage blockages, land cover and downstream conditions. A slope or
low-elevation screen identifies places where water *could* collect; it does not
identify where flooding *does* occur, how often, or how deep.

Publishing such a screen as a flood map would be a false precision with real
consequences for land use, insurance and emergency planning. NCI therefore does
not publish one.

## Implemented now: rainfall extremes

The risk engine detects, from validated daily rainfall:

* **Rx1day** above the site's baseline wet-day 95th percentile;
* **Rx5day** above the baseline 95th percentile of complete five-day totals;
* their dates, durations, peaks and thresholds.

These are recorded as meteorological events with `evidence_class = nci_analysis`
and a quality note stating that a rainfall extreme is not a flood observation.
Rainfall alerts are capped at **advisory** by the rule engine; they are never
raised to warning on rainfall alone.

## Planned screening layer (not computed)

If the missing terrain and hydrology inputs are acquired, the defensible first
step is a **screening** layer with these properties:

* derived from a conditioned DEM, drainage position, slope and soil context;
* calibrated against a flood inventory, with a reported hit rate and false-alarm
  rate;
* labelled `experimental` and never described as inundation;
* published only after hydrologist review and county agreement;
* accompanied by the resolution and completeness of every input.

Without a flood inventory, calibration is impossible, so the layer stays planned.

## What would justify a flood model

1. A verified flood inventory covering multiple events and locations.
2. A gauged or well-constrained rainfall–runoff model for the relevant catchments.
3. Channel and floodplain geometry, or a surveyed cross-section set.
4. Hydraulic model calibration and independent validation.
5. A documented return-period analysis.
6. Review by a qualified hydrologist and the county disaster-management authority.

Only then could NCI report flood extent, depth or a return-period classification —
and even then, with the model, version, calibration period and uncertainty stated.

## Public communication rule

No flood-risk classification is published. The public page states that the
framework exists, that rainfall extremes are monitored, and that no flood map,
depth or class is produced. An empty flood panel with a stated reason is the
correct output; a colourful unsupported map is not.
