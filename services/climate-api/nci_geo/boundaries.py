"""Administrative boundary validation and hierarchy construction.

Reads GeoJSON boundary editions, validates geometry and topology, assigns each
ward to a parent by measured area overlap, and produces a report whose checks
map one-to-one onto ``public.quality_reports`` rows.

Nothing here invents a boundary, a code or a name. Every value comes from the
source file or from a documented reference in ``admin_reference``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from shapely.geometry.base import BaseGeometry

from . import crs, geometry as geom
from .admin_reference import CountyReference, LEVEL_LABELS

# A child whose majority overlap with its parent is below this share is
# reported as ambiguous. 95% is a judgement call, recorded here so it is
# visible and changeable: below it the two source layers disagree materially.
AMBIGUOUS_PARENT_SHARE = 95.0
# Below this share the assignment is weak enough to fail validation outright.
FAIL_PARENT_SHARE = 50.0
# Display generalisation tolerance in metres. Chosen so a ward outline keeps its
# shape at county zoom while losing sub-pixel detail; the analysis geometry is
# never simplified.
DISPLAY_TOLERANCE_M = 60.0


@dataclass
class AreaFeature:
    name: str
    level: str
    external_id: Optional[str]
    geometry: BaseGeometry
    source_properties: Dict[str, Any] = field(default_factory=dict)
    area_km2: Optional[float] = None
    display_geometry: Optional[BaseGeometry] = None
    parent_index: Optional[int] = None
    parent_name: Optional[str] = None
    parent_overlap_share: Optional[float] = None
    code: Optional[str] = None


@dataclass
class CheckResult:
    name: str
    status: str  # pass | warning | fail | missing
    message: str
    details: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "message": self.message,
            "details": self.details,
        }


@dataclass
class BoundaryBundle:
    reference: CountyReference
    county: AreaFeature
    constituencies: List[AreaFeature]
    wards: List[AreaFeature]
    checks: List[CheckResult]
    report: Dict[str, Any]
    source: Dict[str, Any]
    repairs: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def status(self) -> str:
        statuses = {check.status for check in self.checks}
        if "fail" in statuses:
            return "invalid"
        if "warning" in statuses or "missing" in statuses:
            return "valid_with_warnings"
        return "valid"

    @property
    def feature_count(self) -> int:
        return len(self.constituencies) + len(self.wards) + 1

    def areas_by_level(self, level: str) -> List[AreaFeature]:
        if level == "county":
            return [self.county]
        if level == "constituency":
            return self.constituencies
        if level == "ward":
            return self.wards
        return []


def _read_collection(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"boundary file not found: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("type") != "FeatureCollection":
        raise ValueError(f"{path} is not a GeoJSON FeatureCollection")
    features = payload.get("features")
    if not isinstance(features, list) or not features:
        raise ValueError(f"{path} contains no features")
    declared = payload.get("crs")
    if declared:
        # A GeoJSON crs member is deprecated and, when present, must be 4326.
        # Anything else is refused rather than trusted.
        text = json.dumps(declared)
        if "4326" not in text and "CRS84" not in text:
            raise ValueError(f"{path} declares a non-WGS84 CRS: {text}")
    return features


def _to_area(
    feature: Dict[str, Any],
    level: str,
    *,
    repair_log: List[Dict[str, Any]],
) -> AreaFeature:
    properties = dict(feature.get("properties") or {})
    name = str(properties.get("shapeName") or properties.get("name") or "").strip()
    if not name:
        raise ValueError("boundary feature has no name; refusing to invent one")

    raw = geom.geometry_from_geojson(feature["geometry"])
    validation = geom.validate_geometry(raw)
    if validation.is_null or validation.is_empty:
        raise ValueError(f"{name}: geometry is null or empty")

    if not validation.ok:
        repair = geom.repair_geometry(raw)
        repair_log.append(
            {
                "name": name,
                "external_id": properties.get("shapeID"),
                "original_geometry_type": raw.geom_type,
                "validation_errors": [issue.as_dict() for issue in repair.original_issues],
                "repair_method": repair.method,
                "repaired_is_valid": repair.repaired_is_valid,
                "repaired_geometry_type": repair.geometry_type,
                "area_delta_m2": repair.area_delta_m2,
                "original_sha256": geom.geometry_fingerprint(raw),
            }
        )
        raw = repair.geometry

    multipolygon = geom.to_multipolygon(raw)
    return AreaFeature(
        name=name,
        level=level,
        external_id=str(properties["shapeID"]) if properties.get("shapeID") else None,
        geometry=multipolygon,
        source_properties=properties,
        area_km2=round(crs.area_km2(multipolygon), 3),
    )


def _assign_parents(
    children: Sequence[AreaFeature], parents: Sequence[AreaFeature]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    assignments: List[Dict[str, Any]] = []
    ambiguous: List[Dict[str, Any]] = []
    for child in children:
        child_metric = crs.to_metric(child.geometry)
        total = child_metric.area
        if total <= 0:
            raise ValueError(f"{child.name}: zero-area geometry cannot be assigned a parent")
        shares = []
        for index, parent in enumerate(parents):
            intersection = child_metric.intersection(crs.to_metric(parent.geometry)).area
            shares.append((intersection / total * 100.0, index))
        shares.sort(reverse=True)
        share, index = shares[0]
        child.parent_index = index
        child.parent_name = parents[index].name
        child.parent_overlap_share = round(share, 2)
        record = {
            "child": child.name,
            "parent": parents[index].name,
            "overlap_share": round(share, 2),
            "runner_up": parents[shares[1][1]].name if len(shares) > 1 else None,
            "runner_up_share": round(shares[1][0], 2) if len(shares) > 1 else None,
        }
        assignments.append(record)
        if share < AMBIGUOUS_PARENT_SHARE:
            ambiguous.append(record)
    return assignments, ambiguous


def build_bundle(
    *,
    reference: CountyReference,
    county_path: Path,
    adm2_path: Path,
    adm3_path: Path,
    source: Dict[str, Any],
    display_tolerance_m: float = DISPLAY_TOLERANCE_M,
) -> BoundaryBundle:
    """Load, validate and relate one boundary edition."""
    repair_log: List[Dict[str, Any]] = []
    checks: List[CheckResult] = []

    county_features = _read_collection(county_path)
    if len(county_features) != 1:
        raise ValueError(
            f"county file must contain exactly one feature for {reference.name}, found {len(county_features)}"
        )
    county = _to_area(county_features[0], "county", repair_log=repair_log)
    county.code = reference.code
    county.external_id = county.external_id or reference.iso_3166_2

    adm2_level = reference.source_levels.get("ADM2", "constituency")
    adm3_level = reference.source_levels.get("ADM3", "ward")
    constituencies = [
        _to_area(feature, adm2_level, repair_log=repair_log) for feature in _read_collection(adm2_path)
    ]
    wards = [_to_area(feature, adm3_level, repair_log=repair_log) for feature in _read_collection(adm3_path)]

    if not constituencies:
        raise ValueError("no second-level administrative units found")
    if not wards:
        raise ValueError("no ward units found")

    # -- geometry checks ---------------------------------------------------
    invalid_types = [
        {"name": area.name, "geometry_type": area.geometry.geom_type}
        for area in [county, *constituencies, *wards]
        if area.geometry.geom_type not in geom.ALLOWED_GEOMETRY_TYPES
    ]
    checks.append(
        CheckResult(
            "boundary_geometry_types",
            "pass" if not invalid_types else "fail",
            "All geometries are polygonal." if not invalid_types else "Non-polygonal geometry present.",
            {"unexpected": invalid_types},
        )
    )

    duplicate_pairs = geom.detect_duplicate_geometries(
        [(area.name, area.geometry) for area in [*constituencies, *wards]]
    )
    duplicate_ids = _duplicate_external_ids([*constituencies, *wards])
    checks.append(
        CheckResult(
            "boundary_duplicates",
            "pass" if not duplicate_pairs and not duplicate_ids else "fail",
            "No duplicate geometry or duplicate source identifiers.",
            {"duplicate_geometries": duplicate_pairs, "duplicate_external_ids": duplicate_ids},
        )
    )

    checks.append(
        CheckResult(
            "boundary_repairs",
            "pass" if not repair_log else "warning",
            "No geometry required repair."
            if not repair_log
            else f"{len(repair_log)} geometr{'y' if len(repair_log) == 1 else 'ies'} repaired; originals retained.",
            {"repairs": repair_log},
        )
    )

    # -- containment and coverage -----------------------------------------
    county_metric = crs.to_metric(county.geometry)
    outside_county = []
    for area in [*constituencies, *wards]:
        outside_area = crs.to_metric(area.geometry).difference(county_metric).area
        if outside_area > 0.01:
            outside_county.append({"name": area.name, "outside_m2": round(outside_area, 3)})
    # A residual of a few square metres is coordinate rounding and boundary
    # generalisation, not a containment failure. Above 0.01 km2 it is real.
    material_overshoot = [item for item in outside_county if item["outside_m2"] > 10_000]
    checks.append(
        CheckResult(
            "boundary_within_county",
            "warning" if material_overshoot else "pass",
            "Every unit lies inside the county outline."
            if not outside_county
            else (
                f"{len(outside_county)} unit(s) extend beyond the county outline by at most "
                f"{max(item['outside_m2'] for item in outside_county):.1f} m2: source generalisation "
                "residual, recorded and left unmodified."
            ),
            {
                "outside": outside_county,
                "material_overshoot": material_overshoot,
                "threshold_m2": 10_000,
                "clipped": False,
            },
        )
    )

    constituency_gap = geom.coverage_gap(county.geometry, [area.geometry for area in constituencies])
    ward_gap = geom.coverage_gap(county.geometry, [area.geometry for area in wards])
    gap_status = "pass" if ward_gap["uncovered_pct"] <= 0.5 else "warning"
    checks.append(
        CheckResult(
            "boundary_coverage",
            gap_status,
            f"Wards cover {100 - ward_gap['uncovered_pct']:.2f}% of the county; "
            f"{ward_gap['uncovered_km2']:.2f} km2 uncovered.",
            {"wards": ward_gap, "constituencies": constituency_gap},
        )
    )

    ward_overlaps = geom.detect_overlaps([(area.name, area.geometry) for area in wards])
    constituency_overlaps = geom.detect_overlaps(
        [(area.name, area.geometry) for area in constituencies]
    )
    checks.append(
        CheckResult(
            "boundary_overlaps",
            "pass" if not ward_overlaps and not constituency_overlaps else "fail",
            "No overlapping units."
            if not ward_overlaps and not constituency_overlaps
            else "Overlapping units detected.",
            {"wards": ward_overlaps, "constituencies": constituency_overlaps},
        )
    )

    # -- hierarchy ---------------------------------------------------------
    assignments, ambiguous = _assign_parents(wards, constituencies)
    failed_assignments = [item for item in assignments if item["overlap_share"] < FAIL_PARENT_SHARE]
    checks.append(
        CheckResult(
            "boundary_hierarchy",
            "fail" if failed_assignments else ("warning" if ambiguous else "pass"),
            f"{len(assignments)} wards assigned to {len({a['parent'] for a in assignments})} parents by majority area.",
            {
                "assignments": assignments,
                "ambiguous": ambiguous,
                "failed": failed_assignments,
                "ambiguous_threshold_pct": AMBIGUOUS_PARENT_SHARE,
            },
        )
    )

    childless = [area.name for area in constituencies if area.name not in {a["parent"] for a in assignments}]
    checks.append(
        CheckResult(
            "boundary_parentless_units",
            "pass" if not childless else "warning",
            "Every parent unit contains at least one ward." if not childless else "Parent units without wards.",
            {"parents_without_children": childless},
        )
    )

    # -- display geometry --------------------------------------------------
    for area in [county, *constituencies, *wards]:
        area.display_geometry = geom.simplify_for_display(area.geometry, display_tolerance_m)

    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "county": reference.name,
        "county_code": reference.code,
        "levels": {
            "county": len([county]),
            "constituency": len(constituencies),
            "ward": len(wards),
        },
        "areas_km2": {
            "county": county.area_km2,
            "constituency_sum": round(sum(a.area_km2 or 0 for a in constituencies), 3),
            "ward_sum": round(sum(a.area_km2 or 0 for a in wards), 3),
        },
        "checks": [check.as_dict() for check in checks],
        "source": source,
        "display_tolerance_m": display_tolerance_m,
        "ambiguous_parent_threshold_pct": AMBIGUOUS_PARENT_SHARE,
    }

    return BoundaryBundle(
        reference=reference,
        county=county,
        constituencies=constituencies,
        wards=wards,
        checks=checks,
        report=report,
        source=source,
        repairs=repair_log,
    )


def _duplicate_external_ids(areas: Sequence[AreaFeature]) -> List[Dict[str, Any]]:
    seen: Dict[str, str] = {}
    duplicates: List[Dict[str, Any]] = []
    for area in areas:
        if not area.external_id:
            continue
        if area.external_id in seen:
            duplicates.append({"external_id": area.external_id, "names": [seen[area.external_id], area.name]})
        else:
            seen[area.external_id] = area.name
    return duplicates


def bundle_geojson(bundle: BoundaryBundle, level: str) -> Dict[str, Any]:
    """Normalised GeoJSON for a level, using analysis geometry."""
    areas = bundle.areas_by_level(level)
    features = []
    for area in areas:
        properties: Dict[str, Any] = {
            "name": area.name,
            "level": area.level,
            "external_id": area.external_id,
            "area_km2": area.area_km2,
            "parent_name": area.parent_name,
            "parent_overlap_share": area.parent_overlap_share,
        }
        if area.code:
            properties["code"] = area.code
        features.append(geom.geojson_feature(area.name, area.geometry, properties))
    return {"type": "FeatureCollection", "features": features}


def write_normalised(bundle: BoundaryBundle, directory: Path) -> List[Path]:
    """Write validated layers next to the derived files, never over the raw ones."""
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for level, filename in (
        ("county", "validated-county.geojson"),
        ("constituency", "validated-constituencies.geojson"),
        ("ward", "validated-wards.geojson"),
    ):
        path = directory / filename
        path.write_text(json.dumps(bundle_geojson(bundle, level), indent=1), encoding="utf-8")
        written.append(path)
    report_path = directory / "boundary-validation.json"
    report_path.write_text(
        json.dumps({"status": bundle.status, **bundle.report}, indent=2), encoding="utf-8"
    )
    written.append(report_path)
    return written


def level_label(level: str) -> str:
    return LEVEL_LABELS.get(level, level.replace("_", " ").title())


def acquired_date_from(paths: Sequence[Path]) -> Optional[date]:
    stamps = [datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).date() for path in paths if path.exists()]
    return min(stamps) if stamps else None
