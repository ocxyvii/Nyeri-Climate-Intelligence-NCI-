"""Stage 08 governance tests.

Catalogue and licence decisions run without a database. Workflow tests require
NCI_TEST_DATABASE_URL and use a transaction that is rolled back, leaving no
submission, model or promotion behind.
"""

from __future__ import annotations

import os
import uuid

import psycopg
import pytest
from psycopg.rows import dict_row

from nci_governance import (
    catalogue_report,
    catalogue_summary,
    create_submission,
    transition_submission,
)

DSN = os.environ.get("NCI_TEST_DATABASE_URL", "").strip()
requires_database = pytest.mark.skipif(
    not DSN, reason="set NCI_TEST_DATABASE_URL to run governance database tests"
)


def test_catalogue_records_every_source_with_an_explicit_decision() -> None:
    rows = catalogue_report()
    summary = catalogue_summary()

    assert len(rows) == 16
    assert summary["total"] == 16
    assert summary["requiring_review"] == 3
    ids = {row["id"] for row in rows}
    assert {"geoboundaries-ken", "nasa-power", "kmd-county-products"} <= ids


def test_restricted_and_unreviewed_sources_are_not_treated_as_open() -> None:
    by_id = {row["id"]: row for row in catalogue_report()}

    for source_id in ("kmd-county-products", "kmd-enacts", "kaop"):
        row = by_id[source_id]
        assert row["license_review_status"] == "requires_review"
        assert row["redistribution_allowed"] is False
        assert row["commercial_use_allowed"] is False
        assert row["classification"] in ("institutional", "restricted")


def test_open_sources_record_attribution_and_permissions() -> None:
    by_id = {row["id"]: row for row in catalogue_report()}
    nasa = by_id["nasa-power"]

    assert nasa["classification"] == "open_licensed"
    assert nasa["license_review_status"] == "confirmed"
    assert nasa["redistribution_allowed"] is True
    assert nasa["commercial_use_allowed"] is True
    assert nasa["attribution"]


def test_unknown_source_would_be_restricted() -> None:
    from nci_governance import _decision
    from nci_ingest.catalogue import SourceEntry

    entry = SourceEntry(
        id="not-in-catalogue", provider="x", title="x", identifier="x", version="1",
        url="https://example.test", purpose="x", variables=[], temporal_coverage="x",
        spatial_coverage="x", spatial_resolution="x", temporal_resolution="x", crs="EPSG:4326",
        units={}, formats=[], licence="unknown", attribution="", access_method="x",
        authentication="x", update_frequency="x", limitations=[], access_status="investigating",
        processing_status="x", last_verified="2026-11-29",
    )
    decision = _decision(entry)
    assert decision.classification == "restricted"
    assert decision.license_review_status == "requires_review"
    assert decision.redistribution_allowed is False


@requires_database
def test_submission_transition_is_controlled_and_audited() -> None:
    with psycopg.connect(DSN, row_factory=dict_row) as conn:
        try:
            with conn.transaction():
                row = conn.execute(
                    """
                    insert into public.dataset_submissions
                      (name, slug, provider_name, classification, status)
                    values ('Governance probe', 'governance-probe',
                            'Test provider', 'restricted', 'draft')
                    returning id
                    """
                ).fetchone()
                submission_id = str(row["id"])

                with pytest.raises(psycopg.Error):
                    with conn.transaction():
                        conn.execute(
                            "update public.dataset_submissions set status='under_review' where id=%s",
                            (submission_id,),
                        )

                conn.execute(
                    "update public.dataset_submissions set status='submitted' where id=%s",
                    (submission_id,),
                )
                conn.execute(
                    "update public.dataset_submissions set status='under_review' where id=%s",
                    (submission_id,),
                )
                conn.execute(
                    """
                    update public.dataset_submissions
                       set status='approved', reviewed_by='test reviewer', reviewed_at=now()
                     where id=%s
                    """,
                    (submission_id,),
                )
                status = conn.execute(
                    "select status::text from public.dataset_submissions where id=%s",
                    (submission_id,),
                ).fetchone()["status"]
                assert status == "approved"

                audited = conn.execute(
                    "select count(*) as n from public.audit_logs where entity_id=%s",
                    (submission_id,),
                ).fetchone()["n"]
                assert audited >= 3
        finally:
            conn.rollback()


@requires_database
def test_python_submission_helpers_use_the_controlled_workflow(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NCI_DATABASE_URL", DSN)
    created = create_submission(
        name="Helper probe",
        slug="helper-probe",
        provider_name="Test provider",
        classification="restricted",
    )
    try:
        moved = transition_submission(created["id"], "submitted")
        assert moved["status"] == "submitted"
    finally:
        with psycopg.connect(DSN) as cleanup:
            cleanup.execute("delete from public.dataset_submissions where id=%s", (created["id"],))
            cleanup.commit()


@requires_database
def test_model_promotion_requires_evaluation_and_is_transactional() -> None:
    with psycopg.connect(DSN, row_factory=dict_row) as conn:
        try:
            with conn.transaction():
                actor = conn.execute("select id from auth.users order by created_at limit 1").fetchone()
                if actor is None:
                    pytest.skip("no auth user exists in the test database")

                model_key = f"governance_probe_{uuid.uuid4().hex[:8]}"
                model = conn.execute(
                    """
                    insert into public.model_versions (model_key, version, name, status)
                    values (%s, 'test', 'Governance probe', 'evaluating')
                    returning id
                    """,
                    (model_key,),
                ).fetchone()
                model_id = model["id"]

                with pytest.raises(psycopg.Error):
                    with conn.transaction():
                        conn.execute(
                            "update public.model_versions set status='approved', approved_by=%s, approved_at=now() where id=%s",
                            (actor["id"], model_id),
                        )

                conn.execute(
                    """
                    insert into public.model_evaluations
                      (model_version_id, kind, metric, value, sample_size,
                       evaluation_period_start, evaluation_period_end, spatial_scope)
                    values (%s, 'backtest', 'mae', 1.0, 10, '2020-01-01', '2020-12-31', 'probe')
                    """,
                    (model_id,),
                )
                result = conn.execute(
                    "select public.promote_model_version(%s, 'approved', %s, 'test admin', "
                    "'Evaluation complete for governance probe', false) as result",
                    (model_id, actor["id"]),
                ).fetchone()["result"]
                assert result["to_status"] == "approved"

                with pytest.raises(psycopg.Error):
                    with conn.transaction():
                        conn.execute(
                            "update public.model_versions set status='evaluating' where id=%s",
                            (model_id,),
                        )

                result = conn.execute(
                    "select public.promote_model_version(%s, 'deployed', %s, 'test admin', "
                    "'Promote approved probe for rollback test', false) as result",
                    (model_id, actor["id"]),
                ).fetchone()["result"]
                assert result["to_status"] == "deployed"

                with pytest.raises(psycopg.Error):
                    with conn.transaction():
                        conn.execute(
                            "update public.model_versions set status='evaluating' where id=%s",
                            (model_id,),
                        )
        finally:
            conn.rollback()


@requires_database
def test_new_stage08_tables_are_not_anonymous() -> None:
    with psycopg.connect(DSN, row_factory=dict_row) as conn:
        privileges = conn.execute(
            """
            select
              has_table_privilege('anon', 'public.dataset_submissions', 'SELECT') as submissions,
              has_table_privilege('anon', 'public.institutional_integrations', 'SELECT') as integrations,
              has_table_privilege('anon', 'public.access_reviews', 'SELECT') as reviews,
              has_table_privilege('anon', 'public.model_promotions', 'SELECT') as promotions,
              has_table_privilege('anon', 'public.platform_settings', 'SELECT') as settings
            """
        ).fetchone()

    assert privileges["submissions"] is False
    assert privileges["integrations"] is False
    assert privileges["reviews"] is False
    assert privileges["promotions"] is False
    # Public governance flags are intentionally readable; admin settings are not.
    assert privileges["settings"] is True
