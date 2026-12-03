"""Structured request logging and process metrics for the NCI API.

Metrics are per-process counters exposed in Prometheus text format. They are
useful for a single container and honest about their scope: they are not a
distributed tracing system and they do not claim external uptime.
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from collections import defaultdict
from typing import Callable, Dict, Tuple

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("nci.api.access")

REQUEST_COUNT: Dict[Tuple[str, str, int], int] = defaultdict(int)
DURATION_SUM: Dict[Tuple[str, str], float] = defaultdict(float)
DURATION_COUNT: Dict[Tuple[str, str], int] = defaultdict(int)

_SAFE_PATH = re.compile(r"^/[a-zA-Z0-9_./{}-]{0,200}$")


def _path_label(request: Request) -> str:
    route = request.scope.get("route")
    template = getattr(route, "path", None)
    if isinstance(template, str) and _SAFE_PATH.match(template):
        return template
    path = request.url.path
    return path if _SAFE_PATH.match(path) else "/<unmatched>"


class ObservabilityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            path = _path_label(request)
            REQUEST_COUNT[(request.method, path, status)] += 1
            DURATION_SUM[(request.method, path)] += duration_ms
            DURATION_COUNT[(request.method, path)] += 1
            logger.info(
                json.dumps(
                    {
                        "event": "http_request",
                        "request_id": request_id,
                        "method": request.method,
                        "path": path,
                        "status": status,
                        "duration_ms": duration_ms,
                        "service": "nci-climate-api",
                    },
                    separators=(",", ":"),
                )
            )
            if "response" in locals():
                response.headers["x-request-id"] = request_id


def metrics_text() -> str:
    lines = [
        "# HELP nci_http_requests_total HTTP requests handled by this process.",
        "# TYPE nci_http_requests_total counter",
    ]
    for (method, path, status), count in sorted(REQUEST_COUNT.items()):
        lines.append(
            f'nci_http_requests_total{{method="{method}",path="{path}",status="{status}"}} {count}'
        )
    lines.extend(
        [
            "# HELP nci_http_request_duration_ms_sum Cumulative request duration in milliseconds.",
            "# TYPE nci_http_request_duration_ms_sum counter",
        ]
    )
    for (method, path), total in sorted(DURATION_SUM.items()):
        lines.append(
            f'nci_http_request_duration_ms_sum{{method="{method}",path="{path}"}} {total:.2f}'
        )
        lines.append(
            f'nci_http_request_duration_ms_count{{method="{method}",path="{path}"}} '
            f"{DURATION_COUNT[(method, path)]}"
        )
    return "\n".join(lines) + "\n"
