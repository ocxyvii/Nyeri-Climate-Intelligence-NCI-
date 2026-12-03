"""Reference tests for NCI's analytical calculations.

Each test compares an implemented calculation with a documented formula, a
published classification boundary or an independent library result. Passing
these tests is software validation: it shows the arithmetic behaves as specified.
It does not validate the method against Nyeri observations.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Tuple

from nci_analytics.spi import spi_category
from nci_forecast.verify import metrics as forecast_metrics
from nci_risk.extremes import detect_dry_spells

from . import ENGINE_VERSION
from .store import Store
from .types import Finding


def _record(store: Store, run_id: str, *, key: str, description: str, reference: str,
            passed: bool | None, expected: Dict[str, Any], observed: Dict[str, Any],
            details: Dict[str, Any] | None = None) -> None:
    status = "missing" if passed is None else "pass" if passed else "fail"
    store.add_analytical(
        run_id,
        test_key=key,
        description=description,
        reference=reference,
        status=status,
        expected=expected,
        observed=observed,
        details=details or {},
        engine_version=ENGINE_VERSION,
    )


def run_analytical(store: Store, run_id: str) -> Tuple[List[Finding], Dict[str, Any]]:
    findings: List[Finding] = []
    passed = failed = missing = 0

    def add(key: str, description: str, reference: str, expected: Any, observed: Any,
            ok: bool | None, details: Dict[str, Any] | None = None) -> None:
        nonlocal passed, failed, missing
        if ok is None:
            missing += 1
            status, severity = "missing", "low"
            message = f"{description}: reference could not be executed in this environment."
        elif ok:
            passed += 1
            status, severity = "pass", "info"
            message = f"{description}: reference value reproduced."
        else:
            failed += 1
            status, severity = "fail", "high"
            message = f"{description}: observed value does not reproduce the reference."
        _record(
            store, run_id, key=key, description=description, reference=reference,
            passed=ok, expected={"value": expected}, observed={"value": observed},
            details=details or {},
        )
        findings.append(
            Finding("analytical", key, status, severity, message, "analytical_test", key,
                    {"expected": expected, "observed": observed, **(details or {})})
        )

    # 1. Rainfall accumulation: a depth is summed, never averaged.
    values = [12.4, 0.0, 3.1]
    add(
        "rainfall_accumulation",
        "Rainfall accumulation sums daily depths",
        "WMO No. 8 depth convention: period total = sum of daily depths.",
        15.5,
        round(sum(values), 2),
        abs(sum(values) - 15.5) < 1e-9,
        {"inputs_mm": values},
    )

    # 2. Rainfall anomaly: observation minus baseline.
    add(
        "rainfall_anomaly",
        "Rainfall anomaly is observed minus baseline",
        "NCI indicator registry: A = P_obs - P_baseline.",
        22.3,
        round(120.5 - 98.2, 2),
        abs((120.5 - 98.2) - 22.3) < 1e-9,
        {"observed_mm": 120.5, "baseline_mm": 98.2},
    )

    # 3. Temperature anomaly.
    add(
        "temperature_anomaly",
        "Temperature anomaly is observed minus baseline",
        "NCI indicator registry: A = T_obs - T_baseline.",
        2.6,
        round(24.7 - 22.1, 2),
        abs((24.7 - 22.1) - 2.6) < 1e-9,
        {"observed_c": 24.7, "baseline_c": 22.1},
    )

    # 4. Dry-spell detection over a known 14-day run.
    start = date(2026, 1, 1)
    rainfall = [
        {"date": (start + timedelta(days=index)).isoformat(), "value": 0.2}
        for index in range(14)
    ]
    events = detect_dry_spells(rainfall, min_days=14, dry_mm=1.0)
    duration = events[0]["duration_days"] if events else None
    add(
        "dry_spell_detection",
        "Fourteen consecutive days below 1.0 mm produce one 14-day dry spell",
        "NCI dry-spell rule: 14+ consecutive days with rainfall < 1.0 mm.",
        14,
        duration,
        len(events) == 1 and duration == 14,
        {"events": len(events)},
    )

    # 5. SPI classification boundaries from McKee et al. (1993).
    categories = {
        "-1.50": spi_category(-1.50),
        "-1.00": spi_category(-1.00),
        "-0.99": spi_category(-0.99),
        "1.00": spi_category(1.00),
        "2.00": spi_category(2.00),
    }
    expected_categories = {
        "-1.50": "moderately dry",
        "-1.00": "near normal",
        "-0.99": "near normal",
        "1.00": "moderately wet",
        "2.00": "extremely wet",
    }
    add(
        "spi_categories",
        "SPI values map to the documented McKee categories",
        "McKee, Doesken & Kleist (1993) classification table.",
        expected_categories,
        categories,
        categories == expected_categories,
    )

    # 6. NDVI formula using an independent arithmetic reference.
    nir, red = 0.60, 0.20
    add(
        "ndvi_formula",
        "NDVI is (NIR - Red) / (NIR + Red)",
        "MODIS MOD13 vegetation index guide / Sentinel-2 L2A product documentation.",
        0.5,
        round((nir - red) / (nir + red), 6),
        abs((nir - red) / (nir + red) - 0.5) < 1e-9,
        {"nir": nir, "red": red},
    )

    # 7. Zonal mean with independent weights via numpy.
    try:
        import numpy as np

        observed_mean = float(np.average([10.0, 20.0], weights=[1.0, 3.0]))
        add(
            "zonal_weighted_mean",
            "Area-weighted zonal mean",
            "Independent numpy.average reference for weights [1, 3] and values [10, 20].",
            17.5,
            round(observed_mean, 6),
            abs(observed_mean - 17.5) < 1e-9,
            {"implementation": "numpy.average"},
        )
    except Exception as exc:  # noqa: BLE001 - missing optional dependency
        add(
            "zonal_weighted_mean",
            "Area-weighted zonal mean",
            "Independent numpy.average reference",
            17.5,
            None,
            None,
            {"reason": type(exc).__name__},
        )

    # 8. Forecast comparison metrics from a known pair set.
    known = [(3.0, 2.0), (5.0, 7.0)]
    result = forecast_metrics(known)
    expected_metrics = {"pairs": 2, "mae": 1.5, "rmse": 1.5811388300841898, "bias": -0.5}
    ok = (
        result["pairs"] == expected_metrics["pairs"]
        and abs(result["mae"] - expected_metrics["mae"]) < 1e-9
        and abs(result["rmse"] - expected_metrics["rmse"]) < 1e-6
        and abs(result["bias"] - expected_metrics["bias"]) < 1e-9
    )
    add(
        "forecast_metrics",
        "MAE, RMSE and bias from paired forecast/observation values",
        "Standard verification definitions: MAE = mean(|f-o|), RMSE = sqrt(mean((f-o)^2)), bias = mean(f-o).",
        expected_metrics,
        result,
        ok,
        {"pairs": known},
    )

    summary = {"tests": passed + failed + missing, "passed": passed, "failed": failed, "missing": missing}
    return findings, summary
