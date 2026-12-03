"""Reference tests for forecast verification metrics and hazard detection.

The detection cases use hand-written model summaries: a threshold decision can
be checked on paper against the documented constants.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from nci_forecast import verify, warnings
from nci_forecast.warnings import Detection, detect

NOW = datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc)


def model(
    key: str,
    *,
    rain24: float = 0.0,
    rain72: float = 0.0,
    gust24: float = 5.0,
    week_rain: float | None = None,
    has_values: bool = True,
) -> dict:
    metrics = {
        "rain_mm": rain24,
        "rain_probability_max": 0.4,
        "temperature_max_c": 24.0,
        "temperature_min_c": 12.0,
        "wind_gust_max_ms": gust24,
        "humidity_mean": 70.0,
        "hours_with_values": 24,
    }
    return {
        "model_key": key,
        "has_values": has_values,
        "horizons": {
            "24": {"Kieni": dict(metrics)},
            "48": {"Kieni": {**metrics, "rain_mm": (rain24 + rain72) / 2}},
            "72": {"Kieni": {**metrics, "rain_mm": rain72}},
        },
        "week": {
            "Kieni": {
                # Default to a wet week so a rain-threshold test is not also a dry-week test.
                "rain_mm": week_rain if week_rain is not None else max(rain72, 30.0),
                "rain_probability_max": 0.4,
                "temperature_max_c": 25.0,
                "temperature_min_c": 11.0,
                "wind_gust_max_ms": gust24,
                "days_with_values": 7,
            }
        },
    }


def found(summaries, spi=None, rule=None):
    detections = detect(summaries, spi or {}, NOW)
    if rule:
        return [item for item in detections if item.rule_id == rule]
    return detections


# -- verification metrics ----------------------------------------------------


def test_metrics_match_hand_calculation() -> None:
    # Errors: +2, -1, 0  => MAE 1.0, RMSE sqrt(5/3) = 1.29099, bias +0.3333
    result = verify.metrics([(12.0, 10.0), (9.0, 10.0), (10.0, 10.0)])
    assert result["pairs"] == 3
    assert result["mae"] == pytest.approx(1.0)
    assert result["rmse"] == pytest.approx((5 / 3) ** 0.5)
    assert result["bias"] == pytest.approx(1 / 3)


def test_metrics_with_no_pairs_are_withheld() -> None:
    assert verify.metrics([]) == {"pairs": 0, "mae": None, "rmse": None, "bias": None}


def test_contingency_table_counts_all_four_cells() -> None:
    pairs = [
        (12.0, 15.0),  # hit
        (2.0, 0.0),    # false alarm
        (0.5, 20.0),   # miss
        (0.0, 0.0),    # correct negative
    ]
    table = verify.contingency(pairs, threshold=1.0)
    assert table == {"hits": 1, "false_alarms": 1, "misses": 1, "correct_negatives": 1}


def test_brier_score_of_confident_correct_and_wrong_forecasts() -> None:
    # (1.0 - 1)^2 + (1.0 - 0)^2 + (0.0 - 0)^2 = 1 / 3
    assert verify.brier([(1.0, True), (1.0, False), (0.0, False)]) == pytest.approx(1 / 3)
    assert verify.brier([]) is None


def test_minimum_sample_is_enforced_by_constant() -> None:
    assert verify.MIN_PAIRS == 10


# -- heavy rain --------------------------------------------------------------


def test_single_model_heavy_rain_is_only_information() -> None:
    detections = found([model("ecmwf_ifs", rain24=60.0)])
    assert len(detections) == 1
    assert detections[0].severity == "information"
    assert detections[0].hazard_id == "extreme_daily_rainfall"


def test_two_models_heavy_rain_is_advisory() -> None:
    detections = found([model("ecmwf_ifs", rain24=55.0), model("noaa_gfs", rain24=70.0)])
    assert detections[0].severity == "advisory"


def test_two_models_very_heavy_rain_is_watch() -> None:
    detections = found([model("ecmwf_ifs", rain24=120.0), model("noaa_gfs", rain24=105.0)])
    assert detections[0].severity == "watch"


def test_rain_below_threshold_detects_nothing() -> None:
    assert found([model("ecmwf_ifs", rain24=30.0), model("noaa_gfs", rain24=45.0)]) == []


def test_best_match_is_not_a_detection_model() -> None:
    """The provider-selected blend can change model between runs, so it cannot
    cross a threshold on its own."""

    assert found([model("open_meteo_best_match", rain24=80.0)]) == []


def test_model_without_values_is_ignored() -> None:
    assert found([model("ecmwf_ifs", rain24=80.0, has_values=False)]) == []


# -- flood concern -----------------------------------------------------------


def test_72_hour_accumulation_is_a_rainfall_concern_not_a_flood_forecast() -> None:
    detections = found([model("ecmwf_ifs", rain72=110.0), model("noaa_gfs", rain72=120.0)],
                       rule="flood_rainfall_concern_72h")
    assert detections[0].severity == "advisory"
    assert detections[0].hazard_id == "heavy_5day_rainfall"
    assert "not a flood forecast" in detections[0].summary
    assert detections[0].evidence["hydrological_inputs_held"] == []


def test_72_hour_high_accumulation_with_agreement_is_watch() -> None:
    detections = found([model("ecmwf_ifs", rain72=160.0), model("noaa_gfs", rain72=155.0)],
                       rule="flood_rainfall_concern_72h")
    assert detections[0].severity == "watch"


# -- wind --------------------------------------------------------------------


def test_gale_force_gust_is_advisory() -> None:
    detections = found([model("ecmwf_ifs", gust24=18.0), model("noaa_gfs", gust24=19.0)],
                       rule="strong_wind_24h")
    assert detections[0].hazard_id == "strong_wind"
    assert detections[0].severity == "advisory"


def test_two_model_storm_force_gust_is_watch() -> None:
    detections = found([model("ecmwf_ifs", gust24=38.5), model("noaa_gfs", gust24=28.4)],
                       rule="strong_wind_24h")
    assert detections[0].severity == "watch"


def test_light_wind_detects_nothing() -> None:
    assert found([model("ecmwf_ifs", gust24=9.0), model("noaa_gfs", gust24=11.0)]) == []


# -- dry week ----------------------------------------------------------------


def test_dry_week_is_information_without_a_stored_deficit() -> None:
    detections = found([model("ecmwf_ifs", week_rain=0.2), model("noaa_gfs", week_rain=0.0)],
                       rule="dry_week_forecast")
    assert detections[0].severity == "information"
    assert detections[0].hazard_id == "agricultural_dry_spell"


def test_dry_week_with_negative_spi_is_advisory() -> None:
    detections = found(
        [model("ecmwf_ifs", week_rain=0.2), model("noaa_gfs", week_rain=0.0)],
        spi={"Kieni": {"value": -0.8, "category": "mildly dry", "period_label": "2025-12"}},
        rule="dry_week_forecast",
    )
    assert detections[0].severity == "advisory"


# -- drought -----------------------------------------------------------------


@pytest.mark.parametrize("value, expected", [(-1.0, "advisory"), (-1.4, "advisory"), (-1.5, "watch"), (-2.2, "watch")])
def test_spi_detection_levels(value: float, expected: str) -> None:
    detections = found([], spi={"Kieni": {"value": value, "category": "drought", "period_label": "2025-12"}})
    assert detections[0].severity == expected
    assert detections[0].evidence_class == "nci_analysis"
    assert "not a drought declaration" in detections[0].summary


def test_spi_above_threshold_detects_nothing() -> None:
    assert found([], spi={"Kieni": {"value": -0.25, "category": "near normal"}}) == []


# -- structure ---------------------------------------------------------------


def test_detection_never_exceeds_watch() -> None:
    summaries = [
        model("ecmwf_ifs", rain24=200.0, rain72=260.0, gust24=40.0),
        model("noaa_gfs", rain24=190.0, rain72=250.0, gust24=35.0),
        model("ecmwf_aifs", rain24=180.0, rain72=240.0, gust24=33.0),
    ]
    detections = found(summaries)
    assert detections
    assert all(item.severity in {"information", "advisory", "watch"} for item in detections)
    assert all(item.evidence_class == "nci_experimental_prediction" for item in detections)


def test_alert_key_is_stable_per_rule_area_and_day() -> None:
    for summary in ("ecmwf_ifs", "noaa_gfs"):
        pass
    detections = found([model("ecmwf_ifs", rain24=60.0), model("noaa_gfs", rain24=60.0)])
    assert detections[0].alert_key == "heavy_rain_24h:Kieni:2026-12-01"
    assert detections[0].alert_key == detections[0].alert_key


def test_unavailable_rules_name_missing_inputs_and_never_heat_or_flood_claims() -> None:
    ids = {rule["rule_id"] for rule in warnings.UNAVAILABLE_RULES}
    assert "extreme_heat_forecast" in ids
    assert "riverine_flood_forecast" in ids
    for rule in warnings.UNAVAILABLE_RULES:
        assert rule["requires"] and rule["reason"]


def test_thresholds_are_the_documented_constants() -> None:
    assert warnings.HEAVY_RAIN_24H_MM == 50.0
    assert warnings.VERY_HEAVY_RAIN_24H_MM == 100.0
    assert warnings.FLOOD_CONCERN_72H_MM == 100.0
    assert warnings.GALE_MS == 17.2
    assert warnings.STORM_MS == 24.5
    assert warnings.SPI_ADVISORY == -1.0
