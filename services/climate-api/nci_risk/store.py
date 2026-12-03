"""Persistence for the risk layer.

The CLI writer uses a privileged connection; the public API only reads. Every
analytical row points at a `risk_runs` row, so no assessment, event, prediction
or alert exists without provenance.

Alerts are de-duplicated by `alert_key` plus revision. A continuing event does
not create a second alert: it escalates or de-escalates the existing one. Alert
audit rows are append-only and are written in the same transaction as the state
change.
"""

from __future__ import annotations

import hashlib
import json
from typing import Dict, Iterable, List, Optional, Sequence

import psycopg
from psycopg.rows import dict_row

from . import alerts as alert_rules
from . import exposure, hazards, models, projections, vulnerability
from . import risk, forecast


class RiskStoreError(RuntimeError):
    pass


def config_hash(bundle: dict) -> str:
    payload = {
        "engine": bundle["version"],
        "methodology": bundle["sites"][0]["methodology"]["version"],
        "products": sorted(site["source_product"]["sha256"] for site in bundle["sites"]),
        "hazard_registry": {key: value.status for key, value in sorted(hazards.HAZARDS.items())},
        "models": {key: value.version for key, value in sorted(models.MODELS.items())},
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


class RiskStore:
    def __init__(self, dsn: str) -> None:
        if not dsn:
            raise RiskStoreError("a PostgreSQL connection string is required to persist risk results")
        self.dsn = dsn

    def _connect(self):
        from nci_db import connection

        return connection(self.dsn)

    # -- registries ---------------------------------------------------------
    def sync_registries(self) -> dict:
        counts = {}
        with self._connect() as conn, conn.cursor() as cur:
            cur.executemany(
                """
                insert into public.climate_hazards
                  (id, name, hazard_group, description, definition, required_data, detection_method,
                   temporal_scale, spatial_resolution, threshold_method, thresholds,
                   validation_requirements, limitations, indicator_ids, version, status)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s::public.hazard_status)
                on conflict (id) do update set
                  name = excluded.name, hazard_group = excluded.hazard_group,
                  description = excluded.description, definition = excluded.definition,
                  required_data = excluded.required_data, detection_method = excluded.detection_method,
                  temporal_scale = excluded.temporal_scale, spatial_resolution = excluded.spatial_resolution,
                  threshold_method = excluded.threshold_method, thresholds = excluded.thresholds,
                  validation_requirements = excluded.validation_requirements,
                  limitations = excluded.limitations, indicator_ids = excluded.indicator_ids,
                  version = excluded.version, status = excluded.status, updated_at = now()
                """,
                [
                    (
                        item["id"], item["name"], item["group"], item["description"], item["definition"],
                        list(item["required_data"]), item["detection"], item["temporal_scale"],
                        item["spatial_resolution"], item["threshold_method"], json.dumps(item["thresholds"]),
                        list(item["validation"]), list(item["limitations"]), list(item["indicator_ids"]),
                        item["version"], item["status"],
                    )
                    for item in hazards.all_hazards()
                ],
            )
            counts["hazards"] = len(hazards.HAZARDS)

            cur.executemany(
                """
                insert into public.exposure_datasets
                  (id, asset_class, name, provider, product, product_version, coverage, reference_period,
                   spatial_resolution, methodology, licence, permitted_use, quality_note, limitations,
                   status, source_url)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (id) do update set
                  asset_class = excluded.asset_class, name = excluded.name, provider = excluded.provider,
                  product = excluded.product, product_version = excluded.product_version,
                  coverage = excluded.coverage, reference_period = excluded.reference_period,
                  spatial_resolution = excluded.spatial_resolution, methodology = excluded.methodology,
                  licence = excluded.licence, permitted_use = excluded.permitted_use,
                  quality_note = excluded.quality_note, limitations = excluded.limitations,
                  status = excluded.status, source_url = excluded.source_url, updated_at = now()
                """,
                [
                    (
                        item["id"], item["asset_class"], item["name"], item["provider"], item["product"],
                        item["product_version"], item["coverage"], item["reference_period"],
                        item["spatial_resolution"], item["methodology"], item["licence"],
                        item["permitted_use"], item["quality_note"], list(item["limitations"]),
                        item["status"], item["source_url"],
                    )
                    for item in exposure.DATASETS
                ],
            )
            counts["exposure_datasets"] = len(exposure.DATASETS)

            cur.executemany(
                """
                insert into public.vulnerability_indicators
                  (id, name, dimension, description, required_data, reference_source, reference_year,
                   spatial_resolution, minimum_coverage_pct, required_for_composite, limitations, status)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (id) do update set
                  name = excluded.name, dimension = excluded.dimension, description = excluded.description,
                  required_data = excluded.required_data, reference_source = excluded.reference_source,
                  reference_year = excluded.reference_year, spatial_resolution = excluded.spatial_resolution,
                  minimum_coverage_pct = excluded.minimum_coverage_pct,
                  required_for_composite = excluded.required_for_composite,
                  limitations = excluded.limitations, status = excluded.status, updated_at = now()
                """,
                [
                    (
                        item["id"], item["name"], item["dimension"], item["description"],
                        list(item["required_data"]), item["reference_source"], item["reference_year"],
                        item["spatial_resolution"], item["minimum_coverage_pct"],
                        item["required_for_composite"], list(item["limitations"]), item["status"],
                    )
                    for item in vulnerability.INDICATORS
                ],
            )
            counts["vulnerability_indicators"] = len(vulnerability.INDICATORS)

            methodology = risk.methodology_record()
            cur.execute(
                """
                insert into public.risk_methodologies
                  (id, version, framework, description, components, combination_method, weighting,
                   normalisation, spatial_resolution, missing_data_treatment, assumptions, limitations,
                   review_status)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (id, version) do update set
                  framework = excluded.framework, description = excluded.description,
                  components = excluded.components, combination_method = excluded.combination_method,
                  weighting = excluded.weighting, normalisation = excluded.normalisation,
                  spatial_resolution = excluded.spatial_resolution,
                  missing_data_treatment = excluded.missing_data_treatment,
                  assumptions = excluded.assumptions, limitations = excluded.limitations,
                  review_status = excluded.review_status
                """,
                (
                    methodology["id"], methodology["version"], methodology["framework"],
                    methodology["description"], list(methodology["components"]),
                    methodology["combination_method"], methodology["weighting"],
                    methodology["normalisation"], methodology["spatial_resolution"],
                    methodology["missing_data_treatment"], list(methodology["assumptions"]),
                    list(methodology["limitations"]), methodology["review_status"],
                ),
            )
            counts["methodologies"] = 1

            cur.executemany(
                """
                insert into public.forecast_sources
                  (id, provider, product, model_name, access_method, licence, spatial_resolution,
                   temporal_resolution, max_horizon_hours, status, limitations, notes)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (id) do update set
                  provider = excluded.provider, product = excluded.product,
                  model_name = excluded.model_name, access_method = excluded.access_method,
                  licence = excluded.licence, spatial_resolution = excluded.spatial_resolution,
                  temporal_resolution = excluded.temporal_resolution,
                  max_horizon_hours = excluded.max_horizon_hours, status = excluded.status,
                  limitations = excluded.limitations, notes = excluded.notes,
                  last_verified_at = now(), updated_at = now()
                """,
                [
                    (
                        item["id"], item["provider"], item["product"], item["model_name"],
                        item["access_method"], item["licence"], item["spatial_resolution"],
                        item["temporal_resolution"], item["max_horizon_hours"], item["status"],
                        list(item["limitations"]), item["notes"],
                    )
                    for item in forecast.SOURCES
                ],
            )
            counts["forecast_sources"] = len(forecast.SOURCES)

            cur.executemany(
                """
                insert into public.climate_projection_sources
                  (id, provider, product, model, scenario, reference_period, projection_period,
                   variable, spatial_resolution, downscaling_method, bias_correction_method,
                   ensemble_members, status, limitations)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (id) do update set
                  provider = excluded.provider, product = excluded.product, model = excluded.model,
                  scenario = excluded.scenario, reference_period = excluded.reference_period,
                  projection_period = excluded.projection_period, variable = excluded.variable,
                  spatial_resolution = excluded.spatial_resolution,
                  downscaling_method = excluded.downscaling_method,
                  bias_correction_method = excluded.bias_correction_method,
                  ensemble_members = excluded.ensemble_members, status = excluded.status,
                  limitations = excluded.limitations, updated_at = now()
                """,
                [
                    (
                        item["id"], item["provider"], item["product"], item["model"], item["scenario"],
                        item["reference_period"], item["projection_period"], item["variable"],
                        item["spatial_resolution"], item["downscaling_method"],
                        item["bias_correction_method"], item["ensemble_members"], item["status"],
                        list(item["limitations"]),
                    )
                    for item in projections.SOURCES
                ],
            )
            counts["projection_sources"] = len(projections.SOURCES)
        return counts

    # -- run and outputs ----------------------------------------------------
    def save_run(self, bundle: dict) -> str:
        digest = hashlib.sha256(
            json.dumps(sorted(site["source_product"]["sha256"] for site in bundle["sites"])).encode("utf-8")
        ).hexdigest()
        summary = {
            "sites": [site["site"] for site in bundle["sites"]],
            "assessments": sum(len(site["assessments"]) for site in bundle["sites"]),
            "extreme_events": sum(len(site["extreme_events"]) for site in bundle["sites"]),
            "alert_candidates": sum(len(site["alert_candidates"]) for site in bundle["sites"]),
            "latest_period": max(site["summary"]["latest_period"] for site in bundle["sites"]),
            "alert_gate": {site["site"]: site["alert_gate"] for site in bundle["sites"]},
            "distinct_series": bundle["independence"]["distinct_series"],
            "risk_classification": "not_assessed",
        }
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                insert into public.risk_runs
                  (pipeline, engine_version, status, config_hash, input_digest, parameters, summary,
                   started_at, finished_at)
                values ('climate-risk', %s, 'succeeded', %s, %s, %s::jsonb, %s::jsonb, now(), now())
                on conflict (pipeline, config_hash) do update set
                  status = 'succeeded', input_digest = excluded.input_digest,
                  parameters = excluded.parameters, summary = excluded.summary,
                  started_at = now(), finished_at = now()
                returning id
                """,
                (
                    bundle["version"],
                    config_hash(bundle),
                    digest,
                    json.dumps({"sites": len(bundle["sites"]), "baseline": bundle["sites"][0]["baseline"]}),
                    json.dumps(summary),
                ),
            )
            run_id = cur.fetchone()["id"]
            for table in ("hazard_assessments", "drought_monitoring", "agriculture_monitoring", "extreme_events"):
                cur.execute(f"delete from public.{table} where run_id = %s", (run_id,))
        return str(run_id)

    def save_site(self, run_id: str, site: dict) -> dict:
        counts = {"assessments": 0, "events": 0, "agriculture": 0, "predictions": 0, "models": 0}
        with self._connect() as conn, conn.cursor() as cur:
            for item in site["assessments"]:
                cur.execute(
                    """
                    insert into public.hazard_assessments
                      (run_id, methodology_id, methodology_version, site, hazard_id, period_label,
                       period_start, period_end, level, basis, exposure_status, vulnerability_status,
                       evidence, completeness_pct)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s::public.risk_severity, %s, %s, %s,
                            %s::jsonb, %s)
                    on conflict (run_id, site, hazard_id, period_label) do update set
                      level = excluded.level, basis = excluded.basis, evidence = excluded.evidence,
                      exposure_status = excluded.exposure_status,
                      vulnerability_status = excluded.vulnerability_status
                    """,
                    (
                        run_id, site["methodology"]["id"], site["methodology"]["version"], site["site"],
                        item["hazard_id"], item["period_label"], None, None, item["level"],
                        item["basis"], item["exposure_status"], item["vulnerability_status"],
                        json.dumps({"risk_status": item["risk_status"], "reason": item["reason"],
                                    "detail": item["evidence"]}),
                        item["completeness_pct"],
                    ),
                )
                counts["assessments"] += 1

            drought = site["drought"]
            if drought.get("available"):
                cur.execute(
                    """
                    insert into public.drought_monitoring
                      (run_id, site, period_label, spi_3, spi_6, spi_12, drought_class,
                       persistence_months, severity_spi_3, change_3m, meteorological_only,
                       agricultural_status, hydrological_status, review_required, evidence)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, true, %s, %s, true, %s::jsonb)
                    on conflict (run_id, site, period_label) do update set
                      spi_3 = excluded.spi_3, spi_6 = excluded.spi_6, spi_12 = excluded.spi_12,
                      drought_class = excluded.drought_class,
                      persistence_months = excluded.persistence_months,
                      severity_spi_3 = excluded.severity_spi_3, change_3m = excluded.change_3m,
                      evidence = excluded.evidence
                    """,
                    (
                        run_id, site["site"], drought["period"], drought["spi"].get(3),
                        drought["spi"].get(6), drought["spi"].get(12), drought["drought_class"],
                        drought["persistence"]["months"], drought["persistence"]["severity"],
                        drought["change_3m"], drought["agricultural_status"],
                        drought["hydrological_status"],
                        json.dumps({"reasons": drought["reasons"], "classes": drought["classes"],
                                    "confidence": drought["confidence"],
                                    "threshold_source": drought["evidence"]["threshold_source"]}),
                    ),
                )

            for event in site["extreme_events"]:
                cur.execute(
                    """
                    insert into public.extreme_events
                      (run_id, site, hazard_id, event_type, start_date, end_date, duration_days,
                       peak_value, threshold_value, unit, method, evidence_class, quality_note, evidence)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'nci_analysis', %s, %s::jsonb)
                    on conflict (run_id, site, hazard_id, start_date) do update set
                      end_date = excluded.end_date, duration_days = excluded.duration_days,
                      peak_value = excluded.peak_value, evidence = excluded.evidence
                    """,
                    (
                        run_id, site["site"], event["hazard_id"], event["event_type"],
                        event["start_date"], event["end_date"], event["duration_days"],
                        event["peak_value"], event["threshold_value"], event["unit"],
                        event["method"], event["quality_note"], json.dumps(event["evidence"]),
                    ),
                )
                counts["events"] += 1

            seasonal = site["agriculture"]["assessment"]
            for season in seasonal["seasons"]:
                if not season.get("available"):
                    continue
                cur.execute(
                    """
                    insert into public.agriculture_monitoring
                      (run_id, site, season, year, total_mm, baseline_mean_mm, departure_pct,
                       percentile_rank, comparison, longest_dry_spell_days, wet_days, mean_tmax_c,
                       crop_specific, evidence)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, false, %s::jsonb)
                    on conflict (run_id, site, season, year) do update set
                      total_mm = excluded.total_mm, baseline_mean_mm = excluded.baseline_mean_mm,
                      departure_pct = excluded.departure_pct, percentile_rank = excluded.percentile_rank,
                      comparison = excluded.comparison,
                      longest_dry_spell_days = excluded.longest_dry_spell_days,
                      wet_days = excluded.wet_days, mean_tmax_c = excluded.mean_tmax_c
                    """,
                    (
                        run_id, site["site"], season["season"], season["latest_year"],
                        season["latest_total_mm"], season["baseline_mean_mm"], season["departure_pct"],
                        season["percentile_rank"], season["comparison"],
                        season["longest_dry_spell_days"], season["wet_days"], season["mean_tmax_c"],
                        json.dumps({"baseline_stdev_mm": season["baseline_stdev_mm"],
                                    "coefficient_of_variation": season["coefficient_of_variation"],
                                    "crop_specific": False}),
                    ),
                )
                counts["agriculture"] += 1

            for result in site["model_evaluation"]["models"]:
                version_id = self._save_model(cur, result, site)
                if version_id:
                    counts["models"] += 1
                    counts["predictions"] += self._save_prediction(cur, version_id, run_id, site, result)
        return counts

    def _save_model(self, cur, result: dict, site: dict) -> Optional[str]:
        spec = result["model"]
        cur.execute(
            """
            insert into public.model_versions
              (model_key, version, name, objective, framework, status, training_data_note, hyperparameters)
            values (%s, %s, %s, %s, %s, 'evaluating', %s, %s::jsonb)
                            on conflict (model_key, version) do update set
                  -- Lifecycle status is governed by an explicit promotion. A new
                  -- evaluation must never demote an approved or deployed model.
                  training_data_note = excluded.training_data_note,
                  hyperparameters = excluded.hyperparameters, updated_at = now()
                returning id
            """,
            (
                spec["key"], spec["version"], spec["name"], spec["purpose"], spec["framework"],
                "Validated Stage 4 Nyeri products; per-site scope is recorded on each evaluation row.",
                json.dumps(spec["hyperparameters"]),
            ),
        )
        version_id = str(cur.fetchone()["id"])
        cur.execute(
            "delete from public.model_evaluations where model_version_id = %s and spatial_scope = %s",
            (version_id, site["site"]),
        )

        if result.get("available"):
            pooled = result["pooled"]
            if spec["model_type"] == "logistic":
                model = pooled["model"]
                baseline = pooled["climatology"]
                for metric in ("pr_auc", "roc_auc", "brier", "precision", "recall", "f1"):
                    value = model.get(metric)
                    if value is None:
                        continue
                    cur.execute(
                        """
                        insert into public.model_evaluations
                          (model_version_id, kind, metric, value, baseline_value, sample_size,
                           evaluation_period_start, evaluation_period_end, spatial_scope, notes)
                        values (%s, 'backtest', %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            version_id, metric, float(value), baseline.get(metric), model.get("n"),
                            result["period"].split(" to ")[0] + "-01",
                            result["period"].split(" to ")[1] + "-01", site["site"],
                            "chronological walk-forward; baseline is the training base rate",
                        ),
                    )
            else:
                model = pooled["model"]
                climatology = pooled["climatology"]
                for metric in ("mae", "rmse", "bias", "correlation"):
                    if model.get(metric) is None:
                        continue
                    cur.execute(
                        """
                        insert into public.model_evaluations
                          (model_version_id, kind, metric, value, baseline_value, sample_size,
                           evaluation_period_start, evaluation_period_end, spatial_scope, notes)
                        values (%s, 'backtest', %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            version_id, metric, float(model[metric]), climatology.get(metric),
                            model.get("n"), result["period"].split(" to ")[0] + "-01",
                            result["period"].split(" to ")[1] + "-01", site["site"],
                            "chronological walk-forward; baseline is calendar-month climatology",
                        ),
                    )
        return version_id

    def _save_prediction(self, cur, version_id: str, run_id: str, site: dict, result: dict) -> int:
        prediction = result.get("prediction") or {}
        if not prediction.get("available"):
            return 0
        cur.execute(
            """
            insert into public.model_predictions
              (model_version_id, run_id, site, target, valid_at, horizon_months, value,
               lower_bound, upper_bound, baseline_value, baseline_name, features_asof, detail)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
            on conflict (model_version_id, site, target, valid_at) do update set
              value = excluded.value, lower_bound = excluded.lower_bound,
              upper_bound = excluded.upper_bound, baseline_value = excluded.baseline_value,
              features_asof = excluded.features_asof, detail = excluded.detail
            """,
            (
                version_id, run_id, site["site"], prediction["target"], prediction["valid_at"],
                prediction.get("horizon_months", 1), prediction["value"],
                prediction.get("lower_bound"), prediction.get("upper_bound"),
                prediction.get("baseline_value"), prediction.get("baseline_name"),
                prediction["features_asof"],
                json.dumps({
                    "conclusion": result.get("conclusion"),
                    "interval_note": prediction.get("interval_note"),
                    "model_status": result["model"]["status"],
                }),
            ),
        )
        return 1

    # -- alerts -------------------------------------------------------------
    def latest_alert(self, cur, alert_key: str) -> Optional[dict]:
        cur.execute(
            "select * from public.alerts where alert_key = %s order by revision desc limit 1",
            (alert_key,),
        )
        return cur.fetchone()

    def sync_alerts(self, sites: Sequence[dict]) -> dict:
        summary = {"created": 0, "escalated": 0, "de_escalated": 0, "reaffirmed": 0, "gated": 0}
        with self._connect() as conn, conn.cursor() as cur:
            for site in sites:
                if not site["alert_gate"]["open"]:
                    summary["gated"] += 1
                    continue
                for candidate in site["alert_candidates"]:
                    existing = self.latest_alert(cur, candidate["alert_key"])
                    decision = alert_rules.decide(existing, candidate)
                    if decision["action"] == "reaffirm":
                        cur.execute(
                            """
                            update public.alerts set valid_to = %s, summary = %s, evidence = %s::jsonb
                            where id = %s and status in ('draft', 'under_review', 'approved', 'published')
                            """,
                            (candidate["valid_to"], candidate["summary"],
                             json.dumps(candidate["evidence"]), existing["id"]),
                        )
                        summary["reaffirmed"] += 1
                        continue
                    revision = 1 if existing is None else int(existing["revision"]) + 1
                    cur.execute(
                        """
                        insert into public.alerts
                          (alert_key, revision, hazard_id, area_scope, severity, status, title, summary,
                           evidence_class, evidence, triggering_indicator, trigger_threshold,
                           confidence_note, recommended_action, issuing_authority, requires_review,
                           created_by, run_id, valid_from, valid_to, supersedes_id)
                        values (%s, %s, %s, %s, %s::public.alert_severity, 'draft', %s, %s,
                                %s::public.evidence_class, %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        returning id
                        """,
                        (
                            candidate["alert_key"], revision, candidate["hazard_id"], candidate["area_scope"],
                            candidate["severity"], candidate["title"], candidate["summary"],
                            candidate["evidence_class"], json.dumps(candidate["evidence"]),
                            candidate["triggering_indicator"], candidate["trigger_threshold"],
                            candidate["confidence_note"], candidate["recommended_action"],
                            candidate["issuing_authority"], candidate["requires_review"],
                            candidate["created_by"], site.get("run_id"),
                            candidate["valid_from"], candidate["valid_to"],
                            existing["id"] if existing else None,
                        ),
                    )
                    alert_id = cur.fetchone()["id"]
                    cur.execute(
                        """
                        insert into public.alert_audit
                          (alert_id, actor, actor_role, action, from_status, to_status, note, evidence)
                        values (%s, %s, 'system', %s, %s, 'draft', %s, %s::jsonb)
                        """,
                        (
                            alert_id, candidate["created_by"],
                            "created" if decision["action"] in {"create", "reopen"} else decision["action"],
                            existing["status"] if existing else None,
                            decision["reason"], json.dumps({"trigger": candidate["triggering_indicator"]}),
                        ),
                    )
                    key = {"create": "created", "reopen": "created",
                           "escalate": "escalated", "de-escalate": "de_escalated"}[decision["action"]]
                    summary[key] += 1
        return summary

    def transition_alert(
        self,
        claim: str,
        action: str,
        *,
        actor: str,
        actor_role: str,
        note: Optional[str] = None,
    ) -> dict:
        """Apply a lifecycle action by id or prefix of id, writing audit atomically."""
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "select * from public.alerts where id::text = %s or id::text like %s "
                "order by created_at desc limit 1",
                (claim, f"{claim}%"),
            )
            alert = cur.fetchone()
            if alert is None:
                return {"allowed": False, "reason": "alert not found"}
            result = alert_rules.transition(
                dict(alert), action, actor=actor, actor_role=actor_role, note=note
            )
            if not result["allowed"]:
                return {"allowed": False, "reason": result["reason"], "alert_id": str(alert["id"])}

            updates = dict(result["updates"])
            assignments = ", ".join(f"{column} = %s" for column in updates)
            cur.execute(
                f"update public.alerts set {assignments} where id = %s",
                (*updates.values(), alert["id"]),
            )
            cur.execute(
                """
                insert into public.alert_audit
                  (alert_id, actor, actor_role, action, from_status, to_status, note, evidence)
                values (%s, %s, %s, %s, %s::public.alert_status, %s::public.alert_status, %s, '{}'::jsonb)
                """,
                (
                    alert["id"], actor, actor_role, action, alert["status"],
                    result["status"], note,
                ),
            )
        return {"allowed": True, "alert_id": str(alert["id"]), "status": result["status"], "updates": updates}

    # -- forecast cycles ----------------------------------------------------
    def save_cycles(self, cycles: Sequence[dict]) -> int:
        saved = 0
        with self._connect() as conn, conn.cursor() as cur:
            for cycle in cycles:
                cur.execute(
                    """
                    insert into public.forecast_cycles
                      (source_id, run_time, forecast_hour, valid_time, variables, grid_shape, bounds,
                       storage_path, sha256, extracted)
                    values (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s::jsonb)
                    on conflict (source_id, run_time, forecast_hour) do update set
                      variables = excluded.variables, grid_shape = excluded.grid_shape,
                      bounds = excluded.bounds, extracted = excluded.extracted
                    """,
                    (
                        cycle["source_id"], cycle["run_time"], cycle["forecast_hour"],
                        cycle["valid_time"], cycle["variables"], cycle["grid_shape"],
                        json.dumps(cycle["bounds"]), cycle["path"], cycle["sha256"],
                        json.dumps(cycle.get("extracted", [])),
                    ),
                )
                saved += 1
        return saved
