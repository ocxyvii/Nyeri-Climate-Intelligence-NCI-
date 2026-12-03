"""`nci-analytics` command line.

Analytics runs outside the web service, exactly like acquisition and processing:
a request handler never computes a 35-year trend or a gamma fit.

    nci-analytics registry --json
    nci-analytics run --product <path> [<path> ...] [--persist]
    nci-analytics compare --product <path> [<path> ...]
    nci-analytics inspect --analysis <path>
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import List, Optional

from . import baselines, registry
from .engine import analyse_product, compare_sites
from .store import AnalyticsStore, AnalyticsStoreError


def _root() -> Path:
    return Path(__file__).resolve().parents[3]


def _default_output(dataset: str, site: str) -> Path:
    return _root() / "data" / "derived" / "nci-analytics" / dataset / f"{site}.json"


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def command_registry(args: argparse.Namespace) -> int:
    items = registry.by_status(args.status) if args.status else registry.all_indicators()
    if args.json:
        print(json.dumps({"items": items, "summary": registry.summary()}, indent=2, sort_keys=True))
        return 0
    for item in items:
        print(f"{item['id']:<36} {item['status']:<28} {item['unit']:<22} {item['name']}")
    counts = registry.summary()["by_status"]
    print("\n" + "  ".join(f"{status}={count}" for status, count in counts.items()))
    return 0


def _parse_scales(raw: str) -> List[int]:
    scales = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        value = int(part)
        if value < 1 or value > 24:
            raise SystemExit("accumulation scales must be between 1 and 24 months")
        scales.append(value)
    return sorted(set(scales)) or [3, 6, 12]


def _products(paths: List[str]) -> List[Path]:
    """Product files only: a glob over the processing directory also matches
    `.manifest.json` companions, which describe the file rather than hold data."""
    resolved = [Path(raw) for raw in paths if not raw.endswith(".manifest.json")]
    if not resolved:
        raise SystemExit("no Stage 4 product files were supplied")
    return resolved


def command_run(args: argparse.Namespace) -> int:
    baseline = baselines.get_baseline(args.baseline)
    scales = _parse_scales(args.scales)
    outputs = []
    payloads = []
    for path in _products(args.product):
        analysis = analyse_product(path, baseline_key=args.baseline, spi_scales=scales)
        payloads.append(analysis)
        dataset = analysis["dataset_slug"]
        destination = Path(args.output) if args.output and len(payloads) == 1 else _default_output(
            dataset, analysis["site"]
        )
        _write(destination, analysis)
        outputs.append((analysis["site"], destination, analysis["rows"]))
        print(
            f"{analysis['site']:<12} rows={len(analysis['rows']):<6} "
            f"indicators={len(analysis['indicators']):<3} "
            f"confidence={analysis['confidence']['level']:<10} -> {destination}"
        )

    if args.persist:
        dsn = args.dsn or os.environ.get("NCI_DATABASE_URL") or os.environ.get("DATABASE_URL")
        try:
            store = AnalyticsStore(dsn or "")
        except AnalyticsStoreError as error:
            raise SystemExit(str(error)) from error
        print(f"\nregistry: {store.sync_registry()} indicators, {store.sync_baselines()} baselines")
        for analysis in payloads:
            saved = store.save_analysis(analysis, scales=scales)
            print(f"persisted {analysis['site']}: run {saved['run_id']} ({saved['rows']} rows)")

    if args.compare and len(payloads) > 1:
        comparison = compare_sites(payloads)
        print("\ncomparison:", json.dumps(comparison["comparison"][-1] if comparison.get("available") else comparison))
    return 0


def command_compare(args: argparse.Namespace) -> int:
    payloads = [
        analyse_product(path, baseline_key=args.baseline, spi_scales=(3,))
        for path in _products(args.product)
    ]
    comparison = compare_sites(payloads, indicator=args.indicator)
    print(json.dumps(comparison, indent=2, sort_keys=True))
    return 0


def command_inspect(args: argparse.Namespace) -> int:
    analysis = json.loads(Path(args.analysis).read_text(encoding="utf-8"))
    print(json.dumps(
        {
            "site": analysis["site"],
            "baseline": analysis["baseline"]["key"],
            "record": analysis["record"],
            "rows": len(analysis["rows"]),
            "indicators": analysis["indicators"],
            "confidence": analysis["confidence"],
            "latest_spi": analysis["latest_spi"],
            "trends": {
                key: {
                    "conclusion": value.get("conclusion"),
                    "sufficient_data": value.get("sufficient_data"),
                }
                for key, value in analysis["blocks"]["trends"].items()
            },
        },
        indent=2,
        sort_keys=True,
    ))
    return 0


def command_freshness(args: argparse.Namespace) -> int:
    dsn = args.dsn or os.environ.get("NCI_DATABASE_URL") or os.environ.get("DATABASE_URL")
    try:
        store = AnalyticsStore(dsn or "")
    except AnalyticsStoreError as error:
        raise SystemExit(str(error)) from error
    print(json.dumps({"freshness": store.freshness()}, indent=2, default=str, sort_keys=True))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="nci-analytics",
        description="NCI climate analytics engine: indicators, baselines, anomalies, trends, SPI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_registry = sub.add_parser("registry", help="list indicator definitions")
    p_registry.add_argument("--json", action="store_true")
    p_registry.add_argument("--status", choices=registry.STATUSES)
    p_registry.set_defaults(func=command_registry)

    p_run = sub.add_parser("run", help="analyse one or more Stage 4 products")
    p_run.add_argument("--product", nargs="+", required=True)
    p_run.add_argument("--baseline", default="wmo-1991-2020", choices=sorted(baselines.BASELINES))
    p_run.add_argument("--scales", default="3,6,12", help="SPI accumulation periods in months")
    p_run.add_argument("--output", help="output file (single product only)")
    p_run.add_argument("--persist", action="store_true", help="write runs and results to PostgreSQL")
    p_run.add_argument("--dsn", help="override the database URL")
    p_run.add_argument("--compare", action="store_true", help="print a cross-site comparison")
    p_run.set_defaults(func=command_run)

    p_compare = sub.add_parser("compare", help="compare one indicator across analysed points")
    p_compare.add_argument("--product", nargs="+", required=True)
    p_compare.add_argument("--indicator", default="rainfall_annual_total")
    p_compare.add_argument("--baseline", default="wmo-1991-2020", choices=sorted(baselines.BASELINES))
    p_compare.set_defaults(func=command_compare)

    p_inspect = sub.add_parser("inspect", help="summarise a produced analysis file")
    p_inspect.add_argument("--analysis", required=True)
    p_inspect.set_defaults(func=command_inspect)

    p_fresh = sub.add_parser("freshness", help="monitoring view of analytics runs")
    p_fresh.add_argument("--dsn")
    p_fresh.set_defaults(func=command_freshness)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
