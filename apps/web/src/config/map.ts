import type { StyleSpecification } from "maplibre-gl";

export type BasemapId = "satellite" | "topo" | "streets";

export interface BasemapOption {
  id: BasemapId;
  label: string;
  shortLabel: string;
  tiles: string[];
  tileSize: number;
  maxzoom: number;
  attribution: string;
  licenseLabel: string;
  description: string;
  isImagery: boolean;
}

const CUSTOM_OSM_TILE_URL = import.meta.env.VITE_MAP_TILE_URL;

export const BASEMAP_OPTIONS: Record<BasemapId, BasemapOption> = {
  satellite: {
    id: "satellite",
    label: "Sentinel-2 Cloudless",
    shortLabel: "Satellite",
    tiles: [
      "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg",
    ],
    tileSize: 256,
    maxzoom: 13,
    attribution:
      "Sentinel-2 cloudless - https://s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2024)",
    licenseLabel: "Annual mosaic · CC BY-NC-SA 4.0 (non-commercial)",
    description:
      "Background annual satellite mosaic for spatial context only — not an analysis-time monitoring observation.",
    isImagery: true,
  },
  topo: {
    id: "topo",
    label: "OpenTopoMap",
    shortLabel: "Topo",
    tiles: [
      "https://a.tile.opentopomap.org/{z}/{x}/{y}.png",
      "https://b.tile.opentopomap.org/{z}/{x}/{y}.png",
      "https://c.tile.opentopomap.org/{z}/{x}/{y}.png",
    ],
    tileSize: 256,
    maxzoom: 17,
    attribution:
      "Map data: © OpenStreetMap contributors, SRTM | Map style: © OpenTopoMap (CC-BY-SA)",
    licenseLabel: "Elevation & contours · CC-BY-SA 3.0",
    description: "Topographic map with SRTM elevation contours and coastal hydrology.",
    isImagery: false,
  },
  streets: {
    id: "streets",
    label: "OpenStreetMap",
    shortLabel: "Streets",
    tiles: [CUSTOM_OSM_TILE_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    tileSize: 256,
    maxzoom: 19,
    attribution: "© OpenStreetMap contributors",
    licenseLabel: "Cartographic map · ODbL",
    description: "Standard OpenStreetMap road, settlement, and administrative reference layer.",
    isImagery: false,
  },
};

export const BASEMAP_ORDER: BasemapId[] = ["satellite", "topo", "streets"];

export const MAP_CONFIG = {
  /** Default basemap: key-free Copernicus Sentinel-2 cloudless annual mosaic (EOX, CC BY-NC-SA 4.0). */
  defaultBasemap: (CUSTOM_OSM_TILE_URL ? "streets" : "satellite") as BasemapId,
  /** Replaceable open raster basemap configuration (preserved for backwards compatibility). */
  tileUrlTemplate:
    CUSTOM_OSM_TILE_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
  attribution: "© OpenStreetMap contributors",
  /** Default view centered on India's coastal mangrove belt (Sundarbans / Bay of Bengal). */
  defaultCenter: [82.0, 19.5] as [number, number],
  defaultZoom: 4.2,
};

export function getBasemapLayerId(id: BasemapId): string {
  return `basemap-${id}-layer`;
}

/**
 * Single multi-source style containing all three legally usable, key-free basemaps.
 * Switching basemaps toggles layer visibility instantaneously without reloading the
 * MapLibre style or disturbing polygon boundaries, analytical rasters, or markers.
 */
export function buildBasemapStyle(
  initialBasemap: BasemapId = MAP_CONFIG.defaultBasemap
): StyleSpecification {
  const sources: StyleSpecification["sources"] = {};
  const layers: StyleSpecification["layers"] = [
    {
      id: "observatory-ocean-bg",
      type: "background",
      paint: {
        "background-color": "#07151a",
      },
    },
  ];

  for (const id of BASEMAP_ORDER) {
    const opt = BASEMAP_OPTIONS[id];
    sources[`basemap-${id}`] = {
      type: "raster",
      tiles: opt.tiles,
      tileSize: opt.tileSize,
      maxzoom: opt.maxzoom,
      attribution: opt.attribution,
    };
    layers.push({
      id: getBasemapLayerId(id),
      type: "raster",
      source: `basemap-${id}`,
      minzoom: 0,
      maxzoom: 22,
      layout: {
        visibility: id === initialBasemap ? "visible" : "none",
      },
    });
  }

  return {
    version: 8,
    sources,
    layers,
  };
}
