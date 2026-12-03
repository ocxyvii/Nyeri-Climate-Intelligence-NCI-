"""Reference data for administrative coverage.

Counties, codes and level labels are data, not scattered constants. Adding a
county means adding an entry here (or, once the platform is multi-tenant, a
row in the database). Only Nyeri is defined because only Nyeri has been
verified against a source.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional


@dataclass(frozen=True)
class CountyReference:
    code: str          # Official three-digit county code (Constitution/IEBC)
    iso_3166_2: str    # ISO 3166-2 subdivision code
    name: str
    source_levels: Dict[str, str]  # source ADM level -> NCI administrative_level


COUNTIES: Dict[str, CountyReference] = {
    "019": CountyReference(
        code="019",
        iso_3166_2="KE-36",
        name="Nyeri",
        source_levels={
            "ADM1": "county",
            # geoBoundaries ADM2 for Kenya contains the six constituencies, not
            # the eight sub-counties. Labelling it sub_county would be wrong.
            "ADM2": "constituency",
            "ADM3": "ward",
        },
    )
}

LEVEL_LABELS: Dict[str, str] = {
    "county": "County",
    "sub_county": "Sub-county",
    "constituency": "Constituency",
    "ward": "Ward",
    "division": "Division",
    "location": "Location",
    "other": "Other",
}


# Accepted alternative spellings for a county code. Kept explicit so a typo
# cannot silently select a different county.
COUNTY_CODE_ALIASES: Dict[str, str] = {
    "19": "019",
    "KE-36": "019",
    "KE36": "019",
}


def county_by_iso(iso_code: str) -> Optional[CountyReference]:
    for reference in COUNTIES.values():
        if reference.iso_3166_2 == iso_code:
            return reference
    return None


def county_by_code(code: str) -> Optional[CountyReference]:
    return COUNTIES.get(code)
