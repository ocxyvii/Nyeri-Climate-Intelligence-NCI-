"""Command-line entry point for the risk and early-warning engine.

Monitoring and training run here, never inside an HTTP request. The API only
reads stored results and applies a reviewed alert transition.
"""

from __future__ import annotations

import argparse
import glob as glob_module
import json
import os
import sys
from pathlib import Path
from typing import List

from . import exposure, forecast, hazards, location, models, monitor, projections, risk, vulnerability
from .store import RiskStore


def _products(patterns: List[str]) -> List[Path]:
    paths: List[Path] = []
    for pattern in patterns:
        matches = sorted(glob_module.glob(pattern))
        if not matches and Path(pattern).exists():
            matches = [pattern]
        paths.extend(Path(item) for item in matches if not item.endswith(".manifest.json"))
    unique = sorted({path.resolve() for path in paths})
    if not unique:
        raise SystemExit(f"no product matched {patterns}")
    return unique


def _store(args) -> RiskStore:
    dsn = args.database_url or os.environ.get("NCI_DATABASE_URL", "")
    if not dsn:
        raise SystemExit("NCI_DATABASE_URL is required for this command")
    return RiskStore(dsn)


def cmd_registry(args) -> int:
    payload = {
        "hazards": hazards.all_hazards(),
        "hazard_summary": hazards.summary(),
        "exposure": exposure.all_datasets(),
        "exposure_status": exposure.exposure_status(),
        "vulnerability": vulnerability.all_indicators(),
        "vulnerability_status": vulnerability.availability(),
        "methodology": risk.methodology_record(),
        "models": models.all_models(),
        "model_governance": models.governance(),
        "forecast_sources": forecast.registry(),
        "forecast_capability": forecast.capability(),
        "projections": projections.status(),
    }
    print(json.dumps(payload, indent=2))
    return 0


def cmd_monitor(args) -> int:
    paths = _products(args.product)
    bundle = monitor.analyse_products(paths)
    summary = {
        "sites": [
            {
                "site": site["site"],
                **site["summary"],
                "hazards": [
                    {"hazard": item["hazard_id"], "level": item["level"], "status": item["risk_status"]}
                    for item in site["assessments"]
                ],
                "alert_gate": site["alert_gate"],
                "model_conclusions": {
                    result["model"]["key"]: result.get("conclusion")
                    for result in site["model_evaluation"]["models"]
                },
            }
            for site in bundle["sites"]
        ],
        "independence": bundle["independence"],
    }

    if args.persist:
        store = _store(args)
        store.sync_registries()
        run_id = store.save_run(bundle)
        counts = {"assessments": 0, "events": 0, "agriculture": 0, "predictions": 0, "models": 0}
        for site in bundle["sites"]:
            site["run_id"] = run_id
            result = store.save_site(run_id, site)
            for key, value in result.items():
                counts[key] += value
        alerts_summary = store.sync_alerts(bundle["sites"])
        summary["persisted"] = {"run_id": run_id, **counts, "alerts": alerts_summary}

    if args.json:
        Path(args.json).write_text(json.dumps(bundle, indent=2), encoding="utf-8")
        summary["bundle"] = args.json
    print(json.dumps(summary, indent=2))
    return 0


def cmd_forecast(args) -> int:
    cycle = forecast.read_cycle(args.grib)
    payload = {"cycle": cycle, "capability": forecast.capability()}
    if args.product:
        points = []
        for path in _products(args.product):
            product = json.loads(Path(path).read_text(encoding="utf-8"))
            validated = location.validate(product["location"], site=product["site"])
            if not validated["valid"]:
                raise SystemExit(f"{product['site']}: {validated['warning']}")
            points.append({
                "site": product["site"],
                "latitude": validated["latitude"],
                "longitude": validated["longitude"],
                "coordinate_warning": validated["warning"],
            })
        payload["extracted"] = forecast.extract_points(cycle, points)
        cycle["extracted"] = payload["extracted"]

    if args.persist:
        store = _store(args)
        store.sync_registries()
        payload["cycles_saved"] = store.save_cycles([cycle])
    print(json.dumps(payload, indent=2))
    return 0


def cmd_models(args) -> int:
    print(json.dumps({"models": models.all_models(), "governance": models.governance()}, indent=2))
    return 0


def cmd_alerts(args) -> int:
    store = _store(args)
    import psycopg
    from psycopg.rows import dict_row

    conditions = []
    params: list = []
    if args.status:
        conditions.append("status = %s")
        params.append(args.status)
    if args.site:
        conditions.append("area_scope = %s")
        params.append(args.site)
    where = f"where {' and '.join(conditions)}" if conditions else ""
    with psycopg.connect(store.dsn, row_factory=dict_row) as conn:
        rows = [dict(row) for row in conn.execute(
            f"""
            select id, alert_key, revision, hazard_id, area_scope, severity, status,
                   title, evidence_class, requires_review, created_by, approved_by,
                   valid_from, valid_to, created_at
            from public.alerts {where}
            order by created_at desc limit %s
            """,
            (*params, args.limit),
        ).fetchall()]
    print(json.dumps({"items": rows, "total": len(rows)}, indent=2, default=str))
    return 0


def cmd_transition(args) -> int:
    store = _store(args)
    result = store.transition_alert(
        args.id, args.action, actor=args.actor, actor_role=args.role, note=args.note
    )
    print(json.dumps(result, indent=2, default=str))
    return 0 if result.get("allowed") else 1


def cmd_freshness(args) -> int:
    store = _store(args)
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(store.dsn, row_factory=dict_row) as conn:
        rows = [dict(row) for row in conn.execute(
            "select * from public.risk_freshness order by site"
        ).fetchall()]
    print(json.dumps({"items": rows, "total": len(rows)}, indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nci-risk", description="NCI climate risk and early-warning engine")
    parser.add_argument("--database-url", default=None, help="PostgreSQL DSN (defaults to NCI_DATABASE_URL)")
    sub = parser.add_subparsers(dest="command", required=True)

    registry = sub.add_parser("registry", help="print every registry and its status")
    registry.set_defaults(func=cmd_registry)

    monitor_parser = sub.add_parser("monitor", help="assess hazards, drought, extremes and models")
    monitor_parser.add_argument("--product", nargs="+", required=True)
    monitor_parser.add_argument("--persist", action="store_true")
    monitor_parser.add_argument("--json", default=None)
    monitor_parser.set_defaults(func=cmd_monitor)

    forecast_parser = sub.add_parser("forecast", help="inspect a held NWP cycle")
    forecast_parser.add_argument("--grib", required=True)
    forecast_parser.add_argument("--product", nargs="*", default=[])
    forecast_parser.add_argument("--persist", action="store_true")
    forecast_parser.set_defaults(func=cmd_forecast)

    models_parser = sub.add_parser("models", help="model registry and governance")
    models_parser.set_defaults(func=cmd_models)

    alerts_parser = sub.add_parser("alerts", help="list alert records")
    alerts_parser.add_argument("--status", default=None)
    alerts_parser.add_argument("--site", default=None)
    alerts_parser.add_argument("--limit", type=int, default=50)
    alerts_parser.set_defaults(func=cmd_alerts)

    transition = sub.add_parser("transition", help="apply a reviewed alert transition")
    transition.add_argument("--id", required=True)
    transition.add_argument("--action", required=True,
                            choices=["submit", "approve", "reject", "publish", "expire", "cancel", "revise"])
    transition.add_argument("--actor", required=True)
    transition.add_argument("--role", required=True,
                            choices=["alert_reviewer", "alert_approver", "system_admin"])
    transition.add_argument("--note", default=None)
    transition.set_defaults(func=cmd_transition)

    freshness = sub.add_parser("freshness", help="risk-layer freshness per site")
    freshness.set_defaults(func=cmd_freshness)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except (ValueError, KeyError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
