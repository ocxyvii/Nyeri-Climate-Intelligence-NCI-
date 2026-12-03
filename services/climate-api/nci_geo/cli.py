"""Command-line entry points for geospatial work.

    nci-geo validate  --county 019 --adm1 ... --adm2 ... --adm3 ...
    nci-geo load      --county 019 --adm1 ... --dataset-slug ... --version ...
    nci-geo raster    --path ... --layer-slug nyeri-dem-30m --storage-path ...
    nci-geo zonal     --raster ... --layer-slug ... --level ward

Long-running work happens here, not in an HTTP handler.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, Optional

from shapely.geometry import shape

from . import boundaries, crs, raster
from .admin_reference import COUNTY_CODE_ALIASES, county_by_code
from .store import GeoStore


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _dsn() -> str:
    dsn = _env("NCI_DATABASE_URL") or _env("DATABASE_URL")
    if not dsn:
        raise SystemExit(
            "NCI_DATABASE_URL is not set. Apply supabase/migrations/* to a PostGIS "
            "database and export its connection string first."
        )
    return dsn


def _add_source_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--county", default="019", help="official county code (Nyeri = 019)")
    parser.add_argument("--adm1", required=True, type=Path, help="county GeoJSON")
    parser.add_argument("--adm2", required=True, type=Path, help="constituency GeoJSON")
    parser.add_argument("--adm3", required=True, type=Path, help="ward GeoJSON")
    parser.add_argument("--provider", default="geoBoundaries (William & Mary geoLab)")
    parser.add_argument(
        "--licence", default="ADM1 Public Domain; ADM2 CC BY 3.0 IGO; ADM3 CC BY 4.0"
    )
    parser.add_argument("--version-label", default="gbOpen 2026-11-02")
    parser.add_argument(
        "--source-url", default="https://www.geoboundaries.org/api/current/gbOpen/KEN/ADM1/"
    )
    parser.add_argument("--published-date", default="2026-11-02")
    parser.add_argument("--acquired-date", default="")
    parser.add_argument("--display-tolerance-m", type=float, default=boundaries.DISPLAY_TOLERANCE_M)


def _parse_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise SystemExit(f"invalid ISO date: {value}") from None


def _bundle_from_args(args: argparse.Namespace) -> boundaries.BoundaryBundle:
    reference = county_by_code(args.county) or county_by_code(
        COUNTY_CODE_ALIASES.get(args.county, "")
    )
    if reference is None:
        raise SystemExit(
            f"county {args.county} is not a verified administrative reference; "
            "add it to nci_geo/admin_reference.py before loading boundaries"
        )
    source = {
        "provider": args.provider,
        "licence": args.licence,
        "version_label": args.version_label,
        "source_url": args.source_url,
        "published_date": args.published_date,
        "acquired_date": args.acquired_date or boundaries.acquired_date_from([args.adm1]),
        "files": {
            "adm1": str(args.adm1),
            "adm2": str(args.adm2),
            "adm3": str(args.adm3),
        },
        "levels": reference.source_levels,
    }
    return boundaries.build_bundle(
        reference=reference,
        county_path=args.adm1,
        adm2_path=args.adm2,
        adm3_path=args.adm3,
        source=source,
        display_tolerance_m=args.display_tolerance_m,
    )


def command_validate(args: argparse.Namespace) -> int:
    bundle = _bundle_from_args(args)
    output = args.output or Path("data/reports") / f"boundary-validation-{args.county}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "status": bundle.status,
        "county_code": bundle.reference.code,
        "county_name": bundle.reference.name,
        **bundle.report,
        "repairs": bundle.repairs,
    }
    output.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    print(f"status: {bundle.status}")
    for check in bundle.checks:
        print(f"  [{check.status:7}] {check.name}: {check.message}")
    print(f"report: {output}")
    return 0 if bundle.status != "invalid" else 1


def command_load(args: argparse.Namespace) -> int:
    bundle = _bundle_from_args(args)
    if bundle.status == "invalid":
        print("boundary validation failed; refusing to load. Run `nci-geo validate` for details.")
        return 1

    store = GeoStore(_dsn())
    dataset_version_id = args.dataset_version_id
    if not dataset_version_id and args.dataset_slug and args.version:
        dataset_version_id = _resolve_dataset_version(args.dataset_slug, args.version, _dsn())
    if not dataset_version_id:
        raise SystemExit(
            "a registry dataset version is required: pass --dataset-slug and --version, "
            "or --dataset-version-id"
        )

    slug_prefix = args.slug_prefix or f"geoboundaries-ken-{args.version_label.replace(' ', '-').lower()}"
    result = store.load_boundaries(
        bundle,
        dataset_version_id=dataset_version_id,
        slug_prefix=slug_prefix,
        provider=args.provider,
        licence=args.licence,
        version_label=args.version_label,
        source_url=args.source_url,
        published_date=_parse_date(args.published_date),
        acquired_date=_parse_date(args.acquired_date) or boundaries.acquired_date_from([args.adm1]),
        approved_by=args.approved_by,
    )
    print(json.dumps(
        {
            "county_id": result.county_id,
            "boundary_versions": result.boundary_version_ids,
            "areas_loaded": len(result.administrative_area_ids),
            "repairs_recorded": len(result.repair_ids),
            "status": bundle.status,
        },
        indent=2,
    ))
    return 0


def command_raster(args: argparse.Namespace) -> int:
    path = Path(args.path)
    metadata = raster.inspect_raster(path)
    if args.dry_run:
        print(json.dumps(metadata.as_dict(), indent=2))
        return 0
    store = GeoStore(_dsn())
    layer_id = store.upsert_layer(
        slug=args.layer_slug,
        name=args.layer_name or args.layer_slug.replace("-", " ").title(),
        description=args.description,
        kind="raster",
        category=args.category,
        provider=args.provider,
        licence=args.licence,
        attribution=args.attribution,
        units=args.units,
        temporal_coverage=args.temporal_coverage,
        spatial_resolution_m=round(max(metadata.resolution_m_x, metadata.resolution_m_y), 3),
        crs_srid=metadata.crs_epsg,
        is_published=args.publish,
    )
    product_id = store.upsert_raster_product(
        layer_id=layer_id,
        metadata=metadata,
        storage_bucket=args.bucket,
        storage_path=args.storage_path or f"datasets/{args.layer_slug}/{path.name}",
        file_format=args.file_format,
        processing_version=args.processing_version,
    )
    print(json.dumps({"layer_id": layer_id, "raster_product_id": product_id, **metadata.as_dict()}, indent=2))
    return 0


def command_zonal(args: argparse.Namespace) -> int:
    store = GeoStore(_dsn())
    service = _service(_dsn())
    areas = service.areas(county_code=args.county, level=args.level, limit=500)["items"]
    if not areas:
        raise SystemExit(f"no {args.level} areas loaded for county {args.county}")

    area_geometry = {}
    for item in areas:
        detail = service.area(item["id"], include_geometry=True)
        area_geometry[item["id"]] = shape(_as_geojson(detail["geometry"]))

    results = []
    for area_id, geometry in area_geometry.items():
        stats = raster.zonal_statistics(Path(args.raster), geometry, band=args.band)
        store.upsert_zonal_statistics(
            raster_product_id=args.raster_product_id,
            admin_area_id=area_id,
            variable=args.variable,
            unit=args.units,
            result=stats,
            dataset_version_id=args.dataset_version_id,
            is_published=args.publish,
            tool_versions={"nci_geo": "0.3.0", "rasterio": _rasterio_version()},
        )
        results.append({"admin_area_id": area_id, **stats["values"], "coverage_pct": stats["coverage_pct"]})
    print(json.dumps({"admin_areas": len(results), "method": results[0]["method"] if results else None, "results": results}, indent=2, default=str))
    return 0


def _as_geojson(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def _rasterio_version() -> str:
    import rasterio

    return rasterio.__version__


def _service(dsn: str):
    from .service import GeoService

    return GeoService(dsn)


def _resolve_dataset_version(dataset_slug: str, version_label: str, dsn: str) -> Optional[str]:
    import psycopg

    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            """
            select v.id
            from public.dataset_versions v
            join public.datasets d on d.id = v.dataset_id
            where d.slug = %s and v.version_label = %s
            """,
            (dataset_slug, version_label),
        ).fetchone()
    return str(row[0]) if row else None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nci-geo",
        description="NCI geospatial validation, boundary loading and raster registration.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate", help="validate a boundary edition")
    _add_source_arguments(validate_parser)
    validate_parser.add_argument("--output", type=Path)
    validate_parser.set_defaults(handler=command_validate)

    load_parser = subparsers.add_parser("load", help="load a validated boundary edition into PostGIS")
    _add_source_arguments(load_parser)
    load_parser.add_argument("--dataset-slug", default="geoboundaries-ken")
    load_parser.add_argument("--version", default="gbopen-2026-11-02")
    load_parser.add_argument("--dataset-version-id")
    load_parser.add_argument("--slug-prefix")
    load_parser.add_argument("--approved-by")
    load_parser.set_defaults(handler=command_load)

    raster_parser = subparsers.add_parser("raster", help="inspect and register a raster product")
    raster_parser.add_argument("--path", required=True, type=Path)
    raster_parser.add_argument("--layer-slug", required=True)
    raster_parser.add_argument("--layer-name")
    raster_parser.add_argument("--description")
    raster_parser.add_argument("--category", default="terrain")
    raster_parser.add_argument("--provider", default="Copernicus / ESA")
    raster_parser.add_argument("--licence", default="Copernicus DEM free and open, attribution required")
    raster_parser.add_argument("--attribution", default="ESA / Copernicus DEM")
    raster_parser.add_argument("--units", default="m")
    raster_parser.add_argument("--temporal-coverage")
    raster_parser.add_argument("--bucket", default="nci-datasets")
    raster_parser.add_argument("--storage-path")
    raster_parser.add_argument("--file-format", default="geotiff")
    raster_parser.add_argument("--processing-version")
    raster_parser.add_argument("--publish", action="store_true")
    raster_parser.add_argument("--dry-run", action="store_true")
    raster_parser.set_defaults(handler=command_raster)

    zonal_parser = subparsers.add_parser("zonal", help="compute zonal statistics for a registered raster")
    zonal_parser.add_argument("--raster", required=True, type=Path)
    zonal_parser.add_argument("--raster-product-id", required=True)
    zonal_parser.add_argument("--variable", required=True)
    zonal_parser.add_argument("--units", required=True)
    zonal_parser.add_argument("--county", default="019")
    zonal_parser.add_argument("--level", default="ward")
    zonal_parser.add_argument("--band", type=int, default=1)
    zonal_parser.add_argument("--dataset-version-id")
    zonal_parser.add_argument("--publish", action="store_true")
    zonal_parser.set_defaults(handler=command_zonal)

    return parser


def main(argv: Optional[list] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
