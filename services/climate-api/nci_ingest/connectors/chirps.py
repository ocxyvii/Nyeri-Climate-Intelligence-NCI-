"""CHIRPS v3 monthly rainfall (Africa domain).

Access was verified as documented but the data host was unreachable from the
build environment (TCP timeout to data.chc.ucsb.edu). The connector is therefore
implemented and unit-tested with mocked responses, and is expected to fail with a
recorded, explicit error until the host is reachable from the deployment network.

CHIRPS is a satellite-gauge rainfall estimate at 0.05 degrees. It is not a
station observation and its skill at daily and sub-county scale is limited.
"""

from __future__ import annotations

from calendar import monthrange
from datetime import date
from typing import Any, Dict, List, Tuple

from ..types import Check, ConnectorResult, DatasetSpec, FetchedFile, ProviderSpec
from .base import BaseConnector, ConnectorContext

BASE = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/africa/tifs"
DEFAULT_MONTHS = [(2024, 1), (2024, 2), (2024, 3), (2024, 4), (2024, 5), (2024, 6)]


def _filename(year: int, month: int) -> str:
    return f"chirps-v3.0.{year}.{month:02d}.tif"


def _url(year: int, month: int) -> str:
    return f"{BASE}/{_filename(year, month)}"


class ChirpsConnector(BaseConnector):
    source_id = "chirps-v3"

    def months(self, spec: Any) -> List[Tuple[int, int]]:
        configured = spec.extra.get("months")
        if not configured:
            return DEFAULT_MONTHS
        return [(int(year), int(month)) for year, month in configured]

    def fetch(self, context: ConnectorContext) -> ConnectorResult:
        files: List[FetchedFile] = []
        checks: List[Check] = []
        periods: List[Dict[str, Any]] = []

        for year, month in self.months(context.spec):
            url = _url(year, month)
            files.append(self.download(context, url, _filename(year, month), layer="raw"))
            last_day = monthrange(year, month)[1]
            periods.append(
                {
                    "start": date(year, month, 1).isoformat(),
                    "end": date(year, month, last_day).isoformat(),
                    "file": _filename(year, month),
                }
            )

        try:
            import rasterio  # noqa: PLC0415

            with rasterio.open(context.workdir / _filename(*self.months(context.spec)[0])) as dataset:
                bounds = [round(value, 4) for value in dataset.bounds]
                checks.append(
                    Check(
                        "raster.metadata",
                        "pass",
                        "CHIRPS GeoTIFF opens with georeferencing",
                        {"crs": str(dataset.crs), "bounds": bounds, "res": list(dataset.res)},
                    )
                )
                checks.append(
                    Check(
                        "coverage.spatial",
                        "pass" if bounds[0] <= 36.6 and bounds[2] >= 37.3 else "warning",
                        "Africa domain covers the Nyeri window",
                        {"bounds": bounds},
                    )
                )
        except Exception as exc:  # noqa: BLE001
            checks.append(Check("raster.metadata", "fail", f"cannot read CHIRPS raster: {exc}"))

        checks.append(
            Check(
                "scientific.product_identity",
                "warning",
                "CHIRPS is a satellite-gauge estimate, not a station observation; "
                "preliminary and final products are not interchangeable",
                {"product": "CHIRPS v3.0 monthly, Africa domain, final"},
            )
        )

        return ConnectorResult(
            provider=self._provider(),
            dataset=self._dataset(),
            version_label="v3.0",
            files=files,
            variables=[
                {"name": "precipitation", "unit": "mm/month", "description": "Monthly rainfall total"},
            ],
            temporal={
                "start": periods[0]["start"] if periods else None,
                "end": periods[-1]["end"] if periods else None,
                "resolution": "monthly",
                "months": periods,
            },
            spatial={
                "bbox": [20.0, -40.0, 55.0, 40.0],
                "crs": "EPSG:4326",
                "resolution": "0.05 degrees (~5.5 km)",
                "coverage_note": "Africa domain file; Nyeri is a small subset of each raster.",
            },
            checks=checks,
            warnings=[
                "CHIRPS is a satellite-gauge estimate. It must not be presented as a station measurement."
            ],
            processing={"connector": "chirps", "domain": "africa", "product": "final"},
            parameters={"months": [f"{year}-{month:02d}" for year, month in self.months(context.spec)]},
        )

    def _provider(self) -> ProviderSpec:
        return ProviderSpec(
            slug="chc-ucsb",
            name="Climate Hazards Center, UC Santa Barbara",
            organisation_type="research_centre",
            website_url="https://www.chc.ucsb.edu/data/chirps3",
            licence_url="https://www.chc.ucsb.edu/data/chirps",
            access_notes="Public archive. Attribution and citation of the CHIRPS v3 dataset required.",
        )

    def _dataset(self) -> DatasetSpec:
        return DatasetSpec(
            slug="chirps-v3-monthly-africa",
            name="CHIRPS v3 monthly rainfall (Africa domain)",
            summary="0.05 degree monthly satellite-gauge rainfall totals for the Africa domain.",
            product_type="satellite_estimate",
            licence="Public research data; CHIRPS citation and attribution required",
            access_url=BASE,
            temporal_resolution="monthly",
            spatial_resolution="0.05 degrees (~5.5 km)",
            crs="EPSG:4326",
            provenance_notes="CHIRPS v3.0 final monthly, Africa domain.",
        )
