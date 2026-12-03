"""Command line entry point: `nci-ingest`.

Examples
--------
    nci-ingest sources
    nci-ingest run --source geoboundaries-ken
    nci-ingest run --all --dry-run
    nci-ingest report
    nci-ingest inspect --file data/objects/nci-datasets/.../file.tif
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .catalogue import load_catalogue
from .connectors import connector_ids
from .formats import detect_format
from .http import HttpClient
from .logging_setup import configure_logging
from .pipeline import Pipeline
from .registry import Registry
from .settings import Settings
from .storage import LocalObjectStore, SupabaseStorageStore
from .validation import sha256_file


def _build_store(settings: Settings) -> Any:
    settings.validate()
    if settings.storage_backend == "supabase":
        return SupabaseStorageStore(
            settings.supabase_url, settings.supabase_service_key, settings.bucket
        )
    return LocalObjectStore(settings.data_root / "objects" / settings.bucket, settings.bucket)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nci-ingest",
        description="NCI climate data acquisition and registration.",
    )
    parser.add_argument("--log-level", default="info")

    sub = parser.add_subparsers(dest="command", required=True)

    sources = sub.add_parser("sources", help="list the source catalogue")
    sources.add_argument("--status", help="filter by access status")
    sources.add_argument("--json", action="store_true")

    run = sub.add_parser("run", help="acquire and register one or more sources")
    run.add_argument("--source", action="append", default=[])
    run.add_argument("--all", action="store_true", help="run every source with a connector")
    run.add_argument("--dry-run", action="store_true")
    run.add_argument("--json", action="store_true")

    report = sub.add_parser("report", help="report registry and catalogue state")
    report.add_argument("--json", action="store_true")

    inspect = sub.add_parser("inspect", help="inspect a local file")
    inspect.add_argument("--file", required=True)

    recover = sub.add_parser("recover", help="mark jobs abandoned by a dead worker as failed")
    recover.add_argument("--older-than", type=int, default=30, help="minutes (default 30)")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = _parser().parse_args(argv)
    configure_logging(args.log_level)
    settings = Settings.from_env()
    catalogue = load_catalogue()

    if args.command == "sources":
        rows = []
        for entry in catalogue.values():
            if args.status and entry.access_status != args.status:
                continue
            rows.append(
                {
                    "id": entry.id,
                    "access_status": entry.access_status,
                    "processing_status": entry.processing_status,
                    "priority": entry.priority,
                    "connector": entry.connector,
                    "licence": entry.licence,
                    "last_verified": entry.last_verified,
                }
            )
        rows.sort(key=lambda row: (row["priority"] or 99, row["id"]))
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for row in rows:
                print(
                    f"{row['id']:<24} {row['access_status']:<24} "
                    f"{row['processing_status']:<48} {row['licence']}"
                )
        return 0

    if args.command == "inspect":
        path = Path(args.file)
        if not path.exists():
            print(f"file not found: {path}", file=sys.stderr)
            return 2
        info = detect_format(path)
        payload: Dict[str, Any] = {
            "file": str(path),
            "byte_size": path.stat().st_size,
            "sha256": sha256_file(path),
            "detected_format": info.detected,
            "db_format": info.db_format,
            "declared_extension": info.declared_extension,
            "matches_extension": info.matches_extension,
        }
        if info.detected in ("geotiff", "cog", "tiff") or path.suffix.lower() in (".tif", ".tiff"):
            try:
                import rasterio  # noqa: PLC0415

                with rasterio.open(path) as dataset:
                    payload["raster"] = {
                        "crs": str(dataset.crs),
                        "size": [dataset.width, dataset.height],
                        "bounds": [round(value, 6) for value in dataset.bounds],
                        "resolution": [round(value, 8) for value in dataset.res],
                        "bands": dataset.count,
                        "dtype": dataset.dtypes[0],
                        "nodata": dataset.nodata,
                    }
            except Exception as exc:  # noqa: BLE001
                payload["raster_error"] = str(exc)
        print(json.dumps(payload, indent=2))
        return 0

    # Commands below need the registry.
    if not settings.database_url:
        print(
            "No database configured. Set NCI_DATABASE_URL (Supabase connection string) "
            "before running or reporting.",
            file=sys.stderr,
        )
        return 2

    registry = Registry(settings.require_database())
    store = _build_store(settings)

    with HttpClient(
        user_agent=settings.user_agent,
        timeout=settings.http_timeout,
        retries=settings.http_retries,
        max_download_bytes=settings.max_download_bytes,
    ) as http:
        pipeline = Pipeline(settings, registry, store, http, catalogue)

        if args.command == "recover":
            count = registry.fail_stale_jobs(args.older_than)
            print(f"marked {count} stale job(s) as failed")
            return 0

        if args.command == "report":
            payload = pipeline.report()
            print(json.dumps(payload, indent=2) if args.json else _format_report(payload))
            return 0

        if args.command == "run":
            source_ids = list(args.source)
            if args.all:
                source_ids = [source_id for source_id in connector_ids()]
            if not source_ids:
                print("Provide --source <id> or --all.", file=sys.stderr)
                return 2

            results = []
            failures = 0
            for source_id in source_ids:
                if source_id not in catalogue:
                    print(f"unknown source: {source_id}", file=sys.stderr)
                    failures += 1
                    continue
                result = pipeline.run(source_id, dry_run=args.dry_run)
                results.append(result)
                if result.status in ("failed", "blocked"):
                    failures += 1
            if args.json:
                print(json.dumps([result.__dict__ for result in results], indent=2, default=str))
            else:
                for result in results:
                    print(
                        f"{result.source_id:<24} {result.status:<26} "
                        f"files={result.files_stored} bytes={result.bytes_stored}"
                        + (f" error={result.error}" if result.error else "")
                    )
            return 1 if failures else 0

    return 2


def _format_report(payload: Dict[str, Any]) -> str:
    registry = payload["registry"]
    lines = [
        f"NCI registry report — {payload['generated_at']}",
        f"providers={registry['providers']} datasets={registry['datasets']} "
        f"versions={registry['versions']} assets={registry['assets']} "
        f"bytes={registry['asset_bytes']}",
        f"jobs: {registry['jobs']}",
        f"quality: {registry['quality_reports']}",
        "catalogue:",
        f"  total={payload['catalogue']['total']}",
    ]
    for status, count in sorted(payload["catalogue"]["by_access_status"].items()):
        lines.append(f"  {status}={count}")
    lines.append("datasets:")
    for row in registry["catalogue"]:
        lines.append(
            f"  {row['dataset']:<28} {row['version']:<26} {row['status']:<12} "
            f"files={row['files']:<3} bytes={row['bytes']}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
