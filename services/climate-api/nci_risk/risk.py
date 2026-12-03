"""Climate risk framework: hazard, exposure, vulnerability and their combination.

The framework follows the IPCC AR6 WGII risk framing: risk arises from the
interaction of a climate hazard with exposure and vulnerability. This module
implements two things and refuses a third:

1. A documented mapping from indicator values to a hazard level, using fixed
   published thresholds (SPI categories, baseline percentiles).
2. A categorical combination matrix that requires exposure and vulnerability at
   a stated level and resolution.
3. It refuses to compute a composite risk score when exposure or vulnerability
   is missing. In that case it returns `status="hazard_only"` and `risk_level=None`
   — hazard information is still useful, but it is not a risk classification.
"""

from __future__ import annotations

from typing import Optional

LEVELS = ("none", "minor", "moderate", "severe", "extreme")
LEVEL_RANK = {level: index for index, level in enumerate(LEVELS)}

METHODOLOGY = {
    "id": "ipcc-ar6-hazard-exposure-vulnerability",
    "version": "1.0",
    "framework": "IPCC AR6 WGII climate risk framework",
    "description": (
        "Risk is treated as the interaction of hazard, exposure and vulnerability. Hazard is "
        "assessed from validated climate indicators; exposure from held asset datasets; "
        "vulnerability from held socioeconomic indicators. Each component is reported "
        "separately before any combination."
    ),
    "components": ["hazard", "exposure", "vulnerability"],
    "combination_method": (
        "Categorical decision matrix. A hazard level and an exposure level select a potential "
        "impact level; a high vulnerability level raises it by one class, capped at extreme. "
        "No arithmetic score and no colour gradient are produced."
    ),
    "weighting": (
        "None. No weights are applied, because no exposure or vulnerability dataset exists to "
        "calibrate them and a weighted index would imply precision the inputs do not have."
    ),
    "normalisation": (
        "Hazard indicators are mapped with fixed published thresholds (McKee SPI bands; "
        "site-baseline percentiles). No min-max scaling across areas is used, so a hazard level "
        "does not change when another area is added."
    ),
    "spatial_resolution": (
        "Hazard: the source grid cell or point, stated per hazard. Exposure and vulnerability: "
        "whatever resolution their source datasets have. No ward-level risk layer is produced by "
        "resampling a coarse grid."
    ),
    "missing_data_treatment": (
        "If exposure or vulnerability is missing, a risk classification is not produced. The "
        "hazard level is reported as a screening result with `status=hazard_only`. Missing values "
        "are never replaced with zero or with a regional average."
    ),
    "assumptions": [
        "A hazard indicator describes the grid cell it was computed for, not an administrative area.",
        "Exposure and vulnerability are independent of the hazard value; neither is inferred from it.",
        "A hazard level is not an impact prediction.",
    ],
    "limitations": [
        "No exposure or vulnerability dataset has been acquired, so no full risk classification exists.",
        "The matrix has not been calibrated against observed impacts in Nyeri.",
        "Institutional review of the methodology is outstanding.",
    ],
    "review_status": "documented",
}

# Potential-impact matrix for the day a reviewed exposure layer exists. Rows are
# hazard levels, columns exposure levels, in LEVELS order.
IMPACT_MATRIX = {
    "none":     {"none": "none",     "minor": "none",     "moderate": "minor",    "severe": "minor",    "extreme": "moderate"},
    "minor":    {"none": "none",     "minor": "minor",    "moderate": "minor",    "severe": "moderate", "extreme": "moderate"},
    "moderate": {"none": "minor",    "minor": "minor",    "moderate": "moderate", "severe": "moderate", "extreme": "severe"},
    "severe":   {"none": "minor",    "minor": "moderate", "moderate": "severe",   "severe": "severe",   "extreme": "extreme"},
    "extreme":  {"none": "moderate", "minor": "severe",   "moderate": "severe",   "severe": "extreme",  "extreme": "extreme"},
}


def _raise(level: str, steps: int = 1) -> str:
    index = min(LEVEL_RANK[level] + steps, len(LEVELS) - 1)
    return LEVELS[index]


def spi_level(spi: Optional[float]) -> str:
    """Hazard level from SPI, using McKee et al. (1993) bands."""
    if spi is None:
        return "none"
    if spi <= -2.00:
        return "severe"
    if spi <= -1.50:
        return "moderate"
    if spi <= -1.00:
        return "minor"
    return "none"


def percentile_level(exceedance: bool) -> str:
    """A single percentile exceedance is a low-level hazard signal, not a disaster class."""
    return "minor" if exceedance else "none"


def dry_spell_level(days: Optional[int], *, threshold_days: int = 14) -> str:
    if days is None or days < threshold_days:
        return "none"
    if days >= 2 * threshold_days:
        return "moderate"
    return "minor"


def combine(
    hazard_level: str,
    *,
    exposure_level: Optional[str] = None,
    vulnerability_level: Optional[str] = None,
    exposure_source: Optional[str] = None,
    vulnerability_source: Optional[str] = None,
) -> dict:
    """Combine components, or explain precisely why no risk class is produced."""
    if hazard_level not in LEVELS:
        raise ValueError(f"unknown hazard level {hazard_level!r}")
    for name, value in (("exposure", exposure_level), ("vulnerability", vulnerability_level)):
        if value is not None and value not in LEVELS:
            raise ValueError(f"unknown {name} level {value!r}")

    missing = []
    if exposure_level is None:
        missing.append("exposure")
    if vulnerability_level is None:
        missing.append("vulnerability")

    if missing:
        return {
            "methodology": METHODOLOGY["id"],
            "methodology_version": METHODOLOGY["version"],
            "status": "hazard_only",
            "hazard_level": hazard_level,
            "exposure_level": exposure_level,
            "vulnerability_level": vulnerability_level,
            "risk_level": None,
            "reason": (
                "A risk classification requires hazard, exposure and vulnerability. "
                f"Missing: {', '.join(missing)}. The hazard level is reported as a screening "
                "result and is not a risk class or an impact prediction."
            ),
            "missing_components": missing,
        }

    impact = IMPACT_MATRIX[hazard_level][exposure_level]  # type: ignore[index]
    risk_level = _raise(impact) if vulnerability_level == "extreme" else impact
    return {
        "methodology": METHODOLOGY["id"],
        "methodology_version": METHODOLOGY["version"],
        "status": "risk_assessed",
        "hazard_level": hazard_level,
        "exposure_level": exposure_level,
        "vulnerability_level": vulnerability_level,
        "risk_level": risk_level,
        "potential_impact": impact,
        "exposure_source": exposure_source,
        "vulnerability_source": vulnerability_source,
        "reason": None,
        "missing_components": [],
    }


def methodology_record() -> dict:
    return dict(METHODOLOGY)
