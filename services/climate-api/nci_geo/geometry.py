"""Geometry validation, repair and topology checks.

Design rule: repair never happens silently. Every repaired geometry returns the
validation errors it had, the method used, and the area change, so the caller
can persist a repair record next to the original file.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from shapely import make_valid
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.validation import explain_validity
from shapely.wkt import dumps as wkt_dumps

from . import crs

ALLOWED_GEOMETRY_TYPES = {"Polygon", "MultiPolygon"}


@dataclass
class GeometryIssue:
    code: str
    message: str

    def as_dict(self) -> Dict[str, str]:
        return {"code": self.code, "message": self.message}


@dataclass
class ValidationResult:
    is_null: bool
    is_empty: bool
    is_valid: bool
    geometry_type: Optional[str]
    reasons: List[str] = field(default_factory=list)
    issues: List[GeometryIssue] = field(default_factory=list)
    part_count: int = 0

    @property
    def ok(self) -> bool:
        return not self.is_null and not self.is_empty and self.is_valid and not self.issues

    def as_dict(self) -> Dict[str, object]:
        return {
            "is_null": self.is_null,
            "is_empty": self.is_empty,
            "is_valid": self.is_valid,
            "geometry_type": self.geometry_type,
            "reasons": self.reasons,
            "issues": [issue.as_dict() for issue in self.issues],
            "part_count": self.part_count,
        }


@dataclass
class RepairResult:
    geometry: BaseGeometry
    method: str
    original_issues: List[GeometryIssue]
    area_delta_m2: float
    repaired_is_valid: bool
    geometry_type: str


def validate_geometry(geometry: Optional[BaseGeometry], expect: str = "polygon") -> ValidationResult:
    if geometry is None:
        return ValidationResult(True, True, False, None, ["geometry is null"])
    if geometry.is_empty:
        return ValidationResult(False, True, False, geometry.geom_type, ["geometry is empty"])

    reasons: List[str] = []
    issues: List[GeometryIssue] = []
    valid = bool(geometry.is_valid)
    if not valid:
        reasons.append(explain_validity(geometry))
        issues.append(GeometryIssue("invalid_geometry", explain_validity(geometry)))

    if expect == "polygon" and geometry.geom_type not in ALLOWED_GEOMETRY_TYPES:
        issues.append(
            GeometryIssue(
                "unexpected_geometry_type",
                f"expected Polygon or MultiPolygon, got {geometry.geom_type}",
            )
        )

    part_count = len(geometry.geoms) if hasattr(geometry, "geoms") else 1
    return ValidationResult(
        is_null=False,
        is_empty=False,
        is_valid=valid,
        geometry_type=geometry.geom_type,
        reasons=reasons,
        issues=issues,
        part_count=part_count,
    )


def repair_geometry(geometry: BaseGeometry) -> RepairResult:
    """Repair a polygon geometry and report exactly what was done.

    ``make_valid`` preserves the original area more faithfully than
    ``buffer(0)``, so it is tried first. ``buffer(0)`` is used only when
    make_valid returns a non-polygonal result. A geometry that cannot be
    repaired raises: silently loading a broken polygon is not an option.
    """
    before = validate_geometry(geometry)
    if before.ok:
        raise ValueError("repair_geometry called on a geometry that is already valid")

    original_issues = list(before.issues)
    original_area = geometry.area

    candidates: List[Tuple[str, BaseGeometry]] = []
    try:
        candidates.append(("shapely.make_valid", make_valid(geometry)))
    except Exception as exc:  # pragma: no cover - defensive
        original_issues.append(GeometryIssue("make_valid_failed", str(exc)))
    try:
        candidates.append(("shapely.buffer0", geometry.buffer(0)))
    except Exception as exc:  # pragma: no cover - defensive
        original_issues.append(GeometryIssue("buffer0_failed", str(exc)))

    for method, candidate in candidates:
        if candidate is None or candidate.is_empty:
            continue
        polygonised = _polygonal_only(candidate)
        if polygonised is None or polygonised.is_empty:
            continue
        if not polygonised.is_valid:
            polygonised = _polygonal_only(make_valid(polygonised))
            if polygonised is None or polygonised.is_empty or not polygonised.is_valid:
                continue
        delta = _area_m2(polygonised) - _area_m2(geometry)
        return RepairResult(
            geometry=polygonised,
            method=method,
            original_issues=original_issues,
            area_delta_m2=delta,
            repaired_is_valid=polygonised.is_valid,
            geometry_type=polygonised.geom_type,
        )

    raise ValueError(
        "geometry could not be repaired: " + "; ".join(issue.message for issue in original_issues)
    )


def _polygonal_only(geometry: BaseGeometry) -> Optional[BaseGeometry]:
    if geometry.geom_type in ALLOWED_GEOMETRY_TYPES:
        return geometry
    if geometry.geom_type == "GeometryCollection":
        polygons = [g for g in geometry.geoms if g.geom_type in ALLOWED_GEOMETRY_TYPES and not g.is_empty]
        if not polygons:
            return None
        merged: List[Polygon] = []
        for item in polygons:
            if item.geom_type == "Polygon":
                merged.append(item)
            else:
                merged.extend(list(item.geoms))
        return MultiPolygon(merged) if len(merged) > 1 else merged[0]
    return None


def _area_m2(geometry: BaseGeometry) -> float:
    return crs.to_metric(geometry).area


def to_multipolygon(geometry: BaseGeometry) -> MultiPolygon:
    if geometry.geom_type == "MultiPolygon":
        return geometry
    if geometry.geom_type == "Polygon":
        return MultiPolygon([geometry])
    polygonised = _polygonal_only(geometry)
    if polygonised is None:
        raise ValueError(f"cannot convert {geometry.geom_type} to MultiPolygon")
    return to_multipolygon(polygonised)


def simplify_for_display(geometry: BaseGeometry, tolerance_m: float) -> BaseGeometry:
    """Create a display derivative without touching the analysis geometry.

    Simplification runs in the metric CRS so the tolerance is expressed in
    metres. Only topologically valid output is accepted.
    """
    if tolerance_m <= 0:
        raise ValueError("display tolerance must be positive")
    simplified = crs.to_storage(crs.to_metric(geometry).simplify(tolerance_m, preserve_topology=True))
    if simplified.is_empty:
        raise ValueError("simplification produced an empty geometry")
    if not simplified.is_valid:
        simplified = make_valid(simplified)
    return simplified


def geometry_fingerprint(geometry: BaseGeometry) -> str:
    """Stable hash of a geometry, used to detect duplicates and record repairs."""
    payload = wkt_dumps(geometry, rounding_precision=9, trim=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def detect_duplicate_geometries(features: Sequence[Tuple[str, BaseGeometry]]) -> List[Dict[str, str]]:
    seen: Dict[str, str] = {}
    duplicates: List[Dict[str, str]] = []
    for name, geometry in features:
        fingerprint = geometry_fingerprint(geometry)
        if fingerprint in seen:
            duplicates.append({"name": name, "duplicate_of": seen[fingerprint], "sha256": fingerprint})
        else:
            seen[fingerprint] = name
    return duplicates


def detect_overlaps(features: Sequence[Tuple[str, BaseGeometry]], threshold_m2: float = 1.0) -> List[Dict[str, object]]:
    """Pairwise overlap detection in the metric CRS.

    Boundaries from a single source are expected to be mutually exclusive.
    A positive result is a real topological defect, not a rendering artefact.
    """
    overlaps: List[Dict[str, object]] = []
    metric = [(name, crs.to_metric(geometry)) for name, geometry in features]
    for index, (name, geometry) in enumerate(metric):
        for other_name, other in metric[index + 1 :]:
            if not geometry.intersects(other):
                continue
            area = geometry.intersection(other).area
            if area > threshold_m2:
                overlaps.append({"first": name, "second": other_name, "overlap_m2": round(area, 3)})
    return overlaps


def coverage_gap(parent: BaseGeometry, children: Sequence[BaseGeometry]) -> Dict[str, float]:
    """Area of the parent not covered by any child, and child area outside it."""
    parent_metric = crs.to_metric(parent)
    clip = parent_metric.buffer(0)
    inside_total = 0.0
    outside_total = 0.0
    covered = None
    for child in children:
        child_metric = crs.to_metric(child)
        inside = child_metric.intersection(clip)
        outside_total += child_metric.difference(clip).area
        inside_total += inside.area
        covered = inside if covered is None else covered.union(inside)
    covered_area = covered.area if covered is not None else 0.0
    parent_area = clip.area
    return {
        "parent_area_km2": parent_area / 1_000_000.0,
        "child_area_inside_parent_km2": inside_total / 1_000_000.0,
        "child_area_outside_parent_km2": outside_total / 1_000_000.0,
        "union_inside_parent_km2": covered_area / 1_000_000.0,
        "uncovered_km2": max(parent_area - covered_area, 0.0) / 1_000_000.0,
        "uncovered_pct": (max(parent_area - covered_area, 0.0) / parent_area * 100.0) if parent_area else 0.0,
    }


def geojson_feature(name: str, geometry: BaseGeometry, properties: Optional[Dict[str, object]] = None) -> Dict[str, object]:
    props = {"name": name}
    if properties:
        props.update(properties)
    return {"type": "Feature", "properties": props, "geometry": mapping(geometry)}


def serialise_feature_collection(features: Iterable[Dict[str, object]]) -> str:
    return json.dumps({"type": "FeatureCollection", "features": list(features)}, separators=(",", ":"))


def geometry_from_geojson(payload: Dict[str, object]) -> BaseGeometry:
    return shape(payload)  # type: ignore[arg-type]
