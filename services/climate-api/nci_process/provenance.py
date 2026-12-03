"""Processing provenance and reproducibility records.

A product is only defensible if a reviewer can answer: which bytes went in, which
code ran, with which parameters, and which bytes came out. `ProcessingRun` holds
exactly that and `manifest()` writes it next to the products.

`config_hash` is a digest of inputs, parameters and code version. Two runs with
the same hash are expected to produce identical output; a changed hash explains
why they might not.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def code_version(repository_root: Optional[Path] = None) -> str:
    """Identify the code that produced a product.

    Falls back to an explicit "uncommitted" marker rather than inventing a
    version number.
    """
    root = repository_root or Path(__file__).resolve().parents[3]
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return "unversioned"
    if result.returncode != 0 or not result.stdout.strip():
        return "uncommitted"
    dirty = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain"],
        capture_output=True,
        text=True,
        timeout=5,
    )
    suffix = "-dirty" if dirty.stdout.strip() else ""
    return result.stdout.strip() + suffix


def tool_versions() -> Dict[str, str]:
    versions = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
    }
    for module in ("numpy", "rasterio", "shapely", "pyproj"):
        try:
            imported = __import__(module)
        except ImportError:
            continue
        versions[module] = getattr(imported, "__version__", "unknown")
    return versions


@dataclass
class ProcessingRun:
    pipeline: str
    parameters: Dict[str, object]
    code: str = field(default_factory=code_version)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: Optional[datetime] = None
    inputs: List[Dict[str, object]] = field(default_factory=list)
    outputs: List[Dict[str, object]] = field(default_factory=list)
    conversions: List[Dict[str, object]] = field(default_factory=list)
    steps: List[Dict[str, object]] = field(default_factory=list)
    status: str = "running"
    warnings: List[str] = field(default_factory=list)
    tools: Dict[str, str] = field(default_factory=tool_versions)

    def add_input(self, path: Path, *, role: str, dataset_slug: Optional[str] = None) -> None:
        path = Path(path)
        self.inputs.append(
            {
                "role": role,
                "dataset": dataset_slug,
                "path": str(path),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )

    def add_output(self, path: Path, *, kind: str, bytes_written: Optional[int] = None) -> None:
        path = Path(path)
        self.outputs.append(
            {
                "kind": kind,
                "path": str(path),
                "bytes": bytes_written if bytes_written is not None else path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )

    def add_conversion(self, record) -> None:
        self.conversions.append(record.as_dict() if hasattr(record, "as_dict") else dict(record))

    def step(self, name: str, *, status: str = "ok", detail: Optional[dict] = None) -> None:
        self.steps.append(
            {
                "name": name,
                "status": status,
                "detail": detail or {},
                "at": datetime.now(timezone.utc).isoformat(),
            }
        )

    def finish(self, status: str = "succeeded") -> None:
        self.finished_at = datetime.now(timezone.utc)
        self.status = status

    @property
    def config_hash(self) -> str:
        payload = {
            "pipeline": self.pipeline,
            "parameters": self.parameters,
            "code": self.code,
            "inputs": sorted(
                ({"sha256": item["sha256"], "role": item["role"]} for item in self.inputs),
                key=lambda item: (item["role"], item["sha256"]),
            ),
        }
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(encoded).hexdigest()

    def manifest(self) -> dict:
        return {
            "pipeline": self.pipeline,
            "status": self.status,
            "code_version": self.code,
            "config_hash": self.config_hash,
            "started_at": self.started_at.isoformat(),
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "parameters": self.parameters,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "conversions": self.conversions,
            "steps": self.steps,
            "warnings": self.warnings,
            "tools": self.tools,
        }

    def write(self, path: Path) -> dict:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        manifest = self.manifest()
        path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
        return manifest
