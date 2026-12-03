from pathlib import Path

import pytest

from nci_ingest.storage import LocalObjectStore, asset_key


def test_asset_key_layout_is_layer_aware() -> None:
    assert (
        asset_key("chirps-v3-monthly-africa", "v3.0", "raw", "chirps-v3.0.2024.01.tif")
        == "datasets/chirps-v3-monthly-africa/v3.0/raw/chirps-v3.0.2024.01.tif"
    )


def test_asset_key_strips_path_traversal() -> None:
    key = asset_key("d", "v1", "raw", "../../etc/passwd")

    assert ".." not in key
    assert key.startswith("datasets/d/v1/raw/")


def test_local_store_writes_and_is_idempotent(tmp_path: Path) -> None:
    root = tmp_path / "bucket"
    store = LocalObjectStore(root, "nci-datasets")
    source = tmp_path / "payload.json"
    source.write_text('{"a": 1}', encoding="utf-8")

    first = store.put(source, "datasets/d/v1/raw/payload.json", "application/json")
    mtime = (root / "datasets/d/v1/raw/payload.json").stat().st_mtime_ns
    second = store.put(source, "datasets/d/v1/raw/payload.json", "application/json")

    assert first.sha256 == second.sha256
    assert second.byte_size == len('{"a": 1}')
    assert (root / "datasets/d/v1/raw/payload.json").stat().st_mtime_ns == mtime
    assert store.exists("datasets/d/v1/raw/payload.json")


def test_local_store_rejects_escaping_key(tmp_path: Path) -> None:
    store = LocalObjectStore(tmp_path / "bucket", "nci-datasets")

    with pytest.raises(ValueError):
        store.path_for("../outside.txt")


def test_store_overwrites_only_when_content_changes(tmp_path: Path) -> None:
    root = tmp_path / "bucket"
    store = LocalObjectStore(root, "nci-datasets")
    source = tmp_path / "payload.json"
    source.write_text('{"a": 1}', encoding="utf-8")
    store.put(source, "datasets/d/v1/raw/payload.json")

    source.write_text('{"a": 2}', encoding="utf-8")
    updated = store.put(source, "datasets/d/v1/raw/payload.json")

    assert updated.sha256 != "0" * 64
    assert (root / "datasets/d/v1/raw/payload.json").read_text(encoding="utf-8") == '{"a": 2}'
