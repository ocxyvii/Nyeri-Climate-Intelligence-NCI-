"""Canonical climate variable dictionary for NCI.

One canonical definition per measurable thing, plus an explicit mapping from a
provider's parameter name to that definition. Two variables only share a
canonical name when a climate scientist would treat them as the same quantity
with the same units and the same meaning.

Nothing here is inferred from a parameter name alone: every unit in
`SOURCE_MAPPINGS` was read from the acquired file's own metadata (NASA POWER
records `units` and `longname` per parameter inside the JSON) or from the
provider's product documentation named in `documentation`.

Adding a source means adding a row. An unmapped parameter raises instead of
being guessed at.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class Bounds:
    """Physical plausibility bounds for one variable, in its canonical unit."""

    valid_min: Optional[float]
    valid_max: Optional[float]
    suspect_min: Optional[float] = None
    suspect_max: Optional[float] = None

    def classify(self, value: float) -> str:
        """Return 'valid', 'suspect' or 'invalid'.

        `suspect` values are kept and flagged; `invalid` values are kept in the
        raw record but excluded from aggregation. Neither is ever deleted.
        """
        if self.valid_min is not None and value < self.valid_min:
            return "invalid"
        if self.valid_max is not None and value > self.valid_max:
            return "invalid"
        if self.suspect_min is not None and value < self.suspect_min:
            return "suspect"
        if self.suspect_max is not None and value > self.suspect_max:
            return "suspect"
        return "valid"


@dataclass(frozen=True)
class Variable:
    name: str
    label: str
    definition: str
    unit: str
    kind: str
    aggregation: str
    bounds: Bounds
    documentation: str
    notes: str = ""

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "label": self.label,
            "definition": self.definition,
            "canonical_unit": self.unit,
            "kind": self.kind,
            "aggregation": self.aggregation,
            "valid_range": [self.bounds.valid_min, self.bounds.valid_max],
            "suspect_range": [self.bounds.suspect_min, self.bounds.suspect_max],
            "documentation": self.documentation,
            "notes": self.notes,
        }


# Aggregation is a property of the variable, never a global default.
#   sum   — an accumulation over time is physically meaningful (rainfall depth)
#   mean  — a state variable averaged over the period
#   min   — the period minimum of the underlying observations
#   max   — the period maximum of the underlying observations
#   count — a count is the only safe summary (categorical classes)
CANONICAL_VARIABLES: Dict[str, Variable] = {
    "rainfall_depth": Variable(
        name="rainfall_depth",
        label="Precipitation depth",
        definition=(
            "Total liquid precipitation depth reaching the surface over a stated "
            "interval, expressed as millimetres of water. It is a depth, not a rate, "
            "and is only meaningful together with the interval it covers."
        ),
        unit="mm",
        kind="depth",
        aggregation="sum",
        bounds=Bounds(valid_min=0.0, valid_max=500.0, suspect_max=150.0),
        documentation=(
            "WMO Guide to Instruments and Methods of Observation (No. 8) for the "
            "depth convention; NASA POWER parameter metadata for PRECTOTCORR."
        ),
        notes=(
            "Daily totals sum to monthly and seasonal totals. Never average daily "
            "depths for a period total, and never compare a gridded estimate with a "
            "gauge reading as if they were the same measurement."
        ),
    ),
    "precipitation_rate": Variable(
        name="precipitation_rate",
        label="Precipitation rate",
        definition=(
            "Instantaneous or interval-average precipitation intensity in millimetres "
            "per hour. Integration over the interval is required before it can be "
            "compared with a depth."
        ),
        unit="mm h-1",
        kind="rate",
        aggregation="mean",
        bounds=Bounds(valid_min=0.0, valid_max=300.0, suspect_max=100.0),
        documentation="WMO No. 8, precipitation intensity conventions.",
        notes="A rate is never summed directly; multiply by the interval length in hours.",
    ),
    "air_temperature_mean": Variable(
        name="air_temperature_mean",
        label="Mean air temperature",
        definition=(
            "Air temperature at 2 m above ground, averaged over the stated interval, "
            "in degrees Celsius."
        ),
        unit="degC",
        kind="temperature",
        aggregation="mean",
        bounds=Bounds(valid_min=-30.0, valid_max=50.0, suspect_min=-5.0, suspect_max=40.0),
        documentation="WMO No. 8; NASA POWER T2M metadata (units: C, height 2 m).",
        notes="A mean is only defined over the observations actually available; see completeness.",
    ),
    "air_temperature_min": Variable(
        name="air_temperature_min",
        label="Minimum air temperature",
        definition=(
            "Lowest air temperature at 2 m above ground during the stated interval, "
            "in degrees Celsius."
        ),
        unit="degC",
        kind="temperature",
        aggregation="min",
        bounds=Bounds(valid_min=-30.0, valid_max=50.0, suspect_min=-5.0, suspect_max=40.0),
        documentation="WMO No. 8; NASA POWER T2M_MIN metadata (units: C, height 2 m).",
        notes="A period minimum is the minimum of valid observations, never derived from a mean.",
    ),
    "air_temperature_max": Variable(
        name="air_temperature_max",
        label="Maximum air temperature",
        definition=(
            "Highest air temperature at 2 m above ground during the stated interval, "
            "in degrees Celsius."
        ),
        unit="degC",
        kind="temperature",
        aggregation="max",
        bounds=Bounds(valid_min=-30.0, valid_max=50.0, suspect_min=-5.0, suspect_max=40.0),
        documentation="WMO No. 8; NASA POWER T2M_MAX metadata (units: C, height 2 m).",
        notes="A period maximum is the maximum of valid observations, never derived from a mean.",
    ),
    "relative_humidity": Variable(
        name="relative_humidity",
        label="Relative humidity",
        definition=(
            "Relative humidity at 2 m above ground, expressed as a percentage of "
            "saturation at the same temperature and pressure."
        ),
        unit="%",
        kind="fraction",
        aggregation="mean",
        bounds=Bounds(valid_min=0.0, valid_max=100.0, suspect_min=5.0),
        documentation="WMO No. 8; NASA POWER RH2M metadata (units: %).",
        notes=(
            "Specific humidity and dewpoint are different variables and are never "
            "converted into this one without a documented derivation."
        ),
    ),
    "wind_speed": Variable(
        name="wind_speed",
        label="Wind speed at 2 m",
        definition="Horizontal wind speed at 2 m above ground in metres per second.",
        unit="m s-1",
        kind="speed",
        aggregation="mean",
        bounds=Bounds(valid_min=0.0, valid_max=75.0, suspect_max=25.0),
        documentation="WMO No. 8; NASA POWER WS2M metadata (units: m/s, height 2 m).",
        notes=(
            "The reference height is part of the definition. A 10 m wind is not the "
            "same variable and is not converted here without a documented profile."
        ),
    ),
    "solar_radiation": Variable(
        name="solar_radiation",
        label="Downward shortwave radiation",
        definition=(
            "All-sky surface shortwave downward irradiance accumulated over one day, "
            "in megajoules per square metre per day."
        ),
        unit="MJ m-2 day-1",
        kind="flux",
        aggregation="sum",
        bounds=Bounds(valid_min=0.0, valid_max=45.0, suspect_max=35.0),
        documentation="NASA POWER ALLSKY_SFC_SW_DWN metadata (units: MJ/m^2/day).",
        notes=(
            "This is a daily energy total, so daily values sum. A mean irradiance in "
            "W m-2 is a different quantity: divide by 86.4 to obtain it."
        ),
    ),
    "elevation": Variable(
        name="elevation",
        label="Surface elevation",
        definition="Height of the land surface above mean sea level, in metres.",
        unit="m",
        kind="terrain",
        aggregation="mean",
        bounds=Bounds(valid_min=-500.0, valid_max=9000.0, suspect_max=6000.0),
        documentation="Copernicus DEM GLO-30 product description (vertical datum EGM2008).",
        notes="Not a climate variable; retained so terrain context travels with products.",
    ),
    "ndvi": Variable(
        name="ndvi",
        label="Normalised difference vegetation index",
        definition=(
            "Dimensionless vegetation index computed from surface reflectance as "
            "(NIR - Red) / (NIR + Red), over a stated compositing period with cloud "
            "and shadow pixels masked."
        ),
        unit="1",
        kind="index",
        aggregation="mean",
        bounds=Bounds(valid_min=-1.0, valid_max=1.0, suspect_min=-0.2, suspect_max=0.95),
        documentation="Sentinel-2 L2A product documentation; MODIS MOD13 NDVI product guide.",
        notes=(
            "No NDVI value may be published without its observation date and the "
            "masked-pixel fraction. No NDVI dataset has been acquired yet."
        ),
    ),
    "land_cover_class": Variable(
        name="land_cover_class",
        label="Land-cover class",
        definition="Categorical land-cover class from a named classification scheme.",
        unit="class",
        kind="categorical",
        aggregation="count",
        bounds=Bounds(valid_min=None, valid_max=None),
        documentation="Scheme-specific; the legend must travel with the product.",
        notes="Categorical: never averaged, never resampled with interpolation.",
    ),
}


@dataclass(frozen=True)
class SourceMapping:
    dataset_slug: str
    source_parameter: str
    variable: str
    source_unit: str
    conversion: str
    documentation: str
    extra: dict = field(default_factory=dict)


# (dataset_slug, source_parameter) -> mapping. Units are copied from the source
# file metadata, not from memory.
SOURCE_MAPPINGS: Dict[Tuple[str, str], SourceMapping] = {}


def _register(mapping: SourceMapping) -> None:
    key = (mapping.dataset_slug, mapping.source_parameter)
    if key in SOURCE_MAPPINGS:
        raise ValueError(f"duplicate source mapping for {key}")
    if mapping.variable not in CANONICAL_VARIABLES:
        raise ValueError(f"mapping references unknown canonical variable {mapping.variable!r}")
    SOURCE_MAPPINGS[key] = mapping


_POWER = "nasa-power-daily"
for _param, _var, _unit, _note in [
    ("PRECTOTCORR", "rainfall_depth", "mm/day", "daily precipitation depth total"),
    ("T2M", "air_temperature_mean", "C", "2 m air temperature, daily mean"),
    ("T2M_MIN", "air_temperature_min", "C", "2 m air temperature, daily minimum"),
    ("T2M_MAX", "air_temperature_max", "C", "2 m air temperature, daily maximum"),
    ("RH2M", "relative_humidity", "%", "2 m relative humidity, daily mean"),
    ("WS2M", "wind_speed", "m/s", "2 m wind speed, daily mean"),
    ("ALLSKY_SFC_SW_DWN", "solar_radiation", "MJ/m^2/day", "daily shortwave energy total"),
]:
    _register(
        SourceMapping(
            dataset_slug=_POWER,
            source_parameter=_param,
            variable=_var,
            source_unit=_unit,
            conversion="POWER reports this parameter already in the canonical unit and interval",
            documentation="NASA POWER daily API parameter metadata (units and longname in the response)",
        )
    )


def resolve(dataset_slug: str, source_parameter: str) -> SourceMapping:
    """Map a provider parameter to a canonical variable.

    Raises KeyError when the pair is unknown: an unmapped parameter must fail
    loudly rather than be assigned a plausible-looking variable.
    """
    try:
        return SOURCE_MAPPINGS[(dataset_slug, source_parameter)]
    except KeyError:
        raise KeyError(
            f"no canonical mapping for {dataset_slug}.{source_parameter}; "
            "add an explicit SourceMapping with the provider documentation first"
        ) from None


def variable(name: str) -> Variable:
    try:
        return CANONICAL_VARIABLES[name]
    except KeyError:
        raise KeyError(f"unknown canonical variable {name!r}") from None


def dictionary() -> list:
    return [CANONICAL_VARIABLES[name].as_dict() for name in sorted(CANONICAL_VARIABLES)]


def mappings_for(dataset_slug: str) -> list:
    return [
        {
            "source_parameter": mapping.source_parameter,
            "variable": mapping.variable,
            "source_unit": mapping.source_unit,
            "canonical_unit": CANONICAL_VARIABLES[mapping.variable].unit,
            "conversion": mapping.conversion,
            "documentation": mapping.documentation,
        }
        for (slug, _), mapping in sorted(SOURCE_MAPPINGS.items())
        if slug == dataset_slug
    ]
