"""Agricultural climate monitoring for Nyeri's two rainfall seasons.

What this module does: summarises rainfall totals, dry spells, wet days and
temperature for MAM and OND, compares the latest complete season with the
1991-2020 distribution, and states the comparison in percentile terms.

What it cannot do, and does not pretend to: crop-specific assessment. That needs
a verified Nyeri crop calendar, crop distribution and crop requirements, none of
which is held. Vegetation condition and soil moisture are unavailable. So no
planting recommendation, yield estimate or food-security statement is produced.
"""

from __future__ import annotations

from datetime import date
from statistics import mean
from typing import Dict, List, Optional, Sequence

from . import extremes

SEASONS = {
    "MAM": (3, 4, 5),
    "OND": (10, 11, 12),
}

DEPARTURE_BANDS = (
    (20.0, "much below normal"),
    (40.0, "below normal"),
    (60.0, "near normal"),
    (80.0, "above normal"),
    (100.1, "much above normal"),
)


def _rank_label(percentile_rank: Optional[float]) -> Optional[str]:
    if percentile_rank is None:
        return None
    for limit, label in DEPARTURE_BANDS:
        if percentile_rank < limit:
            return label
    return "much above normal"


def _percentile_rank(value: float, reference: Sequence[float]) -> Optional[float]:
    if not reference:
        return None
    below = sum(1 for item in reference if item < value)
    equal = sum(1 for item in reference if item == value)
    return round((below + 0.5 * equal) / len(reference) * 100, 1)


def _daily_series(daily: Sequence[dict]) -> List[dict]:
    rows = []
    for record in daily:
        value = record.get("value") if record.get("flag", "valid") in {"valid", "suspect"} else None
        rows.append({"date": date.fromisoformat(record["date"]), "value": value})
    rows.sort(key=lambda row: row["date"])
    return rows


def seasonal_summary(
    rainfall_daily: Sequence[dict],
    tmax_daily: Sequence[dict],
    *,
    baseline: tuple[int, int] = (1991, 2020),
) -> dict:
    rain = _daily_series(rainfall_daily)
    tmax = _daily_series(tmax_daily)
    tmax_by_day = {row["date"]: row["value"] for row in tmax}

    seasons: Dict[str, List[dict]] = {name: [] for name in SEASONS}
    for name, months in SEASONS.items():
        years = sorted({row["date"].year for row in rain})
        for year in years:
            window = [row for row in rain if row["date"].year == year and row["date"].month in months]
            expected = sum(1 for month in months for _ in range(1, 32) if _valid_day(year, month, _))
            usable = [row for row in window if row["value"] is not None]
            if len(usable) < expected * 0.9:
                continue
            total = sum(row["value"] for row in usable)
            dry_runs = extremes.detect_dry_spells(
                [{"date": row["date"].isoformat(), "value": row["value"]} for row in window],
                min_days=7,
            )
            longest = max((event["duration_days"] for event in dry_runs), default=0)
            season_tmax = [
                tmax_by_day[row["date"]]
                for row in window
                if tmax_by_day.get(row["date"]) is not None
            ]
            seasons[name].append({
                "season": name,
                "year": year,
                "total_mm": round(total, 2),
                "wet_days": sum(1 for row in usable if row["value"] >= 1.0),
                "longest_dry_spell_days": longest,
                "mean_tmax_c": round(mean(season_tmax), 2) if season_tmax else None,
                "days": len(usable),
            })

    output = []
    for name, rows in seasons.items():
        baseline_values = [row["total_mm"] for row in rows if baseline[0] <= row["year"] <= baseline[1]]
        if not baseline_values:
            output.append({
                "season": name,
                "available": False,
                "reason": "No complete season in the 1991-2020 baseline.",
            })
            continue
        average = mean(baseline_values)
        spread = (sum((value - average) ** 2 for value in baseline_values) / (len(baseline_values) - 1)) ** 0.5
        latest = max(rows, key=lambda row: row["year"])
        rank = _percentile_rank(latest["total_mm"], baseline_values)
        output.append({
            "season": name,
            "available": True,
            "years_analysed": len(rows),
            "baseline_years": len(baseline_values),
            "baseline_mean_mm": round(average, 2),
            "baseline_stdev_mm": round(spread, 2),
            "coefficient_of_variation": round(spread / average, 3) if average else None,
            "latest_year": latest["year"],
            "latest_total_mm": latest["total_mm"],
            "departure_mm": round(latest["total_mm"] - average, 2),
            "departure_pct": round((latest["total_mm"] - average) / average * 100, 1) if average else None,
            "percentile_rank": rank,
            "comparison": _rank_label(rank),
            "longest_dry_spell_days": latest["longest_dry_spell_days"],
            "wet_days": latest["wet_days"],
            "mean_tmax_c": latest["mean_tmax_c"],
        })

    return {
        "available": any(item["available"] for item in output),
        "seasons": output,
        "status": "experimental",
        "crop_specific": False,
        "reason_crop_specific": (
            "No verified Nyeri crop calendar, crop distribution or crop requirement dataset is held. "
            "Seasonal rainfall and dry spells are reported; they are not converted into crop-stage "
            "stress, yield impact or planting advice."
        ),
        "other_inputs": {
            "soil_moisture": "unavailable (ERA5-Land not acquired)",
            "vegetation_condition": "unavailable (no processed NDVI/EVI)",
            "crop_calendar": "unavailable",
        },
        "note": (
            "Comparison bands are percentile ranks within the site's own baseline distribution. "
            "They describe rainfall, not crop outcomes, and are an NCI application convention."
        ),
    }


def _valid_day(year: int, month: int, day: int) -> bool:
    try:
        date(year, month, day)
        return True
    except ValueError:
        return False


def farmer_summary(assessment: dict, *, site: str) -> dict:
    """A short, non-advisory summary a farmer-facing page can render honestly."""
    if not assessment.get("available"):
        return {
            "available": False,
            "site": site,
            "text": "No seasonal rainfall assessment is available for this site.",
        }
    parts = []
    for season in assessment["seasons"]:
        if not season.get("available"):
            continue
        parts.append(
            f"{season['season']} {season['latest_year']}: {season['latest_total_mm']:.1f} mm, "
            f"{season['departure_pct']:+.1f}% against the 1991-2020 mean "
            f"({season['comparison']}), longest dry spell {season['longest_dry_spell_days']} days."
        )
    return {
        "available": True,
        "site": site,
        "text": " ".join(parts),
        "guidance": (
            "This describes rainfall at a coarse reanalysis grid cell. It is not a crop forecast. "
            "For planting, input and pest decisions, consult Nyeri County agricultural extension "
            "officers and the Kenya Meteorological Department."
        ),
        "status": "experimental",
    }
