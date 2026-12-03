"""Operator CLI for NCI governance workflows."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, List, Optional

from . import (
    GovernanceError,
    apply_catalogue_metadata,
    catalogue_report,
    catalogue_summary,
    create_submission,
    list_submissions,
    promote_model,
    transition_submission,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nci-governance",
        description="Dataset, licence, submission and model governance operations.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    catalog = sub.add_parser("catalogue", help="review licence decisions for every source")
    catalog.add_argument("--json", action="store_true")
    catalog.add_argument("--summary", action="store_true")

    apply_meta = sub.add_parser(
        "apply-catalogue", help="write reviewed metadata to matching datasets"
    )
    apply_meta.add_argument("--dry-run", action="store_true")

    submissions = sub.add_parser("submissions", help="list dataset submissions")
    submissions.add_argument("--status")

    submit = sub.add_parser("submit", help="create a draft dataset submission")
    submit.add_argument("--name", required=True)
    submit.add_argument("--slug", required=True)
    submit.add_argument("--provider", required=True)
    submit.add_argument("--description")
    submit.add_argument("--source-url")
    submit.add_argument("--licence")
    submit.add_argument(
        "--classification",
        default="restricted",
        choices=["public", "open_licensed", "restricted", "commercial", "institutional", "sensitive"],
    )
    submit.add_argument("--submitter", help="auth user UUID of the submitter")
    submit.add_argument("--organisation")

    transition = sub.add_parser("transition", help="move a submission through its state machine")
    transition.add_argument("submission_id")
    transition.add_argument("status")
    transition.add_argument("--reviewer", help="name recorded for review decisions")
    transition.add_argument("--note")
    transition.add_argument("--dataset-id")

    promote = sub.add_parser("promote-model", help="promote, retire or reject a model version")
    promote.add_argument("model_key")
    promote.add_argument("version")
    promote.add_argument("status", choices=["approved", "deployed", "retired", "rejected"])
    promote.add_argument("--actor-id", required=True, help="existing auth user UUID")
    promote.add_argument("--actor-label", required=True)
    promote.add_argument("--rationale", required=True)
    promote.add_argument("--retire-current", action="store_true")

    return parser


def _print(value: Any) -> None:
    print(json.dumps(value, indent=2, default=str))


def main(argv: Optional[List[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "catalogue":
            if args.summary:
                _print(catalogue_summary())
            elif args.json:
                _print(catalogue_report())
            else:
                for row in catalogue_report():
                    print(
                        f"{row['id']:<22} {row['classification']:<14} "
                        f"{row['license_review_status']:<16} "
                        f"redistribute={str(row['redistribution_allowed']).lower():<5} "
                        f"commercial={str(row['commercial_use_allowed']).lower():<5} "
                        f"{row['title']}"
                    )
                    for issue in row["issues"]:
                        print(f"    ! {issue}")
            return 0

        if args.command == "apply-catalogue":
            _print(apply_catalogue_metadata(dry_run=args.dry_run))
            return 0

        if args.command == "submissions":
            _print(list_submissions(args.status))
            return 0

        if args.command == "submit":
            _print(
                create_submission(
                    name=args.name,
                    slug=args.slug,
                    provider_name=args.provider,
                    description=args.description,
                    source_url=args.source_url,
                    licence=args.licence,
                    classification=args.classification,
                    submitted_by=args.submitter,
                    organisation=args.organisation,
                )
            )
            return 0

        if args.command == "transition":
            _print(
                transition_submission(
                    args.submission_id,
                    args.status,
                    reviewed_by=args.reviewer,
                    note=args.note,
                    dataset_id=args.dataset_id,
                )
            )
            return 0

        if args.command == "promote-model":
            _print(
                promote_model(
                    args.model_key,
                    args.version,
                    args.status,
                    actor_id=args.actor_id,
                    actor_label=args.actor_label,
                    rationale=args.rationale,
                    retire_current=args.retire_current,
                )
            )
            return 0
    except (GovernanceError, ValueError) as exc:
        print(f"governance error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"governance failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
