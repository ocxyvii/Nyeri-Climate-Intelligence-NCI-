"""NOAA GFS 0.25 degree subset via NOMADS.

Acquired as a forecast reference product: global NWP output, not a locally
validated Nyeri forecast. Only a small subregion filter is requested so the
download stays in the kilobyte range.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import rasterio

from ..http import DownloadError
from ..types import Check, ConnectorResult, DatasetSpec, FetchedFile, ProviderSpec
from .base import BaseConnector, ConnectorContext

NOMADS = "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl"
LEFT, RIGHT, TOP, BOTTOM = 36.5, 37.4, 0.1, -0.7


def _url(day: str, cycle: str, forecast_hour: str) -> str:
    return (
        f"{NOMADS}?file=gfs.t{cycle}z.pgrb2.0p25.f{forecast_hour}"
        "&var_TMP=on&var_RH=on&var_PRES=on"
        "&lev_2_m_above_ground=on&lev_surface=on&subregion="
        f"&leftlon={LEFT}&rightlon={RIGHT}&toplat={TOP}&bottomlat={BOTTOM}"
        f"&dir=%2Fgfs.{day}%2F{cycle}%2Fatmos"
    )


class NoaaGfsConnector(BaseConnector):
    source_id = "noaa-gfs"

    def fetch(self, context: ConnectorContext) -> ConnectorResult:
        files: List[FetchedFile] = []
        checks: List[Check] = []
        now = datetime.now(timezone.utc)
        used = None
        last_error = None

        for offset in range(0, 3):
            day = (now - timedelta(days=offset)).strftime("%Y%m%d")
            candidate = (day, "00", "000")
            url = _url(*candidate)
            try:
                files.append(
                    self.download(context, url, f"gfs-0p25-{day}-00z-f000.grib2", layer="raw")
                )
                used = candidate
                break
            except DownloadError as exc:
                last_error = exc
                continue

        if used is None:
            raise RuntimeError(f"no GFS cycle available from NOMADS: {last_error}")

        path = context.workdir / f"gfs-0p25-{used[0]}-00z-f000.grib2"
        try:
            with rasterio.open(path) as dataset:
                checks.append(
                    Check(
                        "grib.readable",
                        "pass",
                        "GRIB subset opens with georeferencing",
                        {
                            "driver": dataset.driver,
                            "size": [dataset.width, dataset.height],
                            "bounds": [round(value, 4) for value in dataset.bounds],
                            "bands": dataset.count,
                        },
                    )
                )
                covers = (
                    dataset.bounds.left <= 37.0
                    and dataset.bounds.right >= 36.7
                    and dataset.bounds.top >= -0.6
                    and dataset.bounds.bottom <= -0.1
                )
                checks.append(
                    Check(
                        "grib.covers_nyeri",
                        "pass" if covers else "warning",
                        "subset geometry intersects the Nyeri window",
                        {"bounds": [round(value, 4) for value in dataset.bounds]},
                    )
                )
        except Exception as exc:  # noqa: BLE001
            checks.append(Check("grib.readable", "fail", f"cannot open GRIB subset: {exc}"))

        checks.append(
            Check(
                "product.status",
                "warning",
                "Global NWP reference output; not an NCI forecast and not validated for Nyeri",
                {"model": "GFS 0.25 degree", "cycle": f"{used[0]} 00z", "forecast_hour": 0},
            )
        )

        return ConnectorResult(
            provider=self._provider(),
            dataset=self._dataset(),
            version_label=f"gfs-{used[0]}-00z",
            files=files,
            variables=[
                {"name": "temperature_2m", "unit": "K (GRIB native)", "description": "TMP at 2 m above ground"},
                {"name": "relative_humidity_2m", "unit": "%", "description": "RH at 2 m above ground"},
                {"name": "surface_pressure", "unit": "Pa", "description": "PRES at surface"},
            ],
            temporal={
                "start": f"{used[0][:4]}-{used[0][4:6]}-{used[0][6:8]}",
                "end": f"{used[0][:4]}-{used[0][4:6]}-{used[0][6:8]}",
                "resolution": "analysis (forecast hour 000)",
                "note": "Single cycle analysis field; forecast hours not acquired in Stage 02.",
            },
            spatial={
                "bbox": [LEFT, BOTTOM, RIGHT, TOP],
                "crs": "EPSG:4326",
                "resolution": "0.25 degrees",
                "coverage_note": "NOMADS subregion filter around Nyeri; not a local downscaled product.",
            },
            checks=checks,
            warnings=[
                "GFS is a global model. Its grid cells are far larger than a ward and it is not "
                "validated against Nyeri observations."
            ],
            processing={
                "connector": "noaa_gfs",
                "subset": {"left": LEFT, "right": RIGHT, "top": TOP, "bottom": BOTTOM},
                "decoding": "GDAL GRIB driver; meteorological decoding pipeline is Stage 09 work",
            },
            parameters={"cycle": f"{used[0]} 00z", "forecast_hour": "000"},
        )

    def _provider(self) -> ProviderSpec:
        return ProviderSpec(
            slug="noaa-ncep",
            name="NOAA National Centers for Environmental Prediction",
            organisation_type="government_agency",
            website_url="https://www.ncep.noaa.gov",
            licence_url="https://www.weather.gov/disclaimer",
            access_notes="Open NOMADS access; no key required. Fair-use limits apply.",
        )

    def _dataset(self) -> DatasetSpec:
        return DatasetSpec(
            slug="noaa-gfs-subset",
            name="NOAA GFS 0.25 degree subset (Nyeri window)",
            summary="Single-cycle GFS analysis subset retained as a forecast reference product.",
            product_type="numerical_weather_prediction",
            licence="US Government open data (NOAA); no endorsement implied",
            access_url=NOMADS,
            temporal_resolution="6-hourly cycles (only f000 acquired)",
            spatial_resolution="0.25 degrees",
            crs="EPSG:4326",
            provenance_notes="NOMADS subregion filter; global model output, not locally validated.",
        )
