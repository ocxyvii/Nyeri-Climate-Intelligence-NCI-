"""Model training, chronological validation and honest evaluation.

This module deliberately avoids a random train/test split. Every prediction is
produced from features that exist strictly before the predicted month, and the
test blocks move forward through time. A model is judged against climatology and
persistence on exactly the same out-of-sample months, and the skill interval is a
paired bootstrap over those months.

Only numpy is used: scikit-learn is not installed in this environment, and a
transparent ridge/logistic implementation is easier to audit than a dependency
outside the validated stack.

What this is not: evidence of operational skill. A backtest over 35 monthly
years at a coarse grid cell is a scientific check, not a deployment decision.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

import numpy as np

from . import models

MIN_TRAIN = 120
BLOCK = 12
SEED = 20261128


# --------------------------------------------------------------------- inputs


def monthly_frame(payload: dict) -> List[dict]:
    """Monthly rainfall and mean temperature from a validated Stage 4 product."""
    values: Dict[tuple, dict] = {}
    for item in payload.get("aggregates", []):
        if item.get("frequency") != "month" or item.get("status") != "complete":
            continue
        try:
            year, month = (int(part) for part in item["label"].split("-"))
        except (ValueError, KeyError):
            continue
        row = values.setdefault((year, month), {
            "year": year, "month": month, "period": f"{year}-{month:02d}",
            "rainfall": None, "tmean": None,
        })
        if item["variable"] == "rainfall_depth":
            row["rainfall"] = float(item["value"])
        elif item["variable"] == "air_temperature_mean":
            row["tmean"] = float(item["value"])

    rows = [values[key] for key in sorted(values)]
    continuous: List[dict] = []
    for row in rows:
        if continuous:
            previous = continuous[-1]
            if row["year"] * 12 + row["month"] - (previous["year"] * 12 + previous["month"]) != 1:
                break
        continuous.append(row)
    return continuous


def spi3_series(payload: dict) -> Dict[str, float]:
    """SPI-3 by month label, computed by the Stage 5 method on the same product."""
    from nci_analytics.spi import compute_spi

    monthly = [
        (row["year"], row["month"], row["rainfall"])
        for row in monthly_frame(payload)
        if row["rainfall"] is not None
    ]
    result = compute_spi(monthly, scale=3, baseline_start=1991, baseline_end=2020)
    return {
        row["label"]: row["spi"]
        for row in result.get("values", [])
        if row.get("spi") is not None
    }


def _harmonics(month: int) -> List[float]:
    angle = 2.0 * math.pi * (month - 1) / 12.0
    return [math.sin(angle), math.cos(angle)]


# ---------------------------------------------------------------- regression


def _standardise(train: np.ndarray) -> tuple:
    mean = train.mean(axis=0)
    spread = train.std(axis=0)
    spread[spread == 0] = 1.0
    return mean, spread


def fit_ridge(X: np.ndarray, y: np.ndarray, *, alpha: float = 1.0) -> dict:
    mean, spread = _standardise(X)
    Xs = (X - mean) / spread
    y_mean = float(y.mean())
    gram = Xs.T @ Xs + alpha * np.eye(Xs.shape[1])
    weights = np.linalg.solve(gram, Xs.T @ (y - y_mean))
    return {"mean": mean, "spread": spread, "y_mean": y_mean, "weights": weights}


def predict_ridge(model: dict, X: np.ndarray) -> np.ndarray:
    Xs = (X - model["mean"]) / model["spread"]
    return Xs @ model["weights"] + model["y_mean"]


def fit_logistic(X: np.ndarray, y: np.ndarray, *, l2: float = 1.0, iterations: int = 25) -> dict:
    mean, spread = _standardise(X)
    Xs = (X - mean) / spread
    design = np.column_stack([np.ones(len(Xs)), Xs])
    weights = np.zeros(design.shape[1])
    penalty = np.eye(design.shape[1]) * l2
    penalty[0, 0] = 0.0
    for _ in range(iterations):
        raw = np.clip(design @ weights, -30, 30)
        probabilities = 1.0 / (1.0 + np.exp(-raw))
        gradient = design.T @ (probabilities - y) / len(y) + penalty @ weights / len(y)
        curvature = (design.T @ (design * (probabilities * (1 - probabilities))[:, None])) / len(y)
        curvature += penalty / len(y) + 1e-9 * np.eye(design.shape[1])
        try:
            weights -= np.linalg.solve(curvature, gradient)
        except np.linalg.LinAlgError:
            break
    return {"mean": mean, "spread": spread, "weights": weights}


def predict_logistic(model: dict, X: np.ndarray) -> np.ndarray:
    Xs = (X - model["mean"]) / model["spread"]
    design = np.column_stack([np.ones(len(Xs)), Xs])
    raw = np.clip(design @ model["weights"], -30, 30)
    return 1.0 / (1.0 + np.exp(-raw))


# ------------------------------------------------------------------- metrics


def regression_metrics(observed: Sequence[float], predicted: Sequence[float]) -> dict:
    y = np.asarray(observed, dtype=float)
    p = np.asarray(predicted, dtype=float)
    if len(y) == 0:
        return {"n": 0}
    errors = p - y
    corr = None
    if len(y) > 2 and y.std() > 0 and p.std() > 0:
        corr = float(np.corrcoef(y, p)[0, 1])
    return {
        "n": int(len(y)),
        "mae": round(float(np.abs(errors).mean()), 3),
        "rmse": round(float(np.sqrt((errors ** 2).mean())), 3),
        "bias": round(float(errors.mean()), 3),
        "correlation": None if corr is None else round(corr, 3),
    }


def _auc(observed: np.ndarray, scores: np.ndarray) -> Optional[float]:
    positives = observed.sum()
    negatives = len(observed) - positives
    if positives == 0 or negatives == 0:
        return None
    order = np.argsort(scores, kind="mergesort")
    ranks = np.empty(len(scores), dtype=float)
    ranks[order] = np.arange(1, len(scores) + 1)
    sorted_scores = scores[order]
    index = 0
    while index < len(sorted_scores):
        end = index
        while end + 1 < len(sorted_scores) and sorted_scores[end + 1] == sorted_scores[index]:
            end += 1
        if end > index:
            ranks[order[index:end + 1]] = (index + 1 + end + 1) / 2.0
        index = end + 1
    positive_rank_sum = ranks[observed == 1].sum()
    return float((positive_rank_sum - positives * (positives + 1) / 2.0) / (positives * negatives))


def average_precision(observed: np.ndarray, scores: np.ndarray) -> Optional[float]:
    if observed.sum() == 0:
        return None
    order = np.argsort(-scores, kind="mergesort")
    hits = 0
    precisions = []
    for position, index in enumerate(order, start=1):
        if observed[index] == 1:
            hits += 1
            precisions.append(hits / position)
    return float(np.mean(precisions)) if precisions else None


def binary_metrics(observed: Sequence[int], probabilities: Sequence[float], *, threshold: float = 0.5) -> dict:
    y = np.asarray(observed, dtype=int)
    p = np.asarray(probabilities, dtype=float)
    if len(y) == 0:
        return {"n": 0}
    predicted = (p >= threshold).astype(int)
    tp = int(((predicted == 1) & (y == 1)).sum())
    fp = int(((predicted == 1) & (y == 0)).sum())
    tn = int(((predicted == 0) & (y == 0)).sum())
    fn = int(((predicted == 0) & (y == 1)).sum())
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None and precision + recall > 0
        else None
    )
    return {
        "n": int(len(y)),
        "base_rate": round(float(y.mean()), 3),
        "threshold": threshold,
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "precision": None if precision is None else round(precision, 3),
        "recall": None if recall is None else round(recall, 3),
        "f1": None if f1 is None else round(f1, 3),
        "pr_auc": _round(average_precision(y, p)),
        "roc_auc": _round(_auc(y, p)),
        "brier": round(float(((p - y) ** 2).mean()), 4),
    }


def _round(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(float(value), 3)


def skill_score(model_mae: Optional[float], baseline_mae: Optional[float]) -> Optional[float]:
    if model_mae is None or baseline_mae in (None, 0):
        return None
    return round(1.0 - model_mae / baseline_mae, 4)


def bootstrap_skill_interval(
    observed: Sequence[float],
    model_predicted: Sequence[float],
    baseline_predicted: Sequence[float],
    *,
    draws: int = 1000,
) -> Optional[dict]:
    """Paired bootstrap over absolute errors; deterministic seed."""
    y = np.asarray(observed, dtype=float)
    if len(y) < 10:
        return None
    model_errors = np.abs(np.asarray(model_predicted, dtype=float) - y)
    baseline_errors = np.abs(np.asarray(baseline_predicted, dtype=float) - y)
    rng = np.random.default_rng(SEED)
    values = []
    for _ in range(draws):
        sample = rng.integers(0, len(y), len(y))
        baseline_mean = baseline_errors[sample].mean()
        if baseline_mean == 0:
            continue
        values.append(1.0 - model_errors[sample].mean() / baseline_mean)
    if not values or baseline_errors.mean() == 0:
        return None
    return {
        "skill": round(float(1.0 - model_errors.mean() / baseline_errors.mean()), 4),
        "lower": round(float(np.percentile(values, 2.5)), 4),
        "upper": round(float(np.percentile(values, 97.5)), 4),
        "draws": len(values),
        "note": (
            "Paired bootstrap over out-of-sample absolute errors against the same baseline. "
            "An interval that contains 0 is not evidence of skill."
        ),
    }


# ---------------------------------------------------------------- walk-forward


def _prepared_continuous(rows: Sequence[dict], target: str) -> tuple:
    usable = [row for row in rows if row.get(target) is not None]
    prepared = []
    for position in range(3, len(usable)):
        history = [float(usable[position - offset][target]) for offset in (1, 2, 3)]
        prepared.append({
            "period": usable[position]["period"],
            "month": usable[position]["month"],
            "x": history + [sum(history) / 3.0] + _harmonics(usable[position]["month"]),
            "y": float(usable[position][target]),
            "persistence": history[0],
        })
    return usable, prepared


def walk_forward_continuous(rows: Sequence[dict], *, target: str, alpha: float = 1.0) -> dict:
    _, prepared = _prepared_continuous(rows, target)
    if len(prepared) <= MIN_TRAIN:
        return {"available": False, "reason": f"only {len(prepared)} usable months; {MIN_TRAIN + 1} required"}

    folds = []
    observed, predicted, climatology_predicted, persistence_predicted, periods = [], [], [], [], []
    for fold_start in range(MIN_TRAIN, len(prepared), BLOCK):
        train = prepared[:fold_start]
        test = prepared[fold_start:fold_start + BLOCK]
        X = np.asarray([row["x"] for row in train])
        y = np.asarray([row["y"] for row in train])
        model = fit_ridge(X, y, alpha=alpha)

        climatology: Dict[int, float] = {}
        for month in range(1, 13):
            values = [row["y"] for row in train if row["month"] == month]
            if values:
                climatology[month] = float(np.mean(values))

        test_y = np.asarray([row["y"] for row in test])
        model_pred = predict_ridge(model, np.asarray([row["x"] for row in test]))
        clim_pred = np.asarray([climatology.get(row["month"], float(np.mean(y))) for row in test])
        pers_pred = np.asarray([row["persistence"] for row in test])

        fold_metrics = {
            "fold_start": test[0]["period"],
            "fold_end": test[-1]["period"],
            "n": len(test),
            "model": regression_metrics(test_y, model_pred),
            "climatology": regression_metrics(test_y, clim_pred),
            "persistence": regression_metrics(test_y, pers_pred),
        }
        fold_metrics["skill_vs_climatology"] = skill_score(
            fold_metrics["model"]["mae"], fold_metrics["climatology"]["mae"]
        )
        folds.append(fold_metrics)

        observed.extend(float(value) for value in test_y)
        predicted.extend(float(value) for value in model_pred)
        climatology_predicted.extend(float(value) for value in clim_pred)
        persistence_predicted.extend(float(value) for value in pers_pred)
        periods.extend(row["period"] for row in test)

    pooled_model = regression_metrics(observed, predicted)
    pooled_climatology = regression_metrics(observed, climatology_predicted)
    pooled_persistence = regression_metrics(observed, persistence_predicted)
    return {
        "available": True,
        "folds": folds,
        "pooled": {
            "model": pooled_model,
            "climatology": pooled_climatology,
            "persistence": pooled_persistence,
            "skill_vs_climatology": skill_score(pooled_model["mae"], pooled_climatology["mae"]),
            "skill_vs_persistence": skill_score(pooled_model["mae"], pooled_persistence["mae"]),
            "skill_interval": bootstrap_skill_interval(observed, predicted, climatology_predicted),
        },
        "residuals": [round(float(p - o), 3) for o, p in zip(observed, predicted)],
        "periods": periods,
        "validation": "chronological walk-forward, 12-month blocks, no random shuffling",
    }


def _binary_prepared(rows: Sequence[dict], spi: Dict[str, float]) -> List[dict]:
    prepared = []
    for position in range(3, len(rows)):
        current = rows[position]
        current_spi = spi.get(current["period"])
        history = [spi.get(rows[position - offset]["period"]) for offset in (1, 2, 3)]
        if current_spi is None or any(value is None for value in history) or current.get("rainfall") is None:
            continue
        prepared.append({
            "period": current["period"],
            "month": current["month"],
            "x": [float(value) for value in history]
                 + [float(rows[position - 1]["rainfall"])]
                 + _harmonics(current["month"]),
            "y": 1 if current_spi <= -1.0 else 0,
            "persistence": 1 if history[0] <= -1.0 else 0,
        })
    return prepared


def walk_forward_binary(rows: Sequence[dict], *, spi: Dict[str, float], l2: float = 1.0) -> dict:
    prepared = _binary_prepared(rows, spi)
    if len(prepared) <= MIN_TRAIN:
        return {"available": False, "reason": f"only {len(prepared)} usable months; {MIN_TRAIN + 1} required"}

    folds = []
    observed, probabilities, climatology_probs, persistence_predicted, periods = [], [], [], [], []
    for fold_start in range(MIN_TRAIN, len(prepared), BLOCK):
        train = prepared[:fold_start]
        test = prepared[fold_start:fold_start + BLOCK]
        X = np.asarray([row["x"] for row in train])
        y = np.asarray([row["y"] for row in train])
        if y.sum() == 0 or y.sum() == len(y):
            continue
        model = fit_logistic(X, y, l2=l2)
        probs = predict_logistic(model, np.asarray([row["x"] for row in test]))
        base_rate = float(y.mean())
        test_y = np.asarray([row["y"] for row in test])

        folds.append({
            "fold_start": test[0]["period"],
            "fold_end": test[-1]["period"],
            "n": len(test),
            "model": binary_metrics(test_y, probs),
            "climatology": binary_metrics(test_y, [base_rate] * len(test)),
            "persistence": binary_metrics(test_y, [row["persistence"] for row in test]),
        })
        observed.extend(int(value) for value in test_y)
        probabilities.extend(float(value) for value in probs)
        climatology_probs.extend([base_rate] * len(test))
        persistence_predicted.extend(row["persistence"] for row in test)
        periods.extend(row["period"] for row in test)

    pooled_model = binary_metrics(observed, probabilities)
    pooled_climatology = binary_metrics(observed, climatology_probs)
    return {
        "available": True,
        "folds": folds,
        "pooled": {
            "model": pooled_model,
            "climatology": pooled_climatology,
            "persistence": binary_metrics(observed, persistence_predicted),
            "brier_skill_vs_base_rate": skill_score(
                pooled_model.get("brier"), pooled_climatology.get("brier")
            ),
            "note": (
                "PR-AUC must be compared with the base rate; with rare drought months a high ROC-AUC "
                "can coexist with poor precision."
            ),
        },
        "periods": periods,
        "validation": "chronological walk-forward, 12-month blocks, no random shuffling",
    }


# ------------------------------------------------------------------ predictions


def _next_period(rows: Sequence[dict]) -> tuple:
    last = rows[-1]
    if last["month"] == 12:
        return last["year"] + 1, 1, f"{last['year'] + 1}-01"
    return last["year"], last["month"] + 1, f"{last['year']}-{last['month'] + 1:02d}"


def _interval(residuals: Sequence[float], value: float) -> dict:
    if len(residuals) < 20:
        return {"lower": None, "upper": None, "note": "too few residuals for an interval"}
    bounds = np.percentile([value + residual for residual in residuals], [10, 90])
    return {
        "lower": round(float(bounds[0]), 2),
        "upper": round(float(bounds[1]), 2),
        "note": "80% empirical interval from in-sample residuals; not calibrated probabilistically.",
    }


def _prediction(rows: Sequence[dict], payload: dict, model_key: str, spec) -> dict:
    year, month, period = _next_period(rows)
    if model_key == "nci_drought_flag_logistic":
        spi = spi3_series(payload)
        prepared = _binary_prepared(rows, spi)
        if len(prepared) < 24:
            return {"available": False, "reason": "insufficient history for a prediction"}
        history = [spi.get(rows[-offset]["period"]) for offset in (1, 2, 3)]
        if any(value is None for value in history) or rows[-1].get("rainfall") is None:
            return {"available": False, "reason": "lagged inputs are missing for the next month"}
        features = [float(value) for value in history] + [float(rows[-1]["rainfall"])] + _harmonics(month)
        model = fit_logistic(
            np.asarray([row["x"] for row in prepared]),
            np.asarray([row["y"] for row in prepared]),
            l2=spec.hyperparameters["l2"],
        )
        probability = float(predict_logistic(model, np.asarray([features]))[0])
        base_rate = float(np.mean([row["y"] for row in prepared]))
        return {
            "available": True,
            "target": "probability SPI-3 <= -1.00",
            "valid_at": f"{year}-{month:02d}-01",
            "period": period,
            "value": round(probability, 3),
            "baseline_value": round(base_rate, 3),
            "baseline_name": "training base rate",
            "lower_bound": None,
            "upper_bound": None,
            "features_asof": rows[-1]["period"] + "-01",
            "horizon_months": 1,
            "note": "Experimental probability; not a drought declaration and not an official forecast.",
        }

    target = "rainfall" if model_key == "nci_monthly_rainfall_ridge" else "tmean"
    usable = [row for row in rows if row.get(target) is not None]
    if len(usable) < 24:
        return {"available": False, "reason": "insufficient history for a prediction"}
    history = [usable[-offset][target] for offset in (1, 2, 3)]
    features = history + [sum(history) / 3.0] + _harmonics(month)
    prepared_x, prepared_y = [], []
    for position in range(3, len(usable)):
        prior = [usable[position - offset][target] for offset in (1, 2, 3)]
        prepared_x.append(prior + [sum(prior) / 3.0] + _harmonics(usable[position]["month"]))
        prepared_y.append(float(usable[position][target]))
    model = fit_ridge(np.asarray(prepared_x), np.asarray(prepared_y), alpha=spec.hyperparameters["alpha"])
    value = float(predict_ridge(model, np.asarray([features]))[0])
    residuals = np.asarray(prepared_y) - predict_ridge(model, np.asarray(prepared_x))
    interval = _interval([float(item) for item in residuals], value)

    same_month = [row[target] for row in usable if row["month"] == month]
    baseline = float(np.mean(same_month)) if same_month else float(np.mean(prepared_y))
    return {
        "available": True,
        "target": target,
        "valid_at": f"{year}-{month:02d}-01",
        "period": period,
        "value": round(value, 2),
        "unit": spec.target_unit,
        "baseline_value": round(baseline, 2),
        "baseline_name": "calendar-month climatology",
        "lower_bound": interval["lower"],
        "upper_bound": interval["upper"],
        "interval_note": interval["note"],
        "features_asof": rows[-1]["period"] + "-01",
        "horizon_months": 1,
        "note": "Experimental prediction from an unapproved model; not an official forecast.",
    }


def _conclusion(model_key: str, result: dict) -> str:
    if not result.get("available"):
        return f"Not evaluated: {result.get('reason')}"
    pooled = result["pooled"]
    if model_key == "nci_drought_flag_logistic":
        model = pooled["model"]
        base = model.get("base_rate")
        pr_auc = model.get("pr_auc")
        if pr_auc is None or base is None:
            return "Evaluated, but PR-AUC could not be computed (one class absent in the test months)."
        if pr_auc <= base + 0.02:
            return (
                f"No meaningful discrimination: PR-AUC {pr_auc:.3f} against a base rate of {base:.3f}. "
                "The model is not recommended for operational use."
            )
        return (
            f"PR-AUC {pr_auc:.3f} against a base rate of {base:.3f}. Better than chance in this backtest, "
            "but experimental and not approved."
        )
    skill = pooled.get("skill_vs_climatology")
    if skill is None:
        return "Evaluated, but no skill score could be computed."
    if skill <= 0:
        return (
            f"No improvement over climatology: MAE skill {skill:+.3f}. The candidate does not earn "
            "operational use and is retained only as an evaluated experiment."
        )
    return (
        f"Out-of-sample MAE is {skill * 100:.1f}% better than climatology at this point. That is a "
        "backtest result on a coarse grid cell, not an operational forecast capability."
    )


def evaluate_model(payload: dict, model_key: str) -> dict:
    spec = models.get(model_key)
    rows = monthly_frame(payload)
    if not rows:
        return {"model": spec.as_dict(), "available": False, "reason": "no monthly data in the product"}

    if model_key == "nci_monthly_rainfall_ridge":
        result = walk_forward_continuous(rows, target="rainfall", alpha=spec.hyperparameters["alpha"])
    elif model_key == "nci_monthly_temperature_ridge":
        result = walk_forward_continuous(rows, target="tmean", alpha=spec.hyperparameters["alpha"])
    elif model_key == "nci_drought_flag_logistic":
        result = walk_forward_binary(rows, spi=spi3_series(payload), l2=spec.hyperparameters["l2"])
    else:
        raise KeyError(f"unknown model {model_key!r}")

    result["model"] = spec.as_dict()
    result["site"] = payload.get("site")
    result["period"] = f"{rows[0]['period']} to {rows[-1]['period']}"
    result["conclusion"] = _conclusion(model_key, result)
    result["prediction"] = _prediction(rows, payload, model_key, spec)
    return result


def evaluate_all(payload: dict) -> dict:
    results = [evaluate_model(payload, key) for key in sorted(models.MODELS)]
    return {
        "site": payload.get("site"),
        "models": results,
        "governance": models.governance(),
        "note": (
            "Backtest results only. No model is approved or deployed; predictions are experimental and "
            "clearly separated from observations and official forecasts."
        ),
    }
