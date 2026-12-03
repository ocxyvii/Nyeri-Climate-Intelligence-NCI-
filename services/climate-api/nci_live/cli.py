"""Command line for the live data worker.

  nci-live sync --provider open-meteo --force
  nci-live sync --due
  nci-live status
  nci-live loop --interval 300
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone

from .config import PROVIDERS, load_settings
from .store import Store
from .sync import run_due, run_provider


def _print(payload) -> None:
    print(json.dumps(payload, indent=2, default=str))


def command_sync(args: argparse.Namespace) -> int:
    settings = load_settings()
    if args.due:
        outcomes = run_due(settings=settings)
        _print(outcomes)
        return 0 if all(o.get("status") in ("succeeded", "skipped") for o in outcomes) else 1
    if not args.provider:
        _print({"error": "pass --provider or --due"})
        return 2
    outcome = run_provider(args.provider, force=args.force, settings=settings)
    _print(outcome)
    return 0 if outcome.get("status") in ("succeeded", "skipped") else 1


def command_status(_args: argparse.Namespace) -> int:
    settings = load_settings()
    store = Store(settings.require_database())
    providers = []
    for slug, spec in PROVIDERS.items():
        schedule = store.schedule(spec.product_slug)
        health = store.health(spec.product_slug)
        providers.append(
            {
                "provider": slug,
                "product": spec.product_slug,
                "name": spec.provider_name,
                "interval_minutes": schedule["interval_minutes"] if schedule else None,
                "enabled": schedule["enabled"] if schedule else None,
                "health": health["health"] if health else "never_run",
                "last_attempt_at": health["last_attempt_at"] if health else None,
                "last_success_at": health["last_success_at"] if health else None,
                "latest_data_at": health["latest_data_at"] if health else None,
                "next_sync_at": health["next_sync_at"] if health else None,
                "failure_count": health["failure_count"] if health else 0,
                "last_error": health["last_error"] if health else None,
            }
        )
    _print({"checked_at": datetime.now(timezone.utc).isoformat(), "providers": providers})
    return 0


def command_loop(args: argparse.Namespace) -> int:
    settings = load_settings()
    cycles = 0
    print(f"nci-live loop started; polling every {args.interval}s for due providers", file=sys.stderr)
    while True:
        cycles += 1
        try:
            outcomes = run_due(settings=settings)
            if outcomes:
                _print({"cycle": cycles, "at": datetime.now(timezone.utc).isoformat(), "outcomes": outcomes})
        except Exception as exc:  # noqa: BLE001 - a scheduler loop must survive a bad cycle
            print(f"cycle {cycles} failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        if args.max_cycles and cycles >= args.max_cycles:
            return 0
        time.sleep(args.interval)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nci-live", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sync = sub.add_parser("sync", help="run one provider or every due provider")
    sync.add_argument("--provider", choices=sorted(PROVIDERS))
    sync.add_argument("--force", action="store_true", help="run even when the schedule is not due")
    sync.add_argument("--due", action="store_true", help="run every provider whose interval has elapsed")
    sync.set_defaults(func=command_sync)

    status = sub.add_parser("status", help="print provider health and schedule")
    status.set_defaults(func=command_status)

    loop = sub.add_parser("loop", help="poll for due providers forever")
    loop.add_argument("--interval", type=int, default=300)
    loop.add_argument("--max-cycles", type=int, default=0)
    loop.set_defaults(func=command_loop)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
