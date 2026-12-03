"""Exposure registry and area-based exposure aggregation.

Nothing in this module invents an exposure statistic. The registry records what
each candidate dataset is, what licence governs it and whether it is actually
held. Every entry that is not held returns `status` other than acquired, and
`exposure_status()` therefore reports exposure as unquantified.

`aggregate_exposure` is the pure aggregation used once a dataset exists. It
preserves the source dataset and reference year for every figure and refuses to
mix reference years silently.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Sequence

ASSET_CLASSES = (
    "population",
    "settlements",
    "roads",
    "public_facilities",
    "agricultural_land",
    "water_infrastructure",
    "economic_assets",
    "administrative_reference",
)

DATASETS: List[dict] = [
    {
        "id": "knbs-census-2019",
        "asset_class": "population",
        "name": "Kenya Population and Housing Census 2019",
        "provider": "Kenya National Bureau of Statistics",
        "product": "2019 census ward-level population",
        "product_version": "2019",
        "coverage": "Kenya, ward and sublocation levels",
        "reference_period": "2019-08",
        "spatial_resolution": "ward / sublocation enumeration areas",
        "methodology": "Full national census enumeration, aggregated to administrative units.",
        "licence": "Kenya government open data; attribution required",
        "permitted_use": "Statistical use with source attribution; not for individual identification.",
        "quality_note": "An enumeration count at its reference date, not a current population estimate.",
        "limitations": (
            "Seven years old relative to 2026: it is not a current population.",
            "Ward boundaries in the census product may differ from the geoBoundaries edition in use.",
            "No individual or household record is used or exposed.",
        ),
        "status": "not_acquired",
        "source_url": "https://www.knbs.or.ke/",
    },
    {
        "id": "worldpop-2020",
        "asset_class": "population",
        "name": "WorldPop constrained population",
        "provider": "WorldPop, University of Southampton",
        "product": "Global 100 m age/sex structure, constrained",
        "product_version": "2020 (R2023A)",
        "coverage": "Kenya",
        "reference_period": "2020",
        "spatial_resolution": "100 m grid",
        "methodology": "Random-forest dasymetric redistribution of census counts using settlement and land-cover covariates.",
        "licence": "CC BY 4.0",
        "permitted_use": "Attribution required; redistribution permitted with citation.",
        "quality_note": "A modelled estimate, not a count.",
        "limitations": (
            "Grid-cell values are estimates with their own error; they are not census counts.",
            "Cannot be used to infer vulnerability of individuals.",
            "Coarse settlement covariates can bias sparsely populated highland areas.",
        ),
        "status": "not_acquired",
        "source_url": "https://www.worldpop.org/",
    },
    {
        "id": "ghsl-settlement",
        "asset_class": "settlements",
        "name": "Global Human Settlement Layer built-up surface",
        "provider": "European Commission Joint Research Centre",
        "product": "GHSL built-up surface and settlement model",
        "product_version": "R2023A",
        "coverage": "Global",
        "reference_period": "1975-2030 epochs",
        "spatial_resolution": "100 m / 1 km",
        "methodology": "Satellite-derived built-up surface classification.",
        "licence": "CC BY 4.0",
        "permitted_use": "Attribution required.",
        "quality_note": "Built-up surface, not building footprints or occupancy.",
        "limitations": ("Not acquired.", "Built-up area does not indicate population or structural vulnerability."),
        "status": "not_acquired",
        "source_url": "https://ghsl.jrc.ec.europa.eu/",
    },
    {
        "id": "osm-roads",
        "asset_class": "roads",
        "name": "OpenStreetMap road network",
        "provider": "OpenStreetMap contributors",
        "product": "Road and track network extract",
        "product_version": "not extracted",
        "coverage": "Nyeri County",
        "reference_period": "continuous",
        "spatial_resolution": "vector",
        "methodology": "Volunteered geographic information.",
        "licence": "ODbL 1.0",
        "permitted_use": "Attribution and share-alike obligations apply.",
        "quality_note": "Completeness varies by area and road class.",
        "limitations": (
            "Not extracted or validated.",
            "A mapped road is not proof of passability, condition or year-round access.",
        ),
        "status": "not_requested",
        "source_url": "https://www.openstreetmap.org/",
    },
    {
        "id": "osm-public-facilities",
        "asset_class": "public_facilities",
        "name": "OpenStreetMap schools, health facilities and water points",
        "provider": "OpenStreetMap contributors",
        "product": "Facility point extract",
        "product_version": "not extracted",
        "coverage": "Nyeri County",
        "reference_period": "continuous",
        "spatial_resolution": "vector points",
        "methodology": "Volunteered geographic information.",
        "licence": "ODbL 1.0",
        "permitted_use": "Attribution and share-alike obligations apply.",
        "quality_note": "Mapping is incomplete and inconsistent between facility types.",
        "limitations": (
            "Not extracted.",
            "A mapped facility is not evidence that it is open, staffed or functional.",
        ),
        "status": "not_requested",
        "source_url": "https://www.openstreetmap.org/",
    },
    {
        "id": "esa-worldcover-2021",
        "asset_class": "agricultural_land",
        "name": "ESA WorldCover",
        "provider": "European Space Agency",
        "product": "Global land cover 10 m",
        "product_version": "v200 2021",
        "coverage": "Global",
        "reference_period": "2021",
        "spatial_resolution": "10 m",
        "methodology": "Sentinel-1/2 supervised classification.",
        "licence": "CC BY 4.0",
        "permitted_use": "Attribution required.",
        "quality_note": "Land-cover class, not a crop-type map.",
        "limitations": (
            "Not acquired; deferred on tile size during Stage 2.",
            "Cropland class does not identify which crop is grown or the growing season.",
        ),
        "status": "not_acquired",
        "source_url": "https://esa-worldcover.org/",
    },
    {
        "id": "kenya-crop-area",
        "asset_class": "agricultural_land",
        "name": "Kenya crop area statistics",
        "provider": "Ministry of Agriculture / KALRO",
        "product": "Sub-county crop area and production statistics",
        "product_version": "not acquired",
        "coverage": "Kenya, sub-county",
        "reference_period": None,
        "spatial_resolution": "sub-county tabular",
        "methodology": "Administrative agricultural reporting.",
        "licence": "Government publication; verify reuse terms",
        "permitted_use": "Not yet established.",
        "quality_note": "Reference year and coverage cannot be stated until the source is obtained.",
        "limitations": (
            "Not acquired, so no crop area, production or crop-distribution claim is made.",
            "Sub-county totals cannot be disaggregated to wards without assumptions.",
        ),
        "status": "not_requested",
        "source_url": "https://kilimo.go.ke/",
    },
    {
        "id": "water-infrastructure",
        "asset_class": "water_infrastructure",
        "name": "Water points, intakes and reservoirs",
        "provider": "County Government of Nyeri / WASREB",
        "product": "Water infrastructure register",
        "product_version": "not acquired",
        "coverage": "Nyeri County",
        "reference_period": None,
        "spatial_resolution": "point / polygon",
        "methodology": "Utility and county asset registers.",
        "licence": "Institutional agreement required",
        "permitted_use": "Not yet established; potentially sensitive infrastructure.",
        "quality_note": "No register has been obtained.",
        "limitations": (
            "Not acquired.",
            "Infrastructure locations may be sensitive; no such data is published without authorisation.",
        ),
        "status": "not_requested",
        "source_url": None,
    },
    {
        "id": "geoboundaries-ken",
        "asset_class": "administrative_reference",
        "name": "geoBoundaries Kenya ADM1-ADM3",
        "provider": "William & Mary geoLab",
        "product": "gbOpen administrative boundaries",
        "product_version": "gbopen-2026-11-02",
        "coverage": "Kenya; Nyeri ADM1-ADM3 validated",
        "reference_period": "2026 edition",
        "spatial_resolution": "vector polygons",
        "methodology": "Compiled open administrative boundaries.",
        "licence": "CC BY 4.0",
        "permitted_use": "Attribution required.",
        "quality_note": "Validated in Stage 3: 37 features, no invalid geometry, 7 flagged parent ambiguities.",
        "limitations": (
            "Administrative reference only; it carries no population or asset attributes.",
            "7 wards have ambiguous constituency attribution in the source.",
        ),
        "status": "acquired",
        "source_url": "https://www.geoboundaries.org/",
    },
]


def all_datasets() -> List[dict]:
    return [dict(item) for item in DATASETS]


def get(dataset_id: str) -> dict:
    for item in DATASETS:
        if item["id"] == dataset_id:
            return dict(item)
    raise KeyError(f"unknown exposure dataset {dataset_id!r}")


def exposure_status() -> dict:
    """Whether any exposure statistic can be computed at all."""
    acquired = [item for item in DATASETS if item["status"] == "acquired"]
    quantitative = [
        item for item in acquired
        if item["asset_class"] in {"population", "settlements", "roads", "public_facilities",
                                   "agricultural_land", "water_infrastructure"}
    ]
    return {
        "available": bool(quantitative),
        "quantified_asset_classes": sorted({item["asset_class"] for item in quantitative}),
        "acquired_datasets": [item["id"] for item in acquired],
        "missing_asset_classes": sorted(
            set(ASSET_CLASSES) - {"administrative_reference"} - {item["asset_class"] for item in quantitative}
        ),
        "reason": (
            None if quantitative else
            "No population, settlement, road, facility, agricultural-land or water-infrastructure "
            "dataset has been acquired. Only administrative boundaries are held, and a boundary "
            "contains no exposure attribute. No population figure is estimated or inferred."
        ),
        "note": (
            "Exposure must be computed from a held dataset at its own resolution and reference "
            "year. It is never derived from a hazard indicator."
        ),
    }


def aggregate_exposure(
    records: Sequence[dict],
    *,
    expected_areas: Iterable[str] | None = None,
) -> dict:
    """Aggregate exposure records by area, refusing to hide gaps.

    Each record must carry `area`, `asset_class`, `value`, `dataset` and
    `reference_year`. The result keeps the source and reference year per area,
    reports coverage against `expected_areas`, and never sums across datasets or
    reference years.
    """
    areas = sorted({record["area"] for record in records})
    expected = sorted(set(expected_areas)) if expected_areas is not None else areas
    grouped: Dict[str, Dict[str, dict]] = {}
    problems: List[str] = []

    for record in records:
        missing = [key for key in ("area", "asset_class", "value", "dataset", "reference_year") if key not in record]
        if missing:
            problems.append(f"record for {record.get('area', '?')} missing {', '.join(missing)}")
            continue
        if record["asset_class"] not in ASSET_CLASSES:
            problems.append(f"unknown asset class {record['asset_class']!r}")
            continue
        if not isinstance(record["value"], (int, float)) or record["value"] < 0:
            problems.append(f"invalid value for {record['area']} {record['asset_class']}")
            continue
        key = (record["dataset"], record["reference_year"], record["asset_class"])
        bucket = grouped.setdefault(record["area"], {}).setdefault(
            record["asset_class"],
            {"value": 0.0, "dataset": record["dataset"], "reference_year": record["reference_year"], "sources": set()},
        )
        if (bucket["dataset"], bucket["reference_year"]) != (record["dataset"], record["reference_year"]):
            problems.append(
                f"{record['area']} {record['asset_class']} mixes {bucket['dataset']} ({bucket['reference_year']}) "
                f"with {record['dataset']} ({record['reference_year']})"
            )
            continue
        bucket["value"] += float(record["value"])
        bucket["sources"].add(record["dataset"])

    rows = []
    for area in expected:
        assets = grouped.get(area, {})
        rows.append({
            "area": area,
            "assets": {
                asset_class: {
                    "value": round(payload["value"], 4),
                    "dataset": payload["dataset"],
                    "reference_year": payload["reference_year"],
                    "sources": sorted(payload["sources"]),
                }
                for asset_class, payload in assets.items()
            },
            "asset_classes_present": sorted(assets),
        })

    covered = sum(1 for row in rows if row["asset_classes_present"])
    return {
        "available": bool(records) and not problems,
        "areas_expected": len(expected),
        "areas_with_exposure": covered,
        "coverage_pct": round(covered / len(expected) * 100, 2) if expected else 0.0,
        "rows": rows,
        "problems": problems,
        "note": (
            "Exposure values retain their source dataset and reference year. A value is a "
            "modelled or enumerated estimate, never an exact count of people or assets."
        ),
    }
