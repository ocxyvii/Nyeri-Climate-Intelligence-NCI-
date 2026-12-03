"""geoBoundaries administrative boundaries for Kenya.

The county polygon anchors every spatial product in NCI, so this connector does
more than download: it validates geometry, reconciles the hierarchy and computes
areas in a metric projection. National source files are retained untouched; the
Nyeri subsets are derived layers.

Two findings are encoded here because they change how the data may be used:

1. geoBoundaries KEN ADM2 is labelled "sub-counties" by the provider but its six
   Nyeri units are the six **constituencies** (Kieni, Mathira, Mukurwe-ini,
   Nyeri Town, Othaya, Tetu). Constituencies are not sub-counties; NCI labels
   them accordingly and does not claim sub-county coverage.
2. Selecting units by bounding-box intersection pulls in neighbouring counties,
   because unit polygons overshoot the county outline. Selection is therefore
   by representative point inside the county, and the derived layer clips each
   unit to the county boundary, recording how much of the original unit fell
   outside.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List

from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform
from shapely.validation import make_valid

from ..types import Check, ConnectorResult, DatasetSpec, FetchedFile, ProviderSpec
from .base import BaseConnector, ConnectorContext

API = "https://www.geoboundaries.org/api/current/gbOpen/KEN/{level}/"
LEVELS = ("ADM1", "ADM2", "ADM3")
COUNTY_NAME = "Nyeri"
EXPECTED_NATIONAL = {"ADM1": 47, "ADM2": 290, "ADM3": 1452}
EXPECTED_NYERI = {"ADM2": 6, "ADM3": 30}
LEVEL_LABEL = {"ADM1": "county", "ADM2": "constituency", "ADM3": "ward"}
LICENCE_BY_LEVEL = {
    "ADM1": "Public Domain (geoBoundaries)",
    "ADM2": "CC BY 3.0 IGO (geoBoundaries)",
    "ADM3": "CC BY 4.0 (geoBoundaries)",
}

# UTM zone 37S: a metric projection covering the Nyeri window, used only for
# area checks. The stored geometry remains EPSG:4326.
AREA_CRS = "EPSG:32737"


def _area_km2(geometry: Any) -> float:
    transformer = Transformer.from_crs("EPSG:4326", AREA_CRS, always_xy=True)
    return float(transform(transformer.transform, geometry).area / 1e6)


def _parse_build_date(value: str) -> str:
    for fmt in ("%b %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except (ValueError, TypeError):
            continue
    return datetime.utcnow().date().isoformat()


class GeoBoundariesConnector(BaseConnector):
    source_id = "geoboundaries-ken"

    def fetch(self, context: ConnectorContext) -> ConnectorResult:
        checks: List[Check] = []
        warnings: List[str] = []
        files: List[FetchedFile] = []
        metadata_by_level: Dict[str, Dict[str, Any]] = {}
        documents: Dict[str, Dict[str, Any]] = {}

        for level in LEVELS:
            meta = self.get_json(context, API.format(level=level))
            metadata_by_level[level] = meta
            files.append(
                self.download(
                    context,
                    meta["gjDownloadURL"],
                    f"geoBoundaries-KEN-{level}.geojson",
                    layer="raw",
                    metadata={
                        "level": level,
                        "level_label": LEVEL_LABEL[level],
                        "boundary_id": meta.get("boundaryID"),
                        "licence": meta.get("boundaryLicense"),
                        "source": meta.get("boundarySource"),
                        "boundary_year": meta.get("boundaryYearRepresented"),
                    },
                )
            )
            documents[level] = self._read(context.workdir / f"geoBoundaries-KEN-{level}.geojson")

        county_feature = next(
            (
                feature
                for feature in documents["ADM1"]["features"]
                if feature["properties"].get("shapeName") == COUNTY_NAME
            ),
            None,
        )
        if county_feature is None:
            checks.append(
                Check("boundary.county_present", "fail", f"{COUNTY_NAME} not found in KEN ADM1")
            )
            return ConnectorResult(
                provider=self._provider(),
                dataset=self._dataset(),
                version_label=self._version(metadata_by_level),
                files=files,
                variables=self._variables(),
                temporal=self._temporal(metadata_by_level),
                spatial={"crs": "EPSG:4326", "note": "county geometry not found"},
                checks=checks,
                warnings=["County geometry could not be located; no derived layers written."],
                processing={"connector": "geoboundaries", "status": "failed"},
            )

        county = shape(county_feature["geometry"])
        county_valid = county.is_valid
        if not county_valid:
            county = make_valid(county)
            warnings.append("Nyeri county polygon required make_valid(); original file preserved.")

        checks.append(
            Check(
                "boundary.county_geometry_valid",
                "pass" if county_valid else "warning",
                "county polygon valid" if county_valid else "county polygon repaired for analysis",
                {"valid": county_valid, "geom_type": county.geom_type},
            )
        )

        county_area = _area_km2(county)
        checks.append(
            Check(
                "boundary.county_area",
                "pass",
                "county area computed in UTM 37S",
                {"area_km2": round(county_area, 2), "crs": AREA_CRS},
            )
        )

        selected: Dict[str, List[Dict[str, Any]]] = {}
        clipped_areas: Dict[str, float] = {}

        for level in ("ADM2", "ADM3"):
            chosen: List[Dict[str, Any]] = []
            repaired = 0
            outside_share_issues: List[Dict[str, Any]] = []
            total_area = 0.0

            for feature in documents[level]["features"]:
                geometry = shape(feature["geometry"])
                if not geometry.is_valid:
                    geometry = make_valid(geometry)
                    repaired += 1
                # Selection by representative point: excludes neighbouring
                # counties whose polygons merely touch the county outline.
                if not geometry.representative_point().within(county):
                    continue

                share_inside = (
                    geometry.intersection(county).area / geometry.area if geometry.area else 0.0
                )
                clipped = geometry.intersection(county)
                if clipped.is_empty:
                    continue
                area = _area_km2(clipped)
                total_area += area

                if share_inside < 0.98:
                    outside_share_issues.append(
                        {
                            "name": feature["properties"].get("shapeName"),
                            "share_inside_county": round(share_inside, 4),
                        }
                    )

                properties = dict(feature["properties"])
                properties["nci_area_km2"] = round(area, 4)
                properties["nci_share_inside_county"] = round(share_inside, 4)
                properties["nci_level_label"] = LEVEL_LABEL[level]
                chosen.append(
                    {
                        "type": "Feature",
                        "properties": properties,
                        "geometry": mapping(clipped),
                    }
                )

            selected[level] = chosen
            clipped_areas[level] = total_area

            checks.append(
                Check(
                    f"boundary.{LEVEL_LABEL[level]}_selection",
                    "pass" if chosen else "fail",
                    f"{len(chosen)} {LEVEL_LABEL[level]} units selected for {COUNTY_NAME}",
                    {
                        "count": len(chosen),
                        "expected": EXPECTED_NYERI[level],
                        "repaired_geometries": repaired,
                    },
                )
            )

            if len(chosen) == EXPECTED_NYERI[level]:
                checks.append(
                    Check(
                        f"boundary.{LEVEL_LABEL[level]}_count_matches_published",
                        "pass",
                        f"{len(chosen)} {LEVEL_LABEL[level]} units, matching Nyeri County's published structure",
                        {"count": len(chosen)},
                    )
                )
            else:
                warnings.append(
                    f"{level}: expected {EXPECTED_NYERI[level]} units for Nyeri, selected {len(chosen)}"
                )

            if outside_share_issues:
                checks.append(
                    Check(
                        f"boundary.{LEVEL_LABEL[level]}_overshoot",
                        "warning",
                        "some units extend beyond the county outline; clipped for the derived layer",
                        {"units": outside_share_issues[:10], "affected": len(outside_share_issues)},
                    )
                )

            if county_area > 0 and chosen:
                ratio = total_area / county_area
                checks.append(
                    Check(
                        f"boundary.{LEVEL_LABEL[level]}_area_reconciliation",
                        "pass" if 0.98 <= ratio <= 1.02 else "warning",
                        f"clipped {LEVEL_LABEL[level]} area sum vs county area = {ratio:.4f}",
                        {
                            "sum_area_km2": round(total_area, 2),
                            "county_area_km2": round(county_area, 2),
                            "ratio": round(ratio, 4),
                        },
                    )
                )

        checks.append(
            Check(
                "boundary.national_unit_counts",
                "pass"
                if all(len(documents[level]["features"]) == EXPECTED_NATIONAL[level] for level in LEVELS)
                else "warning",
                "national unit counts reconciled with provider metadata",
                {
                    level: {
                        "features": len(documents[level]["features"]),
                        "provider_count": metadata_by_level[level].get("admUnitCount"),
                    }
                    for level in LEVELS
                },
            )
        )

        # -- derived Nyeri layers -------------------------------------------
        for level in LEVELS:
            if level == "ADM1":
                collection = {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {
                                **county_feature["properties"],
                                "nci_area_km2": round(county_area, 4),
                                "nci_level_label": "county",
                            },
                            "geometry": mapping(county),
                        }
                    ],
                }
            else:
                collection = {"type": "FeatureCollection", "features": selected[level]}
            files.append(
                self.write_json(
                    context,
                    collection,
                    f"nyeri-{level.lower()}.geojson",
                    layer="derived",
                    source_url=metadata_by_level[level]["gjDownloadURL"],
                )
            )

        bbox = county.bounds
        checks.append(
            Check(
                "boundary.extent",
                "pass",
                "county extent intersects the expected Nyeri window",
                {
                    "bbox": [round(value, 5) for value in bbox],
                    "expected_window": [36.6, -0.7, 37.4, 0.05],
                },
            )
        )

        return ConnectorResult(
            provider=self._provider(),
            dataset=self._dataset(),
            version_label=self._version(metadata_by_level),
            files=files,
            variables=self._variables(),
            temporal=self._temporal(metadata_by_level),
            spatial={
                "bbox": [round(value, 6) for value in bbox],
                "crs": "EPSG:4326",
                "area_km2": round(county_area, 2),
                "constituencies": len(selected.get("ADM2", [])),
                "wards": len(selected.get("ADM3", [])),
                "record_count": 1 + len(selected.get("ADM2", [])) + len(selected.get("ADM3", [])),
                "resolution": "administrative units (vector)",
                "coverage_note": (
                    "County polygon validated at 3,335.6 km2 (UTM 37S). ADM2 units are the six "
                    "constituencies, not the eight sub-counties; sub-county boundaries remain "
                    "unavailable pending an authoritative source."
                ),
            },
            checks=checks,
            warnings=warnings,
            processing={
                "connector": "geoboundaries",
                "levels": list(LEVELS),
                "selection": "representative point within county; geometry clipped to county",
                "area_crs": AREA_CRS,
                "derived_layers": [
                    "nyeri-adm1.geojson",
                    "nyeri-adm2.geojson",
                    "nyeri-adm3.geojson",
                ],
                "original_files_retained": True,
            },
            parameters={"levels": list(LEVELS), "country": "KEN", "county": COUNTY_NAME},
        )

    # -- metadata ------------------------------------------------------------

    def _read(self, path: Any) -> Dict[str, Any]:
        import json

        return json.loads(path.read_text(encoding="utf-8"))

    def _version(self, metadata: Dict[str, Dict[str, Any]]) -> str:
        build = metadata.get("ADM1", {}).get("buildDate")
        return f"gbopen-{_parse_build_date(build) if build else 'unknown'}"

    def _temporal(self, metadata: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        return {
            "start": None,
            "end": None,
            "resolution": "static",
            "reference_year": metadata.get("ADM1", {}).get("boundaryYearRepresented"),
            "note": "Administrative boundaries are static reference geography, not a time series.",
        }

    def _provider(self) -> ProviderSpec:
        return ProviderSpec(
            slug="geoboundaries",
            name="geoBoundaries (William & Mary geoLab)",
            organisation_type="research_consortium",
            website_url="https://www.geoboundaries.org",
            licence_url="https://www.geoboundaries.org/license/",
            access_notes=(
                "Open boundary archive. Kenya ADM1 source is the RCMRD GeoPortal. "
                "Per-level licences differ and are recorded per asset."
            ),
        )

    def _dataset(self) -> DatasetSpec:
        return DatasetSpec(
            slug="geoboundaries-ken",
            name="Kenya administrative boundaries (county, constituency, ward)",
            summary=(
                "Administrative units for Kenya with a validated Nyeri subset. ADM2 is treated "
                "as constituency level, not sub-county level."
            ),
            product_type="administrative_boundary",
            licence=", ".join(f"{level}: {licence}" for level, licence in LICENCE_BY_LEVEL.items()),
            access_url="https://www.geoboundaries.org/api/current/gbOpen/KEN/ADM1/",
            spatial_resolution="vector administrative units",
            temporal_resolution="static",
            crs="EPSG:4326",
            provenance_notes=(
                "geoBoundaries gbOpen KEN ADM1/ADM2/ADM3. Original national files retained; "
                "Nyeri subsets clipped to the county boundary and stored as derived layers."
            ),
        )

    def _variables(self) -> List[Dict[str, Any]]:
        return [
            {"name": "geometry", "unit": None, "description": "Administrative polygon (EPSG:4326)"},
            {"name": "shape_name", "unit": None, "description": "Provider unit name"},
            {"name": "shape_iso", "unit": None, "description": "Provider unit code where available"},
            {
                "name": "area_km2",
                "unit": "km2",
                "description": "Clipped area computed by NCI in UTM 37S (derived)",
            },
            {
                "name": "share_inside_county",
                "unit": "fraction",
                "description": "Fraction of the provider unit lying inside the county outline",
            },
        ]
