"""Data and model governance operations.

This package does not decide legal rights. It records an explicit, reviewable
policy decision for every catalogue source, keeps unknown licences restricted,
and provides controlled state transitions for dataset submissions and model
promotion.

Run ``nci-governance`` for the operator commands. Database writes use the shared
pool from :mod:`nci_db` and the service-role-equivalent database connection.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from nci_db import connection
from nci_ingest.catalogue import SourceEntry, load_catalogue

__all__ = [
    "GovernanceError",
    "LicenseDecision",
    "apply_catalogue_metadata",
    "catalogue_report",
    "create_submission",
    "list_submissions",
    "promote_model",
    "transition_submission",
]

SUBMISSION_STATES = (
    "draft",
    "submitted",
    "under_review",
    "approved",
    "rejected",
    "quarantined",
    "ingestion_pending",
    "processing",
    "published",
    "restricted",
    "archived",
)

class GovernanceError(RuntimeError):
    pass


@dataclass(frozen=True)
class LicenseDecision:
    classification: str
    license_review_status: str
    redistribution_allowed: bool
    commercial_use_allowed: bool
    note: str


# Explicit decisions for the 16 investigated sources. A source absent from this
# map is restricted and flagged for review; silence is never permission.
_DECISIONS: Dict[str, LicenseDecision] = {
    "geoboundaries-ken": LicenseDecision(
        "open_licensed", "confirmed", True, True,
        "Layer-specific: ADM1 public domain, ADM2 CC BY 3.0 IGO, ADM3 CC BY 4.0. Attribution required.",
    ),
    "nasa-power": LicenseDecision(
        "open_licensed", "confirmed", True, True,
        "NASA open data / POWER terms of use. Attribution to NASA POWER required.",
    ),
    "copernicus-dem-glo30": LicenseDecision(
        "open_licensed", "confirmed", True, True,
        "Copernicus DEM free and open licence with attribution.",
    ),
    "soilgrids-v2": LicenseDecision(
        "open_licensed", "confirmed", True, True,
        "CC BY 4.0; attribution and citation required.",
    ),
    "sentinel-2-l2a": LicenseDecision(
        "open_licensed", "confirmed", True, True,
        "Copernicus Sentinel data, free and open, attribution required.",
    ),
    "sentinel-1-grd": LicenseDecision(
        "open_licensed", "confirmed", True, True,
        "Copernicus Sentinel data, free and open, attribution required.",
    ),
    "noaa-gfs": LicenseDecision(
        "public", "confirmed", True, True,
        "US Government open data; no copyright. Source attribution retained.",
    ),
    "chirps-v3": LicenseDecision(
        "open_licensed", "confirmed", True, True,
        "CC BY 4.0; citation required. Access is currently temporarily unavailable.",
    ),
    "era5-land": LicenseDecision(
        "open_licensed", "confirmed", True, True,
        "Copernicus licence, attribution required; account credentials required for access.",
    ),
    "gpm-imerg": LicenseDecision(
        "open_licensed", "confirmed", True, True,
        "NASA open data, Earthdata registration required. Attribution required.",
    ),
    "modis-vegetation": LicenseDecision(
        "open_licensed", "confirmed", True, True,
        "NASA open data; attribution required. Not acquired by NCI.",
    ),
    "srtm-30m": LicenseDecision(
        "open_licensed", "confirmed", True, True,
        "NASA/US Government open data; attribution required.",
    ),
    "esa-worldcover": LicenseDecision(
        "open_licensed", "confirmed", True, True,
        "CC BY 4.0; attribution required.",
    ),
    "kmd-county-products": LicenseDecision(
        "institutional", "requires_review", False, False,
        "Government of Kenya data; redistribution requires written permission. No agreement is recorded.",
    ),
    "kmd-enacts": LicenseDecision(
        "institutional", "requires_review", False, False,
        "Government of Kenya institutional data; permission and terms not established.",
    ),
    "kaop": LicenseDecision(
        "restricted", "requires_review", False, False,
        "Licence not yet reviewed. Treat as restricted until the owner confirms terms.",
    ),
}

_RESTRICTED_DEFAULT = LicenseDecision(
    "restricted", "requires_review", False, False,
    "No reviewed licence decision exists. Treat as restricted; do not redistribute or use commercially.",
)


def _decision(entry: SourceEntry) -> LicenseDecision:
    return _DECISIONS.get(entry.id, _RESTRICTED_DEFAULT)


def catalogue_report() -> List[Dict[str, Any]]:
    """Return the licence and metadata review for every catalogue source."""
    rows: List[Dict[str, Any]] = []
    for entry in load_catalogue().values():
        decision = _decision(entry)
        issues: List[str] = []
        if decision.license_review_status != "confirmed":
            issues.append("licence review incomplete")
        if not entry.attribution:
            issues.append("attribution missing")
        if not entry.licence:
            issues.append("licence missing")
        if entry.access_status in ("formal_permission_required", "paid_access", "credentials_required"):
            issues.append(f"access status: {entry.access_status}")
        rows.append(
            {
                "id": entry.id,
                "title": entry.title,
                "provider": entry.provider,
                "version": entry.version,
                "licence": entry.licence,
                "access_status": entry.access_status,
                "classification": decision.classification,
                "license_review_status": decision.license_review_status,
                "redistribution_allowed": decision.redistribution_allowed,
                "commercial_use_allowed": decision.commercial_use_allowed,
                "attribution": entry.attribution,
                "issues": issues,
                "review_note": decision.note,
            }
        )
    return rows


def catalogue_summary() -> Dict[str, Any]:
    rows = catalogue_report()
    by_class: Dict[str, int] = {}
    for row in rows:
        by_class[row["classification"]] = by_class.get(row["classification"], 0) + 1
    return {
        "total": len(rows),
        "by_classification": by_class,
        "requiring_review": sum(1 for row in rows if row["license_review_status"] != "confirmed"),
        "commercial_allowed": sum(1 for row in rows if row["commercial_use_allowed"]),
        "redistribution_allowed": sum(1 for row in rows if row["redistribution_allowed"]),
    }


def apply_catalogue_metadata(dry_run: bool = False) -> Dict[str, Any]:
    """Apply reviewed catalogue metadata to matching datasets.

    Matching is by dataset slug == catalogue source id. No dataset status is
    changed and no dataset is published. Unmatched datasets are reported and
    remain restricted.
    """
    catalogue = load_catalogue()
    decisions = {source_id: _decision(entry) for source_id, entry in catalogue.items()}
    updated: List[str] = []
    unmatched: List[str] = []

    with connection() as conn:
        rows = conn.execute(
            """
            select d.id, d.slug, d.status::text as status
            from public.datasets d
            order by d.slug
            """
        ).fetchall()
        for row in rows:
            entry = catalogue.get(row["slug"])
            if entry is None:
                unmatched.append(row["slug"])
                continue
            decision = decisions[entry.id]
            if dry_run:
                updated.append(row["slug"])
                continue
            conn.execute(
                """
                update public.datasets
                   set classification = %s::public.dataset_classification,
                       external_identifier = %s,
                       attribution = %s,
                       redistribution_allowed = %s,
                       commercial_use_allowed = %s,
                       license_review_status = %s::public.license_review_status,
                       license_review_note = %s,
                       license_reviewed_by = %s,
                       license_reviewed_at = now(),
                       geographic_coverage = %s,
                       update_frequency = %s,
                       data_format = %s,
                       processing_status = %s,
                       known_limitations = %s
                 where id = %s
                """,
                (
                    decision.classification,
                    entry.identifier,
                    entry.attribution,
                    decision.redistribution_allowed,
                    decision.commercial_use_allowed,
                    decision.license_review_status,
                    decision.note,
                    "catalogue-policy-v1",
                    entry.spatial_coverage,
                    entry.update_frequency,
                    ", ".join(entry.formats),
                    entry.processing_status,
                    "\n".join(entry.limitations) if entry.limitations else None,
                    row["id"],
                ),
            )
            updated.append(row["slug"])

    return {
        "dry_run": dry_run,
        "updated": updated,
        "unmatched": unmatched,
        "note": (
            "Policy metadata only. This is not a legal opinion; KMD/institutional terms still "
            "require the data owner's written approval."
        ),
    }


def create_submission(
    *,
    name: str,
    slug: str,
    provider_name: str,
    description: Optional[str] = None,
    source_url: Optional[str] = None,
    licence: Optional[str] = None,
    classification: str = "restricted",
    submitted_by: Optional[str] = None,
    organisation: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if classification not in {
        "public", "open_licensed", "restricted", "commercial", "institutional", "sensitive"
    }:
        raise GovernanceError(f"unknown classification {classification!r}")
    with connection() as conn:
        row = conn.execute(
            """
            insert into public.dataset_submissions
              (name, slug, provider_name, description, source_url, licence,
               classification, submitted_by, submitter_organisation, metadata, status)
            values (%s, %s, %s, %s, %s, %s,
                    %s::public.dataset_classification, %s, %s, %s::jsonb, 'draft')
            returning id, status::text as status
            """,
            (
                name, slug, provider_name, description, source_url, licence,
                classification, submitted_by, organisation,
                _json(metadata or {}),
            ),
        ).fetchone()
    return dict(row)


def transition_submission(
    submission_id: str,
    to_status: str,
    *,
    reviewed_by: Optional[str] = None,
    note: Optional[str] = None,
    dataset_id: Optional[str] = None,
) -> Dict[str, Any]:
    if to_status not in SUBMISSION_STATES:
        raise GovernanceError(f"unknown submission state {to_status!r}")
    with connection() as conn:
        row = conn.execute(
            """
            update public.dataset_submissions
               set status = %s::public.dataset_submission_status,
                   reviewed_by = case when %s in
                     ('approved','rejected','ingestion_pending','processing','published','restricted')
                     then %s else reviewed_by end,
                   reviewed_at = case when %s in
                     ('approved','rejected','ingestion_pending','processing','published','restricted')
                     then now() else reviewed_at end,
                   decision_note = coalesce(%s, decision_note),
                   dataset_id = coalesce(%s, dataset_id)
             where id = %s
             returning id, status::text as status, reviewed_by, reviewed_at, dataset_id
            """,
            (to_status, to_status, reviewed_by, to_status, note, dataset_id, submission_id),
        ).fetchone()
    if row is None:
        raise GovernanceError("submission not found")
    return dict(row)


def list_submissions(status: Optional[str] = None) -> List[Dict[str, Any]]:
    with connection() as conn:
        if status:
            rows = conn.execute(
                """
                select id, name, slug, provider_name, classification::text as classification,
                       status::text as status, reviewed_by, state_changed_at, created_at
                from public.dataset_submissions
                where status = %s::public.dataset_submission_status
                order by created_at desc
                """,
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                select id, name, slug, provider_name, classification::text as classification,
                       status::text as status, reviewed_by, state_changed_at, created_at
                from public.dataset_submissions
                order by created_at desc
                """
            ).fetchall()
    return [dict(row) for row in rows]


def promote_model(
    model_key: str,
    version: str,
    to_status: str,
    *,
    actor_id: str,
    actor_label: str,
    rationale: str,
    retire_current: bool = False,
) -> Dict[str, Any]:
    """Promote, retire or roll back a model through the transactional RPC.

    The database owns the transition matrix, evaluation/approval evidence,
    rollback history and audit record. Resolving the model here keeps the CLI
    addressable by key/version, but does not duplicate promotion rules.
    """
    if to_status not in {"approved", "deployed", "retired", "rejected"}:
        raise GovernanceError("promotion target must be approved, deployed, retired or rejected")
    if len(rationale.strip()) < 10:
        raise GovernanceError("a written rationale of at least 10 characters is required")

    with connection() as conn:
        with conn.transaction():
            target = conn.execute(
                """
                select id, status::text as status
                from public.model_versions
                where model_key = %s and version = %s
                """,
                (model_key, version),
            ).fetchone()
            if target is None:
                raise GovernanceError(f"model {model_key!r} version {version!r} not found")

            result = conn.execute(
                """
                select public.promote_model_version(
                  %s, %s::public.model_lifecycle_status, %s::uuid, %s, %s, %s
                ) as result
                """,
                (target["id"], to_status, actor_id, actor_label, rationale, retire_current),
            ).fetchone()["result"]
    return {
        "model_key": model_key,
        "version": version,
        "from_status": result["from_status"],
        "to_status": result["to_status"],
        "actor": actor_label,
        "rationale": rationale,
    }


def _json(value: Any) -> str:
    import json

    return json.dumps(value, default=str, sort_keys=True)


def licence_decisions() -> Iterable[LicenseDecision]:
    return _DECISIONS.values()
