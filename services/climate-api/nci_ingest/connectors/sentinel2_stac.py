"""STAC scene inventories for Sentinel-2 and Sentinel-1.

Stage 02 records what imagery exists over Nyeri, with dates, cloud cover and
asset links. It deliberately does not download pixels: a single L2A scene is
hundreds of megabytes and vegetation indices require cloud masking, which is
Stage 06 work. The inventory is real data about real acquisitions, and it is
labelled as metadata only.
"""

from __future__ import annotations

from statistics import median
from typing import Any, Dict, List

from ..types import Check, ConnectorResult, DatasetSpec, FetchedFile, ProviderSpec
from .base import BaseConnector, ConnectorContext

STAC_SEARCH = "https://earth-search.aws.element84.com/v1/search"
BBOX = [36.60, -0.65, 37.31, 0.01]
DATETIME_RANGE = "2025-01-01T00:00:00Z/2025-12-31T23:59:59Z"
MAX_SCENES = 300


class StacInventoryConnector(BaseConnector):
    collection = ""
    asset_keys: List[str] = []
    platform_label = ""
    licence = ""
    resolution = ""
    slug = ""

    def fetch(self, context: ConnectorContext) -> ConnectorResult:
        features: List[Dict[str, Any]] = []
        payload: Dict[str, Any] = {
            "collections": [self.collection],
            "bbox": BBOX,
            "datetime": DATETIME_RANGE,
            "limit": 100,
            "sortby": [{"field": "properties.datetime", "direction": "asc"}],
        }
        page = self.get_json_post(context, payload)
        matched = page.get("context", {}).get("matched", page.get("numberMatched"))
        features.extend(page.get("features", []))

        while len(features) < MAX_SCENES:
            token = _next_token(page)
            if not token:
                break
            payload["token"] = token
            page = self.get_json_post(context, payload)
            features.extend(page.get("features", []))

        trimmed = [self._trim(feature) for feature in features[:MAX_SCENES]]
        inventory = {
            "type": "FeatureCollection",
            "stac_search": {
                "endpoint": STAC_SEARCH,
                "collection": self.collection,
                "bbox": BBOX,
                "datetime": DATETIME_RANGE,
            },
            "numberMatched": matched,
            "numberReturned": len(trimmed),
            "features": trimmed,
        }
        filename = f"{self.slug}-inventory-2025.geojson"
        files = [
            self.write_json(context, inventory, filename, layer="raw", source_url=STAC_SEARCH)
        ]

        cloud = [
            feature["properties"]["eo:cloud_cover"]
            for feature in trimmed
            if feature["properties"].get("eo:cloud_cover") is not None
        ]
        dates = sorted(
            feature["properties"]["datetime"][:10]
            for feature in trimmed
            if feature["properties"].get("datetime")
        )

        checks: List[Check] = [
            Check(
                "inventory.scenes",
                "pass" if trimmed else "fail",
                f"{len(trimmed)} scenes intersect the Nyeri window",
                {"returned": len(trimmed), "matched": matched},
            ),
            Check(
                "inventory.temporal",
                "pass" if dates else "missing",
                "acquisition dates recorded" if dates else "no acquisition dates recorded",
                {
                    "first": dates[0] if dates else None,
                    "last": dates[-1] if dates else None,
                    "requested": DATETIME_RANGE,
                },
            ),
        ]
        if cloud:
            checks.append(
                Check(
                    "inventory.cloud_cover",
                    "warning" if median(cloud) > 40 else "pass",
                    "cloud cover distribution recorded; imagery is not cloud-free by default",
                    {
                        "median_percent": round(median(cloud), 1),
                        "max_percent": round(max(cloud), 1),
                        "scenes_above_50_percent": sum(1 for value in cloud if value > 50),
                    },
                )
            )

        checks.append(
            Check(
                "inventory.pixels_not_acquired",
                "warning",
                "this dataset is a scene inventory; no raster pixels were downloaded",
                {"assets_listed": self.asset_keys},
            )
        )

        return ConnectorResult(
            provider=self._provider(),
            dataset=self._dataset(),
            version_label="inventory-2025",
            files=files,
            variables=[
                {"name": "scene_datetime", "unit": None, "description": "Acquisition timestamp (UTC)"},
                {"name": "cloud_cover", "unit": "%", "description": "Scene cloud cover as reported by the provider"},
                {"name": "asset_href", "unit": None, "description": "COG asset link (not downloaded)"},
            ],
            temporal={
                "start": dates[0] if dates else None,
                "end": dates[-1] if dates else None,
                "resolution": "per acquisition",
                "scene_count": len(trimmed),
                "note": "Inventory of available acquisitions, not a processed time series.",
            },
            spatial={
                "bbox": BBOX,
                "crs": "EPSG:4326",
                "resolution": self.resolution,
                "record_count": len(trimmed),
                "coverage_note": "Scene footprints intersect the Nyeri window; per-pixel coverage requires masking.",
            },
            checks=checks,
            warnings=["Scene inventory only. No imagery downloaded, no vegetation index computed."],
            processing={
                "connector": "stac_inventory",
                "endpoint": STAC_SEARCH,
                "max_scenes": MAX_SCENES,
                "pixels_acquired": False,
            },
            parameters={
                "collection": self.collection,
                "bbox": BBOX,
                "datetime": DATETIME_RANGE,
            },
        )

    def get_json_post(self, context: ConnectorContext, payload: Dict[str, Any]) -> Any:
        return context.http.post_json(STAC_SEARCH, payload)

    def _trim(self, feature: Dict[str, Any]) -> Dict[str, Any]:
        properties = feature.get("properties", {})
        assets = feature.get("assets", {})
        return {
            "type": "Feature",
            "id": feature.get("id"),
            "collection": feature.get("collection"),
            "bbox": feature.get("bbox"),
            "geometry": feature.get("geometry"),
            "properties": {
                "datetime": properties.get("datetime"),
                "eo:cloud_cover": properties.get("eo:cloud_cover"),
                "platform": properties.get("platform"),
                "constellation": properties.get("constellation"),
                "gsd": properties.get("gsd"),
                "proj:epsg": properties.get("proj:epsg"),
                "created": properties.get("created"),
            },
            "assets": {
                key: {"href": value.get("href"), "type": value.get("type")}
                for key, value in assets.items()
                if key in self.asset_keys
            },
        }

    def _provider(self) -> ProviderSpec:
        return ProviderSpec(
            slug="copernicus",
            name="Copernicus / European Space Agency",
            organisation_type="space_agency",
            website_url="https://dataspace.copernicus.eu",
            licence_url="https://dataspace.copernicus.eu/terms",
            access_notes=(
                "Sentinel data are free and open under Copernicus terms. This connector uses the "
                "public AWS Open Data STAC mirror (Element 84 earth-search)."
            ),
        )

    def _dataset(self) -> DatasetSpec:
        return DatasetSpec(
            slug=self.slug,
            name=f"{self.platform_label} scene inventory (Nyeri window, 2025)",
            summary=(
                f"STAC inventory of {self.platform_label} acquisitions intersecting the Nyeri window "
                "in 2025, with dates, cloud cover and asset links. No pixels acquired."
            ),
            product_type="satellite_estimate",
            licence=self.licence,
            access_url=STAC_SEARCH,
            temporal_resolution="per acquisition",
            spatial_resolution=self.resolution,
            crs="EPSG:4326",
            provenance_notes="Element 84 earth-search STAC over AWS Open Data; scene metadata only.",
        )


class Sentinel2Connector(StacInventoryConnector):
    source_id = "sentinel-2-l2a"
    slug = "sentinel-2-l2a"
    collection = "sentinel-2-l2a"
    platform_label = "Sentinel-2 L2A"
    resolution = "10/20/60 m"
    licence = "Copernicus Sentinel data, free and open (CC BY 3.0 IGO / Copernicus terms)"
    asset_keys = ["visual", "red", "nir", "scl", "thumbnail"]


class Sentinel1Connector(StacInventoryConnector):
    source_id = "sentinel-1-grd"
    slug = "sentinel-1-grd"
    collection = "sentinel-1-grd"
    platform_label = "Sentinel-1 GRD"
    resolution = "~10 m"
    licence = "Copernicus Sentinel data, free and open (CC BY 3.0 IGO / Copernicus terms)"
    asset_keys = ["hh", "hv", "thumbnail"]


def _next_token(page: Dict[str, Any]) -> str:
    for link in page.get("links", []):
        if link.get("rel") == "next":
            token = link.get("body", {}).get("token") if isinstance(link.get("body"), dict) else None
            if token:
                return token
            href = link.get("href", "")
            if "token=" in href:
                return href.split("token=", 1)[1].split("&")[0]
    return ""
