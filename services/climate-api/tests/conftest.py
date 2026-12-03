"""Shared fixtures for the ingestion test suite.

Synthetic files are used only to test software behaviour. They are never
registered in the production registry and never presented as Nyeri data.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture()
def sample_geojson(tmp_path: Path) -> Path:
    path = tmp_path / "sample.geojson"
    path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"shapeName": "Test"},
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [
                                [[36.8, -0.5], [36.9, -0.5], [36.9, -0.4], [36.8, -0.4], [36.8, -0.5]]
                            ],
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture()
def sample_tiff(tmp_path: Path) -> Path:
    rasterio = pytest.importorskip("rasterio")
    numpy = pytest.importorskip("numpy")
    from rasterio.transform import from_origin

    path = tmp_path / "sample.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=4,
        width=4,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(36.8, -0.4, 0.01, 0.01),
    ) as dataset:
        dataset.write(numpy.ones((4, 4), dtype="float32"), 1)
    return path
