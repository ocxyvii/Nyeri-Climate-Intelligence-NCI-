"""Shared processing types.

The flag vocabulary is deliberately small and explicit. `missing` is not zero,
`suspect` is not invalid, and no code path may collapse the four states into a
single "usable" boolean before the quality report has counted them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional


FLAGS = ("valid", "suspect", "missing", "invalid")


@dataclass(frozen=True)
class Observation:
    """One source observation with its processing state."""

    date: date
    value: Optional[float]
    flag: str
    reasons: tuple = ()

    def __post_init__(self) -> None:
        if self.flag not in FLAGS:
            raise ValueError(f"unknown observation flag {self.flag!r}")

    @property
    def usable(self) -> bool:
        """A suspect value is usable but flagged; missing and invalid are not."""
        return self.flag in {"valid", "suspect"}


@dataclass
class QualityReport:
    variable: str
    records_examined: int = 0
    valid: int = 0
    suspect: int = 0
    invalid: int = 0
    missing: int = 0
    duplicates: int = 0
    expected_days: int = 0
    first_date: Optional[date] = None
    last_date: Optional[date] = None
    warnings: List[str] = field(default_factory=list)
    status: str = "unknown"

    @property
    def completeness_pct(self) -> float:
        if self.expected_days <= 0:
            return 0.0
        return round(100.0 * (self.valid + self.suspect) / self.expected_days, 2)

    def as_dict(self) -> dict:
        return {
            "variable": self.variable,
            "status": self.status,
            "records_examined": self.records_examined,
            "valid": self.valid,
            "suspect": self.suspect,
            "invalid": self.invalid,
            "missing": self.missing,
            "duplicates": self.duplicates,
            "expected_days": self.expected_days,
            "completeness_pct": self.completeness_pct,
            "first_date": self.first_date.isoformat() if self.first_date else None,
            "last_date": self.last_date.isoformat() if self.last_date else None,
            "warnings": self.warnings,
        }
