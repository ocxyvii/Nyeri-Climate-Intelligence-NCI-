"""Command line entry point for scheduled verification."""

from __future__ import annotations

import argparse
import json

from .runner import KINDS, run
from .store import Store
from nci_live.config import load_settings


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nci-verify", description="NCI continuous verification")
    sub = parser.add_subparsers(dest="command", required=True)
    execute = sub.add_parser("run", help="execute a verification run")
    execute.add_argument("--kind", choices=sorted(KINDS), default="full")
    sub.add_parser("summary", help="print the latest run summary")
    sub.add_parser("coverage", help="print the latest coverage summary")
    sub.add_parser("improvements", help="print the improvement register")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    store = Store(load_settings().require_database())

    if args.command == "run":
        result = run(args.kind)
        print(json.dumps({
            "run": result["run"],
            "summary": result["summary"],
            "findings": result["findings"],
        }, default=str, indent=2))
        return 0

    if args.command == "summary":
        latest = store.latest_run()
        print(json.dumps(latest, default=str, indent=2) if latest else json.dumps({"available": False}))
        return 0

    if args.command == "coverage":
        with store.connection() as conn:
            row = conn.execute(
                "select summary, generated_at from public.coverage_reports order by generated_at desc limit 1"
            ).fetchone()
        print(json.dumps(dict(row) if row else {"available": False}, default=str, indent=2))
        return 0

    if args.command == "improvements":
        print(json.dumps(store.improvements(), default=str, indent=2))
        return 0

    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
