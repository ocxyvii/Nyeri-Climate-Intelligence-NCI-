"""ISRIC SoilGrids 2.0 via OGC WCS.

Small GeoTIFF coverages are requested for the Nyeri window rather than the global
maps. SoilGrids values are model predictions at 250 m with stated uncertainty,
not field measurements. The WCS DescribeCoverage document is stored alongside the
rasters because the integer scaling of each property must be confirmed from the
coverage metadata before any conversion is applied.
"""

from __future__ import annotations

from typing import Any, Dict, List

import rasterio

from ..types import Check, ConnectorResult, DatasetSpec, FetchedFile, ProviderSpec
from .base import BaseConnector, ConnectorContext

WCS = "https://maps.isric.org/mapserv"
WEST, SOUTH, EAST, NORTH = 36.60, -0.65, 37.31, 0.01

COVERAGES = [
    ("clay", "clay", "clay_0-5cm_mean", "0-5cm", "clay content"),
    ("clay", "clay", "clay_5-15cm_mean", "5-15cm", "clay content"),
    ("phh2o", "phh2o", "phh2o_0-5cm_mean", "0-5cm", "soil pH in water"),
    ("phh2o", "phh2o", "phh2o_5-15cm_mean", "5-15cm", "soil pH in water"),
    ("soc", "soc", "soc_0-5cm_mean", "0-5cm", "soil organic carbon"),
    ("soc", "soc", "soc_5-15cm_mean", "5-15cm", "soil organic carbon"),
]

# Documented SoilGrids conventions for the integer WCS output. Recorded as a
# review item rather than applied, because the conversion must be confirmed from
# DescribeCoverage before scientific use.
DOCUMENTED_SCALING = {
    "clay": "g/kg (SoilGrids property definition)",
    "phh2o": "pH x 10 (value / 10 to obtain pH)",
    "soc": "dg/kg (value / 10 to obtain g/kg)",
}


class SoilGridsConnector(BaseConnector):
    source_id = "soilgrids-v2"

    def fetch(self, context: ConnectorContext) -> ConnectorResult:
        files: List[FetchedFile] = []
        checks: List[Check] = []
        stats: List[Dict[str, Any]] = []
        seen_maps = set()

        for map_name, property_name, coverage_id, depth, description in COVERAGES:
            if map_name not in seen_maps:
                described = context.http.get_text(
                    WCS,
                    params={
                        "map": f"/map/{map_name}.map",
                        "SERVICE": "WCS",
                        "VERSION": "2.0.1",
                        "REQUEST": "DescribeCoverage",
                        "COVERAGEID": coverage_id,
                    },
                )
                files.append(
                    self._write_text(
                        context, described, f"soilgrids-{property_name}-describe.xml"
                    )
                )
                seen_maps.add(map_name)

            url = (
                f"{WCS}?map=/map/{map_name}.map&SERVICE=WCS&VERSION=2.0.1"
                f"&REQUEST=GetCoverage&COVERAGEID={coverage_id}&FORMAT=GEOTIFF_INT16"
                f"&SUBSET=Long({WEST},{EAST})&SUBSET=Lat({SOUTH},{NORTH})"
                f"&SUBSETTINGCRS=http://www.opengis.net/def/crs/EPSG/0/4326"
                f"&OUTPUTCRS=http://www.opengis.net/def/crs/EPSG/0/4326"
            )
            filename = f"soilgrids-{coverage_id}.tif"
            files.append(self.download(context, url, filename, layer="raw"))

            path = context.workdir / filename
            try:
                with rasterio.open(path) as dataset:
                    data = dataset.read(1, masked=True)
                    stats.append(
                        {
                            "coverage": coverage_id,
                            "crs": str(dataset.crs),
                            "resolution": [round(value, 6) for value in dataset.res],
                            "size": [dataset.width, dataset.height],
                            "min_raw": float(data.min()) if data.count() else None,
                            "max_raw": float(data.max()) if data.count() else None,
                        }
                    )
                    checks.append(
                        Check(
                            f"raster.coverage:{coverage_id}",
                            "pass" if dataset.crs else "fail",
                            f"{coverage_id} retrieved for the Nyeri window",
                            {
                                "crs": str(dataset.crs),
                                "size": [dataset.width, dataset.height],
                                "resolution": [round(value, 6) for value in dataset.res],
                            },
                        )
                    )
            except Exception as exc:  # noqa: BLE001
                checks.append(
                    Check(f"raster.coverage:{coverage_id}", "fail", f"cannot read coverage: {exc}")
                )

        checks.append(
            Check(
                "scientific.units",
                "warning",
                "SoilGrids integer scaling must be confirmed from DescribeCoverage before conversion; "
                "no values are converted or published in this stage",
                {"documented_scaling": DOCUMENTED_SCALING},
            )
        )
        checks.append(
            Check(
                "scientific.representativeness",
                "warning",
                "SoilGrids values are 250 m model predictions with uncertainty, not field measurements",
                {"resolution": "250 m"},
            )
        )

        return ConnectorResult(
            provider=self._provider(),
            dataset=self._dataset(),
            version_label="v2.0-2020",
            files=files,
            variables=[
                {
                    "name": "clay",
                    "unit": "raw WCS integer; documented g/kg",
                    "description": "Clay content by depth (0-5cm, 5-15cm)",
                },
                {
                    "name": "phh2o",
                    "unit": "raw WCS integer; documented pH x 10",
                    "description": "Soil pH in water by depth",
                },
                {
                    "name": "soc",
                    "unit": "raw WCS integer; documented dg/kg",
                    "description": "Soil organic carbon by depth",
                },
            ],
            temporal={
                "start": None,
                "end": None,
                "resolution": "static",
                "reference": "SoilGrids 2.0 (2020 release)",
                "note": "Static soil property maps; no time series.",
            },
            spatial={
                "bbox": [WEST, SOUTH, EAST, NORTH],
                "crs": "EPSG:4326",
                "resolution": "250 m",
                "coverages": [item[2] for item in COVERAGES],
                "raster_metadata": stats,
                "coverage_note": "Requested for the Nyeri window only; not global.",
            },
            checks=checks,
            processing={
                "connector": "soilgrids",
                "wcs_version": "2.0.1",
                "format": "GEOTIFF_INT16",
                "scaling_applied": False,
            },
            parameters={"bbox": [WEST, SOUTH, EAST, NORTH], "coverages": [item[2] for item in COVERAGES]},
        )

    def _write_text(self, context: ConnectorContext, text: str, filename: str) -> FetchedFile:
        path = context.workdir / filename
        path.write_text(text, encoding="utf-8")
        return FetchedFile(
            path=path,
            filename=filename,
            source_url=f"{WCS}?map=/map/soil.map&SERVICE=WCS&VERSION=2.0.1&REQUEST=DescribeCoverage",
            layer="raw",
            content_type="application/xml",
        )

    def _provider(self) -> ProviderSpec:
        return ProviderSpec(
            slug="isric",
            name="ISRIC — World Soil Information",
            organisation_type="research_institute",
            website_url="https://www.isric.org",
            licence_url="https://soilgrids.org/licence",
            access_notes="Open WCS service; CC BY 4.0 attribution required.",
        )

    def _dataset(self) -> DatasetSpec:
        return DatasetSpec(
            slug="soilgrids-v2",
            name="SoilGrids 2.0 soil properties (Nyeri window)",
            summary="250 m clay, pH and organic carbon predictions at two depths for the Nyeri window.",
            product_type="static_geography",
            licence="CC BY 4.0 (ISRIC SoilGrids)",
            access_url="https://maps.isric.org",
            spatial_resolution="250 m",
            temporal_resolution="static",
            crs="EPSG:4326",
            provenance_notes="WCS GetCoverage subsets for the Nyeri window; integer scaling not yet applied.",
        )
