"""Integration tests against the real geoBoundaries edition acquired in Stage 02.

These assert measured properties of the actual files. They do not claim the
source is authoritative for legal purposes, only that NCI's processing of it is
correct and that the documented topology facts hold.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from nci_geo import boundaries
from nci_geo.admin_reference import county_by_code

REPO_ROOT = Path(__file__).resolve().parents[3]
DERIVED = (
    REPO_ROOT
    / "data/objects/nci-datasets/datasets/geoboundaries-ken/gbopen-2026-11-02/derived"
)
COUNTY = DERIVED / "nyeri-adm1.geojson"
CONSTITUENCIES = DERIVED / "nyeri-adm2.geojson"
WARDS = DERIVED / "nyeri-adm3.geojson"

pytestmark = pytest.mark.skipif(
    not COUNTY.exists(), reason="Stage 02 boundary files are not present in this checkout"
)


@pytest.fixture(scope="module")
def bundle() -> boundaries.BoundaryBundle:
    reference = county_by_code("019")
    assert reference is not None
    return boundaries.build_bundle(
        reference=reference,
        county_path=COUNTY,
        adm2_path=CONSTITUENCIES,
        adm3_path=WARDS,
        source={"provider": "geoBoundaries", "version_label": "gbOpen 2026-11-02"},
    )


def test_counts_match_the_source_files(bundle: boundaries.BoundaryBundle) -> None:
    assert len(bundle.constituencies) == 6
    assert len(bundle.wards) == 30
    assert bundle.feature_count == 37


def test_validation_is_not_invalid(bundle: boundaries.BoundaryBundle) -> None:
    assert bundle.status in ("valid", "valid_with_warnings")
    statuses = {check.name: check.status for check in bundle.checks}
    assert statuses["boundary_geometry_types"] == "pass"
    assert statuses["boundary_duplicates"] == "pass"
    assert statuses["boundary_overlaps"] == "pass"
    assert statuses["boundary_hierarchy"] in ("pass", "warning")


def test_county_area_is_plausible_and_measured_metrically(bundle: boundaries.BoundaryBundle) -> None:
    assert bundle.county.area_km2 is not None
    assert 3325 < bundle.county.area_km2 < 3345


def test_every_ward_has_a_parent_constituency(bundle: boundaries.BoundaryBundle) -> None:
    assert all(ward.parent_name for ward in bundle.wards)
    parents = {ward.parent_name for ward in bundle.wards}
    assert parents == {area.name for area in bundle.constituencies}
    assert all(ward.parent_overlap_share is not None for ward in bundle.wards)


def test_wards_do_not_overlap(bundle: boundaries.BoundaryBundle) -> None:
    overlap_check = next(c for c in bundle.checks if c.name == "boundary_overlaps")
    assert overlap_check.details["wards"] == []


def test_documented_gap_between_ward_union_and_county_outline(
    bundle: boundaries.BoundaryBundle,
) -> None:
    coverage = next(c for c in bundle.checks if c.name == "boundary_coverage")
    # Measured from the files: ~1.11% of the county is not covered by any ward.
    assert 0.8 < coverage.details["wards"]["uncovered_pct"] < 1.5
    assert coverage.status == "warning"


def test_ambiguous_parent_assignments_are_reported_not_silently_fixed(
    bundle: boundaries.BoundaryBundle,
) -> None:
    hierarchy = next(c for c in bundle.checks if c.name == "boundary_hierarchy")
    ambiguous = {item["child"] for item in hierarchy.details["ambiguous"]}
    assert "Mahiga" in ambiguous
    assert "Ruguru" in ambiguous
    # Assignment still happens by majority area; a ward may not go unparented.
    assert hierarchy.status == "warning"


def test_external_identifiers_are_unique(bundle: boundaries.BoundaryBundle) -> None:
    ids = [area.external_id for area in [*bundle.constituencies, *bundle.wards]]
    assert all(ids)
    assert len(ids) == len(set(ids))


def test_no_official_code_is_invented_for_wards(bundle: boundaries.BoundaryBundle) -> None:
    # geoBoundaries supplies shapeID but no ward code; NCI must not fabricate one.
    assert all(ward.code is None for ward in bundle.wards)
    assert bundle.county.code == "019"


def test_display_geometry_exists_and_is_smaller(bundle: boundaries.BoundaryBundle) -> None:
    ward = bundle.wards[0]
    assert ward.display_geometry is not None
    wkt_analysis = ward.geometry.wkt
    wkt_display = ward.display_geometry.wkt
    assert len(wkt_display) < len(wkt_analysis)


def test_normalised_outputs_are_written(tmp_path: Path, bundle: boundaries.BoundaryBundle) -> None:
    written = boundaries.write_normalised(bundle, tmp_path)
    names = {path.name for path in written}
    assert {
        "validated-county.geojson",
        "validated-constituencies.geojson",
        "validated-wards.geojson",
        "boundary-validation.json",
    } <= names
    assert all(path.stat().st_size > 0 for path in written)
