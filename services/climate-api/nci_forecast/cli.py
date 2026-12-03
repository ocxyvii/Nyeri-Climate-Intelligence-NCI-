"""Command line for the forecasting layer.

  nci-forecast ingest [--model ecmwf_ifs]
  nci-forecast detect
  nci-forecast verify
  nci-forecast status
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

from . import engine, ingest, verify
from .specs import MODELS


def _dsn() -> str:
    from nci_live.config import load_settings

    return load_settings().require_database()


def command_ingest(args: argparse.Namespace) -> int:
    if args.model:
        outcomes = [ingest.ingest_model(args.model, force=args.force)]
    else:
        outcomes = ingest.ingest_all(force=args.force)
    print(json.dumps(outcomes, indent=2, default=str))
    return 0 if all(item["status"] == "succeeded" for item in outcomes) else 1


def command_detect(_args: argparse.Namespace) -> int:
    print(json.dumps(engine.evaluate(dsn=_dsn()), indent=2, default=str))
    return 0


def command_verify(_args: argparse.Namespace) -> int:
    print(json.dumps(verify.run(dsn=_dsn()), indent=2, default=str))
    return 0


def command_status(_args: argparse.Namespace) -> int:
    latest = engine.latest_evaluation(_dsn())
    payload = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "models": [spec.model_key for spec in MODELS],
        "latest_evaluation": latest["evaluation"] if latest else None,
        "signals": len(latest["signals"]) if latest else 0,
    }
    print(json.dumps(payload, indent=2, default=str))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nci-forecast", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    ingest_cmd = sub.add_parser("ingest", help="fetch each registered forecast model")
    ingest_cmd.add_argument("--model", choices=[spec.model_key for spec in MODELS])
    ingest_cmd.add_argument("--force", action="store_true")
    ingest_cmd.set_defaults(func=command_ingest)

    sub.add_parser("detect", help="evaluate warning rules and draft alerts").set_defaults(func=command_detect)
    sub.add_parser("verify", help="verify stored forecasts against later observations").set_defaults(func=command_verify)
    sub.add_parser("status", help="show the last evaluation").set_defaults(func=command_status)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
