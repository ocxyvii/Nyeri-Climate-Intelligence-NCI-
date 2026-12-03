"""HTTP access with retries, backoff, byte limits and streaming downloads.

Used by every connector so that retry, timeout and rate-limit behaviour is
consistent and observable rather than reimplemented per source.
"""

from __future__ import annotations

import hashlib
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

from .logging_setup import get_logger

logger = get_logger("nci.http")

RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}


class DownloadError(RuntimeError):
    pass


@dataclass
class DownloadResult:
    path: Path
    sha256: str
    byte_size: int
    content_type: Optional[str]
    etag: Optional[str]
    last_modified: Optional[str]
    url: str


class HttpClient:
    def __init__(
        self,
        user_agent: str,
        timeout: float = 120.0,
        retries: int = 3,
        max_download_bytes: int = 400 * 1024 * 1024,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._client = httpx.Client(
            timeout=httpx.Timeout(timeout, connect=20.0),
            follow_redirects=True,
            headers={"User-Agent": user_agent},
            transport=transport,
        )
        self.retries = max(1, retries)
        self.max_download_bytes = max_download_bytes

    def __enter__(self) -> "HttpClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _sleep(self, attempt: int, retry_after: Optional[str] = None) -> None:
        if retry_after:
            try:
                time.sleep(min(float(retry_after), 30.0))
                return
            except ValueError:
                pass
        time.sleep(min(2**attempt + random.uniform(0, 0.4), 20.0))

    def get_json(self, url: str, params: Optional[Dict[str, Any]] = None) -> Any:
        last_error: Optional[Exception] = None
        for attempt in range(self.retries):
            try:
                response = self._client.get(url, params=params)
                if response.status_code in RETRYABLE_STATUS and attempt < self.retries - 1:
                    logger.warning(
                        "http retryable status",
                        extra={"stage": "http", "source_id": url},
                        # message intentionally excludes headers
                    )
                    self._sleep(attempt, response.headers.get("retry-after"))
                    continue
                response.raise_for_status()
                return response.json()
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt < self.retries - 1:
                    self._sleep(attempt)
                    continue
                break
            except httpx.HTTPStatusError as exc:
                last_error = exc
                break
        raise DownloadError(f"GET failed for {url}: {last_error}")

    def get_text(self, url: str, params: Optional[Dict[str, Any]] = None) -> str:
        last_error: Optional[Exception] = None
        for attempt in range(self.retries):
            try:
                response = self._client.get(url, params=params)
                if response.status_code in RETRYABLE_STATUS and attempt < self.retries - 1:
                    self._sleep(attempt, response.headers.get("retry-after"))
                    continue
                response.raise_for_status()
                return response.text
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_error = exc
                if attempt < self.retries - 1:
                    self._sleep(attempt)
                    continue
        raise DownloadError(f"GET failed for {url}: {last_error}")

    def post_json(self, url: str, payload: Dict[str, Any]) -> Any:
        last_error: Optional[Exception] = None
        for attempt in range(self.retries):
            try:
                response = self._client.post(url, json=payload)
                if response.status_code in RETRYABLE_STATUS and attempt < self.retries - 1:
                    self._sleep(attempt, response.headers.get("retry-after"))
                    continue
                response.raise_for_status()
                return response.json()
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_error = exc
                if attempt < self.retries - 1:
                    self._sleep(attempt)
                    continue
        raise DownloadError(f"POST failed for {url}: {last_error}")

    def download(self, url: str, destination: Path) -> DownloadResult:
        """Stream a URL to disk, hashing as it is written.

        The file is written to a `.part` sibling and moved into place only after
        the full body has been received and stayed within the byte limit, so an
        interrupted transfer never leaves a file that looks complete.
        """
        destination.parent.mkdir(parents=True, exist_ok=True)
        partial = destination.with_suffix(destination.suffix + ".part")
        last_error: Optional[Exception] = None

        for attempt in range(self.retries):
            digest = hashlib.sha256()
            written = 0
            try:
                with self._client.stream("GET", url) as response:
                    if response.status_code in RETRYABLE_STATUS and attempt < self.retries - 1:
                        self._sleep(attempt, response.headers.get("retry-after"))
                        continue
                    response.raise_for_status()
                    with partial.open("wb") as handle:
                        for chunk in response.iter_bytes(1024 * 256):
                            written += len(chunk)
                            if written > self.max_download_bytes:
                                raise DownloadError(
                                    f"download exceeds configured limit of "
                                    f"{self.max_download_bytes} bytes: {url}"
                                )
                            digest.update(chunk)
                            handle.write(chunk)
                    content_type = response.headers.get("content-type")
                    etag = response.headers.get("etag")
                    last_modified = response.headers.get("last-modified")
                if written == 0:
                    raise DownloadError(f"empty response body: {url}")
                partial.replace(destination)
                return DownloadResult(
                    path=destination,
                    sha256=digest.hexdigest(),
                    byte_size=written,
                    content_type=content_type,
                    etag=etag,
                    last_modified=last_modified,
                    url=url,
                )
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_error = exc
                partial.unlink(missing_ok=True)
                if attempt < self.retries - 1:
                    self._sleep(attempt)
                    continue
                break
            except DownloadError:
                partial.unlink(missing_ok=True)
                raise

        raise DownloadError(f"download failed for {url}: {last_error}")
