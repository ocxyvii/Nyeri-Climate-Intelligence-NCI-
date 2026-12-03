"""Long-term climate projection framework.

No projection dataset is held. This module registers the sources a defensible
projection layer would need and returns an explicit unavailable state. It does
not resample a coarse model to wards, select a single model, or present a
scenario as a certain future.

Observed historical analysis (Stage 5) is not a projection, and nothing here is
a seasonal forecast.
"""

from __future__ import annotations

from typing import List

SOURCES: List[dict] = [
    {
        "id": "cmip6-esgf",
        "provider": "WCRP / ESGF",
        "product": "CMIP6 global climate models",
        "model": "multi-model ensemble",
        "scenario": "SSP1-2.6, SSP2-4.5, SSP5-8.5",
        "reference_period": "1995-2014",
        "projection_period": "2021-2100",
        "variable": "pr, tas, tasmax, tasmin",
        "spatial_resolution": "~100-250 km native",
        "downscaling_method": "none held",
        "bias_correction_method": "none held",
        "ensemble_members": None,
        "status": "not_acquired",
        "limitations": [
            "Not acquired.",
            "Native resolution is far coarser than a ward; no fine-scale projection may be produced by resampling.",
            "A multi-model ensemble with spread is required; one model would not be presented alone.",
        ],
    },
    {
        "id": "cordex-africa",
        "provider": "CORDEX",
        "product": "CORDEX-Africa regional downscaling",
        "model": "regional climate model ensemble",
        "scenario": "RCP2.6, RCP4.5, RCP8.5 (CORDEX-CORE also SSPs)",
        "reference_period": "1981-2010",
        "projection_period": "2021-2100",
        "variable": "pr, tas, tasmax, tasmin",
        "spatial_resolution": "~25-50 km",
        "downscaling_method": "regional climate model",
        "bias_correction_method": "varies by product; none applied by NCI",
        "ensemble_members": None,
        "status": "not_acquired",
        "limitations": [
            "Not acquired.",
            "Regional-model bias over complex highland terrain must be assessed before any local statement.",
        ],
    },
]


def sources() -> List[dict]:
    return [dict(item) for item in SOURCES]


def status() -> dict:
    return {
        "available": False,
        "sources_held": [item["id"] for item in SOURCES if item["status"] == "acquired"],
        "reason": (
            "No CMIP6 or CORDEX projection data is held. No projection value, trend or scenario "
            "statement is produced, and no coarse model has been resampled to Nyeri wards."
        ),
        "requirements": [
            "Acquire a multi-model ensemble for at least two SSPs with documented provenance.",
            "Assess model bias over Nyeri using the observed record before any local projection.",
            "Report ensemble spread and the reference period explicitly.",
            "Keep projections visually and textually separate from observations and forecasts.",
        ],
        "distinction": {
            "historical_analysis": "Stage 5 indicators, observed 1991-2025 record",
            "weather_forecast": "not available (GFS f000 analysis only)",
            "nci_prediction": "experimental one-month statistical models",
            "climate_projection": "not available",
        },
    }
