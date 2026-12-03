"use client";

import "maplibre-gl/dist/maplibre-gl.css";
import type { GeoJSONSource, Map as MapLibreMap, MapLayerMouseEvent } from "maplibre-gl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  boundsOf,
  fetchAdminAreas,
  type AdminAreaCollection,
  type AdminAreaProperties,
  type AdministrativeLevel,
  type GeoJsonGeometry,
  GeoApiError,
} from "@/lib/geo";
import { administrativeStyle, attribution, basemapStyle, ramps } from "@/lib/map-style";

type MapStatus = "loading" | "ready" | "error";
type Collections = Partial<Record<AdministrativeLevel, AdminAreaCollection>>;
type SelectedArea = { properties: AdminAreaProperties; geometry: GeoJsonGeometry };

export type AdminBoundaryMapProps = {
  countyCode: string;
  levels: AdministrativeLevel[];
  center: [number, number];
  zoom: number;
  ariaLabel: string;
  className?: string;
  heightClass?: string;
  initialLevels?: Partial<Record<AdministrativeLevel, boolean>>;
};

const LEVEL_TITLES: Record<AdministrativeLevel, string> = {
  county: "County",
  constituency: "Constituency",
  sub_county: "Sub-county",
  ward: "Ward",
};

const EMPTY_COLLECTION = { type: "FeatureCollection" as const, features: [] as never[] };

/**
 * Reusable administrative boundary map.
 *
 * The component owns no geography: it requests validated boundaries from the
 * server route, draws only what came back, and reports a visible error when the
 * database has none. Adding a county or a level is configuration.
 */
export function AdminBoundaryMap({
  countyCode,
  levels,
  center,
  zoom,
  ariaLabel,
  className,
  heightClass = "h-[380px] w-full md:h-[480px]",
  initialLevels,
}: AdminBoundaryMapProps) {
  const container = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const [status, setStatus] = useState<MapStatus>("loading");
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [collections, setCollections] = useState<Collections>({});
  const [selected, setSelected] = useState<SelectedArea | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [visible, setVisible] = useState<Record<AdministrativeLevel, boolean>>({
    county: true,
    constituency: initialLevels?.constituency ?? true,
    sub_county: initialLevels?.sub_county ?? false,
    ward: initialLevels?.ward ?? true,
  });

  const levelKey = levels.join(",");
  const levelList = useMemo(
    () => levelKey.split(",").filter(Boolean) as AdministrativeLevel[],
    [levelKey],
  );
  const view = useRef({ center, zoom, levels: levelList });
  view.current = { center, zoom, levels: levelList };

  // The map is created after an async `import("maplibre-gl")`, so a collection
  // can be fetched before its source exists. The ref keeps the latest data
  // available to the map's `load` handler; without it the sources were created
  // holding EMPTY_COLLECTION and never filled, so no boundary was ever drawn.
  const collectionsRef = useRef<Collections>({});
  collectionsRef.current = collections;

  // Same race for layout: the map does not exist when this effect first runs,
  // so a level that starts hidden (initialLevels) must be applied on `load`.
  const visibleRef = useRef(visible);
  visibleRef.current = visible;

  const applyVisibility = useCallback((map: MapLibreMap) => {
    const mapping: Array<[AdministrativeLevel, string[]]> = [
      ["county", ["county-line"]],
      ["constituency", ["constituencies-line"]],
      ["ward", ["wards-fill", "wards-line"]],
    ];
    for (const [level, layerIds] of mapping) {
      for (const layerId of layerIds) {
        if (!map.getLayer(layerId)) continue;
        map.setLayoutProperty(layerId, "visibility", visibleRef.current[level] ? "visible" : "none");
      }
    }
  }, []);

  const applyCollections = useCallback((map: MapLibreMap) => {
    for (const level of view.current.levels) {
      const source = map.getSource(`${level}-source`) as GeoJSONSource | undefined;
      const collection = collectionsRef.current[level];
      if (source && collection) {
        source.setData(collection as unknown as GeoJSON.GeoJSON);
      }
    }
    const wardBounds = collectionsRef.current.ward ? boundsOf(collectionsRef.current.ward) : null;
    if (wardBounds) map.fitBounds(wardBounds, { padding: 28, duration: 0 });
  }, []);

  // -- data ---------------------------------------------------------------
  useEffect(() => {
    const controller = new AbortController();
    setStatus("loading");
    setError(null);

    void (async () => {
      try {
        const loaded = await Promise.all(
          levelList.map((level) => fetchAdminAreas(level, countyCode, controller.signal)),
        );
        if (controller.signal.aborted) return;
        const next: Collections = {};
        for (const collection of loaded) next[collection.meta.level] = collection;
        setCollections(next);
        setStatus("ready");
      } catch (cause) {
        if (controller.signal.aborted) return;
        const apiError = cause instanceof GeoApiError ? cause : null;
        setError({
          code: apiError?.code ?? "unknown_error",
          message:
            apiError?.message ??
            "The geographic data could not be loaded. No boundary is displayed rather than showing placeholder geography.",
        });
        setStatus("error");
      }
    })();

    return () => controller.abort();
  }, [countyCode, levelKey, levelList, attempt]);

  // -- map initialisation (once per successful load) ----------------------
  useEffect(() => {
    if (status !== "ready" || !container.current || mapRef.current) return;
    let cancelled = false;
    let observer: ResizeObserver | undefined;

    void (async () => {
      const maplibregl = await import("maplibre-gl");
      if (cancelled || !container.current) return;

      // MapLibre 6 ships its tile worker as a separate ES module. Next.js does
      // not infer its bundled URL, so point MapLibre at the emitted asset.
      maplibregl.setWorkerUrl(
        new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString(),
      );

      const map = new maplibregl.Map({
        container: container.current,
        style: basemapStyle(),
        center: view.current.center,
        zoom: view.current.zoom,
        attributionControl: { compact: true },
      });
      mapRef.current = map;
      map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
      map.addControl(new maplibregl.ScaleControl({ unit: "metric", maxWidth: 110 }), "bottom-left");

      map.on("load", () => {
        if (cancelled) return;
        for (const level of view.current.levels) {
          map.addSource(`${level}-source`, { type: "geojson", data: EMPTY_COLLECTION });
          if (level === "ward") {
            map.addLayer({
              id: "wards-fill",
              type: "fill",
              source: "ward-source",
              paint: {
                "fill-color": administrativeStyle.ward.fill,
                "fill-opacity": administrativeStyle.ward.fillOpacity,
              },
            });
            map.addLayer({
              id: "wards-line",
              type: "line",
              source: "ward-source",
              paint: {
                "line-color": administrativeStyle.ward.line,
                "line-width": administrativeStyle.ward.width,
              },
            });
          }
          if (level === "constituency") {
            map.addLayer({
              id: "constituencies-line",
              type: "line",
              source: "constituency-source",
              paint: {
                "line-color": administrativeStyle.constituency.line,
                "line-width": administrativeStyle.constituency.width,
                "line-dasharray": administrativeStyle.constituency.dasharray ?? [1],
              },
            });
          }
          if (level === "county") {
            map.addLayer({
              id: "county-line",
              type: "line",
              source: "county-source",
              paint: {
                "line-color": administrativeStyle.county.line,
                "line-width": administrativeStyle.county.width,
              },
            });
          }
        }

        map.addSource("selected-source", { type: "geojson", data: EMPTY_COLLECTION });
        map.addLayer({
          id: "selected-line",
          type: "line",
          source: "selected-source",
          paint: {
            "line-color": administrativeStyle.ward.selectedLine,
            "line-width": 2.6,
          },
        });
        // Data may already have arrived while the module was importing.
        applyCollections(map);
        // Layout may also have been set before the layers existed.
        applyVisibility(map);
        map.triggerRepaint();

        for (const layer of ["wards-fill", "constituencies-line", "county-line"]) {
          map.on("click", layer, (event: MapLayerMouseEvent) => {
            const feature = event.features?.[0];
            if (!feature || !feature.geometry) return;
            setSelected({
              properties: feature.properties as AdminAreaProperties,
              geometry: feature.geometry as GeoJsonGeometry,
            });
          });
          map.on("mouseenter", layer, () => {
            map.getCanvas().style.cursor = "pointer";
          });
          map.on("mouseleave", layer, () => {
            map.getCanvas().style.cursor = "";
          });
        }
      });

      observer = new ResizeObserver(() => map.resize());
      if (container.current) observer.observe(container.current);
    })();

    return () => {
      cancelled = true;
      observer?.disconnect();
      const map = mapRef.current;
      mapRef.current = null;
      map?.remove();
    };
  }, [status, attempt]);

  // -- push data into the sources ----------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (map.loaded()) applyCollections(map);
    else map.once("load", () => applyCollections(map));
  }, [collections, applyCollections]);

  // -- selection highlight ------------------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      const source = map.getSource("selected-source") as GeoJSONSource | undefined;
      if (!source) return;
      source.setData(
        selected
          ? ({
              type: "FeatureCollection",
              features: [
                {
                  type: "Feature",
                  properties: { name: selected.properties.name },
                  geometry: selected.geometry,
                },
              ],
            } as unknown as GeoJSON.GeoJSON)
          : (EMPTY_COLLECTION as unknown as GeoJSON.GeoJSON),
      );
    };
    if (map.loaded()) apply();
    else map.once("load", apply);
  }, [selected]);

  // -- layer visibility ---------------------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (map) applyVisibility(map);
  }, [visible, applyVisibility]);

  const retry = useCallback(() => {
    mapRef.current?.remove();
    mapRef.current = null;
    setSelected(null);
    setCollections({});
    setAttempt((value) => value + 1);
  }, []);

  const toggle = useCallback((level: AdministrativeLevel) => {
    setVisible((current) => ({ ...current, [level]: !current[level] }));
  }, []);

  return (
    <div className={className}>
      <div className="relative">
        <div ref={container} role="application" aria-label={ariaLabel} className={heightClass} />

        {status === "loading" && (
          <div
            className="absolute inset-0 flex items-center justify-center bg-paper-raised/90"
            role="status"
            aria-live="polite"
          >
            <p className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink-soft">
              Loading validated boundaries…
            </p>
          </div>
        )}

        {status === "error" && (
          <div className="absolute inset-0 flex items-center justify-center bg-paper-raised/95 p-6" role="alert">
            <div className="max-w-sm text-center">
              <p className="data-label">Boundaries unavailable</p>
              <p className="mt-2 text-[13px] leading-relaxed text-ink-soft">{error?.message}</p>
              <p className="mt-2 font-mono text-[10.5px] uppercase tracking-[0.08em] text-ink-faint">
                {error?.code}
              </p>
              <button
                type="button"
                onClick={retry}
                className="mt-4 border border-rule-strong px-3 py-1.5 font-mono text-[10.5px] uppercase tracking-[0.1em] text-ink hover:bg-wash"
              >
                Retry
              </button>
            </div>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-rule px-4 py-2.5">
        <div className="flex flex-wrap gap-x-4 gap-y-1" role="group" aria-label="Administrative layers">
          {levelList.map((level) => (
            <label
              key={level}
              className="flex cursor-pointer items-center gap-1.5 font-mono text-[10.5px] uppercase tracking-[0.06em] text-ink-soft"
            >
              <input
                type="checkbox"
                checked={visible[level]}
                onChange={() => toggle(level)}
                className="h-3 w-3"
                style={{ accentColor: administrativeStyle.county.line }}
              />
              {LEVEL_TITLES[level]}
              <span className="text-ink-faint">({collections[level]?.features.length ?? 0})</span>
            </label>
          ))}
        </div>
        <span className="ml-auto font-mono text-[10px] text-ink-faint">EPSG:4326 · MapLibre GL JS</span>
      </div>

      {selected && (
        <div className="border-t border-rule bg-wash/40 px-4 py-3" aria-live="polite">
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-[13.5px] font-medium text-ink">{selected.properties.name}</p>
              <p className="mt-0.5 font-mono text-[10.5px] uppercase tracking-[0.08em] text-ink-faint">
                {LEVEL_TITLES[selected.properties.level] ?? selected.properties.level}
                {selected.properties.code ? ` · code ${selected.properties.code}` : ""}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-faint underline-offset-2 hover:underline"
            >
              Clear
            </button>
          </div>
          <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 font-mono text-[10.5px] text-ink-soft sm:grid-cols-3">
            <div>
              <dt className="text-ink-faint">Area (EPSG:32737)</dt>
              <dd>
                {selected.properties.area_km2 === null
                  ? "not recorded"
                  : `${selected.properties.area_km2.toFixed(2)} km²`}
              </dd>
            </div>
            <div>
              <dt className="text-ink-faint">Inside parent</dt>
              <dd>
                {selected.properties.overlap_share === null
                  ? "—"
                  : `${selected.properties.overlap_share.toFixed(1)}%`}
              </dd>
            </div>
            <div>
              <dt className="text-ink-faint">Source id</dt>
              <dd className="truncate">{selected.properties.external_id ?? "—"}</dd>
            </div>
          </dl>
          <p className="mt-2 text-[11.5px] leading-relaxed text-ink-faint">
            Area is measured in UTM 37S. A share below 100% means the source&apos;s ward and constituency
            outlines disagree; the parent is assigned by majority area and the ambiguity is recorded.
          </p>
        </div>
      )}

      <details className="border-t border-rule px-4 py-2.5">
        <summary className="cursor-pointer font-mono text-[10.5px] uppercase tracking-[0.08em] text-ink-soft">
          Legend, sources and limits
        </summary>
        <div className="mt-2 grid gap-3 sm:grid-cols-2">
          <ul className="space-y-1.5 text-[11.5px] text-ink-soft">
            <li className="flex items-center gap-2">
              <span
                aria-hidden
                className="inline-block h-0 w-6 border-t-2"
                style={{ borderColor: administrativeStyle.county.line }}
              />
              County boundary
            </li>
            <li className="flex items-center gap-2">
              <span
                aria-hidden
                className="inline-block h-0 w-6 border-t-2 border-dashed"
                style={{ borderColor: administrativeStyle.constituency.line }}
              />
              Constituency boundary (source ADM2)
            </li>
            <li className="flex items-center gap-2">
              <span
                aria-hidden
                className="inline-block h-3 w-6 border"
                style={{
                  borderColor: administrativeStyle.ward.line,
                  backgroundColor: ramps.sequential.rainfall[1],
                  opacity: 0.8,
                }}
              />
              Ward boundary (source ADM3)
            </li>
          </ul>
          <div className="space-y-1 text-[11.5px] leading-relaxed text-ink-faint">
            <p>{attribution.boundaries}</p>
            <p>{attribution.basemap}</p>
            <p>
              Displayed geometry is a 60 m generalised derivative; area and any future statistic use the
              unmodified analytical geometry.
            </p>
            <p>No climate or environmental layer is drawn: none has been published.</p>
          </div>
        </div>
      </details>
    </div>
  );
}
