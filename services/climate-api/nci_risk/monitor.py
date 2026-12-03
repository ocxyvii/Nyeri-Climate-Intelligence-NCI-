"""Risk monitoring orchestration for one validated point product.

Reads the Stage 4 product, reuses Stage 5 SPI, detects extreme events, builds
hazard-only assessments, drought monitoring, agricultural seasonal monitoring
and model evaluations, then emits alert candidates. Nothing here writes to the
database: `store.py` owns persistence and `cli.py` decides when to persist.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from nci_analytics.spatial import series_signature
from nci_analytics.spi import compute_spi

from . import agriculture, alerts, drought, extremes, hazards, location as location_module, risk, training

ENGINE_VERSION = "0.6.0"
BASELINE = (1991, 2020)


def _load(path: Path) -> dict:
    import json

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("site", "daily", "aggregates", "location", "quality"):
        if key not in payload:
            raise ValueError(f"{path} is not a Stage 4 analysis-ready product (missing {key!r})")
    return payload


def _daily(payload: dict, variable: str) -> List[dict]:
    return payload["daily"].get(variable, [])


def _monthly(payload: dict, variable: str) -> List[tuple]:
    rows = [
        (int(item["label"].split("-")[0]), int(item["label"].split("-")[1]), float(item["value"]))
        for item in payload.get("aggregates", [])
        if item.get("variable") == variable
        and item.get("frequency") == "month"
        and item.get("status") == "complete"
    ]
    return sorted(rows)


def _spi_series(payload: dict, scales: Sequence[int] = (3, 6, 12)) -> Dict[int, List[dict]]:
    monthly = _monthly(payload, "rainfall_depth")
    output: Dict[int, List[dict]] = {}
    for scale in scales:
        result = compute_spi(monthly, scale=scale, baseline_start=BASELINE[0], baseline_end=BASELINE[1])
        output[scale] = [
            {"period": row["label"], "value": row["spi"], "detail": row}
            for row in result.get("values", [])
            if row.get("spi") is not None
        ]
    return output


def _five_day_p95(payload: dict) -> Optional[float]:
    rows = [row for row in _daily(payload, "rainfall_depth") if row.get("flag") in {"valid", "suspect"}]
    values = []
    ordered = sorted(rows, key=lambda row: row["date"])
    for index in range(len(ordered) - 4):
        window = ordered[index:index + 5]
        if any(item.get("value") is None for item in window):
            continue
        first = date.fromisoformat(window[0]["date"])
        last = date.fromisoformat(window[-1]["date"])
        if (last - first).days != 4:
            continue
        if BASELINE[0] <= first.year <= BASELINE[1]:
            values.append(sum(float(item["value"]) for item in window))
    return extremes.percentile(values, 95)


def _assessments(
    payload: dict,
    *,
    drought_record: dict,
    events: List[dict],
    thresholds: dict,
) -> List[dict]:
    site = payload["site"]
    assessments = []

    def add(hazard_id: str, level: str, basis: str, evidence: dict, period: str, completeness: Optional[float] = None):
        combination = risk.combine(level)
        assessments.append({
            "site": site,
            "hazard_id": hazard_id,
            "period_label": period,
            "level": level,
            "basis": basis,
            "exposure_status": "not_available",
            "vulnerability_status": "not_available",
            "risk_status": combination["status"],
            "risk_level": None,
            "reason": combination["reason"],
            "evidence": evidence,
            "completeness_pct": completeness,
        })

    rain_events = [event for event in events if event["hazard_id"] == "extreme_daily_rainfall"]
    if rain_events:
        latest = max(rain_events, key=lambda event: event["end_date"])
        level = risk.percentile_level(True)
    else:
        latest = None
        level = "none"
    add(
        "extreme_daily_rainfall",
        level,
        f"Rx1day compared with the baseline wet-day P95 ({thresholds['wet_p95']:.2f} mm)",
        {
            "threshold_mm": round(thresholds["wet_p95"], 2),
            "events_detected": len(rain_events),
            "latest_event": latest,
            "period_scope": f"{BASELINE[0]}-{BASELINE[1]} baseline, 1991-2025 record",
        },
        latest["start_date"] if latest else "1991-2025",
    )

    five_day = [event for event in events if event["hazard_id"] == "heavy_5day_rainfall"]
    latest_five = max(five_day, key=lambda event: event["end_date"]) if five_day else None
    add(
        "heavy_5day_rainfall",
        risk.percentile_level(bool(five_day)),
        f"Rx5day compared with the baseline five-day P95 ({thresholds['five_day_p95']:.2f} mm)",
        {
            "threshold_mm": None if thresholds["five_day_p95"] is None else round(thresholds["five_day_p95"], 2),
            "events_detected": len(five_day),
            "latest_event": latest_five,
        },
        latest_five["start_date"] if latest_five else "1991-2025",
    )

    if drought_record.get("available"):
        spi3 = drought_record["spi"].get(3)
        add(
            "prolonged_rainfall_deficit",
            risk.spi_level(spi3),
            f"SPI-3 {spi3:.3f} for {drought_record['period']} (McKee 1993)",
            {
                "spi": drought_record["spi"],
                "classes": drought_record["classes"],
                "persistence": drought_record["persistence"],
                "status": drought_record["status"],
                "review_required": True,
            },
            drought_record["period"],
        )
        spi12 = drought_record["spi"].get(12)
        add(
            "meteorological_drought_12m",
            risk.spi_level(spi12),
            f"SPI-12 {spi12}" if spi12 is not None else "SPI-12 unavailable",
            {"spi_12": spi12, "class": drought_record["classes"].get(12)},
            drought_record["period"],
        )

    heat = [event for event in events if event["hazard_id"] == "extreme_heat_event"]
    latest_heat = max(heat, key=lambda event: event["end_date"]) if heat else None
    add(
        "extreme_heat_event",
        "minor" if heat else "none",
        f"3+ day runs above the calendar-month P90 ({thresholds['heat_days']} qualifying runs)",
        {"runs_detected": len(heat), "latest_event": latest_heat},
        latest_heat["start_date"] if latest_heat else "1991-2025",
    )

    cold = [event for event in events if event["hazard_id"] == "cold_extreme"]
    latest_cold = max(cold, key=lambda event: event["end_date"]) if cold else None
    add(
        "cold_extreme",
        "minor" if cold else "none",
        f"3+ night runs below the calendar-month P10 ({len(cold)} qualifying runs)",
        {"runs_detected": len(cold), "latest_event": latest_cold},
        latest_cold["start_date"] if latest_cold else "1991-2025",
    )

    dry_spells = [event for event in events if event["hazard_id"] == "agricultural_dry_spell"]
    latest_dry = max(dry_spells, key=lambda event: event["end_date"]) if dry_spells else None
    add(
        "agricultural_dry_spell",
        risk.dry_spell_level(latest_dry["duration_days"] if latest_dry else None),
        "14+ consecutive days below 1.0 mm inside MAM or OND",
        {
            "episodes_detected": len(dry_spells),
            "latest_event": latest_dry,
            "crop_specific": False,
            "reason_no_crop_specific": "No verified crop calendar is held.",
        },
        latest_dry["start_date"] if latest_dry else "1991-2025",
    )

    return assessments


def analyse_site(path: Path) -> dict:
    payload = _load(path)
    site = payload["site"]
    rain = _daily(payload, "rainfall_depth")
    tmax = _daily(payload, "air_temperature_max")
    tmin = _daily(payload, "air_temperature_min")

    wet_p95 = extremes.wet_day_p95(rain, range(BASELINE[0], BASELINE[1] + 1))
    five_day_p95 = _five_day_p95(payload)
    tmax_p90 = extremes.monthly_tmax_p90(tmax, range(BASELINE[0], BASELINE[1] + 1))
    tmin_p10 = extremes.monthly_tmin_p10(tmin, range(BASELINE[0], BASELINE[1] + 1))
    if wet_p95 is None:
        raise ValueError(f"{site}: no baseline wet-day rainfall, so no extreme rainfall hazard can be assessed")

    events: List[dict] = []
    events.extend(extremes.detect_heavy_rain_days(rain, wet_p95))
    if five_day_p95 is not None:
        events.extend(extremes.five_day_windows(rain, five_day_p95))
    events.extend(extremes.detect_heat_runs(tmax, tmax_p90))
    events.extend(extremes.detect_cold_runs(tmin, tmin_p10))

    # Agricultural dry spells are restricted to the two rainfall seasons.
    for year in sorted({date.fromisoformat(row["date"]).year for row in rain if row.get("value") is not None}):
        for season, months in agriculture.SEASONS.items():
            start = date(year, months[0], 1)
            end = date(year, months[-1], 28 if months[-1] == 2 else 30 if months[-1] in (4, 6, 9, 11) else 31)
            events.extend(extremes.detect_dry_spells(rain, min_days=14, start=start, end=end))

    spi = _spi_series(payload)
    drought_record = drought.assess(site, spi)
    seasonal = agriculture.seasonal_summary(rain, tmax)
    farm_note = agriculture.farmer_summary(seasonal, site=site)

    thresholds = {
        "wet_p95": wet_p95,
        "five_day_p95": five_day_p95,
        "heat_days": len([event for event in events if event["hazard_id"] == "extreme_heat_event"]),
        "cold_days": len([event for event in events if event["hazard_id"] == "cold_extreme"]),
    }
    assessments = _assessments(payload, drought_record=drought_record, events=events, thresholds=thresholds)
    evaluation = training.evaluate_all(payload)

    now = datetime.now(timezone.utc)
    latest_observation = max(date.fromisoformat(row["date"]) for row in rain if row.get("value") is not None)
    data_age_days = (now.date() - latest_observation).days
    # A warning about current conditions cannot be issued from a stale record.
    # The acquired series ends in 2025, so the gate is expected to close today.
    stale_after_days = 35
    gate_open = data_age_days <= stale_after_days

    candidates = []
    if gate_open:
        drought_alert = alerts.drought_candidate(
            drought_record,
            area_scope=site,
            valid_from=now,
            valid_to=now + timedelta(days=30),
        )
        if drought_alert:
            candidates.append(drought_alert)
        for event in events:
            if event["hazard_id"] not in {"extreme_daily_rainfall", "heavy_5day_rainfall"}:
                continue
            if (now.date() - date.fromisoformat(event["end_date"])).days > 7:
                continue
            candidates.append(alerts.event_candidate(
                event,
                area_scope=site,
                valid_from=now,
                valid_to=now + timedelta(days=7),
            ))

    alert_gate = {
        "open": gate_open,
        "latest_observation": latest_observation.isoformat(),
        "data_age_days": data_age_days,
        "stale_after_days": stale_after_days,
        "reason": (
            None if gate_open else
            f"No alert is issued: the latest observation is {latest_observation.isoformat()}, "
            f"{data_age_days} days old. A warning about current conditions requires current data. "
            "Detected historical events and the current drought status remain visible as analysis."
        ),
    }

    return {
        "engine": "nci-risk",
        "version": ENGINE_VERSION,
        "methodology": risk.METHODOLOGY,
        "site": site,
        "source_product": {
            "path": str(path),
            "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
            "quality_status": payload["quality"]["status"],
        },
        "baseline": {"start_year": BASELINE[0], "end_year": BASELINE[1]},
        "location": location_module.validate(payload["location"], site=site),
        "series_signature": series_signature([row.get("value") for row in rain]),
        "thresholds": thresholds,
        "exports": {
            hz.id: hz.status for hz in hazards.HAZARDS.values()
        },
        "assessments": assessments,
        "drought": drought_record,
        "agriculture": {"assessment": seasonal, "farmer_summary": farm_note},
        "extreme_events": events,
        "model_evaluation": evaluation,
        "alert_candidates": candidates,
        "alert_gate": alert_gate,
        "summary": {
            "latest_period": drought_record.get("period"),
            "hazard_assessments": len(assessments),
            "extreme_events": len(events),
            "drought_class": drought_record.get("drought_class"),
            "drought_status": drought_record.get("status"),
            "alert_candidates": len(candidates),
            "alert_gate": alert_gate["open"],
            "data_age_days": data_age_days,
            "risk_classification": "not_assessed",
            "risk_reason": (
                "No exposure or vulnerability dataset is held; only hazard screening is reported."
            ),
        },
    }


def analyse_products(paths: Sequence[Path]) -> dict:
    sites = [analyse_site(Path(path)) for path in paths]
    series = {}
    for site in sites:
        series.setdefault(site["series_signature"], []).append(site["site"])
    return {
        "engine": "nci-risk",
        "version": ENGINE_VERSION,
        "sites": sites,
        "independence": {
            "products": len(sites),
            "distinct_series": len(series),
            "groups": {key: sorted(value) for key, value in series.items()},
            "note": (
                "Sites grouped together share an identical daily rainfall series, because several "
                "requested coordinates fall inside one coarse reanalysis grid cell. Their hazard, event "
                "and alert counts are not independent observations."
            ),
        },
    }
