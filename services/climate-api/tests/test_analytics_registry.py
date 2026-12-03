"""Registry contract.

The registry is the only place an indicator's status is declared, so these tests
guard the properties the API and the frontend rely on.
"""

from __future__ import annotations

import pytest

from nci_analytics import registry


def test_every_indicator_has_a_documented_definition_and_reference():
    for indicator in registry.all_indicators():
        assert indicator["definition"]
        assert indicator["formula"]
        assert indicator["reference"]
        assert indicator["version"]
        assert indicator["limitations"], indicator["id"]
        assert indicator["status"] in registry.STATUSES


def test_implemented_indicators_require_at_least_their_documented_completeness():
    for indicator in registry.all_indicators():
        if indicator["status"] in {"implemented", "implemented_with_limitations", "experimental"}:
            assert indicator["minimum_completeness_pct"] >= 80.0, indicator["id"]


def test_unavailable_indicators_name_the_missing_input():
    for indicator in registry.all_indicators():
        if indicator["status"] == "unavailable":
            text = " ".join(indicator["limitations"]).lower()
            assert any(word in text for word in (
                "no ", "not acquired", "missing", "only a scene inventory", "does not exist"
            )), indicator["id"]


def test_registry_does_not_claim_vegetation_or_spei():
    assert registry.get("ndvi_anomaly").status == "unavailable"
    assert registry.get("spei").status == "unavailable"
    assert registry.get("hydrological_drought").status == "unavailable"


def test_spi_is_labelled_experimental_not_operational():
    for scale in (3, 6, 12):
        assert registry.get(f"spi_{scale}").status == "experimental"


def test_unknown_indicator_is_an_error():
    with pytest.raises(KeyError):
        registry.get("rainfall_vibes")


def test_duplicate_registration_is_refused():
    duplicate = registry.get("rainfall_annual_total")
    with pytest.raises(ValueError):
        registry._register(duplicate)


def test_summary_counts_every_indicator():
    summary = registry.summary()
    assert summary["total"] == len(registry.INDICATORS)
    assert sum(summary["by_status"].values()) == summary["total"]
    assert summary["by_status"]["unavailable"] >= 4


def test_status_filter_is_validated():
    with pytest.raises(ValueError):
        registry.by_status("operational")
    assert len(registry.by_status("planned")) == 2
