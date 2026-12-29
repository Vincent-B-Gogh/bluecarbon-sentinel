"""Canonical EcoWatch evidence manifest generation and SHA-256 integrity verification."""

from __future__ import annotations

import hashlib
import json
import platform
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from app.core.security import utc_now
from app.schemas.ecowatch import ArtifactCheckResult, ManifestVerificationResponse
from app.services.ecowatch.acquisition_service import AcquiredBandFile, sha256_file


def collect_software_versions() -> dict[str, str]:
    """Capture installed scientific and geospatial package versions for provenance."""
    packages = (
        "bluecarbon",
        "numpy",
        "rasterio",
        "shapely",
        "pyproj",
        "pystac-client",
        "reportlab",
        "fastapi",
    )
    versions: dict[str, str] = {"python": platform.python_version()}
    for pkg in packages:
        try:
            versions[pkg] = version(pkg)
        except PackageNotFoundError:
            versions[pkg] = "not-installed"
    return versions


def canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    """Serialize dictionary to deterministic canonical UTF-8 JSON bytes."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    """Compute SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def _safe_run_artifact(run_dir: Path, path: Path, provenance_class: str, description: str) -> dict[str, Any]:
    rel = path.relative_to(run_dir).as_posix()
    return {
        "identifier": rel,
        "provenance_class": provenance_class,
        "description": description,
        "sha256": sha256_file(path),
        "size_bytes": path.stat().st_size,
    }


def build_and_write_manifest(
    *,
    run_id: str,
    project_id: str,
    project_name: str,
    boundary_id: str,
    boundary_version: int,
    boundary_geojson_str: str,
    provider: str,
    stac_collection: str,
    t1_meta: dict[str, Any],
    t2_meta: dict[str, Any],
    t1_bands: dict[str, AcquiredBandFile],
    t2_bands: dict[str, AcquiredBandFile],
    analysis_crs: str,
    output_resolution_m: int,
    cloud_mask_method: str,
    results_summary: dict[str, Any],
    model_info: dict[str, Any],
    warnings: list[str],
    software_versions: dict[str, str],
    run_dir: Path,
    derived_files: list[tuple[Path, str, str]],
    reference_metadata: dict[str, Any] | None = None,
) -> tuple[Path, str, dict[str, Any]]:
    """Create canonical manifest JSON, write to run_dir/manifest.json, and return (path, sha256, dict)."""
    artifacts: list[dict[str, Any]] = []

    for tag, band_map in (("t1", t1_bands), ("t2", t2_bands)):
        for role in sorted(band_map):
            bf = band_map[role]
            rel = bf.local_path.relative_to(run_dir).as_posix()
            artifacts.append(
                {
                    "identifier": rel,
                    "provenance_class": "OBSERVED",
                    "description": f"{tag.upper()} clipped Sentinel-2 asset ({bf.asset_key}, role={role})",
                    "sha256": bf.sha256,
                    "size_bytes": bf.size_bytes,
                }
            )

    for path, prov_class, desc in derived_files:
        if path.exists():
            artifacts.append(_safe_run_artifact(run_dir, path, prov_class, desc))

    artifacts.sort(key=lambda item: item["identifier"])

    boundary_canonical = canonical_json_bytes(json.loads(boundary_geojson_str))
    manifest: dict[str, Any] = {
        "schema_version": "bluecarbon-sentinel.ecowatch.manifest.v1",
        "run_id": run_id,
        "project": {
            "project_id": project_id,
            "project_name": project_name,
            "boundary_id": boundary_id,
            "boundary_version": boundary_version,
            "boundary_geometry_sha256": sha256_bytes(boundary_canonical),
        },
        "acquisition": {
            "provenance_class": "OBSERVED",
            "provider": provider,
            "stac_collection": stac_collection,
            "t1": {
                "item_id": t1_meta.get("item_id"),
                "acquired_at": t1_meta.get("acquired_at"),
                "platform": t1_meta.get("platform"),
                "cloud_cover_pct": t1_meta.get("cloud_cover_pct"),
                "processing_baseline": t1_meta.get("processing_baseline"),
                "source_reference": t1_meta.get("source_reference"),
                "assets": t1_meta.get("assets"),
            },
            "t2": {
                "item_id": t2_meta.get("item_id"),
                "acquired_at": t2_meta.get("acquired_at"),
                "platform": t2_meta.get("platform"),
                "cloud_cover_pct": t2_meta.get("cloud_cover_pct"),
                "processing_baseline": t2_meta.get("processing_baseline"),
                "source_reference": t2_meta.get("source_reference"),
                "assets": t2_meta.get("assets"),
            },
        },
        "processing": {
            "analysis_crs": analysis_crs,
            "output_resolution_m": output_resolution_m,
            "cloud_mask_method": cloud_mask_method,
            "index_formulas": {
                "NDVI": "(B08 - B04) / (B08 + B04)",
                "NDMI": "(B08 - B11) / (B08 + B11)",
                "TEMPORAL_DELTA": "I_t2 - I_t1 on valid-pixel intersection",
            },
            "software_versions": software_versions,
        },
        "model_assessment": {
            "provenance_class": "MODEL_DERIVED",
            "status": model_info.get("status"),
            "exploratory_status": model_info.get("exploratory_status"),
            "checkpoint_filename": model_info.get("checkpoint_filename"),
            "checkpoint_sha256": model_info.get("checkpoint_sha256"),
            "arch": model_info.get("arch"),
            "encoder": model_info.get("encoder"),
            "target_item_id": model_info.get("target_item_id"),
            "grid_crs": model_info.get("grid_crs"),
            "grid_resolution_m": model_info.get("grid_resolution_m"),
            "sources": model_info.get("sources"),
            "readiness_matrix": model_info.get("readiness_matrix"),
            "class_summary": model_info.get("class_summary"),
            "confidence_summary": model_info.get("confidence_summary"),
            "gmw_exploratory_comparison": model_info.get("gmw_exploratory_comparison"),
            "evaluation": model_info.get("evaluation"),
            "sampling_plan": model_info.get("sampling_plan"),
            "limitations": model_info.get("limitations"),
            "reason": model_info.get("reason"),
        },
        "reference_dataset": reference_metadata,
        "summary_metrics": results_summary,
        "warnings": warnings,
        "artifacts": artifacts,
        "generated_at_utc": utc_now().isoformat(),
        "blockchain_anchoring": "DEFERRED_NOT_ANCHORED",
    }

    manifest_bytes = canonical_json_bytes(manifest)
    manifest_sha = sha256_bytes(manifest_bytes)
    manifest_path = run_dir / "manifest.json"
    manifest_path.write_bytes(manifest_bytes)
    return manifest_path, manifest_sha, manifest


def verify_run_manifest(
    *,
    run_id: str,
    run_dir: Path,
    manifest_path: Path,
    expected_manifest_sha256: str | None,
) -> ManifestVerificationResponse:
    """Recompute manifest SHA-256 and all listed artifact SHA-256 hashes to detect tampering."""
    checked_at = utc_now()
    if not manifest_path.exists():
        return ManifestVerificationResponse(
            run_id=run_id,
            verified=False,
            manifest_sha256_expected=expected_manifest_sha256,
            manifest_sha256_actual=None,
            manifest_intact=False,
            checked_at=checked_at,
            total_artifacts=0,
            valid_artifacts=0,
            missing_artifacts=["manifest.json"],
            mismatched_artifacts=[],
            artifacts=[],
        )

    raw_manifest = manifest_path.read_bytes()
    actual_manifest_sha = sha256_bytes(raw_manifest)
    manifest_intact = (
        expected_manifest_sha256 is not None and actual_manifest_sha == expected_manifest_sha256
    )

    data = json.loads(raw_manifest.decode("utf-8"))
    listed = data.get("artifacts", [])
    results: list[ArtifactCheckResult] = []
    missing_list: list[str] = []
    mismatched_list: list[str] = []
    valid_count = 0

    resolved_run_dir = run_dir.resolve()
    for entry in listed:
        rel = str(entry.get("identifier", ""))
        expected_sha = str(entry.get("sha256", ""))
        expected_size = int(entry.get("size_bytes", 0))
        candidate = (resolved_run_dir / rel).resolve()

        # Guard against crafted manifest path traversal
        if resolved_run_dir not in candidate.parents and candidate != resolved_run_dir:
            mismatched_list.append(rel)
            results.append(
                ArtifactCheckResult(
                    identifier=rel,
                    expected_sha256=expected_sha,
                    actual_sha256=None,
                    expected_size_bytes=expected_size,
                    actual_size_bytes=None,
                    status="HASH_MISMATCH",
                )
            )
            continue

        if not candidate.exists() or not candidate.is_file():
            missing_list.append(rel)
            results.append(
                ArtifactCheckResult(
                    identifier=rel,
                    expected_sha256=expected_sha,
                    actual_sha256=None,
                    expected_size_bytes=expected_size,
                    actual_size_bytes=None,
                    status="MISSING",
                )
            )
            continue

        actual_sha = sha256_file(candidate)
        actual_size = candidate.stat().st_size
        if actual_sha == expected_sha and actual_size == expected_size:
            valid_count += 1
            results.append(
                ArtifactCheckResult(
                    identifier=rel,
                    expected_sha256=expected_sha,
                    actual_sha256=actual_sha,
                    expected_size_bytes=expected_size,
                    actual_size_bytes=actual_size,
                    status="VALID",
                )
            )
        else:
            mismatched_list.append(rel)
            results.append(
                ArtifactCheckResult(
                    identifier=rel,
                    expected_sha256=expected_sha,
                    actual_sha256=actual_sha,
                    expected_size_bytes=expected_size,
                    actual_size_bytes=actual_size,
                    status="HASH_MISMATCH",
                )
            )

    verified = manifest_intact and len(missing_list) == 0 and len(mismatched_list) == 0
    return ManifestVerificationResponse(
        run_id=run_id,
        verified=verified,
        manifest_sha256_expected=expected_manifest_sha256,
        manifest_sha256_actual=actual_manifest_sha,
        manifest_intact=manifest_intact,
        checked_at=checked_at,
        total_artifacts=len(results),
        valid_artifacts=valid_count,
        missing_artifacts=missing_list,
        mismatched_artifacts=mismatched_list,
        artifacts=results,
    )
