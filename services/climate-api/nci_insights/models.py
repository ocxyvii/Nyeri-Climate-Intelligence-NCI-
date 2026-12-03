"""Insight data structures.

`InsightDraft` is what a rule returns before it is persisted. It deliberately
carries the evidence dict so a reviewer can reproduce the statement from the
stored indicator results without trusting the prose.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional

SEVERITIES = ("none", "info", "low", "moderate", "high", "severe")
CONFIDENCES = ("low", "medium", "high")
CATEGORIES = ("rainfall", "temperature", "drought", "agricultural", "environmental", "forecast")
SCOPES = ("county", "constituency", "site")


@dataclass(frozen=True)
class RuleDefinition:
    rule_id: str
    name: str
    category: str
    inputs: tuple
    description: str
    method_ref: str
    requires: tuple = ()


@dataclass
class InsightDraft:
    rule_id: str
    category: str
    title: str
    summary: str
    explanation: str
    geographic_scope: str
    period_start: Optional[date]
    period_end: Optional[date]
    severity: str
    confidence: str
    methodology: str
    evidence: Dict[str, Any]
    sources: List[str]
    area_names: List[str] = field(default_factory=list)
    site: Optional[str] = None
    hazard: Optional[str] = "none"
    confidence_note: Optional[str] = None
    method_ref: Optional[str] = None
    valid_until: Optional[datetime] = None

    @property
    def key(self) -> str:
        period = self.period_end.isoformat() if self.period_end else "none"
        scope = self.site or "county"
        return f"{self.rule_id}:{scope}:{period}"

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"invalid severity {self.severity!r}")
        if self.confidence not in CONFIDENCES:
            raise ValueError(f"invalid confidence {self.confidence!r}")
        if self.category not in CATEGORIES:
            raise ValueError(f"invalid category {self.category!r}")
        if self.geographic_scope not in SCOPES:
            raise ValueError(f"invalid scope {self.geographic_scope!r}")
        if not self.evidence:
            raise ValueError("an insight without evidence is not publishable")
