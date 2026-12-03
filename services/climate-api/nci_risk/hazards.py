"""Climate hazard registry.

A hazard is a potentially damaging climate or environmental condition. Every
entry states its scientific definition, the data it requires, how it is
detected, the temporal and spatial scale at which that detection is meaningful,
the threshold method, what validation it still needs, and its actual status.

Status is deliberately conservative:

* `monitoring` — computed from the validated Stage 5 indicators, but not yet
  validated against ground observations or approved by an institution for
  public warning use.
* `experimental` — computed, method documented, not validated.
* `planned` — method designed, inputs not sufficient to compute it.
* `unavailable` — a required dataset does not exist in this platform.

There is no `operational` status. A registry entry is a definition, not an
operational capability, and nothing here is an official KMD product.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

HAZARD_STATUSES = ("monitoring", "experimental", "planned", "unavailable")
HAZARD_GROUPS = ("meteorological", "agricultural", "hydrological", "environmental")

POWER_SCALE = (
    "point extraction of a MERRA-2 grid cell (nominally 0.5 x 0.625 degrees); "
    "not a ward or farm measurement"
)

MCKEE_SOURCE = (
    "McKee, Doesken & Kleist (1993), Proceedings of the 8th Conference on Applied "
    "Climatology: SPI >= -0.99 near normal, -1.00 to -1.49 moderately dry, "
    "-1.50 to -1.99 severely dry, <= -2.00 extremely dry."
)
ETCCDI_SOURCE = (
    "ETCCDI percentile indices (Zhang et al. 2011, WIREs Clim Change 2:851-870): "
    "thresholds are taken from the site's own 1991-2020 baseline, not a fixed "
    "millimetre value."
)
AGROMET_SOURCE = (
    "FAO agrometeorology dry-spell convention: a dry spell is a run of days with "
    "rainfall below a stated small threshold. The 14-day length used here is an "
    "application convention, not a county-approved operational trigger."
)


@dataclass(frozen=True)
class Hazard:
    id: str
    name: str
    group: str
    description: str
    definition: str
    required_data: tuple
    detection: str
    temporal_scale: str
    spatial_resolution: str
    threshold_method: str
    thresholds: tuple
    validation: tuple
    limitations: tuple
    indicator_ids: tuple
    status: str
    version: str = "1.0"

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "group": self.group,
            "description": self.description,
            "definition": self.definition,
            "required_data": list(self.required_data),
            "detection": self.detection,
            "temporal_scale": self.temporal_scale,
            "spatial_resolution": self.spatial_resolution,
            "threshold_method": self.threshold_method,
            "thresholds": [dict(item) for item in self.thresholds],
            "validation": list(self.validation),
            "limitations": list(self.limitations),
            "indicator_ids": list(self.indicator_ids),
            "status": self.status,
            "version": self.version,
        }


HAZARDS: Dict[str, Hazard] = {}


def _register(hazard: Hazard) -> None:
    if hazard.id in HAZARDS:
        raise ValueError(f"duplicate hazard id {hazard.id!r}")
    if hazard.group not in HAZARD_GROUPS:
        raise ValueError(f"unknown hazard group {hazard.group!r}")
    if hazard.status not in HAZARD_STATUSES:
        raise ValueError(f"unknown hazard status {hazard.status!r}")
    if not hazard.thresholds:
        raise ValueError(f"hazard {hazard.id!r} must document at least one threshold")
    HAZARDS[hazard.id] = hazard


for _spec in [
    dict(
        id="extreme_daily_rainfall",
        name="Extreme daily rainfall",
        group="meteorological",
        description="A single day whose rainfall exceeds the site's own high-percentile threshold.",
        definition=(
            "Rx1day exceeds the 95th percentile of wet-day rainfall (days >= 1.0 mm) "
            "in the 1991-2020 baseline."
        ),
        required_data=("validated daily rainfall", "1991-2020 baseline daily rainfall"),
        detection="Count and date days above the baseline R95p threshold; report the peak value.",
        temporal_scale="daily",
        spatial_resolution=POWER_SCALE,
        threshold_method="Empirical percentile of the site's own baseline wet-day distribution.",
        thresholds=(
            {"level": "minor", "rule": "Rx1day > baseline P95 in a 24-hour period", "source": ETCCDI_SOURCE},
        ),
        validation=(
            "Compare against gauge daily maxima at the same locations.",
            "Confirm the reanalysis does not systematically under-represent convective peaks.",
        ),
        limitations=(
            "Daily accumulation cannot resolve sub-daily intensity.",
            "An extreme rainfall day is not a flood, and this hazard makes no flood claim.",
        ),
        indicator_ids=("rainfall_max_1day", "rainfall_very_wet_day_total"),
        status="monitoring",
    ),
    dict(
        id="heavy_5day_rainfall",
        name="Heavy five-day rainfall",
        group="meteorological",
        description="Accumulated rainfall over five consecutive days above the baseline high percentile.",
        definition=(
            "Rx5day exceeds the 95th percentile of all complete five-day totals in the "
            "1991-2020 baseline."
        ),
        required_data=("validated daily rainfall", "1991-2020 baseline daily rainfall"),
        detection="Rolling five-day sums over complete windows, compared with the baseline distribution.",
        temporal_scale="5-day",
        spatial_resolution=POWER_SCALE,
        threshold_method="Empirical percentile of baseline five-day totals.",
        thresholds=(
            {"level": "minor", "rule": "Rx5day > baseline P95 of five-day totals", "source": ETCCDI_SOURCE},
        ),
        validation=("Cross-check the five-day threshold against gauge accumulations and any flood records.",),
        limitations=(
            "A wet five-day window does not establish saturation, runoff or inundation.",
            "No soil-moisture or catchment state is included.",
        ),
        indicator_ids=("rainfall_max_5day",),
        status="monitoring",
    ),
    dict(
        id="prolonged_rainfall_deficit",
        name="Prolonged rainfall deficit (meteorological drought)",
        group="meteorological",
        description="A sustained precipitation deficit relative to the site's climatology.",
        definition="SPI-3 at or below -1.00, in the McKee et al. classification.",
        required_data=("validated daily rainfall", "at least 20 baseline years per calendar month"),
        detection="Gamma-fitted SPI-3 per calendar month, classified with fixed SPI bands, plus persistence.",
        temporal_scale="monthly, 3-month accumulation",
        spatial_resolution=POWER_SCALE,
        threshold_method="Fixed published SPI categories; no county-specific tuning.",
        thresholds=(
            {"level": "minor", "rule": "SPI-3 <= -1.00", "source": MCKEE_SOURCE},
            {"level": "moderate", "rule": "SPI-3 <= -1.50", "source": MCKEE_SOURCE},
            {"level": "severe", "rule": "SPI-3 <= -2.00", "source": MCKEE_SOURCE},
        ),
        validation=(
            "Validate against gauge-based SPI from KMD or an operational gridded product.",
            "Compare onset and cessation with county agricultural records.",
        ),
        limitations=(
            "Meteorological only: it is not agricultural, hydrological or socioeconomic drought.",
            "SPI is distribution-fitted per month; short or non-stationary records weaken it.",
        ),
        indicator_ids=("spi_3", "rainfall_anomaly"),
        status="experimental",
    ),
    dict(
        id="meteorological_drought_12m",
        name="Twelve-month meteorological drought",
        group="meteorological",
        description="A year-scale precipitation deficit, relevant to recharge and surface water.",
        definition="SPI-12 at or below -1.00 on the McKee classification.",
        required_data=("validated daily rainfall", "at least 20 baseline years"),
        detection="Gamma-fitted SPI-12 per calendar month with fixed SPI bands.",
        temporal_scale="monthly, 12-month accumulation",
        spatial_resolution=POWER_SCALE,
        threshold_method="Fixed published SPI categories.",
        thresholds=(
            {"level": "minor", "rule": "SPI-12 <= -1.00", "source": MCKEE_SOURCE},
            {"level": "moderate", "rule": "SPI-12 <= -1.50", "source": MCKEE_SOURCE},
            {"level": "severe", "rule": "SPI-12 <= -2.00", "source": MCKEE_SOURCE},
        ),
        validation=("Compare against groundwater, reservoir and streamflow records before any hydrological claim.",),
        limitations=(
            "A 12-month precipitation deficit is not evidence of hydrological drought.",
            "No evapotranspiration term is included; SPEI is unavailable.",
        ),
        indicator_ids=("spi_12",),
        status="experimental",
    ),
    dict(
        id="extreme_heat_event",
        name="Extreme heat event",
        group="meteorological",
        description="A run of days with maximum temperature above the local high percentile.",
        definition=(
            "At least three consecutive days with TX above the calendar-month 90th "
            "percentile of the 1991-2020 baseline."
        ),
        required_data=("validated daily maximum temperature", "1991-2020 baseline daily temperature"),
        detection="Run detection on percentile exceedance, allowing no missing days inside a run.",
        temporal_scale="daily",
        spatial_resolution=POWER_SCALE,
        threshold_method="Calendar-month percentile from the site's own baseline.",
        thresholds=(
            {"level": "minor", "rule": "3+ consecutive days with TX > baseline P90 for the month", "source": ETCCDI_SOURCE},
        ),
        validation=(
            "Compare against station maximum temperatures and health-sector heat observations.",
            "Assess whether reanalysis smooths valley or urban heat signals.",
        ),
        limitations=(
            "Not a KMD heatwave warning and not a health-risk assessment.",
            "Percentile exceedance alone does not encode humidity, acclimatisation or exposure.",
        ),
        indicator_ids=("temperature_heat_events", "temperature_warm_days"),
        status="experimental",
    ),
    dict(
        id="cold_extreme",
        name="Cold extreme",
        group="meteorological",
        description="A run of unusually cold nights relative to the local baseline.",
        definition=(
            "At least three consecutive nights with TN below the calendar-month 10th "
            "percentile of the 1991-2020 baseline."
        ),
        required_data=("validated daily minimum temperature", "1991-2020 baseline"),
        detection="Run detection on lower-tail percentile exceedance.",
        temporal_scale="daily",
        spatial_resolution=POWER_SCALE,
        threshold_method="Calendar-month P10 from the site's own baseline.",
        thresholds=(
            {"level": "minor", "rule": "3+ consecutive nights with TN < baseline P10", "source": ETCCDI_SOURCE},
        ),
        validation=("Compare with station minima and crop-frost records.",),
        limitations=(
            "A cold-night run is not a frost diagnosis: surface temperature and humidity are not modelled.",
            "No crop-specific frost threshold is applied.",
        ),
        indicator_ids=("temperature_cold_nights",),
        status="experimental",
    ),
    dict(
        id="agricultural_dry_spell",
        name="Dry spell in a rainfall season",
        group="agricultural",
        description="A run of dry days inside the long or short rains, relevant to rain-fed crops.",
        definition=(
            "At least 14 consecutive days with rainfall below 1.0 mm inside the MAM or "
            "OND season."
        ),
        required_data=("validated daily rainfall", "a verified crop calendar for crop-specific windows"),
        detection="Run-length detection inside season boundaries; report start, end and duration.",
        temporal_scale="daily, summarised per season",
        spatial_resolution=POWER_SCALE,
        threshold_method="Documented agrometeorological convention; not a county-approved trigger.",
        thresholds=(
            {"level": "minor", "rule": "14+ consecutive days < 1.0 mm inside MAM or OND", "source": AGROMET_SOURCE},
        ),
        validation=(
            "Obtain a verified Nyeri crop calendar and validate against extension-officer reports.",
            "Calibrate the dry-spell length against observed crop stress.",
        ),
        limitations=(
            "Season boundaries are calendar months, not the actual onset and cessation of rains.",
            "No crop-specific window, soil water balance or cultivar is modelled.",
            "A dry spell is not a crop-loss estimate.",
        ),
        indicator_ids=("rainfall_consecutive_dry_days", "rainfall_seasonal_total"),
        status="experimental",
    ),
    dict(
        id="agricultural_heat_stress",
        name="Heat stress during a rainfall season",
        group="agricultural",
        description="High maximum temperatures during the growing season.",
        definition=(
            "At least three consecutive days with TX above the calendar-month P90 "
            "inside MAM or OND."
        ),
        required_data=("validated daily maximum temperature", "crop-specific temperature thresholds"),
        detection="Season-restricted percentile run detection.",
        temporal_scale="daily, summarised per season",
        spatial_resolution=POWER_SCALE,
        threshold_method="Percentile from the site's own baseline; no crop-specific cardinal temperatures.",
        thresholds=(
            {"level": "minor", "rule": "3+ consecutive days with TX > baseline P90 inside the season", "source": ETCCDI_SOURCE},
        ),
        validation=("Obtain crop-specific cardinal temperatures from KALRO or another recognised agronomic source.",),
        limitations=(
            "Air temperature at 2 m is not canopy temperature.",
            "No crop, growth stage or irrigation status is represented.",
        ),
        indicator_ids=("temperature_warm_days", "temperature_heat_events"),
        status="experimental",
    ),
    dict(
        id="soil_moisture_deficit",
        name="Soil moisture deficit",
        group="agricultural",
        description="Root-zone soil moisture below the local baseline for the period.",
        definition="Anomaly of root-zone volumetric soil moisture against a same-period baseline.",
        required_data=("ERA5-Land or equivalent soil moisture series", "baseline period"),
        detection="Not implemented: no soil moisture series has been acquired.",
        temporal_scale="dekadal to monthly",
        spatial_resolution="~9 km (ERA5-Land) if acquired",
        threshold_method="Requires a documented percentile or anomaly threshold once data exists.",
        thresholds=(
            {"level": "undefined", "rule": "No threshold is defined without the input series", "source": "not applicable"},
        ),
        validation=("Compare with in-situ soil moisture or a validated land-surface model.",),
        limitations=(
            "ERA5-Land is not acquired: the CDS token is missing.",
            "No substitute series is used, and no value is inferred from rainfall.",
        ),
        indicator_ids=("soil_moisture_anomaly",),
        status="unavailable",
    ),
    dict(
        id="vegetation_stress",
        name="Vegetation stress",
        group="environmental",
        description="Vegetation condition below its seasonal baseline.",
        definition="Negative anomaly of a validated vegetation index (NDVI/EVI) against the same composite period.",
        required_data=("cloud-masked Sentinel-2 or MODIS composites", "multi-year baseline"),
        detection="Not implemented: only scene inventories exist, with no pixels or cloud masking.",
        temporal_scale="16-day or monthly composite",
        spatial_resolution="10-20 m (Sentinel-2) if processed",
        threshold_method="Requires a documented percentile threshold once composites exist.",
        thresholds=(
            {"level": "undefined", "rule": "No threshold is defined without processed composites", "source": "not applicable"},
        ),
        validation=("Validate against field observations and separate land-cover change from climate stress.",),
        limitations=(
            "No vegetation index has been computed, so no vegetation hazard is reported.",
            "Greenness is not yield.",
        ),
        indicator_ids=("ndvi_anomaly",),
        status="unavailable",
    ),
    dict(
        id="flood_terrain_susceptibility",
        name="Flood terrain susceptibility (screening)",
        group="hydrological",
        description="Terrain-based screening of places where water could accumulate or concentrate.",
        definition=(
            "A screening layer from slope, relative elevation and drainage position. It is "
            "not an inundation model and does not define flood extent or depth."
        ),
        required_data=(
            "hydrologically conditioned DEM",
            "river network",
            "soil properties",
            "land cover",
            "historical flood records for calibration",
        ),
        detection=(
            "Designed but not computed: the DEM is held and slope can be derived, but no "
            "conditioned hydrology, drainage network or flood inventory exists for calibration."
        ),
        temporal_scale="static susceptibility",
        spatial_resolution="30 m DEM available; screening resolution would be stated per layer",
        threshold_method="Requires calibration against observed flood locations; none exist in the platform.",
        thresholds=(
            {"level": "undefined", "rule": "No susceptibility class is published without calibration", "source": "not applicable"},
        ),
        validation=(
            "Obtain a verified historical flood inventory and river network.",
            "Calibrate and validate against observed events before any public classification.",
        ),
        limitations=(
            "A DEM alone cannot establish where flooding will occur.",
            "No flood-depth or inundation boundary may be produced from this layer.",
        ),
        indicator_ids=("flood_indicator",),
        status="planned",
    ),
    dict(
        id="riverine_flood",
        name="Riverine flood",
        group="hydrological",
        description="Flooding from a river or stream exceeding channel capacity.",
        definition="Requires a calibrated hydrological and hydraulic model, or gauge observations of stage and discharge.",
        required_data=("streamflow or stage records", "channel geometry", "rating curves", "hydraulic model"),
        detection="Not implemented: no hydrological observations or models exist for Nyeri in this platform.",
        temporal_scale="event",
        spatial_resolution="not applicable",
        threshold_method="Requires an institutionally agreed return-period or stage threshold.",
        thresholds=(
            {"level": "undefined", "rule": "No threshold without stage/discharge records", "source": "not applicable"},
        ),
        validation=("Calibrate and validate a hydraulic model, then have it reviewed by a qualified hydrologist.",),
        limitations=("No riverine flood hazard is reported, and rainfall extremes are not substituted for it.",),
        indicator_ids=(),
        status="unavailable",
    ),
    dict(
        id="landslide_susceptibility",
        name="Landslide susceptibility",
        group="environmental",
        description="Slope and soil conditions associated with rainfall-triggered landsliding.",
        definition="A calibrated susceptibility model combining slope, soil, land cover and rainfall thresholds.",
        required_data=("DEM", "soil properties", "land cover", "landslide inventory"),
        detection=(
            "Designed but not computed: DEM and SoilGrids rasters are held, but there is no "
            "landslide inventory and no validated rainfall threshold."
        ),
        temporal_scale="static susceptibility plus rainfall trigger",
        spatial_resolution="30 m DEM available",
        threshold_method="Requires a landslide inventory for calibration.",
        thresholds=(
            {"level": "undefined", "rule": "No susceptibility class without a landslide inventory", "source": "not applicable"},
        ),
        validation=("Compile a verified landslide inventory and validate any susceptibility classes against it.",),
        limitations=("Not computed, and no landslide hazard is displayed.",),
        indicator_ids=(),
        status="planned",
    ),
    dict(
        id="water_scarcity",
        name="Water scarcity",
        group="hydrological",
        description="Insufficient water supply relative to demand.",
        definition="Requires water-source, storage, abstraction and demand data.",
        required_data=("reservoir levels", "groundwater records", "abstraction and demand data"),
        detection="Not implemented: no water-supply or demand data exists in this platform.",
        temporal_scale="monthly to seasonal",
        spatial_resolution="not applicable",
        threshold_method="Requires institutional demand and supply thresholds.",
        thresholds=(
            {"level": "undefined", "rule": "No threshold without supply and demand data", "source": "not applicable"},
        ),
        validation=("Agree indicators and thresholds with the county water authority.",),
        limitations=("Rainfall deficit is not water scarcity; no such claim is made.",),
        indicator_ids=(),
        status="unavailable",
    ),
]:
    _register(Hazard(**_spec))


def all_hazards() -> List[dict]:
    return [HAZARDS[key].as_dict() for key in sorted(HAZARDS)]


def get(hazard_id: str) -> Hazard:
    try:
        return HAZARDS[hazard_id]
    except KeyError:
        raise KeyError(f"unknown hazard {hazard_id!r}") from None


def summary() -> dict:
    counts = {status: 0 for status in HAZARD_STATUSES}
    groups = {group: 0 for group in HAZARD_GROUPS}
    for hazard in HAZARDS.values():
        counts[hazard.status] += 1
        groups[hazard.group] += 1
    return {
        "total": len(HAZARDS),
        "by_status": counts,
        "by_group": groups,
        "operational": 0,
        "note": (
            "No hazard is operational. Monitoring and experimental hazards are computed from "
            "Stage 5 indicators; none has been validated against ground observations or "
            "approved by an institution for public warning use."
        ),
    }
