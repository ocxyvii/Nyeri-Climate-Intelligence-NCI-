"""Shared result types for verification checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict


@dataclass
class Finding:
    domain: str
    check_name: str
    status: str
    severity: str
    message: str
    entity_type: str | None = None
    entity_id: str | None = None
    details: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        allowed_status = {"pass", "warning", "fail", "missing", "not_applicable"}
        allowed_severity = {"info", "low", "medium", "high", "critical"}
        if self.status not in allowed_status:
            raise ValueError(f"invalid finding status: {self.status}")
        if self.severity not in allowed_severity:
            raise ValueError(f"invalid finding severity: {self.severity}")
