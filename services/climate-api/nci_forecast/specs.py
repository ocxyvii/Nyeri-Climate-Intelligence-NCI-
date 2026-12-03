"""Forecast model registry.

Every entry names a real model reachable through the Open-Meteo forecast API.
Open-Meteo is the access route, not the model author: the provider of the model
is named separately and its licence recorded, so an NCI forecast can always say
which model produced it.

KMD is deliberately absent. NCI holds no feed, API key or formal agreement for
Kenya Meteorological Department forecasts, so no KMD product is registered and
none is imitated. The `/forecast/models` endpoint reports that gap explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class ModelSpec:
    model_key: str
    product_slug: str
    product_name: str
    model_name: str
    model_version: str
    api_model: str
    provider_slug: str
    provider_name: str
    provider_website: str
    resolution: str
    temporal: str
    licence: str
    attribution: str
    run_cadence: str
    notes: str = ""


MODELS: Tuple[ModelSpec, ...] = (
    ModelSpec(
        model_key="ecmwf_ifs",
        product_slug="open-meteo-ecmwf-ifs",
        product_name="ECMWF IFS forecast (via Open-Meteo)",
        model_name="ECMWF Integrated Forecasting System",
        model_version="IFS 0.25° (ecmwf_ifs025, Open-Meteo distribution)",
        api_model="ecmwf_ifs025",
        provider_slug="open-meteo",
        provider_name="Open-Meteo",
        provider_website="https://open-meteo.com/",
        resolution="0.25° global grid (≈28 km); point sample at a constituency centroid",
        temporal="hourly to 72 h, daily to 7 days",
        licence="ECMWF member-state data via Open-Meteo; Open-Meteo API terms, CC BY 4.0",
        attribution="ECMWF IFS via Open-Meteo",
        run_cadence="IFS cycles at 00/06/12/18 UTC; Open-Meteo serves the latest available",
    ),
    ModelSpec(
        model_key="ecmwf_aifs",
        product_slug="open-meteo-ecmwf-aifs",
        product_name="ECMWF AIFS forecast (via Open-Meteo)",
        model_name="ECMWF Artificial Intelligence Forecasting System",
        model_version="AIFS 0.25° (ecmwf_aifs025, Open-Meteo distribution)",
        api_model="ecmwf_aifs025",
        provider_slug="open-meteo",
        provider_name="Open-Meteo",
        provider_website="https://open-meteo.com/",
        resolution="0.25° global grid (≈28 km); point sample at a constituency centroid",
        temporal="hourly to 72 h, daily to 7 days",
        licence="ECMWF AIFS via Open-Meteo; Open-Meteo API terms, CC BY 4.0",
        attribution="ECMWF AIFS via Open-Meteo",
        run_cadence="AIFS cycles at 00/06/12/18 UTC; Open-Meteo serves the latest available",
        notes=(
            "Machine-learning forecast. Treated as an independent model for comparison, "
            "not as a replacement for the physical IFS run."
        ),
    ),
    ModelSpec(
        model_key="noaa_gfs",
        product_slug="open-meteo-noaa-gfs",
        product_name="NOAA GFS forecast (via Open-Meteo)",
        model_name="NOAA Global Forecast System",
        model_version="GFS 0.25° seamless (gfs_seamless, Open-Meteo distribution)",
        api_model="gfs_seamless",
        provider_slug="open-meteo",
        provider_name="Open-Meteo",
        provider_website="https://open-meteo.com/",
        resolution="0.25° global grid (≈28 km); point sample at a constituency centroid",
        temporal="hourly to 72 h, daily to 7 days",
        licence="NOAA GFS is US Government open data; Open-Meteo API terms, CC BY 4.0",
        attribution="NOAA GFS via Open-Meteo",
        run_cadence="GFS cycles every 6 hours; Open-Meteo serves the latest available",
    ),
    ModelSpec(
        model_key="open_meteo_best_match",
        product_slug="open-meteo-forecast",
        product_name="Open-Meteo best-match forecast",
        model_name="Open-Meteo best_match (provider selection per variable)",
        model_version="best_match",
        api_model="best_match",
        provider_slug="open-meteo",
        provider_name="Open-Meteo",
        provider_website="https://open-meteo.com/",
        resolution="model-dependent, typically ≈11 km; point sample at a constituency centroid",
        temporal="hourly to 72 h, daily to 7 days",
        licence="Open-Meteo data CC BY 4.0",
        attribution="Weather data by Open-Meteo.com",
        run_cadence="hourly refresh",
        notes=(
            "A provider-selected blend, not a single identifiable model. It is compared "
            "for context and never used as the deciding model."
        ),
    ),
)

MODELS_BY_KEY: Dict[str, ModelSpec] = {spec.model_key: spec for spec in MODELS}
MODELS_BY_PRODUCT: Dict[str, ModelSpec] = {spec.product_slug: spec for spec in MODELS}

# Models that may drive a detection rule. best_match is excluded from
# threshold decisions because its underlying model can change between runs,
# which would make a threshold crossing unattributable.
DETECTION_MODELS = ("ecmwf_ifs", "ecmwf_aifs", "noaa_gfs")

KMD_STATUS = {
    "registered": False,
    "reason": (
        "NCI holds no KMD feed, API credential or formal data-sharing agreement. No KMD "
        "forecast is ingested, reproduced or imitated. Consult KMD directly for official "
        "forecasts and warnings."
    ),
}
