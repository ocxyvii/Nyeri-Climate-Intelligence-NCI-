"""Raster metadata and zonal statistics tests.

The small GeoTIFF built by the ``grid`` fixture is synthetic and labelled: it
tests the weighting arithmetic. The Nyeri DEM test reads the real file acquired
in Stage 02.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import box

from nci_geo import raster

REPO_ROOT = Path(__file__).resolve().parents[3]
DEM = (
    REPO_ROOT
    / "data/objects/nci-datasets/datasets/copernicus-dem-glo30/glo30-2021/derived/nyeri-dem-30m-window.tif"
)

rasterio = pytest.importorskip("rasterio")
from rasterio.transform import from_origin  # noqa: E402


@pytest.fixture()
def grid(tmp_path: Path) -> Path:
    """Synthetic 4x4 grid, 0.01 degrees per pixel, values 1..16, one no-data cell."""
    data = np.arange(1, 17, dtype="float32").reshape(4, 4)
    data[0, 0] = -9999
    path = tmp_path / "synthetic-grid.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=4,
        width=4,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(36.80, -0.40, 0.01, 0.01),
        nodata=-9999,
    ) as dataset:
        dataset.write(data, 1)
    return path


def test_real_dem_metadata_is_read_from_the_file() -> None:
    if not DEM.exists():
        pytest.skip("DEM not present in this checkout")
    metadata = raster.inspect_raster(DEM)
    assert metadata.crs_epsg == 4326
    assert metadata.width == 2545 and metadata.height == 2354
    assert metadata.band_count == 1
    # 1 arc-second is ~30 m at this latitude; a degrees value would be ~0.00028.
    assert 28 < metadata.resolution_m_x < 33
    assert metadata.bounds[0] < metadata.bounds[2]
    assert metadata.footprint_geojson["type"] in ("Polygon", "MultiPolygon")
    assert metadata.is_cog is False  # the derived window is a plain tiled GeoTIFF


def test_raster_without_crs_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "no-crs.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=2,
        width=2,
        count=1,
        dtype="uint8",
        transform=from_origin(0, 0, 1, 1),
    ) as dataset:
        dataset.write(np.ones((2, 2), dtype="uint8"), 1)
    with pytest.raises(raster.RasterError, match="no CRS"):
        raster.inspect_raster(path)


def test_zonal_mean_excludes_nodata_and_reports_coverage(grid: Path) -> None:
    whole = box(36.80, -0.44, 36.84, -0.40)
    result = raster.zonal_statistics(grid, whole, band=1)
    # 15 valid pixels of 1..16 minus the masked 1.
    assert result["values"]["mean"] == pytest.approx((2 + 16) * 15 / 2 / 15)
    assert result["values"]["minimum"] == 2
    assert result["values"]["maximum"] == 16
    assert result["valid_pixel_count"] == 15
    assert result["nodata_pixel_count"] == 1
    assert result["coverage_pct"] == pytest.approx(93.75, abs=0.01)


def test_area_weighting_uses_exact_pixel_overlap(grid: Path) -> None:
    # The west half of the grid: area weighting must agree with taking the two
    # western columns, and the coverage must be the valid share of that half.
    half = box(36.80, -0.44, 36.82, -0.40)
    result = raster.zonal_statistics(grid, half, band=1)
    assert result["method"] == "area_weighted_pixel_overlap"
    # Western two columns, north to south: the no-data cell then 2; 5, 6; 9, 10;
    # 13, 14. Seven valid values, one no-data value.
    assert result["values"]["mean"] == pytest.approx(59 / 7)
    assert result["valid_pixel_count"] == 7
    assert result["nodata_pixel_count"] == 1


def test_partial_pixel_contributes_its_fraction(grid: Path) -> None:
    # A box covering the western third of one pixel in the second row (value 5):
    # the pixel is split, so its weight must be ~1/3, not 0 and not 1.
    narrow = box(36.800, -0.420, 36.8033333333, -0.410)
    result = raster.zonal_statistics(grid, narrow, band=1)
    assert result["values"]["mean"] == pytest.approx(5, abs=0.01)
    # One third of one pixel carries data, so the weighted pixel sum is ~0.333.
    assert result["weighted_pixel_sum"] == pytest.approx(1 / 3, abs=0.01)
    assert result["coverage_pct"] == pytest.approx(100.0, abs=0.01)


def test_statistics_require_a_polygon(grid: Path) -> None:
    with pytest.raises(ValueError, match="polygon"):
        raster.zonal_statistics(grid, box(36.8, -0.4, 36.81, -0.39).boundary)


def test_real_dem_zonal_statistics_are_plausible() -> None:
    if not DEM.exists():
        pytest.skip("DEM not present in this checkout")
    # A small Nyeri box: elevation must fall in a physically possible range and
    # the coverage must be reported alongside it.
    area = box(36.90, -0.45, 36.93, -0.42)
    result = raster.zonal_statistics(DEM, area, band=1, statistics=("mean", "minimum", "maximum", "stddev"))
    assert result["values"]["mean"] is not None
    assert 1000 < result["values"]["mean"] < 3000
    assert result["coverage_pct"] > 90
    assert result["source_resolution_m"] == pytest.approx(30, abs=3)
    assert "method_notes" in result
