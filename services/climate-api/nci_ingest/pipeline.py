"""Ingestion pipeline.

fetch -> verify -> store -> register -> report.

The pipeline never marks a dataset approved or published. It records what was
acquired and what the checks found; scientific approval stays a human action.
"""

from __future__ import annotations

import traceback
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from .catalogue import load_catalogue
from .connectors import get_connector
from .formats import detect_format
from .logging_setup import get_logger
from .registry import Registry
from .settings import Settings
from .storage import asset_key
from .types import Check, RunResult
from .validation import check_file_present, check_format, sha256_file, summarise

logger = get_logger("nci.pipeline")


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        registry: Registry,
        store: Any,
        http: Any,
        catalogue=None,
        connectors: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.settings = settings
        self.registry = registry
        self.store = store
        self.http = http
        self.catalogue = catalogue or load_catalogue()
        # Injectable for tests; production uses the module-level registry.
        self.connectors = connectors

    def run(self, source_id: str, dry_run: bool = False) -> RunResult:
        spec = self.catalogue.get(source_id)
        if spec is None:
            raise KeyError(f"unknown source id: {source_id}")

        connector = (self.connectors or {}).get(source_id) or get_connector(source_id)
        if connector is None:
            return RunResult(
                source_id=source_id,
                job_id=None,
                status="blocked",
                error=(
                    f"{source_id} has no automated connector. Access status is "
                    f"{spec.access_status}; follow the documented route in the catalogue."
                ),
            )

        if dry_run:
            return RunResult(
                source_id=source_id,
                job_id=None,
                status="planned",
                warnings=[connector.describe()],
            )

        run_id = uuid.uuid4().hex[:12]
        job_id: Optional[str] = None
        context = None
        result = RunResult(source_id=source_id, job_id=None, status="failed")

        try:
            job_id = self.registry.create_job({"source_id": source_id, "run_id": run_id})
            result.job_id = job_id
            self.registry.update_job(job_id, status="downloading", attempts=1)

            context = connector.build_context(
                spec=spec,
                settings=self.settings,
                http=self.http,
                run_id=run_id,
            )
            fetched = connector.fetch(context)

            self.registry.update_job(job_id, status="validating")
            checks = list(fetched.checks)
            summary = summarise(checks)
            version_status = "rejected" if summary["verdict"] == "failed" else "validated"

            # Registry identities are resolved before any file is copied into
            # object storage: a naming or constraint failure must not leave
            # stored files with no provenance row.
            provider_id = self.registry.ensure_provider(fetched.provider)
            dataset_id = self.registry.ensure_dataset(fetched.dataset, provider_id)
            self.registry.replace_variables(dataset_id, fetched.variables)

            self.registry.update_job(job_id, status="processing")
            stored = []
            total_bytes = 0

            for item in fetched.files:
                if not item.path.exists():
                    checks.append(
                        Check(
                            f"integrity.file:{item.filename}",
                            "fail",
                            "connector reported a file that does not exist",
                            {"path": str(item.path)},
                        )
                    )
                    continue
                checks.append(check_file_present(item.path, item.filename))
                checks.append(check_format(item.path, None, item.filename))
                digest = sha256_file(item.path)
                info = detect_format(item.path)
                key = asset_key(
                    fetched.dataset.slug, fetched.version_label, item.layer, item.filename
                )
                stored_object = self.store.put(item.path, key, item.content_type)
                stored.append((item, info, digest, stored_object))
                total_bytes += stored_object.byte_size

            temporal_start = fetched.temporal.get("start")
            temporal_end = fetched.temporal.get("end")
            version_id = self.registry.upsert_version(
                dataset_id,
                fetched.version_label,
                status=version_status,
                coverage={"temporal": fetched.temporal, "spatial": fetched.spatial},
                provenance={
                    "source": spec.id,
                    "provider": fetched.provider.name,
                    "catalogue_url": spec.url,
                    "access_method": spec.access_method,
                    "licence": spec.licence,
                    "attribution": spec.attribution,
                    "retrieved_at": datetime.now(timezone.utc).isoformat(),
                    "run_id": run_id,
                    "parameters": fetched.parameters,
                },
                processing=fetched.processing,
                validation_summary=summary,
                temporal_start=temporal_start,
                temporal_end=temporal_end,
                record_count=fetched.spatial.get("record_count"),
            )

            retrieved_at = datetime.now(timezone.utc)
            for item, info, digest, stored_object in stored:
                self.registry.upsert_asset(
                    version_id,
                    layer=item.layer,
                    bucket=stored_object.bucket,
                    key=stored_object.key,
                    file_format=info.db_format,
                    byte_size=stored_object.byte_size,
                    checksum_sha256=digest,
                    original_filename=item.filename,
                    metadata={
                        "detected_format": info.detected,
                        "declared_extension": info.declared_extension,
                        **item.metadata,
                    },
                    source_url=item.source_url,
                    content_type=item.content_type,
                    retrieved_at=retrieved_at,
                    source_etag=item.etag,
                    source_last_modified=item.last_modified,
                )

            self.registry.replace_quality_reports(version_id, job_id, checks)
            job_status = (
                "completed"
                if summary["verdict"] == "validated"
                else ("completed_with_warnings" if summary["verdict"] != "failed" else "failed")
            )
            self.registry.update_job(
                job_id,
                dataset_version_id=version_id,
                status=job_status,
                bytes_transferred=total_bytes,
                warnings=fetched.warnings,
                finished_at=datetime.now(timezone.utc),
                error_summary=(
                    "validation failed; version recorded as rejected"
                    if job_status == "failed"
                    else None
                ),
            )

            self.registry.write_audit(
                "ingestion.run",
                "dataset_version",
                version_id,
                {
                    "source": source_id,
                    "run_id": run_id,
                    "verdict": summary["verdict"],
                    "files": len(stored),
                    "bytes": total_bytes,
                },
            )

            result.version_id = version_id
            result.dataset_version = fetched.version_label
            result.files_stored = len(stored)
            result.bytes_stored = total_bytes
            result.warnings = fetched.warnings
            result.status = job_status
            return result

        except Exception as exc:  # noqa: BLE001 - failure must be recorded, not swallowed
            logger.error("ingestion failed", exc_info=True, extra={"source_id": source_id})
            message = f"{type(exc).__name__}: {exc}"
            if job_id:
                try:
                    self.registry.update_job(
                        job_id,
                        status="failed",
                        error_summary=message[:2000],
                        finished_at=datetime.now(timezone.utc),
                        log=[{"event": "exception", "traceback": traceback.format_exc()[-4000:]}],
                    )
                except Exception:  # pragma: no cover - registry unavailable
                    logger.error("could not record job failure", exc_info=True)
            result.status = "failed"
            result.error = message
            return result

        finally:
            # Work files are duplicates of what object storage already holds.
            if context is not None:
                try:
                    context.cleanup()
                except OSError:  # pragma: no cover - cleanup must not mask failures
                    logger.warning("work directory cleanup failed", exc_info=True)

    def report(self) -> Dict[str, Any]:
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "registry": self.registry.summary(),
            "catalogue": {
                "total": len(self.catalogue),
                "by_access_status": _count_by(self.catalogue, "access_status"),
            },
        }


def _count_by(entries: Dict[str, Any], attribute: str) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for entry in entries.values():
        key = getattr(entry, attribute)
        counts[key] = counts.get(key, 0) + 1
    return counts
