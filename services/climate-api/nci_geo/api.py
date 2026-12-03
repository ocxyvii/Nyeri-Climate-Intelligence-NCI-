"""Geospatial API surface.

Naming follows the existing service (``/health``), so every geographic route
lives under ``/geo``. Rules applied here:

* coordinates and bounding boxes are validated before they reach SQL;
* pagination is clamped, never trusted;
* a public caller sees administrative reference data and published layers, not
  raster bucket paths;
* spatial work that is expensive (zonal statistics) is not performed inside a
  request: it is computed by the worker and read from ``zonal_statistics``.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from . import crs
from .service import GeoService, InvalidRequest, NotFound

router = APIRouter(prefix="/geo", tags=["geospatial"])

VALID_LEVELS = ("county", "sub_county", "constituency", "ward", "division", "location", "other")


def get_service() -> GeoService:
    from app.config import settings

    if not settings.database_url:
        raise HTTPException(
            status_code=503,
            detail=(
                "Geospatial database is not configured. Set NCI_DATABASE_URL to the "
                "PostgreSQL/PostGIS connection string and apply the migrations."
            ),
        )
    return GeoService(settings.database_url)


class AreaListResponse(BaseModel):
    items: List[Dict[str, Any]]
    total: int
    limit: int
    offset: int


class PointLookupResponse(BaseModel):
    admin_area_id: str
    county_id: Optional[str] = None
    county_code: Optional[str] = None
    level: str
    name: str
    code: Optional[str] = None
    external_id: Optional[str] = None
    parent_id: Optional[str] = None
    area_km2: Optional[float] = None
    boundary_distance_m: Optional[float] = None


class IntersectionRequest(BaseModel):
    geometry: Dict[str, Any] = Field(..., description="GeoJSON geometry in EPSG:4326")
    level: Optional[str] = None
    minimum_share: float = Field(0, ge=0, le=100)


class LayerMetadata(BaseModel):
    slug: str
    title: str
    description: Optional[str] = None
    geometry_source: str
    attribution: str
    unit: Optional[str] = None
    period_start: Optional[str] = None
    period_end: Optional[str] = None
    resolution_note: Optional[str] = None
    ramp_type: str
    legend: Dict[str, Any] = Field(default_factory=dict)
    limitations: Optional[str] = None


def _level(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    if value not in VALID_LEVELS:
        raise HTTPException(status_code=422, detail=f"unknown administrative level: {value}")
    return value


def _bbox(value: Optional[str]) -> Optional[tuple]:
    if not value:
        return None
    parts = value.split(",")
    if len(parts) != 4:
        raise HTTPException(status_code=422, detail="bbox must be minx,miny,maxx,maxy")
    try:
        minx, miny, maxx, maxy = (float(part) for part in parts)
    except ValueError:
        raise HTTPException(status_code=422, detail="bbox values must be numeric") from None
    if not (-180 <= minx < maxx <= 180):
        raise HTTPException(status_code=422, detail="bbox longitudes are out of range or inverted")
    if not (-90 <= miny < maxy <= 90):
        raise HTTPException(status_code=422, detail="bbox latitudes are out of range or inverted")
    if (maxx - minx) > 10 or (maxy - miny) > 10:
        raise HTTPException(status_code=422, detail="bbox is larger than the 10 degree query limit")
    return (minx, miny, maxx, maxy)


def _handle(exc: Exception) -> None:
    if isinstance(exc, HTTPException):
        raise exc
    if isinstance(exc, NotFound):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, InvalidRequest):
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    raise HTTPException(status_code=503, detail="geospatial datastore unavailable") from exc


@router.get("/crs", summary="Coordinate reference system strategy")
async def crs_strategy() -> Dict[str, Any]:
    return crs.crs_summary()


@router.get("/counties", summary="Counties with loaded boundaries")
async def list_counties(service: GeoService = Depends(get_service)) -> List[Dict[str, Any]]:
    try:
        return service.counties()
    except Exception as exc:  # pragma: no cover - transport failure path
        _handle(exc)
        raise


@router.get("/counties/{code}", summary="One county with its boundary geometry")
async def get_county(code: str, service: GeoService = Depends(get_service)) -> Dict[str, Any]:
    if not (len(code) == 3 and code.isdigit()):
        raise HTTPException(status_code=422, detail="county code must be three digits")
    try:
        return service.county(code)
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/areas", response_model=AreaListResponse, summary="Administrative areas")
async def list_areas(
    county: Optional[str] = Query(None, min_length=3, max_length=3),
    level: Optional[str] = None,
    parent_id: Optional[str] = None,
    bbox: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    include_geometry: bool = False,
    service: GeoService = Depends(get_service),
) -> AreaListResponse:
    try:
        return AreaListResponse(
            **service.areas(
                county_code=county,
                level=_level(level),
                parent_id=parent_id,
                bbox=_bbox(bbox),
                limit=limit,
                offset=offset,
                include_geometry=include_geometry,
            )
        )
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/subcounties", summary="Administrative sub-counties with their electoral wards")
async def list_subcounties(
    county: str = Query("019", pattern=r"^[0-9]{3}$"),
    service: GeoService = Depends(get_service),
) -> Dict[str, Any]:
    try:
        items = service.subcounties(county)
        return {"items": items, "total": len(items)}
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/search", summary="Search administrative areas by name, alias or parent")
async def search_areas(
    q: str = Query(..., min_length=2, max_length=80),
    county: str = Query("019", pattern=r"^[0-9]{3}$"),
    limit: int = Query(20, ge=1, le=50),
    service: GeoService = Depends(get_service),
) -> Dict[str, Any]:
    try:
        return service.search(q, county_code=county, limit=limit)
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/areas/{area_id}", summary="One administrative area")
async def get_area(
    area_id: str,
    include_geometry: bool = True,
    service: GeoService = Depends(get_service),
) -> Dict[str, Any]:
    try:
        return service.area(area_id, include_geometry=include_geometry)
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/areas/{area_id}/children", summary="Immediate children of an area")
async def get_children(area_id: str, service: GeoService = Depends(get_service)) -> List[Dict[str, Any]]:
    try:
        return service.children(area_id)
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/areas/{area_id}/hierarchy", summary="Subtree below an area")
async def get_hierarchy(area_id: str, service: GeoService = Depends(get_service)) -> List[Dict[str, Any]]:
    try:
        return service.hierarchy(area_id)
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/point", response_model=PointLookupResponse, summary="Administrative area containing a point")
async def lookup_point(
    lon: float = Query(..., ge=-180, le=180),
    lat: float = Query(..., ge=-90, le=90),
    level: Optional[str] = None,
    service: GeoService = Depends(get_service),
) -> PointLookupResponse:
    try:
        result = service.area_at_point(lon, lat, _level(level))
        payload = dict(result)
        for key in ("admin_area_id", "county_id", "parent_id"):
            if payload.get(key) is not None:
                payload[key] = str(payload[key])
        return PointLookupResponse(**payload)
    except Exception as exc:
        _handle(exc)
        raise


@router.post("/intersections", summary="Areas intersecting a supplied polygon")
async def intersect(
    request: IntersectionRequest = Body(...),
    service: GeoService = Depends(get_service),
) -> List[Dict[str, Any]]:
    geometry = request.geometry
    if geometry.get("type") not in ("Polygon", "MultiPolygon"):
        raise HTTPException(status_code=422, detail="geometry must be a Polygon or MultiPolygon")
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list) or not coordinates:
        raise HTTPException(status_code=422, detail="geometry has no coordinates")
    if _vertex_count(coordinates) > 2000:
        raise HTTPException(status_code=413, detail="geometry exceeds the 2000-vertex request limit")

    import json

    try:
        return service.intersecting(
            json.dumps(geometry), level=_level(request.level), minimum_share=request.minimum_share
        )
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/layers", summary="Published map layers with attribution")
async def list_layers(
    category: Optional[str] = None, service: GeoService = Depends(get_service)
) -> List[Dict[str, Any]]:
    try:
        return service.layers(category=category)
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/layers/{slug}", summary="One published layer")
async def get_layer(slug: str, service: GeoService = Depends(get_service)) -> Dict[str, Any]:
    try:
        return service.layer(slug)
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/map-layers", response_model=List[LayerMetadata], summary="Map layer publication contract")
async def map_layers(service: GeoService = Depends(get_service)) -> List[LayerMetadata]:
    try:
        return [LayerMetadata(**item) for item in service.map_layers()]
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/rasters", summary="Registered raster metadata (no storage paths)")
async def list_rasters(
    layer: Optional[str] = None, service: GeoService = Depends(get_service)
) -> List[Dict[str, Any]]:
    try:
        return service.raster_products(layer_slug=layer)
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/rasters/{product_id}", summary="One raster product's metadata")
async def get_raster(product_id: str, service: GeoService = Depends(get_service)) -> Dict[str, Any]:
    try:
        return service.raster_product(product_id)
    except Exception as exc:
        _handle(exc)
        raise


@router.get("/zonal-statistics", summary="Published zonal statistics")
async def zonal_statistics(
    admin_area_id: Optional[str] = None,
    variable: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    service: GeoService = Depends(get_service),
) -> List[Dict[str, Any]]:
    try:
        return service.zonal_statistics(
            admin_area_id=admin_area_id, variable=variable, limit=limit
        )
    except Exception as exc:
        _handle(exc)
        raise


def _vertex_count(coordinates: Any) -> int:
    total = 0
    stack = [coordinates]
    while stack:
        item = stack.pop()
        if isinstance(item, (list, tuple)):
            if item and isinstance(item[0], (int, float)):
                total += 1
            else:
                stack.extend(item)
    return total
