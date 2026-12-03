"""Spatial rules for processing.

The actual pixel arithmetic lives in `nci_geo.raster.zonal_statistics`; this
module holds the decisions that must be explicit and testable:

* which resampling method a variable class may use,
* which zonal summary a variable class may publish,
* how a categorical raster is summarised (counts and dominant class, never a
  mean),
* why a resolution must not be changed just to match another dataset.
"""

from __future__ import annotations

from typing import Dict, Iterable, Sequence

# nearest preserves class identity; bilinear/cubic interpolate values that must
# exist between pixels. Choosing bilinear for a land-cover class invents classes
# that are not in the legend.
RESAMPLING_BY_KIND: Dict[str, str] = {
    "categorical": "nearest",
    "index": "bilinear",
    "depth": "bilinear",
    "rate": "bilinear",
    "temperature": "bilinear",
    "fraction": "bilinear",
    "speed": "bilinear",
    "flux": "bilinear",
    "terrain": "bilinear",
}

# A zonal mean of rainfall depth is a legitimate statistic, but the *sum* of
# depths across wards is not a volume and must not be reported as one.
SUMMARY_BY_KIND: Dict[str, str] = {
    "categorical": "mode",
    "depth": "mean",
    "rate": "mean",
    "temperature": "mean",
    "fraction": "mean",
    "speed": "mean",
    "flux": "mean",
    "index": "mean",
    "terrain": "mean",
}


def resampling_for(kind: str) -> str:
    try:
        return RESAMPLING_BY_KIND[kind]
    except KeyError:
        raise ValueError(
            f"no documented resampling rule for variable kind {kind!r}; "
            "decide it from the variable definition before resampling"
        ) from None


def summary_for(kind: str, requested: str = "mean") -> str:
    """Return the permitted zonal summary, or raise for a meaningless request."""
    allowed = SUMMARY_BY_KIND.get(kind)
    if allowed is None:
        raise ValueError(f"no documented zonal summary for variable kind {kind!r}")
    if kind == "categorical":
        if requested not in {"mode", "count"}:
            raise ValueError(
                "a categorical raster cannot be averaged; use class counts or the dominant class"
            )
        return requested
    if requested == "mode":
        raise ValueError(f"a {kind} raster is continuous; a dominant class is not defined")
    return requested


def summarise_categorical(values: Sequence[int], legend: Dict[int, str]) -> dict:
    """Class counts and dominant class for a categorical raster."""
    counts: Dict[int, int] = {}
    for value in values:
        code = int(value)
        counts[code] = counts.get(code, 0) + 1
    total = sum(counts.values())
    if not total:
        return {"total": 0, "counts": {}, "dominant": None, "shares": {}}
    dominant = max(counts.items(), key=lambda item: item[1])[0]
    return {
        "total": total,
        "counts": {str(code): count for code, count in sorted(counts.items())},
        "shares": {str(code): round(100.0 * count / total, 2) for code, count in sorted(counts.items())},
        "dominant": {"code": dominant, "label": legend.get(dominant)},
    }


def combine_cell_counts(parts: Iterable[dict]) -> dict:
    """Merge per-area class counts without losing the denominator."""
    totals: Dict[str, int] = {}
    for part in parts:
        for code, count in part.get("counts", {}).items():
            totals[code] = totals.get(code, 0) + int(count)
    total = sum(totals.values())
    return {
        "total": total,
        "counts": dict(sorted(totals.items())),
        "shares": {
            code: round(100.0 * count / total, 2) for code, count in sorted(totals.items())
        } if total else {},
    }


def resolution_note(source_resolution_m: float, target_resolution_m: float) -> str:
    """State the consequence of aggregating a coarse source to a fine zone."""
    if source_resolution_m <= 0 or target_resolution_m <= 0:
        raise ValueError("resolutions must be positive")
    if source_resolution_m >= target_resolution_m:
        return (
            f"source resolution {source_resolution_m:g} m is coarser than the "
            f"{target_resolution_m:g} m zone: each zone value is an average of the same "
            "coarse cells, not independent measurement at zone scale"
        )
    return (
        f"source resolution {source_resolution_m:g} m is finer than the "
        f"{target_resolution_m:g} m zone: multiple source cells contribute per zone"
    )
