"""Settings and provider identities for live synchronisation.

Every provider entry names its real product, licence and native resolution.
These values are written into the database and shown in the UI; they are not
decorative labels.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Tuple

DEFAULT_USER_AGENT = (
    "NCI-Live/1.0 (OmniTrust Africa climate intelligence; contact: data@omnitrust.africa)"
)


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    database_url: str
    http_timeout: float
    http_retries: int
    user_agent: str
    cache_dir: Path
    open_meteo_model: str
    county_code: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=_env("NCI_DATABASE_URL") or _env("DATABASE_URL"),
            http_timeout=float(_env("NCI_LIVE_HTTP_TIMEOUT", "45") or 45),
            http_retries=int(_env("NCI_LIVE_HTTP_RETRIES", "3") or 3),
            user_agent=_env("NCI_USER_AGENT") or DEFAULT_USER_AGENT,
            cache_dir=Path(_env("NCI_LIVE_CACHE", "data/live-cache") or "data/live-cache"),
            open_meteo_model=_env("NCI_OPEN_METEO_MODEL", "best_match"),
            county_code=_env("NCI_COUNTY_CODE", "019"),
        )

    def require_database(self) -> str:
        if not self.database_url:
            raise RuntimeError(
                "NCI_DATABASE_URL is not set. The live worker records every value and "
                "job in PostgreSQL; without a database nothing can be stored."
            )
        return self.database_url


def load_settings() -> Settings:
    return Settings.from_env()


@dataclass(frozen=True)
class ProviderSpec:
    """Identity of a provider product.

    `kind` decides which parser writes the payload: `forecast` products also
    create a forecast run, `observation` products only write point values.
    """

    provider_slug: str
    provider_name: str
    provider_website: str
    product_slug: str
    product_name: str
    model_name: str
    variables: Tuple[str, ...]
    temporal_resolution: str
    spatial_resolution: str
    licence: str
    attribution: str
    kind: str
    access_class: str
    geographic_coverage: str
    freshness_minutes: Dict[str, int]


PROVIDERS: Dict[str, ProviderSpec] = {
    "open-meteo": ProviderSpec(
        provider_slug="open-meteo",
        provider_name="Open-Meteo",
        provider_website="https://open-meteo.com/",
        product_slug="open-meteo-forecast",
        product_name="Open-Meteo numerical weather forecast",
        model_name="best_match (ECMWF IFS / ICON selection by Open-Meteo)",
        variables=(
            "temperature_2m",
            "relative_humidity_2m",
            "dew_point_2m",
            "precipitation",
            "precipitation_probability",
            "cloud_cover",
            "surface_pressure",
            "uv_index",
            "wind_speed_10m",
            "wind_direction_10m",
            "wind_gusts_10m",
            "soil_moisture_0_to_10cm",
            "et0_fao_evapotranspiration",
            "weather_code",
        ),
        temporal_resolution=(
            "hourly, 72 h horizon; daily aggregates 7 days, including UV index and surface pressure"
        ),
        spatial_resolution="model grid (≈11 km ECMWF IFS / ≈11 km ICON); values are grid-cell, not station",
        licence="Open-Meteo data CC BY 4.0; API free for non-commercial use under Open-Meteo terms",
        attribution="Weather data by Open-Meteo.com (CC BY 4.0)",
        kind="forecast",
        access_class="public_api",
        geographic_coverage=(
            "Nyeri County, Kenya: six verified constituency centroids (county and constituency "
            "levels). Values describe the provider grid cell, not every point in the unit."
        ),
        # A forecast run is issued hourly; beyond three hours the last good run
        # is described as delayed rather than fresh.
        freshness_minutes={"recent": 90, "delayed": 180, "stale": 720},
    ),
    "nasa-power": ProviderSpec(
        provider_slug="nasa-power",
        provider_name="NASA POWER",
        provider_website="https://power.larc.nasa.gov/",
        product_slug="nasa-power-daily",
        product_name="NASA POWER daily point meteorology",
        model_name="MERRA-2 reanalysis",
        variables=(
            "T2M",
            "T2M_MAX",
            "T2M_MIN",
            "PRECTOTCORR",
            "RH2M",
            "WS2M",
        ),
        temporal_resolution="daily",
        spatial_resolution="MERRA-2 grid cell (0.5° × 0.625°); a point sample, not a station reading",
        licence="NASA open data; attribution requested, no warranty",
        attribution="NASA POWER (NASA Langley Research Center)",
        kind="observation",
        access_class="public_api",
        geographic_coverage=(
            "Nyeri County, Kenya: the same six verified constituency centroids. MERRA-2 "
            "0.5° × 0.625° grid cells; a point sample, not a station reading."
        ),
        # POWER publishes daily values with a latency of several days.
        freshness_minutes={"recent": 60 * 36, "delayed": 60 * 72, "stale": 60 * 24 * 10},
    ),
}

PRODUCT_TO_PROVIDER = {spec.product_slug: slug for slug, spec in PROVIDERS.items()}
