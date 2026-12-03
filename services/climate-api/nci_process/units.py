"""Explicit unit handling for NCI processing.

Every conversion is returned as a record that names the formula and the source
it rests on, so a product can state exactly what was done. Nothing is inferred
from the magnitude of the numbers, and an undocumented pair raises.

`nci_ingest.units` already holds the linear table used at acquisition. This
module adds the normalisations POWER-style unit spellings need, the
rate-to-depth integration that the acquisition table deliberately refuses to
perform implicitly, and a record type that carries the formula text.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from nci_ingest.units import convert as _linear_convert

# Provider spellings -> SI-style canonical spellings. Only spelling is changed
# here; no numerical conversion happens in this table.
UNIT_ALIASES = {
    "C": "degC",
    "deg C": "degC",
    "celsius": "degC",
    "K": "K",
    "kelvin": "K",
    "m/s": "m s-1",
    "m s-1": "m s-1",
    "mm": "mm",
    "m": "m",
    "mm/day": "mm d-1",
    "mm d-1": "mm d-1",
    "mm/h": "mm h-1",
    "mm h-1": "mm h-1",
    "MJ/m^2/day": "MJ m-2 day-1",
    "MJ m-2 day-1": "MJ m-2 day-1",
    "W/m^2": "W m-2",
    "W m-2": "W m-2",
    "%": "%",
    "percent": "%",
    "fraction": "fraction",
    "1": "1",
}


def normalise_unit(unit: str) -> str:
    """Return the canonical spelling, or raise when the unit is unknown."""
    cleaned = unit.strip()
    if cleaned in UNIT_ALIASES:
        return UNIT_ALIASES[cleaned]
    raise ValueError(
        f"unknown unit {unit!r}; add it to UNIT_ALIASES only after confirming it "
        "against the provider documentation"
    )


@dataclass(frozen=True)
class ConversionRecord:
    """One applied conversion, with everything a reviewer needs to re-derive it."""

    source_variable: str
    source_unit: str
    target_variable: str
    target_unit: str
    formula: str
    factor: float
    offset: float
    documentation: str

    def as_dict(self) -> dict:
        return {
            "source_variable": self.source_variable,
            "source_unit": self.source_unit,
            "target_variable": self.target_variable,
            "target_unit": self.target_unit,
            "formula": self.formula,
            "factor": self.factor,
            "offset": self.offset,
            "documentation": self.documentation,
        }


def convert(
    value: float,
    from_unit: str,
    to_unit: str,
    *,
    source_variable: str = "",
    target_variable: str = "",
    documentation: str = "",
) -> tuple:
    """Convert one value and return ``(converted, ConversionRecord)``."""
    source = normalise_unit(from_unit)
    target = normalise_unit(to_unit)

    if source == target:
        record = ConversionRecord(
            source_variable=source_variable or target_variable,
            source_unit=from_unit,
            target_variable=target_variable or source_variable,
            target_unit=to_unit,
            formula="identity",
            factor=1.0,
            offset=0.0,
            documentation=documentation or "no conversion required",
        )
        return value, record

    if source == "K" and target == "degC":
        result = value - 273.15
        return result, ConversionRecord(
            source_variable or "temperature",
            from_unit,
            target_variable or source_variable or "temperature",
            to_unit,
            "T_degC = T_K - 273.15",
            1.0,
            -273.15,
            documentation or "SI definition of the kelvin relative to degrees Celsius",
        )

    if source == "degC" and target == "K":
        result = value + 273.15
        return result, ConversionRecord(
            source_variable or "temperature",
            from_unit,
            target_variable or source_variable or "temperature",
            to_unit,
            "T_K = T_degC + 273.15",
            1.0,
            273.15,
            documentation or "SI definition of the kelvin relative to degrees Celsius",
        )

    if source == "m" and target == "mm":
        result = value * 1000.0
        return result, ConversionRecord(
            source_variable or "precipitation",
            from_unit,
            target_variable or source_variable or "precipitation",
            to_unit,
            "depth_mm = depth_m x 1000",
            1000.0,
            0.0,
            documentation or "1 m of water equivalent = 1000 mm",
        )

    if source == "mm d-1" and target == "mm":
        raise ValueError(
            "a daily depth cannot be converted to a depth without an interval; "
            "aggregate the daily values instead"
        )

    if source == "mm h-1" and target == "mm":
        raise ValueError(
            "precipitation rate cannot be converted to depth without an interval; "
            "use rate_to_depth(value, hours)"
        )

    # Remaining documented linear pairs live in the acquisition table, whose
    # entries carry the same kind of justification.
    linear = _linear_convert(value, source, target)
    return linear.value, ConversionRecord(
        source_variable,
        from_unit,
        target_variable,
        to_unit,
        f"{target} = {source} x {linear.factor} + {linear.offset}",
        linear.factor,
        linear.offset,
        documentation or linear.note,
    )


def rate_to_depth(
    rate_mm_per_hour: float,
    interval_hours: float,
    *,
    documentation: str = "depth = rate x duration",
) -> tuple:
    """Integrate a rate over an interval.

    The interval is mandatory: a rate without a duration is not a depth. The
    accumulation method is stated in the record so it can be checked.
    """
    if interval_hours <= 0:
        raise ValueError("interval_hours must be positive")
    if rate_mm_per_hour < 0:
        raise ValueError("precipitation rate cannot be negative")
    depth = rate_mm_per_hour * interval_hours
    return depth, ConversionRecord(
        source_variable="precipitation_rate",
        source_unit="mm h-1",
        target_variable="rainfall_depth",
        target_unit="mm",
        formula=f"depth_mm = rate_mm_h x {interval_hours} h",
        factor=interval_hours,
        offset=0.0,
        documentation=documentation,
    )


def mean_irradiance_to_daily_total(value_w_m2: float) -> tuple:
    """Convert a mean flux in W m-2 to a daily energy total in MJ m-2 day-1."""
    if value_w_m2 < 0:
        raise ValueError("irradiance cannot be negative")
    total = value_w_m2 * 86400.0 / 1_000_000.0
    return total, ConversionRecord(
        source_variable="solar_radiation",
        source_unit="W m-2",
        target_variable="solar_radiation",
        target_unit="MJ m-2 day-1",
        formula="E_MJ_m2_day = F_W_m2 x 86400 / 1e6",
        factor=0.0864,
        offset=0.0,
        documentation="86400 s in a day; 1e6 J in a MJ",
    )


def describe_conversion(from_unit: str, to_unit: str) -> Optional[dict]:
    """Report how two units relate without converting a value."""
    try:
        source = normalise_unit(from_unit)
        target = normalise_unit(to_unit)
    except ValueError as error:
        return {"from_unit": from_unit, "to_unit": to_unit, "defined": False, "reason": str(error)}
    if source == target:
        return {"from_unit": from_unit, "to_unit": to_unit, "defined": True, "formula": "identity"}
    if (source, target) in {("K", "degC"), ("degC", "K"), ("m", "mm")}:
        return {"from_unit": from_unit, "to_unit": to_unit, "defined": True, "formula": "linear"}
    if source == "mm h-1":
        return {
            "from_unit": from_unit,
            "to_unit": to_unit,
            "defined": False,
            "reason": "a rate needs an interval before it becomes a depth",
        }
    return {"from_unit": from_unit, "to_unit": to_unit, "defined": False, "reason": "no documented pair"}
