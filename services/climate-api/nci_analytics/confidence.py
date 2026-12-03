"""Confidence and data-coverage metadata.

There is no single invented numerical confidence score. A result carries a
**class** derived from explicit, inspectable rules, plus the reasons for it:

| Class | Rule |
| --- | --- |
| `high` | direct or well-validated source, ≥ 95 % completeness, adequate record (≥ 30 years for climatology/trends), no unresolved method caveat |
| `moderate` | one limitation: 80–95 % completeness, or fewer than 30 but ≥ 10 years, or a coarse-resolution source aggregated to a finer area |
| `limited` | two or more limitations, or 50–80 % completeness |
| `insufficient` | < 50 % completeness, or no baseline, or a required input missing |

`source_type` is part of the class because a reanalysis point sample and a gauge
observation are not the same evidence, whatever their completeness.
"""

from __future__ import annotations

from typing import List, Optional

CLASSES = ("high", "moderate", "limited", "insufficient")

SOURCE_RELIABILITY = {
    "gauge_observation": "high",
    "satellite_estimate": "moderate",
    "reanalysis": "moderate",
    "official_forecast": "high",
    "experimental_model": "limited",
    "derived_indicator": "moderate",
}


def classify(
    *,
    source_type: str,
    completeness_pct: Optional[float],
    record_years: Optional[int] = None,
    spatial_representation: str = "point",
    required_inputs_present: bool = True,
    baseline_sufficient: Optional[bool] = None,
    extra_caveats: Optional[List[str]] = None,
) -> dict:
    """Return `{level, reasons, rules_applied}` with no hidden arithmetic."""
    reasons: List[str] = []
    penalties = 0

    if not required_inputs_present:
        return {
            "level": "insufficient",
            "reasons": ["a required input variable or dataset is not available"],
            "rules_applied": ["required_inputs_present=false"],
        }
    if completeness_pct is None:
        reasons.append("completeness was not reported by the producer")
        penalties += 1
    elif completeness_pct < 50:
        return {
            "level": "insufficient",
            "reasons": [f"{completeness_pct:.1f}% completeness is below the 50% floor"],
            "rules_applied": ["completeness<50"],
        }
    elif completeness_pct < 80:
        reasons.append(f"{completeness_pct:.1f}% completeness is below the 80% threshold")
        penalties += 2
    elif completeness_pct < 95:
        reasons.append(f"{completeness_pct:.1f}% completeness is below the 95% threshold")
        penalties += 1

    reliability = SOURCE_RELIABILITY.get(source_type)
    if reliability is None:
        reasons.append(f"unrecognised source type {source_type!r}")
        penalties += 2
    elif reliability == "moderate":
        reasons.append(f"{source_type.replace('_', ' ')} is not a direct measurement")
        penalties += 1
    elif reliability == "limited":
        reasons.append(f"{source_type.replace('_', ' ')} is experimental")
        penalties += 2

    if record_years is not None:
        if record_years < 10:
            reasons.append(f"{record_years} years of record is too short for climatological statements")
            penalties += 2
        elif record_years < 30:
            reasons.append(f"{record_years} years of record is below the 30-year normal period")
            penalties += 1

    if baseline_sufficient is False:
        reasons.append("the baseline period is not sufficient")
        penalties += 1

    if spatial_representation == "point_in_coarse_grid":
        reasons.append("a coarse grid cell is sampled at a point; this is not an area measurement")
        penalties += 1

    for caveat in extra_caveats or []:
        reasons.append(caveat)
        penalties += 1

    if penalties == 0:
        level = "high"
    elif penalties == 1:
        level = "moderate"
    elif penalties <= 3:
        level = "limited"
    else:
        level = "insufficient"

    return {
        "level": level,
        "reasons": reasons or ["no limitations identified by the classification rules"],
        "rules_applied": [
            f"source_type={source_type}",
            f"completeness_pct={completeness_pct}",
            f"record_years={record_years}",
            f"spatial_representation={spatial_representation}",
            f"penalties={penalties}",
        ],
    }


def classify_for_site(
    *,
    completeness_pct: Optional[float],
    record_years: int,
    baseline_sufficient: bool,
    source_type: str = "reanalysis",
) -> dict:
    """Convenience wrapper for the POWER point products this stage analyses."""
    return classify(
        source_type=source_type,
        completeness_pct=completeness_pct,
        record_years=record_years,
        spatial_representation="point_in_coarse_grid",
        baseline_sufficient=baseline_sufficient,
    )
