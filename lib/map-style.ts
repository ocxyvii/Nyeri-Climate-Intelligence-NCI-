/**
 * Cartographic standards for NCI maps.
 *
 * One place defines the basemap, boundary styling, colour-ramp families and
 * attribution, so no page or component invents its own colours. A scientific
 * layer must declare a ramp type: sequential for magnitude, diverging for
 * signed anomalies around a meaningful zero, categorical for classes.
 */

import type { StyleSpecification } from "maplibre-gl";

/** Development basemap. The production provider is still an open decision. */
export function basemapStyle(): StyleSpecification {
  return {
    version: 8,
    sources: {
      osm: {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        maxzoom: 19,
        attribution: "© OpenStreetMap contributors",
      },
    },
    layers: [{ id: "osm", type: "raster", source: "osm" }],
  };
}

export const attribution = {
  basemap: "© OpenStreetMap contributors",
  boundaries:
    "Boundaries: geoBoundaries (William & Mary geoLab) — ADM1 public domain, ADM2 CC BY 3.0 IGO, ADM3 CC BY 4.0",
  boundariesShort: "© geoBoundaries (William & Mary geoLab)",
} as const;

export const administrativeStyle = {
  county: {
    line: "#0e3a38",
    width: 2.4,
    dasharray: undefined as number[] | undefined,
  },
  constituency: {
    line: "#1f5c86",
    width: 1.5,
    dasharray: [3, 2] as number[] | undefined,
  },
  ward: {
    fill: "#0e3a38",
    fillOpacity: 0.06,
    line: "#4c5a5b",
    width: 1,
    hoverFillOpacity: 0.16,
    selectedFillOpacity: 0.24,
    selectedLine: "#9a5a12",
  },
} as const;

/** Ramp families, colour-vision-deficiency considered. Values are documented hexes. */
export const ramps = {
  sequential: {
    rainfall: ["#f0f6f5", "#c7dedb", "#8fbfba", "#4f9791", "#1c514d", "#0e3a38"],
    temperature: ["#fdf3e3", "#f3cf9a", "#dfa15c", "#b96f36", "#8a4416", "#5a2a0c"],
    elevation: ["#eef1ea", "#cfd8c3", "#a8b894", "#7d9169", "#566b45", "#33452a"],
  },
  diverging: {
    anomaly: ["#7a3b12", "#c07a3f", "#eee6d8", "#7fa8b8", "#1f5c86"],
  },
  categorical: {
    landCover: ["#4f7a3a", "#9ab558", "#d8c98a", "#b0793f", "#8a8f8a", "#3f6d8c"],
  },
  nodata: "#d9d6cc",
} as const;

export const boundaryAttributionText = attribution.boundaries;
