"""Connector registry.

Source ids match `catalogue/sources.yaml`. A source without a connector is
either credential-gated or requires a manual/institutional route; the pipeline
reports that rather than pretending it ran.
"""

from __future__ import annotations

from typing import Dict, Optional, Type

from .base import BaseConnector
from .chirps import ChirpsConnector
from .copernicus_dem import CopernicusDemConnector
from .credentialed import Era5LandConnector, ImergConnector, ModisConnector
from .geoboundaries import GeoBoundariesConnector
from .nasa_power import NasaPowerConnector
from .noaa_gfs import NoaaGfsConnector
from .sentinel2_stac import Sentinel1Connector, Sentinel2Connector
from .soilgrids import SoilGridsConnector

CONNECTORS: Dict[str, Type[BaseConnector]] = {
    "geoboundaries-ken": GeoBoundariesConnector,
    "nasa-power": NasaPowerConnector,
    "copernicus-dem-glo30": CopernicusDemConnector,
    "soilgrids-v2": SoilGridsConnector,
    "sentinel-2-l2a": Sentinel2Connector,
    "sentinel-1-grd": Sentinel1Connector,
    "noaa-gfs": NoaaGfsConnector,
    "chirps-v3": ChirpsConnector,
    "era5-land": Era5LandConnector,
    "gpm-imerg": ImergConnector,
    "modis-vegetation": ModisConnector,
}


def get_connector(source_id: str) -> Optional[BaseConnector]:
    connector_class = CONNECTORS.get(source_id)
    return connector_class() if connector_class else None


def connector_ids() -> list:
    return sorted(CONNECTORS)
