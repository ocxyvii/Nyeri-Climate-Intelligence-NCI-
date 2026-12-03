"""Drought monitoring: classification, persistence and escalation evidence.

The module uses the Stage 5 SPI series. It classifies with fixed McKee et al.
bands, counts how many consecutive months the deficit has persisted, and
recommends a monitoring status. It does not declare agricultural or hydrological
drought, and it never produces an `emergency`.

SPI is precipitation-only and experimental in NCI: every output says so.
"""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional, Sequence

MCKEE_CATEGORIES = (
    (2.00, "extremely wet"),
    (1.50, "severely wet"),
    (1.00, "moderately wet"),
 (-float("inf"), None),
)

DROUGHT_BANDS = (
    (-2.00, "extremely dry"),
    (-1.50, "severely dry"),
    (-1.00, "moderately dry"),
)


def classify_spi(spi: Optional[float]) -> str:
    """McKee et al. (1993) category label for an SPI value."""
    if spi is None:
        return "not available"
    if spi <= -2.00:
        return "extremely dry"
    if spi <= -1.50:
        return "severely dry"
    if spi <= -1.00:
        return "moderately dry"
    if spi < 1.00:
        return "near normal"
    if spi < 1.50:
        return "moderately wet"
    if spi < 2.00:
        return "severely wet"
    return "extremely wet"


def _month_index(label: str) -> Optional[int]:
    try:
        year, month = (int(part) for part in label.split("-")[:2])
    except (ValueError, TypeError):
        return None
    if not 1 <= month <= 12:
        return None
    return year * 12 + (month - 1)


def persistence(values: Sequence[dict], *, threshold: float = -1.0) -> dict:
    """Consecutive months at or below `threshold`, ending at the latest value.

    `values` is ordered oldest to newest and must be monthly. A gap ends the
    run: persistence is not inferred across a missing month.
    """
    usable = [row for row in values if row.get("value") is not None and _month_index(row["period"]) is not None]
    if not usable:
        return {"months": 0, "start": None, "end": None, "severity": None, "complete": True}

    count = 0
    start_label = None
    severity = None
    previous_index = None
    for row in reversed(usable):
        index = _month_index(row["period"])
        if index is None:
            break
        if previous_index is not None and previous_index - index != 1:
            break
        if row["value"] > threshold:
            break
        count += 1
        start_label = row["period"]
        severity = row["value"] if severity is None else min(severity, row["value"])
        previous_index = index

    return {
        "months": count,
        "start": start_label,
        "end": usable[-1]["period"] if count else None,
        "severity": None if severity is None else round(severity, 3),
        "complete": True,
    }


def assess(
    site: str,
    series: Dict[int, Sequence[dict]],
    *,
    latest_period: Optional[str] = None,
) -> dict:
    """Build one drought-monitoring record from stored SPI series by scale."""
    def latest(scale: int) -> Optional[dict]:
        rows = [row for row in series.get(scale, []) if row.get("value") is not None]
        return rows[-1] if rows else None

    spi3 = latest(3)
    spi6 = latest(6)
    spi12 = latest(12)
    period = latest_period or (spi3 or spi6 or spi12 or {}).get("period")
    if period is None:
        return {
            "site": site,
            "period": None,
            "available": False,
            "reason": "No SPI value is stored for this site, so no drought status can be stated.",
        }

    spi3_rows = [row for row in series.get(3, []) if row.get("value") is not None]
    run = persistence(spi3_rows)
    spi3_value = spi3["value"] if spi3 else None
    change = None
    if len(spi3_rows) >= 4:
        change = round(spi3_rows[-1]["value"] - spi3_rows[-4]["value"], 3)

    status = "normal"
    reasons: List[str] = []
    if spi3_value is not None and spi3_value <= -1.0:
        status = "watch"
        reasons.append(f"SPI-3 {spi3_value:.2f} is at or below the -1.00 moderate-dry band")
    if (spi3_value is not None and spi3_value <= -1.5) or run["months"] >= 3:
        status = "warning"
        if spi3_value is not None and spi3_value <= -1.5:
            reasons.append("SPI-3 is at or below -1.50")
        if run["months"] >= 3:
            reasons.append(f"the deficit has persisted for {run['months']} consecutive months")
    long_term = spi12["value"] if spi12 else None
    if long_term is not None and long_term <= -2.0:
        status = "warning"
        reasons.append("SPI-12 is at or below -2.00")
    if not reasons:
        reasons.append("no SPI scale is inside a documented dry band")

    return {
        "site": site,
        "period": period,
        "available": True,
        "spi": {3: spi3_value, 6: spi6["value"] if spi6 else None, 12: long_term},
        "classes": {
            3: classify_spi(spi3_value),
            6: classify_spi(spi6["value"] if spi6 else None),
            12: classify_spi(long_term),
        },
        "drought_class": classify_spi(spi3_value),
        "persistence": run,
        "change_3m": change,
        "status": status,
        "reasons": reasons,
        "review_required": True,
        "meteorological_only": True,
        "agricultural_status": "not_assessed",
        "agricultural_reason": (
            "Agricultural drought requires soil moisture, vegetation condition and a verified crop "
            "calendar. None is available, so SPI is not translated into an agricultural impact."
        ),
        "hydrological_status": "not_assessed",
        "hydrological_reason": (
            "No streamflow, groundwater or reservoir data exists, so hydrological drought is not assessed."
        ),
        "confidence": "limited",
        "confidence_reason": (
            "SPI is fitted to a coarse reanalysis grid cell, is experimental, and has not been validated "
            "against an operational SPI product or gauge observations."
        ),
        "evidence": {
            "input": "Stage 5 SPI-3/6/12 from NASA POWER daily rainfall",
            "baseline": "1991-2020",
            "threshold_source": "McKee, Doesken & Kleist (1993)",
            "spi_detail": {scale: (row or {}).get("detail") for scale, row in ((3, spi3), (6, spi6), (12, spi12))},
        },
        "note": "A monitoring status, not an official drought declaration and not an impact assessment.",
    }
