import pytest

from nci_ingest.units import CANONICAL_UNITS, canonical_unit, convert


def test_kelvin_to_celsius_records_the_conversion() -> None:
    result = convert(300.0, "K", "degC")

    assert result.value == pytest.approx(26.85)
    assert result.factor == 1.0
    assert result.offset == pytest.approx(-273.15)
    assert result.as_metadata()["to_unit"] == "degC"


def test_metres_of_water_to_millimetres() -> None:
    result = convert(0.0025, "m", "mm")

    assert result.value == pytest.approx(2.5)
    assert result.factor == 1000.0


def test_same_unit_is_a_no_op() -> None:
    result = convert(12.0, "mm", "mm")

    assert result.value == 12.0
    assert result.note == "no conversion required"


def test_unknown_conversion_is_refused_rather_than_guessed() -> None:
    with pytest.raises(ValueError, match="no documented conversion"):
        convert(1.0, "furlongs", "mm")


def test_canonical_units_are_declared_per_variable_class() -> None:
    assert canonical_unit("temperature") == "degC"
    assert canonical_unit("precipitation") == "mm"
    assert canonical_unit("unknown_class") is None
    assert CANONICAL_UNITS["soil_moisture"] == "m3 m-3"
