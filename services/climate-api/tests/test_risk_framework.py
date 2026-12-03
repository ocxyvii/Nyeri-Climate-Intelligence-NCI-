"""Risk framework, hazard registry, exposure and vulnerability behaviour."""

from __future__ import annotations

import pytest

from nci_risk import exposure, hazards, risk, vulnerability


def test_hazard_registry_is_consistent_and_never_claims_operational_status():
    assert len(hazards.HAZARDS) == 14
    for hazard in hazards.HAZARDS.values():
        assert hazard.status in hazards.HAZARD_STATUSES
        assert hazard.status != "operational"
        assert hazard.thresholds, hazard.id
        assert hazard.validation, hazard.id
        assert hazard.limitations, hazard.id
        assert hazard.definition and hazard.detection
        assert hazard.group in hazards.HAZARD_GROUPS
    summary = hazards.summary()
    assert summary["operational"] == 0
    assert summary["by_status"]["unavailable"] == 4


def test_unavailable_hazards_state_the_missing_input():
    moisture = hazards.get("soil_moisture_deficit")
    assert moisture.status == "unavailable"
    assert any("ERA5-Land" in limitation for limitation in moisture.limitations)
    flood = hazards.get("riverine_flood")
    assert flood.status == "unavailable"
    assert "hydrolog" in " ".join(flood.validation).lower()


def test_unknown_hazard_is_rejected():
    with pytest.raises(KeyError):
        hazards.get("volcano")


def test_spi_levels_follow_published_bands():
    assert risk.spi_level(None) == "none"
    assert risk.spi_level(-0.99) == "none"
    assert risk.spi_level(-1.00) == "minor"
    assert risk.spi_level(-1.49) == "minor"
    assert risk.spi_level(-1.50) == "moderate"
    assert risk.spi_level(-2.00) == "severe"
    assert risk.spi_level(-3.10) == "severe"


def test_combine_refuses_a_risk_class_without_exposure_and_vulnerability():
    result = risk.combine("moderate")
    assert result["status"] == "hazard_only"
    assert result["risk_level"] is None
    assert result["hazard_level"] == "moderate"
    assert set(result["missing_components"]) == {"exposure", "vulnerability"}
    assert "not a risk class" in result["reason"]

    partial = risk.combine("severe", exposure_level="moderate")
    assert partial["status"] == "hazard_only"
    assert partial["missing_components"] == ["vulnerability"]


def test_combine_matrix_and_vulnerability_escalation():
    result = risk.combine("moderate", exposure_level="moderate", vulnerability_level="minor")
    assert result["status"] == "risk_assessed"
    assert result["potential_impact"] == "moderate"
    assert result["risk_level"] == "moderate"

    escalated = risk.combine("moderate", exposure_level="severe", vulnerability_level="extreme")
    assert escalated["potential_impact"] == "moderate"
    assert escalated["risk_level"] == "severe"


def test_combine_rejects_unknown_levels():
    with pytest.raises(ValueError):
        risk.combine("catastrophic")
    with pytest.raises(ValueError):
        risk.combine("minor", exposure_level="huge")


def test_methodology_declares_no_weighting_and_documented_review_status():
    method = risk.methodology_record()
    assert method["weighting"].startswith("None")
    assert method["review_status"] == "documented"
    assert method["missing_data_treatment"].startswith("If exposure or vulnerability is missing")


def test_exposure_is_unquantified_and_not_inferred():
    status = exposure.exposure_status()
    assert status["available"] is False
    assert status["quantified_asset_classes"] == []
    assert "population" in status["missing_asset_classes"]
    assert "No population figure is estimated" in status["reason"]
    population = exposure.get("knbs-census-2019")
    assert population["status"] == "not_acquired"
    assert population["reference_period"] == "2019-08"


def test_aggregate_exposure_preserves_source_and_flags_mixed_sources():
    records = [
        {"area": "Kieni", "asset_class": "population", "value": 1000, "dataset": "worldpop-2020", "reference_year": 2020},
        {"area": "Kieni", "asset_class": "population", "value": 500, "dataset": "worldpop-2020", "reference_year": 2020},
        {"area": "Tetu", "asset_class": "roads", "value": 12, "dataset": "osm-roads", "reference_year": 2026},
    ]
    result = exposure.aggregate_exposure(records, expected_areas=["Kieni", "Tetu", "Mathira"])
    assert result["available"] is True
    assert result["areas_with_exposure"] == 2
    assert result["coverage_pct"] == pytest.approx(66.67, abs=0.01)
    kieni = next(row for row in result["rows"] if row["area"] == "Kieni")
    assert kieni["assets"]["population"]["value"] == 1500
    assert kieni["assets"]["population"]["reference_year"] == 2020

    mixed = exposure.aggregate_exposure(
        records + [{"area": "Kieni", "asset_class": "population", "value": 10, "dataset": "knbs-census-2019", "reference_year": 2019}]
    )
    assert mixed["available"] is False
    assert any("mixes" in problem for problem in mixed["problems"])


def test_vulnerability_composite_refuses_missing_or_unapproved_inputs():
    status = vulnerability.availability()
    assert status["available"] is False
    assert len(status["missing_required"]) == 4

    partial = vulnerability.composite({"poverty_rate": {"Kieni": 30.0}}, expected_areas=6)
    assert partial["available"] is False
    assert partial["composite_score"] is None
    assert partial["weights"] is None
    assert "poverty_rate" not in partial["missing_indicators"]
    assert "rainfed_agriculture_dependence" in partial["missing_indicators"]

    complete = {
        item["id"]: {area: 1.0 for area in range(6)}
        for item in vulnerability.INDICATORS
        if item["required_for_composite"]
    }
    result = vulnerability.composite(complete, expected_areas=6)
    assert result["available"] is False
    assert "approved weighting scheme is still required" in result["reason"]
    assert result["composite_score"] is None
