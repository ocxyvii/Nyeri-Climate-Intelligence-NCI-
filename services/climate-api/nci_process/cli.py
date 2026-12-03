"""`nci-process` command line.

Processing runs outside the web service: a request handler never reads a
multi-decade series or a raster window.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Optional

from . import provenance, variables
from .products import build_elevation_products, build_power_products
from .quality import summarise_reports


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _default_output(pipeline: str, name: str) -> Path:
    root = Path(__file__).resolve().parents[3]
    return root / "data" / "derived" / "nci-process" / pipeline / f"{name}.json"


def command_variables(args: argparse.Namespace) -> int:
    payload = variables.dictionary()
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0
    for item in payload:
        print(f"{item['name']:<26} {item['canonical_unit']:<14} {item['aggregation']:<6} {item['label']}")
    return 0


def command_inspect(args: argparse.Namespace) -> int:
    path = Path(args.path)
    if path.suffix.lower() == ".json":
        from .products import read_power_file

        series = read_power_file(path)
        print(json.dumps(
            {
                "kind": "nasa-power-daily",
                "site": series.site,
                "location": {
                    "latitude": series.latitude,
                    "longitude": series.longitude,
                    "elevation_m": series.elevation_m,
                },
                "time_standard": series.time_standard,
                "fill_value": series.fill_value,
                "declared_start": series.declared_start.isoformat(),
                "declared_end": series.declared_end.isoformat(),
                "parameters": {
                    name: {"unit": series.parameter_units[name], "longname": series.parameter_longnames[name]}
                    for name in series.parameters
                },
            },
            indent=2,
        ))
        return 0
    if path.suffix.lower() in {".tif", ".tiff"}:
        from nci_geo.raster import inspect_raster

        print(json.dumps(inspect_raster(path).as_dict(), indent=2))
        return 0
    print(f"unsupported file type: {path.suffix}", file=sys.stderr)
    return 2


def command_power(args: argparse.Namespace) -> int:
    path = Path(args.path)
    run = provenance.ProcessingRun(
        pipeline="nasa-power-daily-validated",
        parameters={
            "dataset_slug": "nasa-power-daily",
            "minimum_completeness": args.minimum_completeness,
            "canonical_variables": sorted(variables.CANONICAL_VARIABLES),
        },
    )
    run.add_input(path, role="raw", dataset_slug="nasa-power-daily")
    run.step("read", detail={"format": "NASA POWER daily JSON"})
    payload = build_power_products(path, minimum_completeness=args.minimum_completeness)
    run.step("validate", detail={"quality": payload["quality"]["status"]})
    run.step("aggregate", detail={"rows": len(payload["aggregates"])})
    for conversion in payload["conversions"]:
        run.add_conversion(conversion)

    output = Path(args.output) if args.output else _default_output(
        "nasa-power", f"{payload['site'].lower().replace(' ', '-')}-{date.today().isoformat()}"
    )
    _write(output, payload)
    run.add_output(output, kind="analysis_ready")
    run.finish("succeeded" if payload["quality"]["status"] != "failed" else "failed")

    manifest_path = Path(args.manifest) if args.manifest else output.with_suffix(".manifest.json")
    manifest = run.write(manifest_path)

    print(json.dumps(
        {
            "site": payload["site"],
            "output": str(output),
            "manifest": str(manifest_path),
            "config_hash": manifest["config_hash"],
            "quality": {
                "status": payload["quality"]["status"],
                "failed": payload["quality"]["failed"],
                "warnings": payload["quality"]["warnings"],
            },
            "aggregates": len(payload["aggregates"]),
            "variables": [item["variable"] for item in payload["availability"]],
        },
        indent=2,
    ))
    return 0 if payload["quality"]["status"] != "failed" else 1


def command_elevation(args: argparse.Namespace) -> int:
    dem = Path(args.dem)
    adm3 = Path(args.adm3)
    run = provenance.ProcessingRun(
        pipeline="copernicus-dem-glo30-ward-elevation",
        parameters={"band": args.band, "method": "pixel_centre"},
    )
    run.add_input(dem, role="raw", dataset_slug="copernicus-dem-glo30")
    run.add_input(adm3, role="boundaries", dataset_slug="geoboundaries-ken")
    run.step("read", detail={"format": "GeoTIFF + GeoJSON ADM3"})
    payload = build_elevation_products(dem, adm3, band=args.band)
    run.step("zonal", detail={"areas": len(payload["areas"])})

    output = Path(args.output) if args.output else _default_output(
        "elevation", f"nyeri-wards-{date.today().isoformat()}"
    )
    _write(output, payload)
    run.add_output(output, kind="analysis_ready")
    run.finish("succeeded")
    manifest_path = Path(args.manifest) if args.manifest else output.with_suffix(".manifest.json")
    manifest = run.write(manifest_path)

    print(json.dumps(
        {
            "output": str(output),
            "manifest": str(manifest_path),
            "config_hash": manifest["config_hash"],
            "areas": len(payload["areas"]),
            "resolution_m": payload["source"]["resolution_m"],
        },
        indent=2,
    ))
    return 0


def command_load(args: argparse.Namespace) -> int:
    """Persist a products file and its manifest to PostGIS."""
    import os

    from .store import ProcessingStore

    dsn = os.environ.get("NCI_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not dsn:
        print("NCI_DATABASE_URL is not set; nothing was written", file=sys.stderr)
        return 2

    products = json.loads(Path(args.products).read_text(encoding="utf-8"))
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    manifest.setdefault("quality_summary", products.get("quality", {}))

    store = ProcessingStore(dsn)
    variables_written = store.upsert_variables()
    run_id = store.upsert_run(manifest)
    steps = store.replace_steps(run_id, manifest.get("steps", []))
    rows = store.replace_products(run_id, products)

    print(json.dumps(
        {
            "run_id": run_id,
            "config_hash": manifest["config_hash"],
            "variables": variables_written,
            "steps": steps,
            "products_written": rows,
        },
        indent=2,
    ))
    return 0


def command_report(args: argparse.Namespace) -> int:
    payload = json.loads(Path(args.products).read_text(encoding="utf-8"))
    if "availability" in payload:
        print(f"site: {payload.get('site')}")
        print(f"quality: {payload['quality']['status']}")
        for item in payload["availability"]:
            print(
                f"  {item['variable']:<24} {item['first_date']} -> {item['last_date']} "
                f"{item['completeness_pct']:>6.2f}% {item['status']}"
            )
        rows = payload.get("aggregates", [])
        complete = sum(1 for row in rows if row.get("status") == "complete")
        partial = sum(1 for row in rows if row.get("status") == "partial")
        missing = sum(1 for row in rows if row.get("status") == "missing")
        print(f"aggregates: {len(rows)} total, {complete} complete, {partial} partial, {missing} missing")
        return 0
    if "areas" in payload:
        print(f"product: {payload.get('product')}")
        print(f"areas: {len(payload['areas'])}")
        return 0
    print("unrecognised products file", file=sys.stderr)
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nci-process",
        description="NCI Stage 4 processing: validate, harmonise and aggregate acquired climate data.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    variables_parser = subparsers.add_parser("variables", help="print the canonical variable dictionary")
    variables_parser.add_argument("--json", action="store_true")
    variables_parser.set_defaults(handler=command_variables)

    inspect_parser = subparsers.add_parser("inspect", help="metadata of an acquired file")
    inspect_parser.add_argument("--path", required=True)
    inspect_parser.set_defaults(handler=command_inspect)

    power_parser = subparsers.add_parser("power", help="process a NASA POWER daily JSON file")
    power_parser.add_argument("--path", required=True)
    power_parser.add_argument("--output", type=Path)
    power_parser.add_argument("--manifest", type=Path)
    power_parser.add_argument("--minimum-completeness", type=float, default=90.0)
    power_parser.set_defaults(handler=command_power)

    elevation_parser = subparsers.add_parser("elevation", help="DEM elevation statistics per ward")
    elevation_parser.add_argument("--dem", required=True)
    elevation_parser.add_argument("--adm3", required=True)
    elevation_parser.add_argument("--band", type=int, default=1)
    elevation_parser.add_argument("--output", type=Path)
    elevation_parser.add_argument("--manifest", type=Path)
    elevation_parser.set_defaults(handler=command_elevation)

    load_parser = subparsers.add_parser("load", help="persist products and manifest to PostGIS")
    load_parser.add_argument("--products", required=True)
    load_parser.add_argument("--manifest", required=True)
    load_parser.set_defaults(handler=command_load)

    report_parser = subparsers.add_parser("report", help="summarise a products file")
    report_parser.add_argument("--products", required=True)
    report_parser.set_defaults(handler=command_report)

    return parser


def main(argv: Optional[list] = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
