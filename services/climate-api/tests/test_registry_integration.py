"""Registry integration tests against a real PostgreSQL database.

Run with NCI_TEST_DATABASE_URL pointing at a database where the NCI migrations
have been applied. Skipped otherwise, and never pointed at production.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest

from nci_ingest.registry import Registry
from nci_ingest.types import Check, DatasetSpec, ProviderSpec

DSN = os.environ.get("NCI_TEST_DATABASE_URL", "")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not DSN, reason="NCI_TEST_DATABASE_URL is not set"),
]


@pytest.fixture()
def registry() -> Registry:
    return Registry(DSN)


@pytest.fixture()
def unique_slug() -> str:
    return f"test-{uuid.uuid4().hex[:8]}"


@pytest.fixture(autouse=True)
def remove_test_rows(registry: Registry, unique_slug: str):
    """Never leave synthetic rows behind, even when the database is shared."""
    yield
    with registry.connection() as conn:
        conn.execute("delete from public.datasets where slug = %s", (unique_slug,))
        conn.execute("delete from public.data_providers where slug = %s", (unique_slug,))


def test_registry_writes_are_idempotent(registry: Registry, unique_slug: str) -> None:
    provider = ProviderSpec(slug=unique_slug, name="Test provider", organisation_type="test")
    first_provider = registry.ensure_provider(provider)
    second_provider = registry.ensure_provider(provider)
    assert first_provider == second_provider

    dataset = DatasetSpec(
        slug=unique_slug,
        name="Test dataset",
        summary="integration test",
        product_type="other",
        licence="test",
        access_url="https://example.invalid",
    )
    first_dataset = registry.ensure_dataset(dataset, first_provider)
    second_dataset = registry.ensure_dataset(dataset, first_provider)
    assert first_dataset == second_dataset

    version_kwargs = dict(
        status="validated",
        coverage={"temporal": {}, "spatial": {}},
        provenance={"source": "test"},
        processing={"connector": "test"},
        validation_summary={"verdict": "validated", "counts": {}, "total": 1},
        temporal_start=None,
        temporal_end=None,
        record_count=1,
    )
    first_version = registry.upsert_version(first_dataset, "v1", **version_kwargs)
    second_version = registry.upsert_version(first_dataset, "v1", **version_kwargs)
    assert first_version == second_version

    asset_kwargs = dict(
        layer="raw",
        bucket="nci-datasets",
        key=f"datasets/{unique_slug}/v1/raw/file.json",
        file_format="json",
        byte_size=2,
        checksum_sha256="0" * 64,
        original_filename="file.json",
        metadata={},
        source_url="https://example.invalid/file.json",
        content_type="application/json",
        retrieved_at=datetime.now(timezone.utc),
    )
    first_asset = registry.upsert_asset(first_version, **asset_kwargs)
    second_asset = registry.upsert_asset(first_version, **asset_kwargs)
    assert first_asset == second_asset

    job = registry.create_job({"source_id": "test"})
    registry.update_job(job, status="downloading")
    registry.update_job(job, status="completed", bytes_transferred=2, warnings=["w"])

    registry.replace_quality_reports(
        first_version, job, [Check("integrity.file", "pass", "ok"), Check("x", "missing", "n/a")]
    )
    registry.replace_quality_reports(
        first_version, job, [Check("integrity.file", "pass", "ok")]
    )

    with registry.connection() as conn:
        reports = conn.execute(
            "select count(*) as n from public.quality_reports where dataset_version_id = %s",
            (first_version,),
        ).fetchone()["n"]
        job_row = conn.execute(
            "select status::text, bytes_transferred from public.ingestion_jobs where id = %s",
            (job,),
        ).fetchone()

    assert reports == 1
    assert job_row["status"] == "completed"
    assert job_row["bytes_transferred"] == 2
