"""Spatial rules: resampling, summaries, categorical handling."""

from __future__ import annotations

import pytest

from nci_process.spatial import (
    combine_cell_counts,
    resampling_for,
    resolution_note,
    summarise_categorical,
    summary_for,
)


def test_categorical_data_uses_nearest_neighbour():
    assert resampling_for("categorical") == "nearest"


def test_continuous_data_is_never_resampled_with_nearest():
    for kind in ("temperature", "depth", "fraction", "index", "terrain"):
        assert resampling_for(kind) != "nearest"


def test_unknown_kind_has_no_resampling_rule():
    with pytest.raises(ValueError):
        resampling_for("vibes")


def test_categorical_raster_cannot_be_averaged():
    with pytest.raises(ValueError):
        summary_for("categorical", "mean")
    assert summary_for("categorical", "mode") == "mode"


def test_continuous_raster_cannot_have_a_dominant_class():
    with pytest.raises(ValueError):
        summary_for("temperature", "mode")


def test_categorical_summary_counts_and_dominant_class():
    summary = summarise_categorical([1, 1, 1, 2, 4], {1: "cropland", 2: "forest", 4: "water"})
    assert summary["total"] == 5
    assert summary["dominant"] == {"code": 1, "label": "cropland"}
    assert summary["shares"]["1"] == 60.0


def test_empty_categorical_summary_is_explicit():
    summary = summarise_categorical([], {})
    assert summary["total"] == 0
    assert summary["dominant"] is None


def test_combining_counts_preserves_the_denominator():
    combined = combine_cell_counts([
        {"counts": {"1": 3, "2": 1}},
        {"counts": {"1": 1}},
    ])
    assert combined["total"] == 5
    assert combined["counts"]["1"] == 4


def test_resolution_note_states_the_coarse_source_problem():
    note = resolution_note(0.05, 0.01)
    assert "coarser" in note and "not independent measurement" in note


def test_resolution_note_for_a_fine_source():
    assert "finer" in resolution_note(30, 1000)


def test_resolution_must_be_positive():
    with pytest.raises(ValueError):
        resolution_note(0, 10)
