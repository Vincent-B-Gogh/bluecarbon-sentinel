import maplibregl from "maplibre-gl";
import { Compass, Globe, LocateFixed, MapPin } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  BASEMAP_OPTIONS,
  BASEMAP_ORDER,
  buildBasemapStyle,
  getBasemapLayerId,
  MAP_CONFIG,
  type BasemapId,
} from "../config/map";
import type {
  BoundaryGeometry,
  FieldReferenceRecord,
  Project,
  ProjectBoundary,
  SampleTargetFeature,
} from "../types/api";

export interface BoundaryLayerItem {
  projectId: string;
  projectName: string;
  boundary: ProjectBoundary;
}

export interface RasterOverlayConfig {
  url: string;
  coordinates: [number, number][];
}

interface ProjectMapProps {
  projects: Project[];
  boundaries?: BoundaryLayerItem[];
  rasterOverlay?: RasterOverlayConfig | null;
  rasterOpacity?: number;
  rasterResolutionLabel?: string | null;
  sampleTargets?: SampleTargetFeature[];
  showSampleTargets?: boolean;
  fieldObservations?: FieldReferenceRecord[];
  showFieldObservations?: boolean;
  onSelectSampleTarget?: (sample: SampleTargetFeature) => void;
  onSelectObservation?: (obs: FieldReferenceRecord) => void;
  heightClassName?: string;
  onSelectProject?: (projectId: string) => void;
  initialBasemap?: BasemapId;
}

const RASTER_SOURCE_ID = "ecowatch-raster-source";
const RASTER_LAYER_ID = "ecowatch-raster-layer";
const BOUNDARY_SOURCE_ID = "project-boundaries-source";
const BOUNDARY_FILL_LAYER_ID = "project-boundaries-fill";
const BOUNDARY_CASING_LAYER_ID = "project-boundaries-casing";
const BOUNDARY_LINE_LAYER_ID = "project-boundaries-outline";

const STRATUM_COLORS: Record<string, string> = {
  AGREEMENT_MANGROVE: "#10b981",
  UNET_MANGROVE_ONLY: "#0ea5e9",
  GMW_MANGROVE_ONLY: "#f43f5e",
  MANGROVE_BOUNDARY: "#f59e0b",
  NON_MANGROVE_CONTROL: "#94a3b8",
};

const OBS_STATUS_COLORS: Record<string, string> = {
  UNREVIEWED: "#f59e0b",
  ACCEPTED: "#10b981",
  REVIEWED_ELIGIBLE: "#10b981",
  REJECTED: "#f43f5e",
  REVIEWED_EXCLUDED: "#f43f5e",
};

function formatCoordPair(lat: number, lon: number): string {
  const latDir = lat >= 0 ? "N" : "S";
  const lonDir = lon >= 0 ? "E" : "W";
  return `${Math.abs(lat).toFixed(4)}° ${latDir}, ${Math.abs(lon).toFixed(4)}° ${lonDir}`;
}

function extendBoundsWithGeometry(
  bounds: maplibregl.LngLatBounds,
  geometry: BoundaryGeometry
): void {
  if (geometry.type === "Polygon") {
    for (const ring of geometry.coordinates as number[][][]) {
      for (const pos of ring) {
        bounds.extend([pos[0], pos[1]]);
      }
    }
  } else {
    for (const polygon of geometry.coordinates as number[][][][]) {
      for (const ring of polygon) {
        for (const pos of ring) {
          bounds.extend([pos[0], pos[1]]);
        }
      }
    }
  }
}

function buildFeatureCollection(boundaries: BoundaryLayerItem[]) {
  return {
    type: "FeatureCollection" as const,
    features: boundaries.map((item) => ({
      type: "Feature" as const,
      properties: {
        project_id: item.projectId,
        project_name: item.projectName,
        version: item.boundary.version,
        calculated_area_ha: item.boundary.calculated_area_ha,
      },
      geometry: item.boundary.geometry,
    })),
  };
}

export function ProjectMap({
  projects,
  boundaries = [],
  rasterOverlay = null,
  rasterOpacity = 0.85,
  rasterResolutionLabel = null,
  sampleTargets = [],
  showSampleTargets = true,
  fieldObservations = [],
  showFieldObservations = true,
  onSelectSampleTarget,
  onSelectObservation,
  heightClassName = "h-80",
  onSelectProject,
  initialBasemap,
}: ProjectMapProps) {
  // All React hooks are called unconditionally at the top level.
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const pinMarkersRef = useRef<maplibregl.Marker[]>([]);
  const styleReadyRef = useRef(false);
  const boundariesRef = useRef<BoundaryLayerItem[]>(boundaries);
  boundariesRef.current = boundaries;

  const [basemap, setBasemap] = useState<BasemapId>(
    initialBasemap ?? MAP_CONFIG.defaultBasemap
  );
  const [cursorCoords, setCursorCoords] = useState<{ lat: number; lon: number } | null>(
    null
  );
  const [tileWarning, setTileWarning] = useState(false);

  const mappedProjects = useMemo(
    () =>
      projects.filter(
        (p): p is Project & { latitude: number; longitude: number } =>
          p.latitude !== null && p.longitude !== null
      ),
    [projects]
  );

  const hasSpatialData = mappedProjects.length > 0 || boundaries.length > 0;
  const activeBasemapMeta = BASEMAP_OPTIONS[basemap];

  const handleZoomToStudyArea = useCallback(() => {
    const map = mapRef.current;
    if (!map) return;
    try {
      const bounds = new maplibregl.LngLatBounds();
      let hasBounds = false;
      for (const project of mappedProjects) {
        bounds.extend([project.longitude, project.latitude]);
        hasBounds = true;
      }
      for (const item of boundaries) {
        extendBoundsWithGeometry(bounds, item.boundary.geometry);
        hasBounds = true;
      }
      if (hasBounds) {
        if (boundaries.length > 0 || mappedProjects.length > 1) {
          map.fitBounds(bounds, { padding: 56, maxZoom: 14, duration: 450 });
        } else {
          map.flyTo({
            center: [mappedProjects[0].longitude, mappedProjects[0].latitude],
            zoom: 11,
            duration: 450,
          });
        }
      }
    } catch {
      // Ignore MapLibre errors in headless environments
    }
  }, [mappedProjects, boundaries]);

  // Initialize MapLibre instance once while spatial data is present
  useEffect(() => {
    const container = containerRef.current;
    if (!container || !hasSpatialData || mapRef.current) return;

    let map: maplibregl.Map | null = null;
    try {
      const initialCenter: [number, number] =
        mappedProjects.length === 1
          ? [mappedProjects[0].longitude, mappedProjects[0].latitude]
          : MAP_CONFIG.defaultCenter;

      map = new maplibregl.Map({
        container,
        style: buildBasemapStyle(basemap),
        center: initialCenter,
        zoom: mappedProjects.length === 1 ? 11 : MAP_CONFIG.defaultZoom,
        attributionControl: false,
      });

      map.addControl(
        new maplibregl.NavigationControl({ showCompass: true, visualizePitch: true }),
        "top-right"
      );
      map.addControl(
        new maplibregl.ScaleControl({ maxWidth: 112, unit: "metric" }),
        "bottom-left"
      );

      map.on("mousemove", (evt) => {
        setCursorCoords({ lat: evt.lngLat.lat, lon: evt.lngLat.lng });
      });
      map.on("mouseout", () => {
        setCursorCoords(null);
      });
      map.on("error", () => {
        setTileWarning(true);
      });

      mapRef.current = map;

      map.on("load", () => {
        if (!map) return;
        styleReadyRef.current = true;
        setTileWarning(false);

        if (!map.getSource(BOUNDARY_SOURCE_ID)) {
          map.addSource(BOUNDARY_SOURCE_ID, {
            type: "geojson",
            data: buildFeatureCollection(boundariesRef.current),
          });
          map.addLayer({
            id: BOUNDARY_FILL_LAYER_ID,
            type: "fill",
            source: BOUNDARY_SOURCE_ID,
            paint: {
              "fill-color": "#50D6BB",
              "fill-opacity": 0.12,
            },
          });
          // Dark casing keeps the teal AOI crisp over green mangrove imagery & contours
          map.addLayer({
            id: BOUNDARY_CASING_LAYER_ID,
            type: "line",
            source: BOUNDARY_SOURCE_ID,
            paint: {
              "line-color": "#07151A",
              "line-width": 4.5,
              "line-opacity": 0.72,
            },
          });
          map.addLayer({
            id: BOUNDARY_LINE_LAYER_ID,
            type: "line",
            source: BOUNDARY_SOURCE_ID,
            paint: {
              "line-color": "#50D6BB",
              "line-width": 2.25,
            },
          });
        }
      });
    } catch {
      // WebGL context may be unavailable in headless test environments
    }

    return () => {
      for (const marker of markersRef.current) marker.remove();
      markersRef.current = [];
      for (const marker of pinMarkersRef.current) marker.remove();
      pinMarkersRef.current = [];
      styleReadyRef.current = false;
      mapRef.current?.remove();
      mapRef.current = null;
    };
    // Intentionally tied to presence toggle so existing map instance is reused on data updates
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasSpatialData]);

  // Toggle active basemap visibility instantaneously without reloading the style
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !hasSpatialData) return;

    const applyVisibility = () => {
      try {
        for (const id of BASEMAP_ORDER) {
          const layerId = getBasemapLayerId(id);
          if (map.getLayer(layerId)) {
            map.setLayoutProperty(
              layerId,
              "visibility",
              id === basemap ? "visible" : "none"
            );
          }
        }
        setTileWarning(false);
      } catch {
        // Ignore MapLibre errors in headless environments
      }
    };

    if (styleReadyRef.current || map.isStyleLoaded()) {
      applyVisibility();
    } else {
      map.once("load", applyVisibility);
    }
  }, [basemap, hasSpatialData]);

  // Update GeoJSON source, point markers, and viewport bounds without recreating the map
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !hasSpatialData) return;

    for (const marker of markersRef.current) marker.remove();
    markersRef.current = [];

    try {
      const bounds = new maplibregl.LngLatBounds();
      let hasBounds = false;

      for (const project of mappedProjects) {
        const el = document.createElement("button");
        el.type = "button";
        el.setAttribute("data-marker-type", "SITE_REFERENCE");
        el.title = `${project.name} (${formatCoordPair(project.latitude, project.longitude)})`;
        el.className =
          "h-3.5 w-3.5 rounded-full border-2 border-[#EDF7F4] bg-[#E7B85B] shadow-[0_0_0_3px_rgba(7,21,26,0.75)] transition-transform hover:scale-125 focus:outline-none";

        if (onSelectProject) {
          el.addEventListener("click", () => onSelectProject(project.id));
        }

        const hasBoundaryForProject = boundaries.some((b) => b.projectId === project.id);
        const popup = new maplibregl.Popup({ offset: 14 }).setHTML(
          `<div style="font-size:11.5px;line-height:1.45;max-width:230px">
            <strong>${project.name.replace(/</g, "&lt;")}</strong><br/>
            <span style="font-family:monospace;color:#EDF7F4">${formatCoordPair(project.latitude, project.longitude)}</span><br/>
            <span style="color:#99AFAD">${
              hasBoundaryForProject
                ? "Approximate site-reference coordinate (separate from AOI polygon)"
                : "Reference point only (no boundary polygon uploaded)"
            }</span>
          </div>`
        );

        const marker = new maplibregl.Marker({ element: el })
          .setLngLat([project.longitude, project.latitude])
          .setPopup(popup)
          .addTo(map);
        markersRef.current.push(marker);
        bounds.extend([project.longitude, project.latitude]);
        hasBounds = true;
      }

      for (const item of boundaries) {
        extendBoundsWithGeometry(bounds, item.boundary.geometry);
        hasBounds = true;
      }

      const featureCollection = buildFeatureCollection(boundaries);
      if (styleReadyRef.current || map.isStyleLoaded()) {
        const source = map.getSource(BOUNDARY_SOURCE_ID) as
          | maplibregl.GeoJSONSource
          | undefined;
        if (source) {
          source.setData(featureCollection);
        }
      }

      if (hasBounds) {
        if (boundaries.length > 0 || mappedProjects.length > 1) {
          map.fitBounds(bounds, { padding: 56, maxZoom: 14, duration: 0 });
        } else if (mappedProjects.length === 1) {
          map.setCenter([mappedProjects[0].longitude, mappedProjects[0].latitude]);
          map.setZoom(11);
        }
      }
    } catch {
      // Ignore MapLibre errors in headless environments
    }
  }, [mappedProjects, boundaries, hasSpatialData, onSelectProject]);

  // Update optional Geo-referenced analytical raster overlay below boundary outline
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !hasSpatialData) return;

    const syncOverlay = () => {
      try {
        if (!rasterOverlay || rasterOverlay.coordinates.length !== 4) {
          if (map.getLayer(RASTER_LAYER_ID)) map.removeLayer(RASTER_LAYER_ID);
          if (map.getSource(RASTER_SOURCE_ID)) map.removeSource(RASTER_SOURCE_ID);
          if (map.getLayer(BOUNDARY_FILL_LAYER_ID)) {
            map.setPaintProperty(BOUNDARY_FILL_LAYER_ID, "fill-opacity", 0.12);
          }
          return;
        }

        const coords = rasterOverlay.coordinates as [
          [number, number],
          [number, number],
          [number, number],
          [number, number],
        ];
        const existingSource = map.getSource(RASTER_SOURCE_ID) as
          | maplibregl.ImageSource
          | undefined;

        if (existingSource) {
          existingSource.updateImage({
            url: rasterOverlay.url,
            coordinates: coords,
          });
        } else {
          map.addSource(RASTER_SOURCE_ID, {
            type: "image",
            url: rasterOverlay.url,
            coordinates: coords,
          });
          const beforeLayerId = map.getLayer(BOUNDARY_CASING_LAYER_ID)
            ? BOUNDARY_CASING_LAYER_ID
            : map.getLayer(BOUNDARY_LINE_LAYER_ID)
              ? BOUNDARY_LINE_LAYER_ID
              : undefined;
          map.addLayer(
            {
              id: RASTER_LAYER_ID,
              type: "raster",
              source: RASTER_SOURCE_ID,
              paint: {
                "raster-opacity": rasterOpacity,
                "raster-resampling": "nearest",
              },
            },
            beforeLayerId
          );
        }

        if (map.getLayer(RASTER_LAYER_ID)) {
          map.setPaintProperty(RASTER_LAYER_ID, "raster-opacity", rasterOpacity);
        }
        // Keep polygon fill minimal when inspecting analytical raster imagery underneath
        if (map.getLayer(BOUNDARY_FILL_LAYER_ID)) {
          map.setPaintProperty(BOUNDARY_FILL_LAYER_ID, "fill-opacity", 0.03);
        }
      } catch {
        // Ignore MapLibre errors in headless environments
      }
    };

    if (styleReadyRef.current || map.isStyleLoaded()) {
      syncOverlay();
    } else {
      map.once("load", syncOverlay);
    }
  }, [rasterOverlay, rasterOpacity, hasSpatialData]);

  // Render distinct SAMPLE_TARGET (diamond hollow) and FIELD_REFERENCE (solid circle) pins
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !hasSpatialData) return;

    for (const m of pinMarkersRef.current) m.remove();
    pinMarkersRef.current = [];

    try {
      if (showSampleTargets) {
        for (const st of sampleTargets) {
          const [lon, lat] = st.geometry.coordinates;
          const p = st.properties;
          const col = STRATUM_COLORS[p.sampling_stratum] ?? "#94a3b8";
          const el = document.createElement("button");
          el.type = "button";
          el.setAttribute("data-marker-type", "SAMPLE_TARGET");
          el.setAttribute(
            "aria-label",
            `Sample target ${p.sample_id} (${p.sampling_stratum})`
          );
          el.title = `SAMPLE_TARGET ${p.sample_id} — ${p.sampling_stratum}`;
          el.style.width = "11px";
          el.style.height = "11px";
          el.style.transform = "rotate(45deg)";
          el.style.border = `2px solid ${col}`;
          el.style.backgroundColor = "#07151A";
          el.style.boxShadow = "0 1px 4px rgba(0,0,0,0.65)";
          el.style.cursor = "pointer";
          if (onSelectSampleTarget) {
            el.addEventListener("click", () => onSelectSampleTarget(st));
          }
          const popup = new maplibregl.Popup({ offset: 12 }).setHTML(
            `<div style="font-size:11.5px;line-height:1.45;max-width:220px">
              <strong>[SAMPLE_TARGET] ${p.sample_id}</strong><br/>
              <span>Stratum: ${p.sampling_stratum}</span><br/>
              <span>U-Net: ${p.unet_predicted_class} · GMW: ${p.gmw_reference_class}</span><br/>
              <span>Conf: ${p.model_confidence_score_pct !== null ? `${p.model_confidence_score_pct.toFixed(1)}%` : "N/A"} · Priority: ${p.priority}</span><br/>
              <span style="color:#99AFAD">Proposed survey point (NOT ground truth)</span>
            </div>`
          );
          pinMarkersRef.current.push(
            new maplibregl.Marker({ element: el })
              .setLngLat([lon, lat])
              .setPopup(popup)
              .addTo(map)
          );
        }
      }

      if (showFieldObservations) {
        for (const obs of fieldObservations) {
          const col = OBS_STATUS_COLORS[obs.review_status] ?? "#f59e0b";
          const el = document.createElement("button");
          el.type = "button";
          el.setAttribute("data-marker-type", "FIELD_REFERENCE");
          el.setAttribute(
            "aria-label",
            `Field observation ${obs.observation_id} (${obs.review_status})`
          );
          el.title = `FIELD_REFERENCE ${obs.observation_id} — ${obs.review_status}`;
          el.style.width = "13px";
          el.style.height = "13px";
          el.style.borderRadius = "9999px";
          el.style.border = "2px solid #EDF7F4";
          el.style.backgroundColor = col;
          el.style.boxShadow = "0 1px 5px rgba(0,0,0,0.75)";
          el.style.cursor = "pointer";
          if (onSelectObservation) {
            el.addEventListener("click", () => onSelectObservation(obs));
          }
          const popup = new maplibregl.Popup({ offset: 12 }).setHTML(
            `<div style="font-size:11.5px;line-height:1.45;max-width:220px">
              <strong>[FIELD_REFERENCE] ${obs.observation_id}</strong><br/>
              <span>Class: ${obs.observed_habitat_class} (${obs.observation_method})</span><br/>
              <span>Status: ${obs.review_status} · Date: ${obs.observation_date}</span><br/>
              <span>Accuracy: ${obs.positional_accuracy_m !== null ? `${obs.positional_accuracy_m} m` : "unknown"}</span>
            </div>`
          );
          pinMarkersRef.current.push(
            new maplibregl.Marker({ element: el })
              .setLngLat([obs.longitude, obs.latitude])
              .setPopup(popup)
              .addTo(map)
          );
        }
      }
    } catch {
      // Ignore MapLibre errors in headless environments
    }
  }, [
    sampleTargets,
    showSampleTargets,
    fieldObservations,
    showFieldObservations,
    hasSpatialData,
    onSelectSampleTarget,
    onSelectObservation,
  ]);

  if (!hasSpatialData) {
    return (
      <div
        className={`flex flex-col items-center justify-center rounded-lg border border-dashed border-[#50D6BB]/25 bg-[#0A1D23]/70 p-8 text-center ${heightClassName}`}
      >
        <MapPin className="mb-2.5 h-7 w-7 text-[#687F80]" />
        <p className="text-sm font-medium text-[#EDF7F4]">
          No project boundary or coordinates recorded yet
        </p>
        <p className="mt-1 max-w-md text-xs leading-relaxed text-[#99AFAD]">
          Upload an RFC 7946 GeoJSON Polygon/MultiPolygon boundary or record WGS84 site coordinates
          to view project geography here. Boundaries are never fabricated.
        </p>
      </div>
    );
  }

  const headerSummary =
    boundaries.length > 0
      ? `${boundaries.length} AOI polygon${boundaries.length === 1 ? "" : "s"}${
          mappedProjects.length > 0 ? ` · ${mappedProjects.length} ref. point` : ""
        }`
      : `${mappedProjects.length} site coordinate${
          mappedProjects.length === 1 ? "" : "s"
        } (no boundary uploaded)`;

  const showSampleLegend = showSampleTargets && sampleTargets.length > 0;
  const showObsLegend = showFieldObservations && fieldObservations.length > 0;

  return (
    <div className="overflow-hidden rounded-lg border border-[#50D6BB]/20 bg-[#07151A] shadow-[0_14px_40px_rgba(0,0,0,0.42)]">
      {/* Slim Cartographic Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#50D6BB]/15 bg-[#0A1D23] px-3.5 py-2 text-[11px] text-[#99AFAD]">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 font-medium text-[#EDF7F4]">
            <Globe className="h-3.5 w-3.5 text-[#50D6BB]" />
            {headerSummary}
          </span>
          <span className="text-[#687F80]">·</span>
          <span className="text-[#99AFAD]">
            Basemap:{" "}
            <strong className="font-medium text-[#EDF7F4]">{activeBasemapMeta.label}</strong>
          </span>
          {rasterOverlay && rasterResolutionLabel && (
            <span className="rounded border border-[#A8D58B]/40 bg-[#A8D58B]/12 px-1.5 py-0.5 font-mono text-[10px] text-[#A8D58B]">
              Overlay: {rasterResolutionLabel}
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={handleZoomToStudyArea}
          className="inline-flex items-center gap-1.5 rounded border border-[#50D6BB]/25 bg-[#10252C] px-2.5 py-1 text-[11px] font-medium text-[#EDF7F4] transition-colors hover:border-[#50D6BB]/55 hover:bg-[#142F36] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#50D6BB]"
        >
          <LocateFixed className="h-3 w-3 text-[#50D6BB]" />
          Zoom to area
        </button>
      </div>

      {/* Dominant MapLibre Canvas with Overlaid Controls */}
      <div className="relative">
        <div
          ref={containerRef}
          data-testid="project-map-canvas"
          className={`w-full bg-[#07151A] ${heightClassName}`}
        />

        {/* Basemap Switcher (Top-Left Overlay) */}
        <div
          role="group"
          aria-label="Basemap layer selector"
          className="absolute left-3 top-3 z-10 inline-flex overflow-hidden rounded-md border border-[#50D6BB]/25 bg-[#07151A]/85 p-0.5 shadow-lg backdrop-blur-md"
        >
          {BASEMAP_ORDER.map((id) => {
            const opt = BASEMAP_OPTIONS[id];
            const active = basemap === id;
            return (
              <button
                key={id}
                type="button"
                aria-pressed={active}
                onClick={() => setBasemap(id)}
                title={opt.description}
                className={`rounded px-2.5 py-1 text-[11px] font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[#50D6BB] ${
                  active
                    ? "bg-[#50D6BB] text-[#07151A] shadow-sm"
                    : "text-[#99AFAD] hover:bg-[#142F36]/80 hover:text-[#EDF7F4]"
                }`}
              >
                {opt.shortLabel}
              </button>
            );
          })}
        </div>

        {/* Live Cursor Coordinates Readout (Bottom-Left above Attribution) */}
        {cursorCoords && (
          <div className="pointer-events-none absolute bottom-10 left-3 z-10 hidden items-center gap-1.5 rounded border border-[#50D6BB]/20 bg-[#07151A]/82 px-2 py-0.5 font-mono text-[10px] tabular-nums text-[#EDF7F4] backdrop-blur-sm sm:inline-flex">
            <Compass className="h-3 w-3 text-[#50D6BB]" />
            <span>{formatCoordPair(cursorCoords.lat, cursorCoords.lon)}</span>
            <span className="text-[#687F80]">WGS84</span>
          </div>
        )}

        {/* Compact Legend Overlay (Bottom-Right) */}
        <div className="pointer-events-none absolute bottom-3 right-3 z-10 hidden flex-wrap items-center gap-3 rounded-md border border-[#50D6BB]/20 bg-[#07151A]/82 px-2.5 py-1.5 text-[10px] text-[#EDF7F4] backdrop-blur-md sm:flex">
          {boundaries.length > 0 && (
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-3.5 rounded-[2px] border-[1.5px] border-[#50D6BB] bg-[#50D6BB]/20" />
              Provisional AOI
            </span>
          )}
          {mappedProjects.length > 0 && (
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full border border-[#EDF7F4] bg-[#E7B85B]" />
              Ref. Coordinate
            </span>
          )}
          {showSampleLegend && (
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-2 w-2 rotate-45 border border-[#50D6BB] bg-[#07151A]" />
              Sample Target
            </span>
          )}
          {showObsLegend && (
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full border border-[#EDF7F4] bg-[#10b981]" />
              Field Obs.
            </span>
          )}
        </div>

        {/* Tile load warning (non-blocking) */}
        {tileWarning && (
          <div className="absolute right-14 top-3 z-10 rounded border border-[#E7B85B]/45 bg-[#07151A]/90 px-2.5 py-1 text-[10px] text-[#E7B85B] backdrop-blur-md">
            Tile request issue — try switching basemap
          </div>
        )}
      </div>

      {/* Explicit Legal Attribution & Context Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#50D6BB]/12 bg-[#0A1D23]/95 px-3.5 py-1.5 text-[10px] leading-snug text-[#687F80]">
        <div className="min-w-0 truncate" title={activeBasemapMeta.attribution}>
          {activeBasemapMeta.attribution}
        </div>
        <div className="shrink-0 font-mono text-[#99AFAD]">
          {activeBasemapMeta.licenseLabel}
          {activeBasemapMeta.isImagery ? " · Context only (not run data)" : ""}
        </div>
      </div>
    </div>
  );
}
