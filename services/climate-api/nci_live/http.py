"""Bounded HTTP access for provider requests.

Every request is retried with exponential backoff on transient failures and
rate limiting, never on a 4xx that indicates a wrong request. The response body
is checksummed so a stored run can be tied to the exact payload it came from.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict

import httpx


class FetchError(RuntimeError):
    """A request failed after the allowed attempts."""

    def __init__(self, message: str, *, status: int | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.retryable = retryable


RETRY_STATUS = {408, 425, 429, 500, 502, 503, 504}


@dataclass(frozen=True)
class FetchResult:
    url: str
    payload: Any
    checksum: str
    retrieved_at: datetime
    status: int
    attempts: int
    elapsed_ms: int


def fetch_json(
    url: str,
    *,
    timeout: float,
    retries: int,
    user_agent: str,
    accept: str = "application/json",
) -> FetchResult:
    headers = {"user-agent": user_agent, "accept": accept}
    last_error: Exception | None = None
    started = time.monotonic()

    for attempt in range(1, max(1, retries) + 1):
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                response = client.get(url, headers=headers)
            if response.status_code in RETRY_STATUS:
                raise FetchError(
                    f"provider returned HTTP {response.status_code}",
                    status=response.status_code,
                    retryable=True,
                )
            if response.status_code >= 400:
                raise FetchError(
                    f"provider rejected the request with HTTP {response.status_code}: "
                    f"{response.text[:300]}",
                    status=response.status_code,
                )
            body = response.content
            try:
                payload = json.loads(body)
            except json.JSONDecodeError as exc:
                raise FetchError(f"provider returned a non-JSON body: {exc}") from exc
            return FetchResult(
                url=url,
                payload=payload,
                checksum=hashlib.sha256(body).hexdigest(),
                retrieved_at=datetime.now(timezone.utc),
                status=response.status_code,
                attempts=attempt,
                elapsed_ms=int((time.monotonic() - started) * 1000),
            )
        except (FetchError, httpx.HTTPError) as exc:
            last_error = exc
            retryable = not isinstance(exc, FetchError) or exc.retryable
            if attempt >= retries or not retryable:
                break
            time.sleep(min(8.0, 0.75 * (2 ** (attempt - 1))))

    raise FetchError(str(last_error) if last_error else "provider request failed")


def payload_facts(payload: Any) -> Dict[str, Any]:
    """Small, loggable facts about a payload. Never the whole body."""

    if isinstance(payload, dict):
        return {
            "type": "object",
            "keys": sorted(list(payload.keys()))[:12],
            "reason": payload.get("reason"),
            "error": payload.get("error"),
        }
    if isinstance(payload, list):
        return {"type": "array", "length": len(payload)}
    return {"type": type(payload).__name__}
