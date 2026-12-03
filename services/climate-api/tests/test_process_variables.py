"""The canonical variable dictionary and source mappings."""

from __future__ import annotations

import pytest

from nci_process import variables


def test_every_variable_is_fully_documented():
    for name, item in variables.CANONICAL_VARIABLES.items():
        assert item.definition and len(item.definition) > 40, name
        assert item.canonical_unit if False else item.unit, name
        assert item.documentation, name
        assert item.aggregation in {"sum", "mean", "min", "max", "count"}, name


def test_aggregation_is_scientifically_appropriate():
    assert variables.variable("rainfall_depth").aggregation == "sum"
    assert variables.variable("air_temperature_mean").aggregation == "mean"
    assert variables.variable("air_temperature_min").aggregation == "min"
    assert variables.variable("air_temperature_max").aggregation == "max"
    assert variables.variable("land_cover_class").aggregation == "count"


def test_rate_and_depth_are_separate_variables():
    assert variables.variable("rainfall_depth").unit == "mm"
    assert variables.variable("precipitation_rate").unit == "mm h-1"
    assert variables.variable("rainfall_depth") is not variables.variable("precipitation_rate")


def test_bounds_are_ordered():
    for name, item in variables.CANONICAL_VARIABLES.items():
        bounds = item.bounds
        if bounds.valid_min is not None and bounds.valid_max is not None:
            assert bounds.valid_min < bounds.valid_max, name


def test_power_parameters_are_mapped_and_carry_their_source_unit():
    expected = {
        "PRECTOTCORR", "T2M", "T2M_MIN", "T2M_MAX", "RH2M", "WS2M", "ALLSKY_SFC_SW_DWN",
    }
    mapped = {mapping.source_parameter for mapping in variables.SOURCE_MAPPINGS.values()}
    assert expected <= mapped
    for mapping in variables.SOURCE_MAPPINGS.values():
        assert mapping.source_unit, mapping.source_parameter
        assert mapping.documentation, mapping.source_parameter


def test_unmapped_parameter_raises_instead_of_guessing():
    with pytest.raises(KeyError):
        variables.resolve("nasa-power-daily", "T2M_WETBULB")


def test_unknown_variable_raises():
    with pytest.raises(KeyError):
        variables.variable("rainfall_index")


def test_dictionary_is_json_ready():
    payload = variables.dictionary()
    assert any(item["name"] == "rainfall_depth" for item in payload)
    assert all("valid_range" in item and "suspect_range" in item for item in payload)


def test_mappings_for_dataset_reports_canonical_units():
    rows = variables.mappings_for("nasa-power-daily")
    rainfall = next(row for row in rows if row["source_parameter"] == "PRECTOTCORR")
    assert rainfall["canonical_unit"] == "mm"
    assert rainfall["variable"] == "rainfall_depth"


def test_duplicate_registration_is_rejected():
    with pytest.raises(ValueError):
        variables._register(
            variables.SourceMapping(
                dataset_slug="nasa-power-daily",
                source_parameter="T2M",
                variable="air_temperature_mean",
                source_unit="C",
                conversion="duplicate",
                documentation="test",
            )
        )
