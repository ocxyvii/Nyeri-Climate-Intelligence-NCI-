"""Unit handling: conversions are explicit, documented and refuse guesses."""

from __future__ import annotations

import pytest

from nci_process.units import (
    ConversionRecord,
    convert,
    describe_conversion,
    mean_irradiance_to_daily_total,
    normalise_unit,
    rate_to_depth,
)


def test_kelvin_to_celsius_is_exact():
    value, record = convert(273.15, "K", "C", source_variable="air_temperature_mean")
    assert value == pytest.approx(0.0)
    assert isinstance(record, ConversionRecord)
    assert record.target_unit == "C"
    assert "273.15" in record.formula


def test_celsius_to_kelvin_round_trips():
    value, _ = convert(16.9, "C", "K")
    back, _ = convert(value, "K", "C")
    assert back == pytest.approx(16.9)


def test_metres_of_water_to_millimetres():
    value, record = convert(0.012, "m", "mm")
    assert value == pytest.approx(12.0)
    assert record.factor == 1000.0


def test_identical_units_produce_an_identity_record():
    value, record = convert(4.2, "mm/day", "mm d-1")
    assert value == 4.2
    assert record.formula == "identity"


def test_rate_to_depth_requires_an_interval_and_records_it():
    depth, record = rate_to_depth(2.5, 24)
    assert depth == pytest.approx(60.0)
    assert "24 h" in record.formula


def test_rate_to_depth_rejects_zero_interval():
    with pytest.raises(ValueError):
        rate_to_depth(1.0, 0)


def test_rate_to_depth_rejects_negative_rate():
    with pytest.raises(ValueError):
        rate_to_depth(-1.0, 6)


def test_rate_cannot_be_converted_to_depth_without_an_interval():
    with pytest.raises(ValueError) as error:
        convert(1.0, "mm/h", "mm")
    assert "interval" in str(error.value)


def test_daily_depth_cannot_be_collapsed_to_a_depth():
    with pytest.raises(ValueError):
        convert(3.0, "mm/day", "mm")


def test_unknown_unit_is_refused_rather_than_guessed():
    with pytest.raises(ValueError):
        normalise_unit("furlongs per fortnight")


def test_unknown_pair_is_refused():
    with pytest.raises(ValueError):
        convert(1.0, "%", "degC")


def test_mean_irradiance_to_daily_total_matches_the_86400_second_factor():
    total, record = mean_irradiance_to_daily_total(200.0)
    assert total == pytest.approx(17.28)
    assert record.factor == pytest.approx(0.0864)


def test_negative_irradiance_is_refused():
    with pytest.raises(ValueError):
        mean_irradiance_to_daily_total(-5.0)


def test_describe_conversion_reports_undefined_pairs_without_converting():
    described = describe_conversion("mm h-1", "mm")
    assert described["defined"] is False
    assert "interval" in described["reason"]


def test_conversion_record_serialises_its_evidence():
    _, record = convert(300.0, "K", "C", documentation="SI definition")
    payload = record.as_dict()
    assert payload["formula"] and payload["documentation"] == "SI definition"
    assert set(payload) >= {
        "source_variable", "source_unit", "target_variable",
        "target_unit", "formula", "factor", "offset", "documentation",
    }
