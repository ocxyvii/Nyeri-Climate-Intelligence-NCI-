"""Deterministic climate insight engine.

An insight is a statement about stored evidence, not a new measurement. The
engine reads indicator results and provider observations, applies fixed rules
with published thresholds, and writes structured insights with their evidence,
method, confidence and expiry.

Nothing here calls a model to invent values. Rules are pure functions over
loaded evidence and are unit tested against hand-calculated examples.
"""

from .models import InsightDraft, RuleDefinition
from .rules import RULES, evaluate_rules

__all__ = ["InsightDraft", "RuleDefinition", "RULES", "evaluate_rules"]
