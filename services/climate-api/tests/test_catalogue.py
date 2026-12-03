from nci_ingest.catalogue import ACCESS_STATUSES, REQUIRED_FIELDS, load_catalogue
from nci_ingest.connectors import CONNECTORS


def test_catalogue_entries_have_every_required_field() -> None:
    catalogue = load_catalogue()

    assert catalogue
    for source_id, entry in catalogue.items():
        for field in REQUIRED_FIELDS:
            assert getattr(entry, field) not in (None, ""), f"{source_id}.{field} is empty"
        assert entry.access_status in ACCESS_STATUSES


def test_catalogue_access_statuses_are_used_consistently() -> None:
    catalogue = load_catalogue()

    acquired_claims = [
        entry.id for entry in catalogue.values() if entry.access_status == "successfully_acquired"
    ]
    # Stage 02 derives acquisition state from the registry, never from the
    # static catalogue, so no entry may claim acquisition here.
    assert acquired_claims == []


def test_declared_connectors_exist() -> None:
    catalogue = load_catalogue()

    for entry in catalogue.values():
        if entry.connector:
            assert entry.connector in CONNECTORS, f"{entry.id} declares unknown connector"


def test_catalogue_ids_are_unique_and_stable() -> None:
    catalogue = load_catalogue()

    assert len(catalogue) == 16
    assert set(catalogue) >= {
        "geoboundaries-ken",
        "nasa-power",
        "chirps-v3",
        "era5-land",
        "gpm-imerg",
        "kmd-enacts",
    }
