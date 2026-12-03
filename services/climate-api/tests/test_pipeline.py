"""Pipeline behaviour with injected fakes.

These tests exercise orchestration: job state transitions, validation verdicts,
failure recording and the rule that a source without a connector is reported as
blocked rather than silently skipped.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import pytest

from nci_ingest.catalogue import SourceEntry, load_catalogue
from nci_ingest.connectors.base import BaseConnector, ConnectorContext
from nci_ingest.pipeline import Pipeline
from nci_ingest.settings import Settings
from nci_ingest.storage import LocalObjectStore
from nci_ingest.types import (
    Check,
    ConnectorResult,
    DatasetSpec,
    FetchedFile,
    ProviderSpec,
)


class FakeRegistry:
    def __init__(self) -> None:
        self.calls: List[str] = []
        self.job_updates: List[Dict[str, Any]] = []
        self.version_status: str | None = None
        self.assets: List[Dict[str, Any]] = []
        self.quality: List[Check] = []
        self.audit: List[Dict[str, Any]] = []

    def create_job(self, parameters: Dict[str, Any], version_id: str | None = None) -> str:
        self.calls.append("create_job")
        return "job-1"

    def update_job(self, job_id: str, **fields: Any) -> None:
        self.calls.append("update_job")
        self.job_updates.append(fields)

    def ensure_provider(self, provider: ProviderSpec) -> str:
        self.calls.append("ensure_provider")
        return "provider-1"

    def ensure_dataset(self, dataset: DatasetSpec, provider_id: str) -> str:
        self.calls.append("ensure_dataset")
        return "dataset-1"

    def replace_variables(self, dataset_id: str, variables: List[Dict[str, Any]]) -> None:
        self.calls.append("replace_variables")

    def upsert_version(self, dataset_id: str, version_label: str, **kwargs: Any) -> str:
        self.calls.append("upsert_version")
        self.version_status = kwargs["status"]
        return "version-1"

    def upsert_asset(self, version_id: str, **kwargs: Any) -> str:
        self.calls.append("upsert_asset")
        self.assets.append(kwargs)
        return f"asset-{len(self.assets)}"

    def replace_quality_reports(self, version_id: str, job_id: str | None, checks: List[Check]) -> None:
        self.calls.append("replace_quality_reports")
        self.quality = checks

    def write_audit(self, action: str, entity_type: str, entity_id: str | None, after: Dict[str, Any]) -> None:
        self.calls.append("write_audit")
        self.audit.append({"action": action, "entity_type": entity_type, "after": after})

    def summary(self) -> Dict[str, Any]:
        return {"providers": 1, "datasets": 1, "versions": 1, "assets": 1, "asset_bytes": 10,
                "jobs": {}, "quality_reports": {}, "catalogue": []}


class FakeHttp:
    def download(self, url: str, destination: Path) -> Any:
        raise AssertionError("connectors under test write their own fixtures")

    def get_json(self, url: str, params: Any = None) -> Any:
        return {}

    def post_json(self, url: str, payload: Any) -> Any:
        return {}


class FakeConnector(BaseConnector):
    source_id = "fake-source"

    def __init__(self, failing_check: bool = False, raises: bool = False) -> None:
        super().__init__()
        self.failing_check = failing_check
        self.raises = raises

    def build_context(self, *, spec, settings, http, run_id) -> ConnectorContext:
        return ConnectorContext(spec=spec, settings=settings, http=http, run_id=run_id)

    def fetch(self, context: ConnectorContext) -> ConnectorResult:
        if self.raises:
            raise RuntimeError("provider refused the connection")
        path = context.workdir / "sample.json"
        path.write_text('{"type": "FeatureCollection", "features": []}', encoding="utf-8")
        return ConnectorResult(
            provider=ProviderSpec("fake", "Fake Provider", "test"),
            dataset=DatasetSpec(
                slug="fake-dataset",
                name="Fake dataset",
                summary="test only",
                product_type="other",
                licence="test",
                access_url="https://example.invalid",
            ),
            version_label="v1",
            files=[FetchedFile(path=path, filename="sample.json", source_url="https://example.invalid")],
            variables=[{"name": "geometry", "unit": None, "description": "test"}],
            temporal={"start": None, "end": None, "resolution": "static"},
            spatial={"bbox": [36.6, -0.7, 37.4, 0.1], "crs": "EPSG:4326"},
            checks=[Check("fake.check", "fail" if self.failing_check else "pass", "fake check")],
        )


@pytest.fixture()
def fake_settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url="postgresql://unused",
        storage_backend="local",
        data_root=tmp_path / "data",
        supabase_url="",
        supabase_service_key="",
        bucket="nci-datasets",
        http_timeout=1.0,
        http_retries=1,
        max_download_bytes=1024,
        user_agent="test",
    )


def _entry(source_id: str = "geoboundaries-ken") -> Any:
    catalogue = load_catalogue()
    return catalogue[source_id]


def test_successful_run_transitions_job_and_registers_validated_version(
    fake_settings: Settings, tmp_path: Path
) -> None:
    registry = FakeRegistry()
    store = LocalObjectStore(tmp_path / "bucket", "nci-datasets")
    pipeline = Pipeline(
        fake_settings,
        registry,  # type: ignore[arg-type]
        store,
        FakeHttp(),
        catalogue={"fake-source": _entry()},
        connectors={"fake-source": FakeConnector()},
    )

    result = pipeline.run("fake-source")

    assert result.status == "completed"
    assert registry.version_status == "validated"
    assert [update["status"] for update in registry.job_updates if "status" in update] == [
        "downloading",
        "validating",
        "processing",
        "completed",
    ]
    assert len(registry.assets) == 1
    assert registry.assets[0]["layer"] == "raw"
    assert registry.audit[0]["action"] == "ingestion.run"


def test_failed_check_marks_version_rejected_and_job_failed(
    fake_settings: Settings, tmp_path: Path
) -> None:
    registry = FakeRegistry()
    pipeline = Pipeline(
        fake_settings,
        registry,  # type: ignore[arg-type]
        LocalObjectStore(tmp_path / "bucket", "nci-datasets"),
        FakeHttp(),
        catalogue={"fake-source": _entry()},
        connectors={"fake-source": FakeConnector(failing_check=True)},
    )

    result = pipeline.run("fake-source")

    assert result.status == "failed"
    assert registry.version_status == "rejected"
    assert registry.job_updates[-1]["status"] == "failed"
    assert "validation failed" in registry.job_updates[-1]["error_summary"]


def test_connector_exception_is_recorded_not_raised(
    fake_settings: Settings, tmp_path: Path
) -> None:
    registry = FakeRegistry()
    pipeline = Pipeline(
        fake_settings,
        registry,  # type: ignore[arg-type]
        LocalObjectStore(tmp_path / "bucket", "nci-datasets"),
        FakeHttp(),
        catalogue={"fake-source": _entry()},
        connectors={"fake-source": FakeConnector(raises=True)},
    )

    result = pipeline.run("fake-source")

    assert result.status == "failed"
    assert "provider refused the connection" in (result.error or "")
    assert registry.job_updates[-1]["status"] == "failed"


def test_source_without_connector_is_blocked_with_reason(
    fake_settings: Settings, tmp_path: Path
) -> None:
    registry = FakeRegistry()
    pipeline = Pipeline(
        fake_settings,
        registry,  # type: ignore[arg-type]
        LocalObjectStore(tmp_path / "bucket", "nci-datasets"),
        FakeHttp(),
        catalogue={"kmd-enacts": _entry("kmd-enacts")},
        connectors={},
    )

    result = pipeline.run("kmd-enacts")

    assert result.status == "blocked"
    assert "formal_permission_required" in (result.error or "")
    assert registry.calls == []


def test_dry_run_makes_no_job_or_writes(
    fake_settings: Settings, tmp_path: Path
) -> None:
    registry = FakeRegistry()
    pipeline = Pipeline(
        fake_settings,
        registry,  # type: ignore[arg-type]
        LocalObjectStore(tmp_path / "bucket", "nci-datasets"),
        FakeHttp(),
        catalogue={"fake-source": _entry()},
        connectors={"fake-source": FakeConnector()},
    )

    result = pipeline.run("fake-source", dry_run=True)

    assert result.status == "planned"
    assert registry.calls == []
