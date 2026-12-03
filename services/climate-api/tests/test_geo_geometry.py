"""Geometry validation, repair and topology tests.

The bow-tie polygon is synthetic and labelled as such: it tests the software,
not Nyeri's geography.
"""

from __future__ import annotations

import pytest
from shapely.geometry import MultiPolygon, Polygon, box

from nci_geo import geometry as geom

BOWTIE = Polygon([(0, 0), (1, 1), (1, 0), (0, 1), (0, 0)])
SQUARE_A = box(36.60, -0.60, 36.80, -0.40)
SQUARE_B = box(36.80, -0.60, 37.00, -0.40)


def test_invalid_geometry_is_detected_not_hidden() -> None:
    result = geom.validate_geometry(BOWTIE)
    assert result.is_valid is False
    assert result.ok is False
    assert any(issue.code == "invalid_geometry" for issue in result.issues)


def test_repair_records_method_errors_and_area_change() -> None:
    repair = geom.repair_geometry(BOWTIE)
    assert repair.repaired_is_valid
    assert repair.method.startswith("shapely.")
    assert repair.original_issues
    assert isinstance(repair.area_delta_m2, float)
    assert repair.geometry.geom_type in geom.ALLOWED_GEOMETRY_TYPES


def test_repair_refuses_a_valid_geometry() -> None:
    with pytest.raises(ValueError, match="already valid"):
        geom.repair_geometry(SQUARE_A)


def test_null_and_empty_geometries_are_reported() -> None:
    assert geom.validate_geometry(None).is_null
    assert geom.validate_geometry(Polygon()).is_empty


def test_non_polygonal_geometry_is_rejected_for_boundaries() -> None:
    result = geom.validate_geometry(box(0, 0, 1, 1).boundary)
    assert any(issue.code == "unexpected_geometry_type" for issue in result.issues)


def test_multipolygon_conversion() -> None:
    assert geom.to_multipolygon(SQUARE_A).geom_type == "MultiPolygon"
    assert geom.to_multipolygon(MultiPolygon([SQUARE_A, SQUARE_B])).geom_type == "MultiPolygon"


def test_duplicate_geometries_are_detected() -> None:
    duplicates = geom.detect_duplicate_geometries([("a", SQUARE_A), ("b", SQUARE_A), ("c", SQUARE_B)])
    assert len(duplicates) == 1
    assert duplicates[0]["name"] == "b"
    assert duplicates[0]["duplicate_of"] == "a"


def test_overlapping_units_are_detected() -> None:
    shifted = box(36.70, -0.60, 36.90, -0.40)
    overlaps = geom.detect_overlaps([("a", SQUARE_A), ("b", shifted)])
    assert overlaps and overlaps[0]["first"] == "a"


def test_touching_units_are_not_reported_as_overlapping() -> None:
    assert geom.detect_overlaps([("a", SQUARE_A), ("b", SQUARE_B)]) == []


def test_coverage_gap_measures_uncovered_parent_area() -> None:
    parent = box(36.60, -0.60, 37.00, -0.40)
    gap = geom.coverage_gap(parent, [SQUARE_A])
    assert 49 < gap["uncovered_pct"] < 51


def test_display_simplification_keeps_a_valid_polygon() -> None:
    simplified = geom.simplify_for_display(box(36.6, -0.6, 36.61, -0.59), 10)
    assert simplified.is_valid
    assert not simplified.is_empty
