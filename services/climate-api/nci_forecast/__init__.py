"""Stage 12 forecasting, early warning and alert centre.

This package adds forecast model ingestion, comparison, verification and
deterministic hazard detection on top of the existing live layer (Stage 10) and
insight engine (Stage 11). It does not replace them: forecast runs live in the
same `forecast_runs` / `forecast_values` tables, and alerts use the Stage 06
`alerts` lifecycle, audit and verification tables.
"""

__all__ = ["specs", "store", "ingest", "compare", "warnings", "alerts", "notify", "verify"]
