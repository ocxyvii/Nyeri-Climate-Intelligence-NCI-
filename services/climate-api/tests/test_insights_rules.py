"""Reference tests for the insight rules.

Each case is a hand-calculated example: the input numbers are written as the
expected arithmetic so the classification can be checked without running the
analytics engine.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from nci_insights.models import InsightDraft
from nci_insights.rules import (
    RULES,
    UNAVAILABLE_RULES,
    Evidence,
    ForecastSummary,
    ResultRow,
    evaluate_rules,
)

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
PERIOD_END = date(2025, 12, 31)


def rain_row(percent: float, *, site: str = "Kieni", completeness: float = 100.0) -> ResultRow:
    """A rainfall_anomaly row whose total and normal produce `percent`."""

    baseline = 100.0
    total = baseline * (1 + percent / 100)
    return ResultRow(
        indicator_id="rainfall_anomaly",
        site=site,
        period_label="2025-12",
        period_start=date(2025, 12, 1),
        period_end=PERIOD_END,
        value=round(total, 2),
        unit="mm",
        completeness_pct=completeness,
        detail={
            "category": "below normal" if percent < -15 else "above normal" if percent > 15 else "near normal",
            "baseline_mean": baseline,
            "percent_departure": percent,
            "standardised_anomaly": round(percent / 20, 2),
        },
    )


def spi_row(value: float, *, site: str = "Kieni") -> ResultRow:
    return ResultRow(
        indicator_id="spi_3",
        site=site,
        period_label="2025-12",
        period_start=date(2025, 10, 1),
        period_end=PERIOD_END,
        value=value,
        unit="index",
        completeness_pct=100.0,
        detail={"category": "moderate drought" if value <= -1.0 else "near normal", "total_mm": 180.0},
    )


def temp_row(anomaly: float, *, site: str = "Kieni") -> ResultRow:
    return ResultRow(
        indicator_id="temperature_anomaly",
        site=site,
        period_label="2025-12",
        period_start=date(2025, 12, 1),
        period_end=PERIOD_END,
        value=anomaly,
        unit="degC",
        completeness_pct=100.0,
        detail={"category": "above normal", "baseline_mean": 17.2, "standardised_anomaly": round(anomaly / 0.5, 2)},
    )


def forecast(totals: dict[str, float]) -> ForecastSummary:
    return ForecastSummary(
        product="open-meteo-forecast",
        provider="Open-Meteo",
        run_label="2026-12-01T00:00Z",
        generated_at=datetime(2026, 12, 1, 4, 0, tzinfo=timezone.utc),
        valid_to=datetime(2026, 12, 4, 4, 0, tzinfo=timezone.utc),
        precipitation_72h=totals,
        temperature_max_72h={name: 24.0 for name in totals},
        units={"precipitation": "mm", "temperature_2m": "degC"},
    )


def evidence(rows: list[ResultRow], fc: ForecastSummary | None = None) -> Evidence:
    return Evidence(results={(row.site, row.indicator_id): row for row in rows}, forecast=fc)


def only(rows: list[ResultRow], fc: ForecastSummary | None = None) -> dict[str, InsightDraft]:
    drafts, _ = evaluate_rules(evidence(rows, fc), NOW)
    return {draft.rule_id: draft for draft in drafts}


# -- rainfall ----------------------------------------------------------------


@pytest.mark.parametrize(
    "percent, expected",
    [
        (-61.0, "severe"),  # 39 mm against 100 mm
        (-60.0, "severe"),  # exactly at the severe limit
        (-40.0, "high"),
        (-25.0, "moderate"),
        (-15.0, "low"),
    ],
)
def test_rainfall_deficit_bands(percent: float, expected: str) -> None:
    draft = only([rain_row(percent)])["rainfall_month_anomaly"]
    assert draft.severity == expected
    assert draft.category == "rainfall"


@pytest.mark.parametrize(
    "percent, expected",
    [(15.0, "low"), (40.0, "moderate"), (60.0, "high"), (95.0, "high")],
)
def test_rainfall_surplus_bands(percent: float, expected: str) -> None:
    assert only([rain_row(percent)])["rainfall_month_anomaly"].severity == expected


def test_near_normal_month_is_not_an_insight() -> None:
    drafts, skipped = evaluate_rules(evidence([rain_row(10.0)]), NOW)
    assert [draft.rule_id for draft in drafts] == []
    assert skipped[0][0] == "rainfall_month_anomaly"


def test_rainfall_summary_restates_the_arithmetic() -> None:
    draft = only([rain_row(-40.0)])["rainfall_month_anomaly"]
    # 100 mm normal, 40% below => 60.0 mm total.
    assert "60.0 mm" in draft.summary
    assert draft.evidence["value_mm"] == 60.0
    assert draft.evidence["percent_departure"] == -40.0


# -- SPI ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "value, expected",
    [(-2.0, "severe"), (-1.5, "high"), (-1.0, "moderate"), (-0.5, "low")],
)
def test_spi_bands(value: float, expected: str) -> None:
    assert only([spi_row(value)])["spi3_status"].severity == expected


def test_spi_above_threshold_is_skipped() -> None:
    drafts, skipped = evaluate_rules(evidence([spi_row(-0.4)]), NOW)
    assert drafts == []
    assert skipped[0][0] == "spi3_status"


# -- temperature -------------------------------------------------------------


@pytest.mark.parametrize(
    "anomaly, expected",
    [(0.5, "low"), (1.0, "moderate"), (1.5, "high"), (2.0, "severe")],
)
def test_warm_temperature_bands(anomaly: float, expected: str) -> None:
    assert only([temp_row(anomaly)])["temperature_month_anomaly"].severity == expected


def test_small_warm_departure_is_not_an_insight() -> None:
    """0.3 °C is a real anomaly but below the publication band."""

    drafts, skipped = evaluate_rules(evidence([temp_row(0.3)]), NOW)
    assert drafts == []
    assert skipped[0][0] == "temperature_month_anomaly"


def test_cool_month_is_reported_once() -> None:
    draft = only([temp_row(-1.4)])["temperature_month_anomaly"]
    assert draft.severity == "low"
    assert "cooler" in draft.title


# -- forecast ----------------------------------------------------------------


def test_heavy_forecast_total() -> None:
    draft = only([], forecast({"Kieni": 55.0, "Mathira": 12.5}))["forecast_rain_72h"]
    assert draft.severity == "moderate"
    assert "55 mm" in draft.title


def test_notable_but_not_heavy_forecast_total() -> None:
    draft = only([], forecast({"Kieni": 25.0, "Mathira": 10.0}))["forecast_rain_72h"]
    assert draft.severity == "low"


def test_forecast_totals_in_the_middle_are_skipped() -> None:
    drafts, skipped = evaluate_rules(evidence([], forecast({"Kieni": 12.0, "Mathira": 8.0})), NOW)
    assert "forecast_rain_72h" not in {draft.rule_id for draft in drafts}
    assert any(rule == "forecast_rain_72h" for rule, _ in skipped)


def test_dry_forecast_is_reported() -> None:
    draft = only([], forecast({"Kieni": 0.4, "Mathira": 0.0}))["forecast_rain_72h"]
    assert "no rain" in draft.title.lower()
    assert draft.severity == "low"


# -- agricultural composite --------------------------------------------------


def test_agricultural_signal_requires_both_indicators() -> None:
    draft = only([rain_row(-30.0), spi_row(-1.2)])["agricultural_rainfall_deficit"]
    assert draft.confidence == "low"
    assert draft.evidence["indicators_are_independent"] is False
    assert "soil moisture" in draft.summary or "soil moisture" in draft.confidence_note.lower()


def test_agricultural_signal_absent_when_spi_is_not_negative_enough() -> None:
    drafts, _ = evaluate_rules(evidence([rain_row(-30.0), spi_row(-0.8)]), NOW)
    assert "agricultural_rainfall_deficit" not in {draft.rule_id for draft in drafts}


# -- structural guarantees ---------------------------------------------------


def test_every_draft_carries_the_required_traceability_fields() -> None:
    rows = [rain_row(-40.0), spi_row(-1.4), temp_row(1.6)]
    drafts, _ = evaluate_rules(evidence(rows, forecast({"Kieni": 30.0})), NOW)
    # rainfall + temperature + SPI + forecast, plus the agricultural composite
    # because the rainfall deficit and SPI both fire at Kieni.
    assert len(drafts) == 5
    for draft in drafts:
        assert draft.title and draft.summary and draft.explanation
        assert draft.evidence
        assert draft.sources
        assert draft.methodology
        assert draft.method_ref
        assert draft.geographic_scope == "site" or draft.geographic_scope == "county"
        assert draft.valid_until is not None
        assert draft.valid_until > NOW


def test_historical_insights_expire_after_thirty_days() -> None:
    draft = only([rain_row(-40.0)])["rainfall_month_anomaly"]
    assert draft.valid_until == NOW + timedelta(days=30)


def test_no_rule_claims_hydrological_or_vegetation_findings() -> None:
    rows = [rain_row(-50.0), spi_row(-1.8), temp_row(2.2)]
    drafts, _ = evaluate_rules(evidence(rows, forecast({"Kieni": 60.0})), NOW)
    assert {draft.category for draft in drafts} <= {"rainfall", "drought", "temperature", "forecast", "agricultural"}
    for draft in drafts:
        text = f"{draft.title} {draft.summary} {draft.explanation}".lower()
        assert "hydrological drought" not in text
        assert "ndvi" not in text
        assert "crop yield" not in text


def test_unavailable_rules_name_the_missing_input() -> None:
    ids = {rule["rule_id"] for rule in UNAVAILABLE_RULES}
    assert ids == {"soil_moisture_trend", "vegetation_anomaly", "spei_status", "hydrological_drought"}
    for rule in UNAVAILABLE_RULES:
        assert rule["requires"] and rule["reason"]


def test_rule_ids_are_unique_and_registered() -> None:
    assert len({rule.rule_id for rule in RULES}) == len(RULES) == 5


def test_draft_keys_are_stable_per_rule_site_and_period() -> None:
    draft = only([rain_row(-40.0)])["rainfall_month_anomaly"]
    assert draft.key == "rainfall_month_anomaly:Kieni:2025-12-31"


def test_completeness_downgrades_confidence() -> None:
    draft = only([rain_row(-40.0, completeness=88.0)])["rainfall_month_anomaly"]
    assert draft.confidence == "medium"


def test_insight_rejects_missing_evidence() -> None:
    with pytest.raises(ValueError):
        InsightDraft(
            rule_id="rainfall_month_anomaly",
            category="rainfall",
            title="t",
            summary="s",
            explanation="e",
            geographic_scope="site",
            period_start=None,
            period_end=None,
            severity="low",
            confidence="high",
            methodology="m",
            evidence={},
            sources=["s"],
        )
