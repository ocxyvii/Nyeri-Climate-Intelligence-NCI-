"""Coordinate validation for Stage 4 product metadata.

The NASA POWER source geometry is `[longitude, latitude]`. The Stage 4 product
records `latitude: 37.13, longitude: -0.221` for Nyeri, which is the coordinate
pair reversed: no latitude can exceed 90 degrees, and 37.13 E / 0.221 S is the
correct location.

Stage 6 does not rewrite Stage 4 products, because that would change their
digests and invalidate the Stage 5 analytical runs. Instead every spatial use
validates the pair, corrects it explicitly, and reports that it did so. Nothing
is inferred from an invalid coordinate.
"""

from __future__ import annotations

from typing import Optional


def validate(location: dict, *, site: Optional[str] = None) -> dict:
    latitude = location.get("latitude")
    longitude = location.get("longitude")
    if not isinstance(latitude, (int, float)) or not isinstance(longitude, (int, float)):
        return {
            "site": site,
            "valid": False,
            "latitude": None,
            "longitude": None,
            "swapped": False,
            "warning": "location metadata does not contain numeric latitude and longitude",
        }

    def in_kenya_bounds(lat: float, lon: float) -> bool:
        return -5.0 <= lat <= 6.0 and 33.0 <= lon <= 42.5

    # Stage 4 stored the source's (lon, lat) pair under swapped labels. A
    # latitude outside +-90 is one signal; for a Kenya-only platform the
    # stronger test is which orientation falls inside Kenyan bounds.
    swapped = (abs(latitude) > 90 and abs(longitude) <= 90) or (
        not in_kenya_bounds(float(latitude), float(longitude))
        and in_kenya_bounds(float(longitude), float(latitude))
    )
    corrected_latitude = float(longitude) if swapped else float(latitude)
    corrected_longitude = float(latitude) if swapped else float(longitude)
    in_kenya = in_kenya_bounds(corrected_latitude, corrected_longitude)

    if not -90 <= corrected_latitude <= 90 or not -180 <= corrected_longitude <= 180:
        return {
            "site": site,
            "valid": False,
            "latitude": None,
            "longitude": None,
            "swapped": swapped,
            "warning": "coordinate pair is outside valid latitude/longitude bounds",
        }

    return {
        "site": site,
        "valid": True,
        "latitude": round(corrected_latitude, 5),
        "longitude": round(corrected_longitude, 5),
        "stored_latitude": latitude,
        "stored_longitude": longitude,
        "swapped": swapped,
        "in_kenya_bounds": in_kenya,
        "warning": (
            "Stored latitude/longitude were reversed relative to the source geometry; the validated "
            "pair is used and the Stage 4 product is left unchanged."
            if swapped else None
        ),
    }
