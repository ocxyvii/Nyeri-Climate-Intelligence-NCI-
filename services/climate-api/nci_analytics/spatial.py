"""Spatial comparison across analysed points — with an independence check.

The Stage 3 hierarchy is the reference for administrative areas, but the climate
input for Stage 5 is a set of point extractions from a coarse grid. Two requested
coordinates that fall inside the same grid cell receive **identical** series. A
comparison that treats them as independent observations would be wrong, so this
module groups sites by an exact signature of their daily series and reports how
many genuinely distinct series exist.

`distinct_series` is the effective sample size of a spatial comparison. When it is
smaller than the number of sites, every result says so.
"""

from __future__ import annotations

import hashlib
from typing import Dict, List, Sequence


def series_signature(values: Sequence) -> str:
    payload = "|".join("" if value is None else f"{value:.6f}" for value in values)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def independence_groups(analyses: Sequence[dict], variable: str = "rainfall_depth") -> dict:
    """Group analysed sites by identical daily series for one variable."""
    groups: Dict[str, List[str]] = {}
    for analysis in analyses:
        signature = (analysis.get("series_signature") or {}).get(variable)
        if signature is None:
            continue
        groups.setdefault(signature, []).append(analysis["site"])
    return {
        "variable": variable,
        "sites": sum(len(members) for members in groups.values()),
        "distinct_series": len(groups),
        "groups": {signature: sorted(members) for signature, members in groups.items()},
        "independent": len(groups) == sum(len(members) for members in groups.values()),
    }


def spatial_comparison(analyses: Sequence[dict], *, indicator: str) -> dict:
    """Compare one indicator across sites, refusing to imply more resolution than exists."""
    if not analyses:
        return {"available": False, "reason": "no analyses supplied"}

    independence = independence_groups(analyses)
    per_site: Dict[str, Dict[str, float]] = {}
    for analysis in analyses:
        per_site[analysis["site"]] = {
            row["period_label"]: row["value"]
            for row in analysis["rows"]
            if row["indicator"] == indicator and row["value"] is not None
        }
    if not per_site or not any(per_site.values()):
        return {
            "available": False,
            "reason": f"indicator {indicator!r} has no stored values for the supplied analyses",
            "independence": independence,
        }

    common = set.intersection(*(set(values) for values in per_site.values()))
    if not common:
        return {
            "available": False,
            "reason": "no period is common to every supplied site",
            "independence": independence,
        }

    periods = sorted(common)[-5:]
    rows = []
    for period in periods:
        values = {site: per_site[site][period] for site in per_site}
        rows.append(
            {
                "period": period,
                "values": {site: round(value, 3) for site, value in values.items()},
                "spread": round(max(values.values()) - min(values.values()), 3),
                "highest": max(values, key=values.get),
                "lowest": min(values, key=values.get),
            }
        )

    notes = [
        "Values are independent grid-cell extractions, not ward measurements.",
        f"{independence['distinct_series']} distinct daily series underlie "
        f"{independence['sites']} requested points.",
    ]
    if independence["distinct_series"] < independence["sites"]:
        notes.append(
            "Several requested points fall inside the same source grid cell and therefore share "
            "an identical series; the spread below understates real spatial variation between "
            "those places, and they must not be read as separate observations."
        )

    return {
        "available": True,
        "indicator": indicator,
        "sites": sorted(per_site),
        "periods": periods,
        "comparison": rows,
        "independence": independence,
        "notes": notes,
    }
