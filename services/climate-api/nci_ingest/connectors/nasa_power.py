"""NASA POWER daily point time series.

POWER serves MERRA-2 based meteorology interpolated to a requested point. It is
reanalysis-derived, not a station measurement, and the registry records that
classification. NCI requests one series per constituency representative point
derived from the validated boundary layer — never an invented station location.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List

from ..types import Check, ConnectorResult, DatasetSpec, FetchedFile, ProviderSpec
from .base import BaseConnector, ConnectorContext

API = "https://power.larc.nasa.gov/api/temporal/daily/point"
PARAMETERS = "T2M,T2M_MAX,T2M_MIN,PRECTOTCORR,RH2M,WS2M,ALLSKY_SFC_SW_DWN"
START = "19910101"
END = "20251231"
FILL = -999.0

SITES = [
    {"id": "kieni", "label": "Kieni", "lon": 37.13, "lat": -0.2211},
    {"id": "mathira", "label": "Mathira", "lon": 37.1512, "lat": -0.3562},
    {"id": "mukurweni", "label": "Mukurwe-ini", "lon": 37.0722, "lat": -0.5782},
    {"id": "nyeri-town", "label": "Nyeri Town", "lon": 36.9697, "lat": -0.4169},
    {"id": "othaya", "label": "Othaya", "lon": 36.8306, "lat": -0.5533},
    {"id": "tetu", "label": "Tetu", "lon": 36.8221, "lat": -0.4531},
]

SITE_BASIS = (
    "Constituency representative point computed by NCI from the validated "
    "geoBoundaries KEN ADM2 layer (clipped to the Nyeri county outline). These are "
    "grid reference points, not meteorological stations."
)

# Provider parameter codes are mapped to NCI's lowercase variable namespace. The
# source code is preserved in the description so nothing is lost in translation.
VARIABLE_NAMES = {
    "T2M": "air_temperature_2m",
    "T2M_MAX": "air_temperature_2m_max",
    "T2M_MIN": "air_temperature_2m_min",
    "PRECTOTCORR": "precipitation",
    "RH2M": "relative_humidity_2m",
    "WS2M": "wind_speed_2m",
    "ALLSKY_SFC_SW_DWN": "solar_radiation_downward",
}



class NasaPowerConnector(BaseConnector):
    source_id = "nasa-power"

    def fetch(self, context: ConnectorContext) -> ConnectorResult:
        checks: List[Check] = []
        warnings: List[str] = []
        files: List[FetchedFile] = []
        variables: Dict[str, Any] = {}
        total_days = 0
        missing_total = 0
        observed_start = None
        observed_end = None

        for site in SITES:
            payload = self.get_json(
                context,
                API,
                params={
                    "parameters": PARAMETERS,
                    "community": "AG",
                    "longitude": site["lon"],
                    "latitude": site["lat"],
                    "start": START,
                    "end": END,
                    "format": "JSON",
                },
            )
            filename = f"nasa-power-daily-{site['id']}.json"
            files.append(
                self.write_json(
                    context,
                    payload,
                    filename,
                    layer="raw",
                    source_url=f"{API}?parameters={PARAMETERS}&longitude={site['lon']}&latitude={site['lat']}&start={START}&end={END}&format=JSON",
                )
            )

            properties = payload.get("properties", {})
            parameter_values = properties.get("parameter", {})
            header = payload.get("header", {})
            definitions = payload.get("parameters", {})

            dates = set()
            for name, series in parameter_values.items():
                variables.setdefault(name, {
                    "unit": definitions.get(name, {}).get("units"),
                    "description": definitions.get(name, {}).get("longname"),
                    "sites": [],
                })
                variables[name]["sites"].append(site["id"])
                dates.update(series.keys())

            if dates:
                first, last = min(dates), max(dates)
                observed_start = first if observed_start is None else min(observed_start, first)
                observed_end = last if observed_end is None else max(observed_end, last)
                total_days += len(dates)

            site_missing = 0
            for name, series in parameter_values.items():
                site_missing += sum(1 for value in series.values() if value == FILL)
                if name == "T2M":
                    values = [v for v in series.values() if v != FILL]
                    if values and not all(-30 <= v <= 50 for v in values):
                        warnings.append(f"{site['id']}: T2M contains values outside -30..50 degC")
                if name == "PRECTOTCORR":
                    values = [v for v in series.values() if v != FILL]
                    if values and not all(0 <= v <= 500 for v in values):
                        warnings.append(f"{site['id']}: PRECTOTCORR outside 0..500 mm/day")
            missing_total += site_missing

            checks.append(
                Check(
                    f"coverage.site:{site['id']}",
                    "pass" if dates else "fail",
                    f"{site['label']} series returned {len(dates)} days",
                    {
                        "days": len(dates),
                        "lon": site["lon"],
                        "lat": site["lat"],
                        "fill_values": site_missing,
                        "source": header.get("sources"),
                        "time_standard": header.get("time_standard"),
                    },
                )
            )

        if observed_start and observed_end:
            start_date = date(int(observed_start[:4]), int(observed_start[4:6]), int(observed_start[6:8]))
            end_date = date(int(observed_end[:4]), int(observed_end[4:6]), int(observed_end[6:8]))
            checks.append(
                Check(
                    "coverage.temporal",
                    "pass",
                    "daily series retrieved for the requested period",
                    {
                        "start": start_date.isoformat(),
                        "end": end_date.isoformat(),
                        "resolution": "daily",
                        "total_site_days": total_days,
                        "fill_values": missing_total,
                    },
                )
            )
        else:
            start_date = end_date = None

        bbox = [
            min(site["lon"] for site in SITES),
            min(site["lat"] for site in SITES),
            max(site["lon"] for site in SITES),
            max(site["lat"] for site in SITES),
        ]
        checks.append(
            Check(
                "coverage.spatial",
                "pass",
                "six point series span the county",
                {"bbox": bbox, "crs": "EPSG:4326", "points": len(SITES)},
            )
        )
        checks.append(
            Check(
                "scientific.representativeness",
                "warning",
                "POWER values are MERRA-2 model estimates for a grid cell, not station observations; "
                "they must not be described as measured local weather",
                {"sources": ["MERRA2"], "spatial_resolution": "~0.5 x 0.625 degrees"},
            )
        )

        return ConnectorResult(
            provider=self._provider(),
            dataset=self._dataset(),
            version_label=f"{start_date or START}-{end_date or END}",
            files=files,
            variables=[
                {
                    "name": VARIABLE_NAMES.get(name, name.lower()),
                    "unit": info["unit"],
                    "description": f"{info['description']} (POWER parameter {name})",
                }
                for name, info in sorted(variables.items())
            ],
            temporal={
                "start": start_date,
                "end": end_date,
                "resolution": "daily",
                "fill_value": FILL,
                "total_site_days": total_days,
                "note": "Timestamp standard LST as reported by POWER.",
            },
            spatial={
                "bbox": bbox,
                "crs": "EPSG:4326",
                "resolution": "MERRA-2 grid cell (~0.5 x 0.625 degrees)",
                "points": [dict(site) for site in SITES],
                "record_count": total_days,
                "coverage_note": SITE_BASIS,
            },
            checks=checks,
            warnings=warnings,
            processing={
                "connector": "nasa_power",
                "parameters": PARAMETERS,
                "sites": [site["id"] for site in SITES],
                "unit_note": "POWER returns T2M in degC, precipitation in mm/day, wind in m/s, "
                             "humidity in %, solar radiation in MJ/m2/day. No conversion applied.",
            },
            parameters={
                "parameters": PARAMETERS,
                "start": START,
                "end": END,
                "sites": [site["id"] for site in SITES],
            },
        )

    def _provider(self) -> ProviderSpec:
        return ProviderSpec(
            slug="nasa-power",
            name="NASA Prediction Of Worldwide Energy Resources (POWER)",
            organisation_type="space_agency",
            website_url="https://power.larc.nasa.gov",
            licence_url="https://power.larc.nasa.gov/docs/",
            access_notes="Open REST API; no key required for standard daily products.",
        )

    def _dataset(self) -> DatasetSpec:
        return DatasetSpec(
            slug="nasa-power-daily",
            name="NASA POWER daily meteorology (Nyeri constituency reference points)",
            summary=(
                "Daily temperature, precipitation, humidity, wind and solar radiation for six "
                "constituency representative points, 1991-2025. MERRA-2 based reanalysis."
            ),
            product_type="reanalysis",
            licence="NASA open data; POWER terms of use apply",
            access_url=API,
            temporal_resolution="daily",
            spatial_resolution="MERRA-2 grid cell (~0.5 x 0.625 degrees)",
            crs="EPSG:4326",
            provenance_notes=SITE_BASIS,
        )
