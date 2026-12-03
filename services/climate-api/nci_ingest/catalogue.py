"""Source catalogue: the machine-readable evaluation register.

Every investigated source is recorded with the same fields so that status is
comparable. A source is never marked `successfully_acquired` here; acquisition
state is derived from the registry after files have actually been retrieved and
verified.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import yaml

CATALOGUE_PATH = Path(__file__).resolve().parent / "catalogue" / "sources.yaml"

ACCESS_STATUSES = {
    "identified",
    "investigating",
    "publicly_accessible",
    "registration_required",
    "credentials_required",
    "formal_permission_required",
    "paid_access",
    "successfully_acquired",
    "partially_acquired",
    "temporarily_unavailable",
    "not_suitable",
}

REQUIRED_FIELDS = (
    "id",
    "provider",
    "title",
    "identifier",
    "version",
    "url",
    "purpose",
    "variables",
    "temporal_coverage",
    "spatial_coverage",
    "spatial_resolution",
    "temporal_resolution",
    "crs",
    "units",
    "formats",
    "licence",
    "attribution",
    "access_method",
    "authentication",
    "update_frequency",
    "limitations",
    "access_status",
    "processing_status",
    "last_verified",
)


@dataclass(frozen=True)
class SourceEntry:
    id: str
    provider: str
    title: str
    identifier: str
    version: str
    url: str
    purpose: str
    variables: List[str]
    temporal_coverage: str
    spatial_coverage: str
    spatial_resolution: str
    temporal_resolution: str
    crs: str
    units: Dict[str, str]
    formats: List[str]
    licence: str
    attribution: str
    access_method: str
    authentication: str
    update_frequency: str
    limitations: List[str]
    access_status: str
    processing_status: str
    last_verified: str
    connector: Optional[str] = None
    priority: Optional[int] = None
    notes: Optional[str] = None
    extra: Dict[str, object] = field(default_factory=dict)


def load_catalogue(path: Optional[Path] = None) -> Dict[str, SourceEntry]:
    catalogue_path = path or CATALOGUE_PATH
    with catalogue_path.open("r", encoding="utf-8") as handle:
        document = yaml.safe_load(handle)

    entries: Dict[str, SourceEntry] = {}
    for raw in document.get("sources", []):
        missing = [key for key in REQUIRED_FIELDS if key not in raw]
        if missing:
            raise ValueError(f"source {raw.get('id', '<unknown>')} is missing fields: {missing}")
        if raw["access_status"] not in ACCESS_STATUSES:
            raise ValueError(
                f"source {raw['id']} has invalid access_status {raw['access_status']!r}"
            )
        known = {key: raw[key] for key in REQUIRED_FIELDS}
        extra = {key: value for key, value in raw.items() if key not in known and key not in (
            "connector",
            "priority",
            "notes",
        )}
        entries[raw["id"]] = SourceEntry(
            **known,
            connector=raw.get("connector"),
            priority=raw.get("priority"),
            notes=raw.get("notes"),
            extra=extra,
        )

    duplicates = len(document.get("sources", [])) - len(entries)
    if duplicates:
        raise ValueError("catalogue contains duplicate source ids")
    return entries


def raw_document(path: Optional[Path] = None) -> Dict[str, object]:
    with (path or CATALOGUE_PATH).open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)
