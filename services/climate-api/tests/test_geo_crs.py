"""CRS strategy tests."""

from __future__ import annotations

import pytest
from shapely.geometry import box

from nci_geo import crs


def test_metric_crs_is_utm_37s_for_nyeri() -> None:
    assert crs.utm_epsg(36.95, -0.42) == 32737
    assert crs.utm_zone_for_longitude(36.601) == 37
    assert crs.utm_zone_for_longitude(37.307) == 37
    assert crs.UTM_ZONE_37_LON == (36.0, 42.0)


def test_nyeri_extent_lies_inside_the_metric_zone() -> None:
    west, south, east, north = 36.601151, -0.643567, 37.307785, 0.009813
    for lon in (west, east):
        assert crs.UTM_ZONE_37_LON[0] <= lon <= crs.UTM_ZONE_37_LON[1]
    assert south < 0 < north


def test_area_is_measured_in_metres_not_degrees() -> None:
    # One degree of latitude at the equator is ~110.6 km, so a 1x1 degree box
    # near 0N covers very close to 12,300 km2. A degrees-based area would
    # return 1.0 and be off by four orders of magnitude.
    square = box(36.5, -0.5, 37.5, 0.5)
    area = crs.area_km2(square)
    assert 12_100 < area < 12_500


def test_null_and_empty_geometry_do_not_return_zero_area() -> None:
    with pytest.raises(ValueError):
        crs.area_km2(None)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        crs.area_km2(box(36.0, -1.0, 36.0, -1.0))


def test_validate_lonlat_rejects_out_of_range_and_nan() -> None:
    assert crs.validate_lonlat(36.95, -0.42) == (36.95, -0.42)
    with pytest.raises(ValueError, match="longitude out of range"):
        crs.validate_lonlat(200.0, -0.42)
    with pytest.raises(ValueError, match="latitude out of range"):
        crs.validate_lonlat(36.95, -95.0)
    with pytest.raises(ValueError):
        crs.validate_lonlat(float("nan"), -0.42)


def test_ground_sample_distance_is_metres() -> None:
    x, y = crs.ground_sample_distance(4326, (36.601, -0.644, 37.308, 0.01), 2545, 2354)
    assert 25 < x < 35
    assert 25 < y < 35


def test_crs_summary_declares_all_four_roles() -> None:
    summary = crs.crs_summary()
    assert summary["storage"]["srid"] == 4326
    assert summary["web"]["srid"] == 3857
    assert summary["metric"]["srid"] == 32737
    assert summary["equal_area"]["srid"] == 6933
