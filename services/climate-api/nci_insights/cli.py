"""Command line for the insight engine.

  nci-insights generate
  nci-insights list --category rainfall --severity moderate
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row

from .engine import generate


def _dsn() -> str:
    from nci_live.config import load_settings

    return load_settings().require_database()


def command_generate(_args: argparse.Namespace) -> int:
    result = generate(_dsn())
    print(json.dumps(result, indent=2, default=str))
    return 0


def command_list(args: argparse.Namespace) -> int:
    clauses = ["status = 'active'"]
    values: list = []
    if args.category:
        clauses.append("category = %s")
        values.append(args.category)
    if args.severity:
        clauses.append("severity = %s")
        values.append(args.severity)
    values.append(args.limit)
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        rows = conn.execute(
            f"""
            select rule_id, category, severity, confidence, title, site, period_end
            from public.climate_insights
            where {' and '.join(clauses)}
            order by period_end desc nulls last, severity
            limit %s
            """,
            tuple(values),
        ).fetchall()
    print(json.dumps([dict(row) for row in rows], indent=2, default=str))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nci-insights", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="evaluate rules and store insights")
    gen.set_defaults(func=command_generate)

    listing = sub.add_parser("list", help="list active insights")
    listing.add_argument("--category")
    listing.add_argument("--severity")
    listing.add_argument("--limit", type=int, default=20)
    listing.set_defaults(func=command_list)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
