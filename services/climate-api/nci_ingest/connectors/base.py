"""Connector base types and shared helpers."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from ..catalogue import SourceEntry
from ..http import HttpClient
from ..logging_setup import get_logger
from ..settings import Settings
from ..types import ConnectorResult, FetchedFile


class AccessBlocked(RuntimeError):
    """Raised when a source cannot be used without credentials or permission."""


@dataclass
class ConnectorContext:
    spec: SourceEntry
    settings: Settings
    http: HttpClient
    run_id: str

    @property
    def workdir(self) -> Path:
        directory = self.settings.work_dir / self.run_id
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def cleanup(self) -> None:
        shutil.rmtree(self.workdir, ignore_errors=True)


class BaseConnector:
    source_id: str = ""
    capabilities: List[str] = []

    def __init__(self) -> None:
        self.log = get_logger(f"nci.connector.{self.source_id}")

    def describe(self) -> str:
        return f"{self.source_id}: automated connector available"

    def build_context(
        self,
        *,
        spec: SourceEntry,
        settings: Settings,
        http: HttpClient,
        run_id: str,
    ) -> ConnectorContext:
        return ConnectorContext(spec=spec, settings=settings, http=http, run_id=run_id)

    def fetch(self, context: ConnectorContext) -> ConnectorResult:  # pragma: no cover - abstract
        raise NotImplementedError

    # -- helpers -------------------------------------------------------------

    def download(
        self,
        context: ConnectorContext,
        url: str,
        filename: str,
        *,
        layer: str = "raw",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> FetchedFile:
        destination = context.workdir / filename
        result = context.http.download(url, destination)
        self.log.info(
            "downloaded",
            extra={"source_id": self.source_id, "run_id": context.run_id, "stage": "download"},
        )
        return FetchedFile(
            path=result.path,
            filename=filename,
            source_url=url,
            layer=layer,
            content_type=result.content_type,
            etag=result.etag,
            last_modified=result.last_modified,
            metadata={"sha256": result.sha256, "byte_size": result.byte_size, **(metadata or {})},
        )

    def get_json(self, context: ConnectorContext, url: str, params: Optional[dict] = None) -> Any:
        return context.http.get_json(url, params=params)

    def write_json(
        self,
        context: ConnectorContext,
        payload: Any,
        filename: str,
        *,
        layer: str = "derived",
        source_url: str = "",
    ) -> FetchedFile:
        import json

        path = context.workdir / filename
        path.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
        return FetchedFile(
            path=path,
            filename=filename,
            source_url=source_url,
            layer=layer,
            content_type="application/geo+json" if filename.endswith(".geojson") else "application/json",
        )
