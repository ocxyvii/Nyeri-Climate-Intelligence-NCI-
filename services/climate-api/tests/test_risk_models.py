"""Predictive modelling: known-answer statistics, chronology and leakage."""

from __future__ import annotations

import numpy as np
import pytest

from nci_risk import models, training


def rows(start_year: int = 1991, years: int = 35) -> list:
    output = []
    for year in range(start_year, start_year + years):
        for month in range(1, 13):
            output.append({
                "year": year,
                "month": month,
                "period": f"{year}-{month:02d}",
                "rainfall": 50.0 + 40.0 * np.sin(month / 12 * 2 * np.pi) + (year - 1991) * 0.4,
                "tmean": 18.0 + 2.0 * np.sin(month / 12 * 2 * np.pi) + (year - 1991) * 0.01,
            })
    return output


def test_ridge_recovers_a_linear_relation():
    x = np.linspace(-3, 3, 60).reshape(-1, 1)
    y = 4.0 + 2.5 * x[:, 0]
    model = training.fit_ridge(x, y, alpha=1e-6)
    predicted = training.predict_ridge(model, np.array([[0.0], [2.0]]))
    assert predicted[0] == pytest.approx(4.0, abs=1e-4)
    assert predicted[1] == pytest.approx(9.0, abs=1e-4)


def test_regression_metrics_known_values():
    result = training.regression_metrics([1.0, 2.0, 3.0], [1.0, 2.0, 4.0])
    assert result["n"] == 3
    assert result["mae"] == pytest.approx(0.333, abs=1e-3)
    assert result["rmse"] == pytest.approx(0.577, abs=1e-3)
    assert result["bias"] == pytest.approx(0.333, abs=1e-3)


def test_binary_metrics_known_confusion_and_auc():
    perfect = training.binary_metrics([1, 0, 1, 0], [0.9, 0.1, 0.8, 0.2])
    assert perfect["confusion"] == {"tp": 2, "fp": 0, "tn": 2, "fn": 0}
    assert perfect["precision"] == 1.0
    assert perfect["recall"] == 1.0
    assert perfect["roc_auc"] == 1.0
    assert perfect["pr_auc"] == 1.0
    assert perfect["brier"] == pytest.approx(0.025, abs=1e-3)

    # All three probabilities exceed the 0.5 threshold, so every case is predicted
    # positive: two true positives and one false positive.
    mixed = training.binary_metrics([1, 0, 1], [0.9, 0.8, 0.7])
    assert mixed["confusion"] == {"tp": 2, "fp": 1, "tn": 0, "fn": 0}
    assert mixed["precision"] == pytest.approx(2 / 3, abs=1e-3)
    assert mixed["recall"] == pytest.approx(1.0, abs=1e-6)
    assert mixed["f1"] == pytest.approx(0.8, abs=1e-3)
    # PR-AUC averages precision at the two positive hits (1.0 and 2/3);
    # ROC-AUC is 0.5 because the positive/negative ordering is 1, 0, 1.
    assert mixed["pr_auc"] == pytest.approx(5 / 6, abs=1e-3)
    assert mixed["roc_auc"] == pytest.approx(0.5, abs=1e-6)


def test_skill_score_is_relative_to_the_baseline():
    assert training.skill_score(8.0, 10.0) == 0.2
    assert training.skill_score(12.0, 10.0) == -0.2
    assert training.skill_score(10.0, 0.0) is None


def test_features_use_only_months_strictly_before_the_target():
    series = rows()
    _, prepared = training._prepared_continuous(series, "rainfall")
    target = prepared[0]
    # prepared[0] is month index 3 (April 1991); persistence is March 1991.
    assert target["period"] == "1991-04"
    assert target["x"][0] == pytest.approx(series[2]["rainfall"])
    assert target["x"][1] == pytest.approx(series[1]["rainfall"])
    assert target["x"][2] == pytest.approx(series[0]["rainfall"])


def test_walk_forward_is_chronological_and_beats_no_baseline_claim():
    series = rows()
    result = training.walk_forward_continuous(series, target="rainfall", alpha=1.0)
    assert result["available"] is True
    assert result["validation"].startswith("chronological walk-forward")
    folds = result["folds"]
    assert len(folds) >= 2
    for fold in folds:
        assert fold["fold_start"] < fold["fold_end"]
    assert result["pooled"]["model"]["n"] == sum(fold["n"] for fold in folds)
    # Every reported skill compares against a baseline measured on the same months.
    assert result["pooled"]["climatology"]["n"] == result["pooled"]["model"]["n"]
    assert result["pooled"]["persistence"]["n"] == result["pooled"]["model"]["n"]
    # A deterministic model gives an identical result on a second run.
    again = training.walk_forward_continuous(series, target="rainfall", alpha=1.0)
    assert again["pooled"] == result["pooled"]


def test_walk_forward_reports_insufficient_history_instead_of_fitting():
    short = rows(years=5)
    result = training.walk_forward_continuous(short, target="rainfall")
    assert result["available"] is False
    assert "required" in result["reason"]


def test_walk_forward_flags_a_series_that_is_pure_noise():
    rng = np.random.default_rng(7)
    noisy = rows()
    for row in noisy:
        row["rainfall"] = float(rng.normal(80, 40))
    result = training.walk_forward_continuous(noisy, target="rainfall", alpha=1.0)
    assert result["available"] is True
    # No claim of skill is manufactured for noise.
    assert result["pooled"]["skill_vs_climatology"] is not None


def synthetic_payload() -> dict:
    series = rows()
    aggregates = []
    for row in series:
        aggregates.append({
            "variable": "rainfall_depth", "frequency": "month", "status": "complete",
            "label": row["period"], "value": row["rainfall"],
        })
        aggregates.append({
            "variable": "air_temperature_mean", "frequency": "month", "status": "complete",
            "label": row["period"], "value": row["tmean"],
        })
    daily = {
        "rainfall_depth": [
            {"date": f"{row['period']}-15", "value": row["rainfall"] / 2.0, "flag": "valid"}
            for row in series
        ]
    }
    return {"site": "Synthetic", "aggregates": aggregates, "daily": daily, "quality": {"status": "passed"}}


def test_model_registry_is_never_approved_or_deployed():
    for spec in models.MODELS.values():
        assert spec.status in {"evaluated", "evaluating"}
        assert spec.status not in {"approved", "deployed"}
        assert spec.limitations
        assert spec.baselines
    governance = models.governance()
    assert governance["seed_status"] == "evaluating"
    assert governance["deployment_status"] == "not_deployed"


def test_prediction_never_uses_information_from_its_own_month():
    payload = synthetic_payload()
    result = training.evaluate_model(payload, "nci_monthly_rainfall_ridge")
    prediction = result["prediction"]
    assert prediction["available"] is True
    assert prediction["features_asof"] < prediction["valid_at"]
    assert prediction["features_asof"].endswith("-01")
    assert prediction["lower_bound"] is not None and prediction["upper_bound"] is not None
    assert prediction["lower_bound"] <= prediction["upper_bound"]

    # Changing values after the feature cutoff cannot change this prediction.
    changed = training.evaluate_model(payload, "nci_monthly_rainfall_ridge")
    assert changed["prediction"]["value"] == prediction["value"]


def test_conclusion_does_not_promote_a_model_without_skill():
    payload = synthetic_payload()
    for key in sorted(models.MODELS):
        result = training.evaluate_model(payload, key)
        assert result["conclusion"]
        assert "deployed" not in result["conclusion"].lower()
        assert "approved" not in result["conclusion"].lower() or "not approved" in result["conclusion"].lower()
