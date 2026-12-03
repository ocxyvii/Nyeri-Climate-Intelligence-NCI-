"""Predictive model registry.

Each model solves one stated problem. A model is not deployed because training
finished: it starts at `evaluating`, and promotion to `approved` or `deployed`
requires the governance steps in `MODEL_GOVERNANCE.md`, including a human
approver recorded in `model_versions`.

The three candidates here are deliberately modest: a regularised linear model
for each continuous target and a logistic model for the drought flag. With
35 years of monthly data at two grid cells, a deep model could not be validated.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

MODEL_TYPES = ("persistence", "climatology", "ridge", "logistic", "random_forest", "gradient_boosting")


@dataclass(frozen=True)
class ModelSpec:
    key: str
    version: str
    name: str
    model_type: str
    purpose: str
    target: str
    target_unit: str
    horizon_months: int
    features: tuple
    training_protocol: str
    baselines: tuple
    metrics: tuple
    hyperparameters: dict
    limitations: tuple
    status: str
    framework: str = "numpy (no scikit-learn installed)"

    def as_dict(self) -> dict:
        return {
            "key": self.key,
            "version": self.version,
            "name": self.name,
            "model_type": self.model_type,
            "purpose": self.purpose,
            "target": self.target,
            "target_unit": self.target_unit,
            "horizon_months": self.horizon_months,
            "features": list(self.features),
            "training_protocol": self.training_protocol,
            "baselines": list(self.baselines),
            "metrics": list(self.metrics),
            "hyperparameters": dict(self.hyperparameters),
            "limitations": list(self.limitations),
            "status": self.status,
            "framework": self.framework,
        }


COMMON_LIMITATION = (
    "Trained at one coarse reanalysis point per site; results do not transfer to a ward or farm "
    "without independent validation.",
    "Evaluated on a short monthly record (1991-2025) with walk-forward validation only.",
    "No operational approval has been requested or granted.",
)

MODELS: Dict[str, ModelSpec] = {}


def _register(spec: ModelSpec) -> None:
    if spec.key in MODELS:
        raise ValueError(f"duplicate model key {spec.key!r}")
    if spec.model_type not in MODEL_TYPES:
        raise ValueError(f"unknown model type {spec.model_type!r}")
    MODELS[spec.key] = spec


for _spec in [
    dict(
        key="nci_monthly_rainfall_ridge",
        version="2026.11.1",
        name="Monthly rainfall, one month ahead (ridge)",
        model_type="ridge",
        purpose="Estimate next-month rainfall total at a monitored grid cell from its recent history.",
        target="rainfall_monthly_total",
        target_unit="mm",
        horizon_months=1,
        features=("rainfall lag 1", "rainfall lag 2", "rainfall lag 3", "3-month mean", "annual harmonics"),
        training_protocol=(
            "Chronological walk-forward: 12-month test blocks after a 120-month minimum training "
            "window; features use only observations available before the predicted month."
        ),
        baselines=("climatology (calendar-month mean)", "persistence (previous month)"),
        metrics=("MAE", "RMSE", "bias", "correlation", "MAE skill vs climatology"),
        hyperparameters={"alpha": 1.0, "standardise": True, "min_train_months": 120, "test_block_months": 12},
        limitations=COMMON_LIMITATION + (
            "Rainfall is strongly skewed and partly convective; a linear model cannot represent extremes.",
        ),
        status="evaluated",
    ),
    dict(
        key="nci_monthly_temperature_ridge",
        version="2026.11.1",
        name="Monthly mean temperature, one month ahead (ridge)",
        model_type="ridge",
        purpose="Estimate next-month mean 2 m temperature from its recent history and season.",
        target="temperature_mean_monthly",
        target_unit="degC",
        horizon_months=1,
        features=("temperature lag 1", "temperature lag 2", "temperature lag 3", "3-month mean", "annual harmonics"),
        training_protocol="Same chronological walk-forward protocol as the rainfall model.",
        baselines=("climatology (calendar-month mean)", "persistence (previous month)"),
        metrics=("MAE", "RMSE", "bias", "correlation", "MAE skill vs climatology"),
        hyperparameters={"alpha": 1.0, "standardise": True, "min_train_months": 120, "test_block_months": 12},
        limitations=COMMON_LIMITATION,
        status="evaluated",
    ),
    dict(
        key="nci_drought_flag_logistic",
        version="2026.11.1",
        name="Moderate-dry month, one month ahead (logistic)",
        model_type="logistic",
        purpose="Estimate the probability that SPI-3 next month is at or below -1.00.",
        target="spi3_le_minus_1",
        target_unit="probability",
        horizon_months=1,
        features=("SPI-3 lag 1", "SPI-3 lag 2", "SPI-3 lag 3", "rainfall lag 1", "annual harmonics"),
        training_protocol=(
            "Chronological walk-forward with 12-month test blocks; the label uses SPI-3 of the "
            "predicted month, all features use earlier months only."
        ),
        baselines=("climatology (training base rate)", "persistence (previous month's flag)"),
        metrics=(
            "precision", "recall", "F1", "PR-AUC", "ROC-AUC", "Brier score",
            "Brier skill vs base rate",
        ),
        hyperparameters={"l2": 1.0, "iterations": 25, "min_train_months": 120, "test_block_months": 12},
        limitations=COMMON_LIMITATION + (
            "Drought months are rare, so precision is unstable and PR-AUC must be read against the base rate.",
            "The label is derived from the same SPI series used as a feature; that is legitimate for "
            "one-step-ahead prediction but does not add independent information.",
        ),
        status="evaluated",
    ),
]:
    _register(ModelSpec(**_spec))


def all_models() -> List[dict]:
    return [MODELS[key].as_dict() for key in sorted(MODELS)]


def get(key: str) -> ModelSpec:
    try:
        return MODELS[key]
    except KeyError:
        raise KeyError(f"unknown model {key!r}") from None


def governance() -> dict:
    return {
        "lifecycle": ["draft", "training", "evaluating", "approved", "deployed", "retired", "rejected"],
        "approval_required_for": ["approved", "deployed"],
        "approval_fields": ["approved_by", "approved_at"],
        "seed_status": "evaluating",
        "deployment_status": "not_deployed",
        "rules": [
            "Training completion never deploys a model.",
            "A candidate is compared with persistence and climatology on identical folds.",
            "Every stored prediction names the model version that produced it.",
            "Previous approved versions are retained; a promotion is reversible.",
            "No model is promoted without an approved evaluation record and a named human approver.",
        ],
        "current_state": (
            "Three candidates are trained and evaluated for software and scientific behaviour. None is "
            "approved or deployed, and no prediction is presented as an official forecast."
        ),
    }
