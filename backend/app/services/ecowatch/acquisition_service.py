"""Windowed Sentinel-2 COG acquisition service reading only the AOI footprint."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import rasterio
from pyproj import Transformer
from rasterio.windows import Window, from_bounds
from shapely.geometry import shape
from shapely.ops import transform as shapely_transform

from app.services.ecowatch.stac_service import InternalAcquisition

ROLES_TO_ACQUIRE = ("red", "nir", "swir16", "scl", "blue", "green")


@dataclass(frozen=True)
class AcquiredBandFile:
    """Clipped local raster input plus SHA-256 fingerprint."""

    role: str
    asset_key: str
    local_path: Path
    relpath: str
    sha256: str
    size_bytes: int
    scale: float | None
    offset: float | None
    nodata: int | float | None
    source_resolution_m: int


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file in fixed chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def acquire_clipped_bands(
    acquisition: InternalAcquisition,
    boundary_geojson: dict[str, Any],
    raw_dir: Path,
    storage_root: Path,
    tag: str,
) -> dict[str, AcquiredBandFile]:
    """Read only the AOI-intersecting COG window for required and RGB bands."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    aoi_wgs84 = shape(boundary_geojson)

    missing = [r for r in ("red", "nir", "swir16", "scl") if r not in acquisition.assets_by_role]
    if missing:
        raise ValueError(
            f"Acquisition '{acquisition.sanitized.item_id}' is missing required bands: {', '.join(missing)}."
        )

    acquired: dict[str, AcquiredBandFile] = {}
    for role in ROLES_TO_ACQUIRE:
        ref = acquisition.assets_by_role.get(role)
        if ref is None:
            continue

        out_path = raw_dir / f"{tag}_{role}.tif"
        with rasterio.open(ref.href) as src:
            transformer = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
            aoi_src = shapely_transform(transformer.transform, aoi_wgs84)
            minx, miny, maxx, maxy = aoi_src.bounds
            # Pad by 2 source pixels to guarantee clean boundary resampling
            pad_x = abs(src.transform.a) * 2.0
            pad_y = abs(src.transform.e) * 2.0
            win = from_bounds(
                minx - pad_x,
                miny - pad_y,
                maxx + pad_x,
                maxy + pad_y,
                src.transform,
            ).round_offsets().round_lengths()

            clipped_win = win.intersection(Window(0, 0, src.width, src.height))
            if clipped_win.width <= 0 or clipped_win.height <= 0:
                raise ValueError(
                    f"Acquisition '{acquisition.sanitized.item_id}' asset '{role}' does not overlap AOI."
                )

            data = src.read(1, window=clipped_win)
            win_transform = src.window_transform(clipped_win)
            profile = src.profile.copy()
            profile.update(
                driver="GTiff",
                height=int(clipped_win.height),
                width=int(clipped_win.width),
                count=1,
                transform=win_transform,
                compress="deflate",
                tiled=False,
            )
            if ref.nodata is not None:
                profile["nodata"] = ref.nodata

            with rasterio.open(out_path, "w", **profile) as dst:
                dst.write(data, 1)

        acquired[role] = AcquiredBandFile(
            role=role,
            asset_key=ref.key,
            local_path=out_path,
            relpath=out_path.relative_to(storage_root).as_posix(),
            sha256=sha256_file(out_path),
            size_bytes=out_path.stat().st_size,
            scale=ref.scale,
            offset=ref.offset,
            nodata=ref.nodata,
            source_resolution_m=ref.resolution_m,
        )

    return acquired
