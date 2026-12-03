"""Integration test for persistence against a real PostgreSQL/PostGIS database.

Skipped unless NCI_TEST_DATABASE_URL points at a database with the NCI
migrations applied. The payload is synthetic and clearly labelled; it exists to
prove run idempotency, product replacement and availability reads, not to make
a scientific claim.
"""

from __future__ import annotations

import os
import uuid

import pytest

from nci_process.store import ProcessingStore

DSN = os.environ.get("NCI_TEST_DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not DSN,
    reason="NCI_TEST_DATABASE_URL is not set; persistence is not exercised",
)


def _payload(pipeline: str) -> tuple:
    manifest = {
        "pipeline": pipeline,
        "status": "succeeded",
        "code_version": "test",
        "config_hash": (uuid.uuid4().hex + uuid.uuid4().hex)[:64],
        "started_at": "2026-01-01T00:00:00+00:00",
        "finished_at": "2026-01-01T00:01:00+00:00",
        "parameters": {"synthetic": True},
        "quality_summary": {"status": "passed"},
        "steps": [{"name": "synthetic", "status": "ok", "detail": {}, "at": "2026-01-01T00:00:30+00:00"}],
    }
    products = {
        "product": "synthetic-test",
        "location": {"latitude": -0.42, "longitude": 36.95},
        "aggregates": [
            {
                "label": "2024-01", "frequency": "month", "start": "2024-01-01", "end": "2024-01-31",
                "variable": "rainfall_depth", "method": "sum", "value": 12.5, "unit": "mm",
                "contributing": 31, "expected": 31, "completeness_pct": 100.0,
                "quality_status": "complete",
            },
            {
                "label": "2024-02", "frequency": "month", "start": "2024-02-01", "end": "2024-02-29",
                "variable": "rainfall_depth", "method": "sum", "value": None, "unit": "mm",
                "contributing": 0, "expected": 29, "completeness_pct": 0.0,
                "quality_status": "missing",
            },
        ],
    }
    return manifest, products


def test_run_is_idempotent_and_products_are_replaced():
    pipeline = f"test-synthetic-{uuid.uuid4().hex[:8]}"
    store = ProcessingStore(DSN)
    manifest, products = _payload(pipeline)

    written_variables = store.upsert_variables()
    assert written_variables >= 11

    first_run = store.upsert_run(manifest)
    assert store.replace_products(first_run, products) == 2
    store.replace_steps(first_run, manifest["steps"])

    # Same (pipeline, config_hash): the run must be reused, not duplicated.
    second_run = store.upsert_run(manifest)
    assert second_run == first_run
    assert store.replace_products(second_run, products) == 2

    summary = store.run_summary(first_run)
    assert summary is not None
    assert summary["product_count"] == 2
    assert summary["code_version"] == "test"

    availability = {row["variable"]: row for row in store.availability()}
    assert availability["rainfall_depth"]["product_count"] >= 2

    # A missing period is stored as null, never as zero.
    with store._connect() as conn:
        rows = conn.execute(
            "select period_label, value, quality_status::text as quality_status "
            "from public.climate_aggregates where processing_run_id = %s order by period_label",
            (first_run,),
        ).fetchall()
    assert rows[0]["value"] == 12.5
    assert rows[1]["value"] is None
    assert rows[1]["quality_status"] == "missing"

    with store._connect() as conn:
        conn.execute("delete from public.processing_runs where id = %s", (first_run,))


def test_lineage_requires_two_distinct_versions():
    store = ProcessingStore(DSN)
    with store._connect() as conn:
        row = conn.execute("select id from public.dataset_versions limit 1").fetchone()
    if row is None:
        pytest.skip("no dataset version exists to link")
    version_id = str(row["id"])
    with pytest.raises(Exception):
        store.record_dependency(version_id, version_id)
