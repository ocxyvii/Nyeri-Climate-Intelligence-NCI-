"""Connectors for sources that require credentials NCI does not hold.

These exist so that attempting the source produces a precise, recorded failure
instead of a silent skip or an invented success. Each documents the exact access
route that must be completed.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

from ..types import Check, ConnectorResult, DatasetSpec, ProviderSpec
from .base import AccessBlocked, BaseConnector, ConnectorContext


class Era5LandConnector(BaseConnector):
    source_id = "era5-land"

    def fetch(self, context: ConnectorContext) -> ConnectorResult:
        token = os.environ.get("CDSAPI_TOKEN", "").strip()
        if not token:
            raise AccessBlocked(
                "ERA5-Land requires a Copernicus Climate Data Store account and accepted "
                "licence. Create an account at https://cds.climate.copernicus.eu, accept the "
                "dataset terms, and set CDSAPI_TOKEN in the worker environment. No request was "
                "made and no data was acquired."
            )
        raise AccessBlocked(
            "CDS token is present but live CDS retrieval is deliberately not executed by this "
            "build: the retrieval request has not been validated against the live API. Validate "
            "it in a controlled run before enabling scheduled acquisition."
        )

    def request_preview(self) -> Dict[str, Any]:
        """The documented CDS request shape, exposed for review and tests."""
        return {
            "dataset": "reanalysis-era5-land",
            "request": {
                "variable": [
                    "2m_temperature",
                    "total_precipitation",
                    "volumetric_soil_water_layer_1",
                    "surface_net_solar_radiation",
                ],
                "year": ["2020"],
                "month": ["01"],
                "day": ["01"],
                "time": ["00:00"],
                "area": [0.05, 36.60, -0.65, 37.31],  # N, W, S, E
                "format": "netcdf",
            },
        }

    def _dataset(self) -> DatasetSpec:
        return DatasetSpec(
            slug="era5-land",
            name="ERA5-Land hourly reanalysis (Nyeri extraction)",
            summary="Hourly land-surface reanalysis, spatially restricted to the Nyeri window.",
            product_type="reanalysis",
            licence="Copernicus licence; attribution required",
            access_url="https://cds.climate.copernicus.eu",
            temporal_resolution="hourly",
            spatial_resolution="0.1 degrees (~9 km)",
            crs="EPSG:4326",
            provenance_notes="Not acquired: CDS credentials unavailable.",
        )


class ImergConnector(BaseConnector):
    source_id = "gpm-imerg"

    def fetch(self, context: ConnectorContext) -> ConnectorResult:
        if not os.environ.get("EARTHDATA_USERNAME"):
            raise AccessBlocked(
                "GPM IMERG requires a NASA Earthdata Login and GES DISC authorisation. "
                "Register at https://urs.earthdata.nasa.gov, authorise the GES DISC application, "
                "and set EARTHDATA_USERNAME/EARTHDATA_PASSWORD in the worker environment. "
                "No request was made and no data was acquired."
            )
        raise AccessBlocked(
            "Earthdata credentials are present but IMERG retrieval is not enabled in this build; "
            "the GES DISC subset request must be validated before scheduled use."
        )

    def _dataset(self) -> DatasetSpec:
        return DatasetSpec(
            slug="gpm-imerg",
            name="GPM IMERG precipitation (Nyeri subset)",
            summary="Half-hourly and daily satellite precipitation estimates.",
            product_type="satellite_estimate",
            licence="NASA open data; Earthdata terms apply",
            access_url="https://gpm.nasa.gov/data/imerg",
            temporal_resolution="30 minutes / daily",
            spatial_resolution="0.1 degrees",
            crs="EPSG:4326",
            provenance_notes="Not acquired: Earthdata credentials unavailable.",
        )


class ModisConnector(BaseConnector):
    source_id = "modis-vegetation"

    def fetch(self, context: ConnectorContext) -> ConnectorResult:
        if not os.environ.get("EARTHDATA_USERNAME"):
            raise AccessBlocked(
                "MODIS products require NASA Earthdata Login and LP DAAC access. "
                "Register at https://urs.earthdata.nasa.gov and set EARTHDATA_USERNAME/"
                "EARTHDATA_PASSWORD. No request was made."
            )
        raise AccessBlocked("MODIS retrieval is not enabled in this build.")

    def _dataset(self) -> DatasetSpec:
        return DatasetSpec(
            slug="modis-mod13q1",
            name="MODIS MOD13Q1 vegetation indices",
            summary="16-day 250 m NDVI/EVI for vegetation condition monitoring.",
            product_type="satellite_estimate",
            licence="NASA open data; Earthdata terms apply",
            access_url="https://lpdaac.usgs.gov/products/mod13q1v061/",
            temporal_resolution="16 days",
            spatial_resolution="250 m",
            crs="EPSG:4326",
            provenance_notes="Not acquired: Earthdata credentials unavailable.",
        )
