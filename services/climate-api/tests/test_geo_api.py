"""API contract tests.

The service is replaced by a small in-memory stub. These tests verify request
validation, pagination clamps and error mapping — not database behaviour, which
requires a PostGIS instance and is covered by the marked integration tests.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient

from app.main import app
from nci_geo.api import get_service
from nci_geo.service import InvalidRequest, NotFound


class StubService:
    def __init__(self) -> None:
        self.last_kwargs: Dict[str, Any] = {}

    def counties(self) -> List[Dict[str, Any]]:
        return [{"id": "c1", "code": "019", "name": "Nyeri", "area_km2": 3335.59}]

    def county(self, code: str) -> Dict[str, Any]:
        if code != "019":
            raise NotFound(f"county {code} not found")
        return {"id": "c1", "code": "019", "name": "Nyeri", "geometry": {}}

    def areas(self, **kwargs: Any) -> Dict[str, Any]:
        self.last_kwargs = kwargs
        if kwargs.get("level") == "ward" and kwargs.get("bbox") and kwargs["bbox"][2] > 100:
            raise InvalidRequest("bbox is out of range or inverted")
        return {
            "items": [
                {
                    "id": "a1",
                    "county_code": "019",
                    "level": "ward",
                    "name": "Kiganjo/Mathari",
                    "area_km2": 120.5,
                }
            ],
            "total": 1,
            "limit": kwargs.get("limit") or 100,
            "offset": kwargs.get("offset") or 0,
        }

    def area(self, area_id: str, include_geometry: bool = True) -> Dict[str, Any]:
        if area_id == "missing":
            raise NotFound("administrative area missing not found")
        return {"id": area_id, "name": "Kiganjo/Mathari", "level": "ward"}

    def children(self, area_id: str) -> List[Dict[str, Any]]:
        return [{"admin_area_id": "a1", "name": "Kiganjo/Mathari"}]

    def hierarchy(self, area_id: str) -> List[Dict[str, Any]]:
        if area_id == "missing":
            raise NotFound("administrative area missing not found")
        return [{"admin_area_id": area_id, "depth": 0, "level": "constituency"}]

    def area_at_point(self, lon: float, lat: float, level: Optional[str]) -> Dict[str, Any]:
        if not (35 < lon < 39 and -2 < lat < 1):
            raise NotFound("point is outside the loaded administrative areas")
        return {
            "admin_area_id": "a1",
            "county_id": "c1",
            "county_code": "019",
            "level": level or "ward",
            "name": "Kiganjo/Mathari",
            "code": None,
            "external_id": "90231094B123",
            "parent_id": "p1",
            "area_km2": 120.5,
            "boundary_distance_m": 812.4,
        }

    def intersecting(self, geojson: str, level: Optional[str], minimum_share: float) -> List[Dict[str, Any]]:
        return [{"admin_area_id": "a1", "name": "Kiganjo/Mathari", "intersection_km2": 12.3}]

    def layers(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        return [{"slug": "administrative-wards", "name": "Wards", "category": category or "administrative"}]

    def layer(self, slug: str) -> Dict[str, Any]:
        if slug != "administrative-wards":
            raise NotFound(f"layer {slug} not found")
        return {"slug": slug, "name": "Wards"}

    def map_layers(self) -> List[Dict[str, Any]]:
        return []

    def raster_products(self, layer_slug: Optional[str] = None) -> List[Dict[str, Any]]:
        return []

    def raster_product(self, product_id: str) -> Dict[str, Any]:
        raise NotFound("raster product not found")

    def zonal_statistics(self, **kwargs: Any) -> List[Dict[str, Any]]:
        return []


@pytest.fixture()
def client() -> TestClient:
    stub = StubService()
    app.dependency_overrides[get_service] = lambda: stub
    with TestClient(app) as test_client:
        test_client.stub = stub  # type: ignore[attr-defined]
        yield test_client
    app.dependency_overrides.clear()


def test_health_keeps_its_contract() -> None:
    with TestClient(app) as test_client:
        response = test_client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_crs_strategy_is_public_and_documents_the_metric_srid() -> None:
    with TestClient(app) as test_client:
        response = test_client.get("/geo/crs")
    assert response.status_code == 200
    assert response.json()["metric"]["srid"] == 32737


def test_counties_are_listed(client: TestClient) -> None:
    response = client.get("/geo/counties")
    assert response.status_code == 200
    assert response.json()[0]["code"] == "019"


def test_county_code_must_be_three_digits(client: TestClient) -> None:
    assert client.get("/geo/counties/19").status_code == 422


def test_unknown_county_maps_to_404(client: TestClient) -> None:
    assert client.get("/geo/counties/047").status_code == 404


def test_unknown_level_is_rejected(client: TestClient) -> None:
    assert client.get("/geo/areas", params={"level": "province"}).status_code == 422


def test_limit_is_clamped_to_the_maximum(client: TestClient) -> None:
    assert client.get("/geo/areas", params={"limit": 100000}).status_code == 422
    assert client.get("/geo/areas", params={"limit": 250}).status_code == 200


def test_negative_offset_is_rejected(client: TestClient) -> None:
    assert client.get("/geo/areas", params={"offset": -1}).status_code == 422


def test_malformed_bbox_is_rejected(client: TestClient) -> None:
    assert client.get("/geo/areas", params={"bbox": "36.6,-0.7,37.3"}).status_code == 422
    assert client.get("/geo/areas", params={"bbox": "a,b,c,d"}).status_code == 422


def test_inverted_bbox_is_rejected_by_the_service(client: TestClient) -> None:
    response = client.get("/geo/areas", params={"bbox": "200,-0.7,37.3,0.1"})
    assert response.status_code == 422


def test_valid_bbox_and_pagination_reach_the_service(client: TestClient) -> None:
    response = client.get(
        "/geo/areas",
        params={"level": "ward", "bbox": "36.6,-0.7,37.3,0.1", "limit": 25, "offset": 50},
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert client.stub.last_kwargs["limit"] == 25  # type: ignore[attr-defined]
    assert client.stub.last_kwargs["offset"] == 50  # type: ignore[attr-defined]


def test_missing_area_maps_to_404(client: TestClient) -> None:
    assert client.get("/geo/areas/missing").status_code == 404


def test_point_lookup_returns_the_administrative_area(client: TestClient) -> None:
    response = client.get("/geo/point", params={"lon": 36.95, "lat": -0.42})
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Kiganjo/Mathari"
    assert body["admin_area_id"] == "a1"


def test_point_lookup_serialises_uuid_identifiers() -> None:
    """psycopg returns UUID objects for id columns; the response must serialise them.

    Regression: passing UUIDs straight into PointLookupResponse raised a pydantic
    ValidationError that the route mapped to 503 for every valid point.
    """
    area_id = uuid.uuid4()
    county_id = uuid.uuid4()
    parent_id = uuid.uuid4()

    class UuidService(StubService):
        def area_at_point(self, lon: float, lat: float, level: Optional[str]) -> Dict[str, Any]:
            result = super().area_at_point(lon, lat, level)
            return {
                **result,
                "admin_area_id": area_id,
                "county_id": county_id,
                "parent_id": parent_id,
            }

    app.dependency_overrides[get_service] = lambda: UuidService()
    try:
        with TestClient(app) as test_client:
            response = test_client.get("/geo/point", params={"lon": 36.95, "lat": -0.42})
    finally:
        app.dependency_overrides.pop(get_service, None)

    assert response.status_code == 200
    body = response.json()
    assert body["admin_area_id"] == str(area_id)
    assert body["county_id"] == str(county_id)
    assert body["parent_id"] == str(parent_id)


def test_point_outside_coverage_maps_to_404(client: TestClient) -> None:
    assert client.get("/geo/point", params={"lon": 10.0, "lat": 50.0}).status_code == 404


@pytest.mark.parametrize(
    "params",
    [
        {"lon": 200, "lat": -0.42},
        {"lon": 36.95, "lat": -95},
        {"lon": "east", "lat": -0.42},
        {"lon": 36.95},
    ],
)
def test_invalid_coordinate_requests_are_rejected(client: TestClient, params: dict) -> None:
    assert client.get("/geo/point", params=params).status_code in (400, 422)


def test_intersection_requires_a_polygon(client: TestClient) -> None:
    response = client.post(
        "/geo/intersections",
        json={"geometry": {"type": "Point", "coordinates": [36.95, -0.42]}},
    )
    assert response.status_code == 422


def test_intersection_rejects_oversized_geometry(client: TestClient) -> None:
    ring = [[36.95 + index * 0.0001, -0.42] for index in range(2500)]
    ring.append(ring[0])
    response = client.post(
        "/geo/intersections",
        json={"geometry": {"type": "Polygon", "coordinates": [ring]}},
    )
    assert response.status_code == 413


def test_intersection_accepts_a_polygon(client: TestClient) -> None:
    polygon = {
        "type": "Polygon",
        "coordinates": [[[36.9, -0.45], [36.93, -0.45], [36.93, -0.42], [36.9, -0.42], [36.9, -0.45]]],
    }
    response = client.post("/geo/intersections", json={"geometry": polygon, "level": "ward"})
    assert response.status_code == 200
    assert response.json()[0]["admin_area_id"] == "a1"


def test_unpublished_layer_maps_to_404(client: TestClient) -> None:
    assert client.get("/geo/layers/rainfall-dekadal").status_code == 404


def test_access_requires_database_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import settings

    app.dependency_overrides.clear()
    monkeypatch.setattr(settings, "database_url", None)
    with TestClient(app) as test_client:
        response = test_client.get("/geo/counties")
    assert response.status_code == 503
    assert "NCI_DATABASE_URL" in response.json()["detail"]
