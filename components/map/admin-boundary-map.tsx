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

export type MapMarker = {
  id: string;
  label: string;
  detail?: string;
  latitude: number;
  longitude: number;
};

export type AdminBoundaryMapProps = {
  countyCode: string;
  levels: AdministrativeLevel[];
  center: [number, number];
  zoom: number;
  ariaLabel: string;
  className?: string;
  heightClass?: string;
  initialLevels?: Partial<Record<AdministrativeLevel, boolean>>;
  markers?: MapMarker[];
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
  markers = [],
}: AdminBoundaryMapProps) {
  const container = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const [status, setStatus] = useState<MapStatus>("loading");
  const [mapReady, setMapReady] = useState(false);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [collections, setCollections] = useState<Collections>({});
  const [selected, setSelected] = useState<SelectedArea | null>(null);
  const [selectedMarker, setSelectedMarker] = useState<MapMarker | null>(null);
  const [opacity, setOpacity] = useState<number>(administrativeStyle.ward.fillOpacity);
  const [searchText, setSearchText] = useState("");
  const [searchError, setSearchError] = useState<string | null>(null);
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

  // Boundary sources are added on `style.load`, not on `load`: `load` waits for
  // every basemap tile, so one slow tile server can otherwise prevent the
  // administrative layers from ever being created.
  const layersReadyRef = useRef(false);

  // Same race for layout: the map does not exist when this effect first runs,
  // so a level that starts hidden (initialLevels) must be applied on `load`.
  const visibleRef = useRef(visible);
  visibleRef.current = visible;

  const markersRef = useRef(markers);
  markersRef.current = markers;
  const opacityRef = useRef(opacity);
  opacityRef.current = opacity;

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
  // A hosted deployment can answer 503 while the API's database pool is still
  // opening. Retrying here keeps a cold start from leaving the map empty; the
  // basemap itself is independent and is created on mount below.
  useEffect(() => {
    const controller = new AbortController();
    setStatus("loading");
    setError(null);

    void (async () => {
      const maxAttempts = 3;
      for (let attemptIndex = 0; attemptIndex < maxAttempts; attemptIndex += 1) {
        try {
          const loaded = await Promise.all(
            levelList.map((level) => fetchAdminAreas(level, countyCode, controller.signal)),
          );
          if (controller.signal.aborted) return;
          const next: Collections = {};
          for (const collection of loaded) next[collection.meta.level] = collection;
          setCollections(next);
          setStatus("ready");
          return;
        } catch (cause) {
          if (controller.signal.aborted) return;
          if (attemptIndex < maxAttempts - 1) {
            await new Promise((resolve) => setTimeout(resolve, 1500 * (attemptIndex + 1)));
            if (controller.signal.aborted) return;
            continue;
          }
          const apiError = cause instanceof GeoApiError ? cause : null;
          setError({
            code: apiError?.code ?? "unknown_error",
            message:
              apiError?.message ??
              "The geographic data could not be loaded. No boundary is displayed rather than showing placeholder geography.",
          });
          setStatus("error");
        }
      }
    })();

    return () => controller.abort();
  }, [countyCode, levelKey, levelList, attempt]);

  // -- map initialisation (independent of boundary availability) ----------
  useEffect(() => {
    if (!container.current || mapRef.current) return;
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

      const setMarkerData = (map: MapLibreMap) => {
        const source = map.getSource("monitoring-source") as GeoJSONSource | undefined;
        if (!source) return;
        source.setData({
          type: "FeatureCollection",
          features: markersRef.current
            .filter((marker) => Number.isFinite(marker.latitude) && Number.isFinite(marker.longitude))
            .map((marker) => ({
              type: "Feature" as const,
              properties: {
                id: marker.id,
                label: marker.label,
                detail: marker.detail ?? "",
                latitude: marker.latitude,
                longitude: marker.longitude,
              },
              geometry: { type: "Point" as const, coordinates: [marker.longitude, marker.latitude] },
            })),
        } as unknown as GeoJSON.GeoJSON);
      };

      const addBoundaryLayers = () => {
        if (cancelled || layersReadyRef.current) return;
        layersReadyRef.current = true;
        setMapReady(true);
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

        map.addSource("monitoring-source", {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
        map.addLayer({
          id: "monitoring-points",
          type: "circle",
          source: "monitoring-source",
          paint: {
            "circle-radius": 6,
            "circle-color": "#9a5a12",
            "circle-stroke-color": "#fdfcf9",
            "circle-stroke-width": 2,
          },
        });
        map.on("click", "monitoring-points", (event: MapLayerMouseEvent) => {
          const feature = event.features?.[0];
          if (!feature) return;
          const properties = feature.properties as { id?: string; label?: string; detail?: string; latitude?: number; longitude?: number };
          if (!properties.id || properties.latitude === undefined || properties.longitude === undefined) return;
          setSelectedMarker({
            id: properties.id,
            label: properties.label ?? "Monitoring point",
            detail: properties.detail,
            latitude: Number(properties.latitude),
            longitude: Number(properties.longitude),
          });
        });
        map.on("mouseenter", "monitoring-points", () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", "monitoring-points", () => {
          map.getCanvas().style.cursor = "";
        });
        // Data may already have arrived while the module was importing.
        applyCollections(map);
        setMarkerData(map);
        // Layout may also have been set before the layers existed.
        applyVisibility(map);
        if (map.getLayer("wards-fill")) {
          map.setPaintProperty("wards-fill", "fill-opacity", opacityRef.current);
        }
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
      };

      // `style.load` can fire before this handler is attached on a fast cache
      // hit, so use the current style state as well.
      if (map.isStyleLoaded()) addBoundaryLayers();
      else map.once("style.load", addBoundaryLayers);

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
  }, []);

  // -- push data into the sources ----------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (layersReadyRef.current) applyCollections(map);
    else map.once("style.load", () => applyCollections(map));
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
    if (layersReadyRef.current) apply();
    else map.once("style.load", apply);
  }, [selected]);

  // -- layer visibility ---------------------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (map) applyVisibility(map);
  }, [visible, applyVisibility]);

  // -- opacity ------------------------------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.getLayer("wards-fill")) return;
    map.setPaintProperty("wards-fill", "fill-opacity", opacity);
  }, [opacity]);

  // -- monitoring points --------------------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const source = map.getSource("monitoring-source") as GeoJSONSource | undefined;
    if (!source) return;
    source.setData({
      type: "FeatureCollection",
      features: markers
        .filter((marker) => Number.isFinite(marker.latitude) && Number.isFinite(marker.longitude))
        .map((marker) => ({
          type: "Feature" as const,
          properties: {
            id: marker.id,
            label: marker.label,
            detail: marker.detail ?? "",
            latitude: marker.latitude,
            longitude: marker.longitude,
          },
          geometry: { type: "Point" as const, coordinates: [marker.longitude, marker.latitude] },
        })),
    } as unknown as GeoJSON.GeoJSON);
  }, [markers]);

  const retry = useCallback(() => {
    setSelected(null);
    setAttempt((value) => value + 1);
  }, []);

  const toggle = useCallback((level: AdministrativeLevel) => {
    setVisible((current) => ({ ...current, [level]: !current[level] }));
  }, []);

  const searchBoundary = useCallback(
    (event: React.FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const text = searchText.trim().toLowerCase();
      if (text.length < 2) {
        setSearchError("Enter at least two characters of a boundary name.");
        return;
      }
      const match = Object.values(collections)
        .flatMap((collection) => collection?.features ?? [])
        .find((feature) =>
          [feature.properties.name, feature.properties.display_name, feature.properties.official_name]
            .filter(Boolean)
            .some((name) => String(name).toLowerCase().includes(text)),
        );
      if (!match) {
        setSearchError(`No loaded boundary matches “${searchText.trim()}”. Try a ward, constituency or county name.`);
        return;
      }
      setSearchError(null);
      setSelectedMarker(null);
      setSelected({ properties: match.properties, geometry: match.geometry });
      const source = collections[match.properties.level];
      const bounds = source ? boundsOf({ ...source, features: [match] }) : null;
      const map = mapRef.current;
      if (map && bounds) map.fitBounds(bounds, { padding: 60, maxZoom: 13, duration: 700 });
    },
    [collections, searchText],
  );

  return (
    <div className={className}>
      <div className="relative">
        <div ref={container} role="application" aria-label={ariaLabel} className={heightClass} />

        {!mapReady && (
          <div
            className="absolute inset-0 flex items-center justify-center bg-paper-raised/70"
            role="status"
            aria-live="polite"
          >
            <p className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink-soft">
              Loading map…
            </p>
          </div>
        )}

        {mapReady && status === "loading" && (
          <div className="pointer-events-none absolute inset-x-0 top-0 bg-paper-raised/90 px-3 py-1.5">
            <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-soft">
              Loading validated boundaries…
            </p>
          </div>
        )}

        {status === "error" && (
          <div
            className="absolute inset-x-0 top-0 flex flex-wrap items-center gap-x-3 gap-y-1 bg-paper-raised/95 px-3 py-2"
            role="alert"
          >
            <p className="text-[11.5px] leading-snug text-ink-soft">
              <span className="font-medium text-ink">Boundaries unavailable.</span> {error?.message}
            </p>
            <button
              type="button"
              onClick={retry}
              className="border border-rule-strong px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.1em] text-ink hover:bg-wash"
            >
              Retry
            </button>
          </div>
        )}
      </div>

      <div className="space-y-2 border-t border-rule px-4 py-2.5">
        <div className="flex flex-wrap items-end gap-3">
          <form onSubmit={searchBoundary} className="flex min-w-[220px] flex-1 items-end gap-2">
            <label className="min-w-0 flex-1">
              <span className="data-label block">Find a boundary</span>
              <input
                type="search"
                value={searchText}
                onChange={(event) => setSearchText(event.target.value)}
                placeholder="Ward, constituency or county"
                className="field mt-1 w-full"
              />
            </label>
            <button type="submit" className="btn">Find</button>
          </form>
          <label className="flex items-center gap-2 text-[10.5px] text-ink-soft">
            <span className="font-mono uppercase tracking-[0.08em] text-ink-faint">Ward fill</span>
            <input
              type="range"
              min={0}
              max={0.8}
              step={0.05}
              value={opacity}
              onChange={(event) => setOpacity(Number(event.target.value))}
              aria-label="Ward fill opacity"
              className="w-24 accent-[var(--brand)]"
            />
            <span className="w-8 font-mono text-[10px] text-ink-faint">{Math.round(opacity * 100)}%</span>
          </label>
        </div>
        {searchError ? <p className="text-[11px] text-warning" role="status">{searchError}</p> : null}
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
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
        <span className="ml-auto font-mono text-[10px] text-ink-faint">
          EPSG:4326 · {markers.length} monitoring point(s) · MapLibre GL JS
        </span>
        </div>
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

      {selectedMarker ? (
        <div className="border-t border-rule bg-wash/40 px-4 py-3" aria-live="polite">
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-[13.5px] font-medium text-ink">{selectedMarker.label}</p>
              <p className="mt-0.5 font-mono text-[10.5px] uppercase tracking-[0.08em] text-ink-faint">
                Forecast monitoring point · {selectedMarker.latitude.toFixed(3)}, {selectedMarker.longitude.toFixed(3)}
              </p>
              {selectedMarker.detail ? <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{selectedMarker.detail}</p> : null}
            </div>
            <button
              type="button"
              onClick={() => setSelectedMarker(null)}
              className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-faint underline-offset-2 hover:underline"
            >
              Clear
            </button>
          </div>
          <p className="mt-2 text-[11.5px] leading-relaxed text-ink-faint">
            A marker is a model forecast at a constituency centroid. It is not a ward boundary measurement and not a station observation.
          </p>
        </div>
      ) : null}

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
