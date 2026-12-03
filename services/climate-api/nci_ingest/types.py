"""Domain types shared by connectors and the ingestion pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ProviderSpec:
    slug: str
    name: str
    organisation_type: str
    website_url: Optional[str] = None
    licence_url: Optional[str] = None
    access_notes: Optional[str] = None


@dataclass
class DatasetSpec:
    slug: str
    name: str
    summary: str
    product_type: str
    licence: str
    access_url: str
    temporal_resolution: Optional[str] = None
    spatial_resolution: Optional[str] = None
    crs: Optional[str] = None
    provenance_notes: Optional[str] = None


@dataclass
class FetchedFile:
    path: Path
    filename: str
    source_url: str
    layer: str = "raw"
    content_type: Optional[str] = None
    etag: Optional[str] = None
    last_modified: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Check:
    name: str
    status: str  # pass | warning | fail | missing
    message: str
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConnectorResult:
    provider: ProviderSpec
    dataset: DatasetSpec
    version_label: str
    files: List[FetchedFile]
    variables: List[Dict[str, Any]]
    temporal: Dict[str, Any]
    spatial: Dict[str, Any]
    checks: List[Check] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    processing: Dict[str, Any] = field(default_factory=dict)
    parameters: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RunResult:
    source_id: str
    job_id: Optional[str]
    status: str
    version_id: Optional[str] = None
    dataset_version: Optional[str] = None
    files_stored: int = 0
    bytes_stored: int = 0
    warnings: List[str] = field(default_factory=list)
    error: Optional[str] = None
