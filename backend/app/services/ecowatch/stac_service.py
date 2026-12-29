"""STAC catalog discovery adapter for Sentinel-2 Level-2A acquisitions."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Protocol

from fastapi import HTTPException, status
from pystac_client import Client
from shapely.geometry import shape

from app.core.config import Settings
from app.schemas.ecowatch import AssetDescriptor, StacAcquisition

SUPPORTED_COLLECTION = "sentinel-2-l2a"
REQUIRED_ASSET_ROLES = ("red", "nir", "swir16", "scl")
OPTIONAL_ASSET_ROLES = (
    "blue",
    "green",
    "visual",
    "rededge1",
    "rededge2",
    "rededge3",
    "nir08",
    "swir22",
)

ASSET_ROLE_CANDIDATES: dict[str, tuple[str, ...]] = {
    "red": ("red", "B04"),
    "nir": ("nir", "B08"),
    "swir16": ("swir16", "B11"),
    "scl": ("scl", "SCL"),
    "blue": ("blue", "B02"),
    "green": ("green", "B03"),
    "rededge1": ("rededge1", "B05"),
    "rededge2": ("rededge2", "B06"),
    "rededge3": ("rededge3", "B07"),
    "nir08": ("nir08", "B8A"),
    "swir22": ("swir22", "B12"),
    "visual": ("visual",),
}

DEFAULT_RESOLUTION_BY_ROLE: dict[str, int] = {
    "red": 10,
    "nir": 10,
    "blue": 10,
    "green": 10,
    "visual": 10,
    "swir16": 20,
    "scl": 20,
    "rededge1": 20,
    "rededge2": 20,
    "rededge3": 20,
    "nir08": 20,
    "swir22": 20,
}


@dataclass(frozen=True)
class InternalAssetRef:
    """Internal asset reference holding source href (never serialized to public API)."""

    key: str
    band_role: str
    href: str
    resolution_m: int
    scale: float | None
    offset: float | None
    nodata: int | float | None


@dataclass(frozen=True)
class InternalAcquisition:
    """Internal STAC acquisition representation including resolved asset hrefs."""

    sanitized: StacAcquisition
    assets_by_role: dict[str, InternalAssetRef]


class StacProvider(Protocol):
    """Lightweight provider boundary so STAC catalogs remain swappable."""

    provider_name: str

    def search_acquisitions(
        self,
        boundary_geojson: dict[str, Any],
        start_date: date,
        end_date: date,
        max_cloud_cover: float,
        collection: str,
        limit: int,
    ) -> list[InternalAcquisition]: ...

    def get_acquisition_by_id(
        self,
        item_id: str,
        boundary_geojson: dict[str, Any],
        collection: str,
    ) -> InternalAcquisition: ...


def _parse_baseline_float(baseline: Any) -> float | None:
    if baseline is None:
        return None
    try:
        return float(str(baseline).strip())
    except ValueError:
        return None


def _parse_bool_flag(val: Any) -> bool | None:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = val.strip().lower()
        if low == "true":
            return True
        if low == "false":
            return False
    return None


def _extract_asset_ref(
    role: str,
    key: str,
    asset: Any,
    processing_baseline: Any,
    boa_offset_applied: bool | None,
) -> InternalAssetRef:
    extra = getattr(asset, "extra_fields", None) or {}
    gsd = extra.get("gsd")
    raster_bands = extra.get("raster:bands") or []
    first_band = raster_bands[0] if isinstance(raster_bands, list) and raster_bands else {}

    res = first_band.get("spatial_resolution") or gsd or DEFAULT_RESOLUTION_BY_ROLE.get(role, 20)
    scale = first_band.get("scale")
    offset = first_band.get("offset")
    nodata = first_band.get("nodata")

    if role in (
        "red",
        "nir",
        "swir16",
        "blue",
        "green",
        "rededge1",
        "rededge2",
        "rededge3",
        "nir08",
        "swir22",
    ):
        if scale is None:
            scale = 0.0001
        if boa_offset_applied is True:
            # Element84 Earth Search sets earthsearch:boa_offset_applied=True when COGs
            # already have the -1000 PB>=04.00 BOA offset baked out, even if raster:bands
            # still carries offset=-0.1. Never apply -0.1 a second time.
            offset = 0.0
        elif offset is None:
            pb = _parse_baseline_float(processing_baseline)
            offset = -0.1 if (pb is not None and pb >= 4.0) else 0.0
        if nodata is None:
            nodata = 0
    elif role == "scl" and nodata is None:
        nodata = 0

    return InternalAssetRef(
        key=key,
        band_role=role,
        href=asset.href,
        resolution_m=int(res),
        scale=float(scale) if scale is not None else None,
        offset=float(offset) if offset is not None else None,
        nodata=nodata,
    )


def _compute_aoi_overlap_pct(boundary_geojson: dict[str, Any], item_geom_geojson: dict[str, Any] | None) -> float:
    if not item_geom_geojson:
        return 0.0
    try:
        aoi_geom = shape(boundary_geojson)
        item_geom = shape(item_geom_geojson)
        if aoi_geom.is_empty or aoi_geom.area <= 0:
            return 0.0
        inter = aoi_geom.intersection(item_geom)
        pct = (inter.area / aoi_geom.area) * 100.0
        return round(min(100.0, max(0.0, pct)), 2)
    except Exception:
        return 0.0


def parse_stac_item(
    item: Any,
    boundary_geojson: dict[str, Any],
    provider_name: str,
    catalog_url: str,
) -> InternalAcquisition:
    """Parse a PySTAC Item into sanitized metadata plus internal asset references."""
    props = getattr(item, "properties", None) or {}
    item_assets = getattr(item, "assets", None) or {}
    baseline = props.get("s2:processing_baseline")
    boa_offset_applied = _parse_bool_flag(
        props.get("earthsearch:boa_offset_applied")
        if "earthsearch:boa_offset_applied" in props
        else props.get("s2:boa_offset_applied")
    )

    assets_by_role: dict[str, InternalAssetRef] = {}
    for role, candidate_keys in ASSET_ROLE_CANDIDATES.items():
        for key in candidate_keys:
            if key in item_assets:
                assets_by_role[role] = _extract_asset_ref(
                    role, key, item_assets[key], baseline, boa_offset_applied
                )
                break

    missing_required = [role for role in REQUIRED_ASSET_ROLES if role not in assets_by_role]
    overlap_pct = _compute_aoi_overlap_pct(boundary_geojson, getattr(item, "geometry", None))

    acquired_at = getattr(item, "datetime", None)
    if acquired_at is not None and acquired_at.tzinfo is None:
        acquired_at = acquired_at.replace(tzinfo=timezone.utc)

    cloud_cover = props.get("eo:cloud_cover")
    mgrs_tile = props.get("grid:code") or (
        f"{props.get('mgrs:utm_zone', '')}{props.get('mgrs:latitude_band', '')}{props.get('mgrs:grid_square', '')}"
        or None
    )
    epsg = props.get("proj:epsg")
    if epsg is None and isinstance(props.get("proj:code"), str) and props["proj:code"].startswith("EPSG:"):
        try:
            epsg = int(props["proj:code"].split(":", 1)[1])
        except ValueError:
            epsg = None

    license_str = str(
        props.get("license")
        or "Copernicus Sentinel-2 Data Policy (open/free access; ESA attribution required)"
    )

    sanitized = StacAcquisition(
        provenance_class="OBSERVED",
        item_id=item.id,
        collection=getattr(item, "collection_id", None) or SUPPORTED_COLLECTION,
        provider=provider_name,
        platform=props.get("platform"),
        acquired_at=acquired_at,
        cloud_cover_pct=round(float(cloud_cover), 4) if cloud_cover is not None else None,
        aoi_overlap_pct=overlap_pct,
        processing_baseline=str(baseline) if baseline is not None else None,
        boa_offset_applied=boa_offset_applied,
        mgrs_tile=mgrs_tile,
        epsg=int(epsg) if epsg is not None else None,
        license=license_str,
        attribution="Contains modified Copernicus Sentinel-2 data (ESA) via Element 84 Earth Search COGs",
        source_reference=f"{catalog_url.rstrip('/')}/collections/{SUPPORTED_COLLECTION}/items/{item.id}",
        available_bands=sorted(assets_by_role.keys()),
        assets=[
            AssetDescriptor(
                key=ref.key,
                band_role=ref.band_role,
                resolution_m=ref.resolution_m,
                scale=ref.scale,
                offset=ref.offset,
                nodata=ref.nodata,
            )
            for ref in sorted(assets_by_role.values(), key=lambda r: r.band_role)
        ],
        usable_for_ecowatch=(len(missing_required) == 0 and overlap_pct > 0.0),
        missing_required_bands=missing_required,
    )
    return InternalAcquisition(sanitized=sanitized, assets_by_role=assets_by_role)


class AwsEarthSearchProvider:
    """PySTAC Client provider for Element 84 Earth Search Sentinel-2 L2A COGs."""

    provider_name = "aws_earth_search"

    def __init__(self, catalog_url: str):
        self.catalog_url = catalog_url.rstrip("/")

    def _validate_collection(self, collection: str) -> None:
        if collection != SUPPORTED_COLLECTION:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unsupported STAC collection '{collection}'. EcoWatch V1 supports '{SUPPORTED_COLLECTION}' only.",
            )

    def search_acquisitions(
        self,
        boundary_geojson: dict[str, Any],
        start_date: date,
        end_date: date,
        max_cloud_cover: float,
        collection: str,
        limit: int,
    ) -> list[InternalAcquisition]:
        self._validate_collection(collection)
        dt_range = f"{start_date.isoformat()}T00:00:00Z/{end_date.isoformat()}T23:59:59Z"
        try:
            catalog = Client.open(self.catalog_url)
            search = catalog.search(
                collections=[collection],
                intersects=boundary_geojson,
                datetime=dt_range,
                query={"eo:cloud_cover": {"lte": float(max_cloud_cover)}},
                max_items=limit,
            )
            items = list(search.items())
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"STAC catalog search failed: {exc.__class__.__name__}",
            ) from exc

        parsed = [
            parse_stac_item(it, boundary_geojson, self.provider_name, self.catalog_url)
            for it in items
        ]
        parsed.sort(
            key=lambda x: x.sanitized.acquired_at or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )
        return parsed

    def get_acquisition_by_id(
        self,
        item_id: str,
        boundary_geojson: dict[str, Any],
        collection: str,
    ) -> InternalAcquisition:
        self._validate_collection(collection)
        try:
            catalog = Client.open(self.catalog_url)
            search = catalog.search(collections=[collection], ids=[item_id.strip()], max_items=1)
            items = list(search.items())
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"STAC catalog lookup failed: {exc.__class__.__name__}",
            ) from exc

        if not items:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"STAC item '{item_id}' was not found in collection '{collection}'.",
            )
        return parse_stac_item(items[0], boundary_geojson, self.provider_name, self.catalog_url)


def get_stac_provider(settings: Settings) -> StacProvider:
    """Return the configured STAC catalog provider."""
    return AwsEarthSearchProvider(settings.bcs_stac_api_url)


def parse_boundary_geometry(geometry_geojson_text: str) -> dict[str, Any]:
    """Parse stored boundary GeoJSON string safely."""
    return json.loads(geometry_geojson_text)
