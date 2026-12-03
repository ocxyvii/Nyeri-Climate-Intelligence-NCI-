"""Runtime settings for the ingestion worker.

Secrets arrive from the environment and are never logged. A missing database
URL or storage credential is a hard failure with a plain message, not a silent
fallback to a mock.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    environment: str
    database_url: str
    storage_backend: str
    data_root: Path
    supabase_url: str
    supabase_service_key: str
    bucket: str
    http_timeout: float
    http_retries: int
    max_download_bytes: int
    user_agent: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            environment=_env("NCI_ENVIRONMENT", "development") or "development",
            database_url=_env("NCI_DATABASE_URL") or _env("DATABASE_URL"),
            storage_backend=(
                _env("NCI_OBJECT_STORE") or _env("NCI_STORAGE_BACKEND", "local") or "local"
            ),
            data_root=Path(_env("NCI_DATA_ROOT", "data") or "data"),
            supabase_url=_env("NCI_SUPABASE_URL") or _env("NEXT_PUBLIC_SUPABASE_URL"),
            supabase_service_key=(
                _env("NCI_SUPABASE_SERVICE_ROLE_KEY") or _env("SUPABASE_SERVICE_ROLE_KEY")
            ),
            bucket=(
                _env("NCI_STORAGE_BUCKET") or _env("NCI_BUCKET", "nci-datasets") or "nci-datasets"
            ),
            http_timeout=float(_env("NCI_HTTP_TIMEOUT", "120") or 120),
            http_retries=int(_env("NCI_HTTP_RETRIES", "3") or 3),
            max_download_bytes=int(_env("NCI_MAX_DOWNLOAD_BYTES", str(400 * 1024 * 1024))),
            user_agent=_env(
                "NCI_USER_AGENT",
                "NCI-Ingestion/0.1 (OmniTrust Africa climate intelligence; contact: data@omnitrust.africa)",
            ),
        )

    def validate(self) -> None:
        """Fail early on a configuration the worker cannot honour."""
        if self.storage_backend not in ("local", "supabase"):
            raise RuntimeError(
                "NCI_OBJECT_STORE must be 'local' or 'supabase' (received an unsupported value)."
            )
        if self.storage_backend == "supabase" and not (
            self.supabase_url and self.supabase_service_key
        ):
            raise RuntimeError(
                "Supabase storage requires NCI_SUPABASE_URL and "
                "NCI_SUPABASE_SERVICE_ROLE_KEY. Use NCI_OBJECT_STORE=local for local runs."
            )

    def require_database(self) -> str:
        if not self.database_url:
            raise RuntimeError(
                "No database configured. Set NCI_DATABASE_URL to a PostgreSQL/Supabase "
                "connection string before running an ingestion job."
            )
        return self.database_url

    @property
    def objects_dir(self) -> Path:
        return self.data_root / "objects" / self.bucket

    @property
    def work_dir(self) -> Path:
        return self.data_root / "work"
