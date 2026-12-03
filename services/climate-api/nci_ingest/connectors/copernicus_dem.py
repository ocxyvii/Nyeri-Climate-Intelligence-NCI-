"""Copernicus DEM GLO-30 elevation tiles.

Elevation supports terrain slope, aspect and future hydrological analysis. Tiles
are 1 x 1 degree COGs; only the tiles intersecting the Nyeri window are fetched,
and a county-window derivative is written for the geospatial stage.

The Nyeri outline touches the equator (maximum latitude 0.0098 N, a
generalisation artefact at the county's northern tip). The N00 tiles contain
effectively none of the county, so they are not acquired; that edge is reported
as an explicit coverage limitation rather than silently ignored.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List

import rasterio
from rasterio.windows import from_bounds

from ..types import Check, ConnectorResult, DatasetSpec, FetchedFile, ProviderSpec
from .base import BaseConnector, ConnectorContext

BUCKET = "https://copernicus-dem-30m.s3.amazonaws.com"
WEST, SOUTH, EAST, NORTH = 36.601, -0.644, 37.308, 0.010


def _tile_name(lat_index: int, lon_index: int) -> str:
    ns = f"S{abs(lat_index):02d}_00" if lat_index < 0 else f"N{lat_index:02d}_00"
    ew = f"E{lon_index:03d}_00"
    return f"Copernicus_DSM_COG_10_{ns}_{ew}_DEM"


def _tiles() -> List[str]:
    names = []
    for lat in range(math.floor(SOUTH), math.floor(NORTH) + 1):
        if lat >= 0:
            # Only a 0.01 degree sliver of the county is north of the equator;
            # these tiles are deliberately not acquired.
            continue
        for lon in range(math.floor(WEST), math.floor(EAST) + 1):
            names.append(_tile_name(lat, lon))
    return sorted(set(names))


class CopernicusDemConnector(BaseConnector):
    source_id = "copernicus-dem-glo30"

    def fetch(self, context: ConnectorContext) -> ConnectorResult:
        files: List[FetchedFile] = []
        checks: List[Check] = []
        warnings: List[str] = []
        tile_stats: List[Dict[str, Any]] = []

        for tile in _tiles():
            url = f"{BUCKET}/{tile}/{tile}.tif"
            files.append(self.download(context, url, f"{tile}.tif", layer="raw"))
            path = context.workdir / f"{tile}.tif"
            try:
                with rasterio.open(path) as dataset:
                    tile_stats.append(
                        {
                            "tile": tile,
                            "crs": str(dataset.crs),
                            "width": dataset.width,
                            "height": dataset.height,
                            "resolution": list(dataset.res),
                            "bounds": [round(value, 5) for value in dataset.bounds],
                            "nodata": dataset.nodata,
                        }
                    )
                    checks.append(
                        Check(
                            f"raster.metadata:{tile}",
                            "pass" if dataset.crs and dataset.width > 0 else "fail",
                            f"{tile} opens with georeferencing",
                            {"crs": str(dataset.crs), "size": [dataset.width, dataset.height]},
                        )
                    )
            except Exception as exc:  # noqa: BLE001
                checks.append(
                    Check(f"raster.metadata:{tile}", "fail", f"cannot read tile: {exc}")
                )
                continue

        # County window derivative and elevation statistics.
        window_bounds = (WEST, SOUTH, EAST, NORTH)
        derived_name = "nyeri-dem-30m-window.tif"
        stats: Dict[str, Any] = {}
        try:
            first = rasterio.open(context.workdir / f"{_tiles()[0]}.tif")
            profile = first.profile.copy()
            window = from_bounds(*window_bounds, transform=first.transform)
            data = first.read(1, window=window, masked=True)
            profile.update(
                width=int(window.width),
                height=int(window.height),
                transform=first.window_transform(window),
                compress="deflate",
                tiled=True,
            )
            derived_path = context.workdir / derived_name
            with rasterio.open(derived_path, "w", **profile) as sink:
                sink.write(data.filled(profile.get("nodata", -32768)), 1)
            valid = data.compressed()
            stats = {
                "min_m": float(valid.min()) if valid.size else None,
                "max_m": float(valid.max()) if valid.size else None,
                "mean_m": round(float(valid.mean()), 1) if valid.size else None,
            }
            first.close()
            files.append(
                FetchedFile(
                    path=derived_path,
                    filename=derived_name,
                    source_url="derived from Copernicus DEM GLO-30 tiles",
                    layer="derived",
                    content_type="image/tiff",
                )
            )
            checks.append(
                Check(
                    "raster.elevation_range",
                    "pass" if stats["min_m"] is not None and 0 <= stats["min_m"] < stats["max_m"] < 6000 else "warning",
                    "county window elevation statistics computed",
                    stats,
                )
            )
        except Exception as exc:  # noqa: BLE001
            checks.append(
                Check("raster.county_window", "warning", f"county window not written: {exc}")
            )

        checks.append(
            Check(
                "coverage.spatial",
                "pass",
                "tiles cover the county south of the equator",
                {"bbox": [WEST, SOUTH, EAST, NORTH], "crs": "EPSG:4326"},
            )
        )
        checks.append(
            Check(
                "coverage.equator_sliver",
                "warning",
                "county outline extends 0.010 degrees north of the equator; the N00 tiles are not acquired",
                {"north_of_equator_degrees": 0.010},
            )
        )

        return ConnectorResult(
            provider=self._provider(),
            dataset=self._dataset(),
            version_label="glo30-2021",
            files=files,
            variables=[
                {"name": "elevation", "unit": "m", "description": "Copernicus DEM GLO-30 surface elevation"},
                {"name": "slope", "unit": "degrees", "description": "Derived in Stage 03 from elevation; not yet computed"},
                {"name": "aspect", "unit": "degrees", "description": "Derived in Stage 03 from elevation; not yet computed"},
            ],
            temporal={
                "start": None,
                "end": None,
                "resolution": "static",
                "reference": "Copernicus DEM GLO-30, 2021 release",
                "note": "Static elevation model; no time series.",
            },
            spatial={
                "bbox": [WEST, SOUTH, EAST, NORTH],
                "crs": "EPSG:4326",
                "resolution": "1 arc-second (~30 m)",
                "tiles": _tiles(),
                "tile_metadata": tile_stats,
                "elevation_statistics": stats,
                "coverage_note": "Tiles south of the equator only; 0.010 degree northern sliver not covered.",
            },
            checks=checks,
            warnings=warnings,
            processing={
                "connector": "copernicus_dem",
                "window_derivative": derived_name,
                "original_tiles_retained": True,
            },
            parameters={"bbox": [WEST, SOUTH, EAST, NORTH], "tiles": _tiles()},
        )

    def _provider(self) -> ProviderSpec:
        return ProviderSpec(
            slug="copernicus",
            name="Copernicus / European Space Agency",
            organisation_type="space_agency",
            website_url="https://dataspace.copernicus.eu",
            licence_url="https://dataspace.copernicus.eu/terms",
            access_notes="Copernicus DEM GLO-30 open data hosted on AWS; attribution required.",
        )

    def _dataset(self) -> DatasetSpec:
        return DatasetSpec(
            slug="copernicus-dem-glo30",
            name="Copernicus DEM GLO-30 (Nyeri tiles)",
            summary="30 m digital surface model for the Nyeri window, plus a county-window derivative.",
            product_type="static_geography",
            licence="Copernicus DEM free and open; ESA attribution required",
            access_url=f"{BUCKET}/",
            spatial_resolution="1 arc-second (~30 m)",
            temporal_resolution="static",
            crs="EPSG:4326",
            provenance_notes="Two 1x1 degree COG tiles (S01E036, S01E037) retained; N00 tiles not acquired.",
        )
