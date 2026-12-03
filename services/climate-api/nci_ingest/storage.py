"""Object storage abstraction.

Two backends: a local filesystem store used for development and verification,
and Supabase Storage for hosted environments. Both keep the same key layout so
that a registry row does not change when storage moves.

Raw source files are never overwritten: the key includes dataset, version and
layer.
"""

from __future__ import annotations

import hashlib
import mimetypes
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Protocol

import httpx


@dataclass
class StoredObject:
    bucket: str
    key: str
    byte_size: int
    sha256: str
    uri: str


def asset_key(dataset_slug: str, version_label: str, layer: str, filename: str) -> str:
    safe = filename.replace("/", "_").replace("..", "_")
    return f"datasets/{dataset_slug}/{version_label}/{layer}/{safe}"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


class ObjectStore(Protocol):
    bucket: str

    def put(self, local_path: Path, key: str, content_type: Optional[str] = None) -> StoredObject: ...

    def exists(self, key: str) -> bool: ...


class LocalObjectStore:
    """Filesystem store rooted at `root`; the bucket is a directory."""

    def __init__(self, root: Path, bucket: str) -> None:
        self.root = root
        self.bucket = bucket

    def path_for(self, key: str) -> Path:
        target = (self.root / key).resolve()
        if not str(target).startswith(str(self.root.resolve())):
            raise ValueError(f"storage key escapes bucket root: {key}")
        return target

    def put(self, local_path: Path, key: str, content_type: Optional[str] = None) -> StoredObject:
        destination = self.path_for(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        sha = _sha256(local_path)
        if destination.exists() and _sha256(destination) == sha:
            return StoredObject(
                self.bucket, key, destination.stat().st_size, sha, str(destination)
            )
        partial = destination.with_suffix(destination.suffix + ".part")
        with local_path.open("rb") as source, partial.open("wb") as sink:
            shutil.copyfileobj(source, sink, length=1024 * 256)
        partial.replace(destination)
        return StoredObject(self.bucket, key, destination.stat().st_size, sha, str(destination))

    def exists(self, key: str) -> bool:
        return self.path_for(key).exists()


class SupabaseStorageStore:
    """Supabase Storage backend. Requires a service-role key (server only)."""

    def __init__(self, base_url: str, service_key: str, bucket: str, timeout: float = 120.0) -> None:
        if not base_url or not service_key:
            raise RuntimeError(
                "Supabase storage requires NCI_SUPABASE_URL and "
                "NCI_SUPABASE_SERVICE_ROLE_KEY (or SUPABASE_SERVICE_ROLE_KEY)."
            )
        self.base_url = base_url.rstrip("/")
        self.service_key = service_key
        self.bucket = bucket
        self.timeout = timeout

    def _headers(self, content_type: Optional[str] = None) -> dict:
        headers = {"Authorization": f"Bearer {self.service_key}", "x-upsert": "true"}
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def put(self, local_path: Path, key: str, content_type: Optional[str] = None) -> StoredObject:
        guessed = content_type or mimetypes.guess_type(local_path.name)[0] or "application/octet-stream"
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{key}"
        with httpx.Client(timeout=self.timeout) as client:
            with local_path.open("rb") as handle:
                response = client.post(url, headers=self._headers(guessed), content=handle)
        if response.status_code not in (200, 201):
            raise RuntimeError(
                f"Supabase storage upload failed ({response.status_code}) for key {key}"
            )
        return StoredObject(
            self.bucket, key, local_path.stat().st_size, _sha256(local_path), f"{self.bucket}/{key}"
        )

    def exists(self, key: str) -> bool:
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{key}"
        with httpx.Client(timeout=self.timeout) as client:
            response = client.head(url, headers=self._headers())
        return response.status_code == 200
