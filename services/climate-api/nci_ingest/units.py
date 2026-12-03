"""Unit handling with explicit, recorded conversions.

A conversion is returned as a record rather than applied silently, so the
registry can state what was done. Anything not in the table raises instead of
guessing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Conversion:
    value: float
    from_unit: str
    to_unit: str
    factor: float
    offset: float
    note: str

    def as_metadata(self) -> dict:
        return {
            "from_unit": self.from_unit,
            "to_unit": self.to_unit,
            "factor": self.factor,
            "offset": self.offset,
            "note": self.note,
        }


# (from_unit, to_unit) -> (factor, offset, note)
_LINEAR = {
    ("K", "degC"): (1.0, -273.15, "kelvin to degrees Celsius"),
    ("degC", "K"): (1.0, 273.15, "degrees Celsius to kelvin"),
    ("m", "mm"): (1000.0, 0.0, "metres of water equivalent to millimetres"),
    ("mm", "m"): (0.001, 0.0, "millimetres to metres of water equivalent"),
    ("kg m-2", "mm"): (1.0, 0.0, "1 kg m-2 of water equals 1 mm depth"),
    ("mm h-1", "mm"): (1.0, 0.0, "rate held as millimetres per hour; time integration required"),
    ("m s-1", "km h-1"): (3.6, 0.0, "metres per second to kilometres per hour"),
    ("km h-1", "m s-1"): (1 / 3.6, 0.0, "kilometres per hour to metres per second"),
    ("fraction", "%"): (100.0, 0.0, "fraction to percent"),
    ("%", "fraction"): (0.01, 0.0, "percent to fraction"),
    ("m3 m-3", "%"): (100.0, 0.0, "volumetric fraction to percent"),
    ("W m-2", "MJ m-2 day-1"): (0.0864, 0.0, "mean irradiance to daily total"),
}

CANONICAL_UNITS = {
    "temperature": "degC",
    "precipitation": "mm",
    "precipitation_rate": "mm h-1",
    "wind_speed": "m s-1",
    "relative_humidity": "%",
    "solar_radiation": "MJ m-2 day-1",
    "soil_moisture": "m3 m-3",
}


def convert(value: float, from_unit: str, to_unit: str) -> Conversion:
    if from_unit == to_unit:
        return Conversion(value, from_unit, to_unit, 1.0, 0.0, "no conversion required")
    key = (from_unit, to_unit)
    if key not in _LINEAR:
        raise ValueError(
            f"no documented conversion from {from_unit!r} to {to_unit!r}; "
            "add an explicit conversion with a citation before using this variable"
        )
    factor, offset, note = _LINEAR[key]
    return Conversion(value * factor + offset, from_unit, to_unit, factor, offset, note)


def canonical_unit(variable_class: str) -> Optional[str]:
    return CANONICAL_UNITS.get(variable_class)


def describe(variable_class: str) -> dict:
    unit = CANONICAL_UNITS.get(variable_class)
    if unit is None:
        return {"variable_class": variable_class, "canonical_unit": None, "defined": False}
    return {"variable_class": variable_class, "canonical_unit": unit, "defined": True}
