"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Backend configuration settings."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    bcs_env: str = Field(default="development")
    bcs_app_name: str = Field(default="BlueCarbon Sentinel")
    bcs_log_level: str = Field(default="INFO")

    bcs_api_host: str = Field(default="127.0.0.1")
    bcs_api_port: int = Field(default=8000)
    bcs_cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    bcs_database_url: str = Field(
        default=f"sqlite:///{(REPO_ROOT / 'backend' / 'data' / 'bluecarbon_sentinel.db').as_posix()}"
    )

    bcs_session_cookie_name: str = Field(default="bcs_session")
    bcs_session_expire_minutes: int = Field(default=480, ge=5, le=43200)
    bcs_cookie_secure: bool = Field(default=False)

    bcs_max_geojson_bytes: int = Field(default=2_097_152, ge=1024, le=20_971_520)
    bcs_max_geojson_coordinates: int = Field(default=25_000, ge=100, le=500_000)
    bcs_max_geojson_rings: int = Field(default=500, ge=1, le=10_000)
    bcs_max_geojson_polygons: int = Field(default=200, ge=1, le=5_000)

    bcs_storage_dir: str = Field(default=str((REPO_ROOT / "backend" / "storage").as_posix()))
    bcs_stac_api_url: str = Field(default="https://earth-search.aws.element84.com/v1")
    bcs_stac_collection: str = Field(default="sentinel-2-l2a")
    bcs_model_path: str = Field(default=str((REPO_ROOT / "models" / "bluecarbon_v2.pt").as_posix()))
    bcs_max_ecowatch_aoi_ha: float = Field(default=10_000.0, gt=0.0, le=100_000.0)
    bcs_ecowatch_resolution_m: int = Field(default=20, ge=10, le=60)
    bcs_reference_comparison_resolution_m: int = Field(default=30, ge=20, le=60)
    bcs_gmw_record_url: str = Field(default="https://zenodo.org/api/records/21346457")
    bcs_enable_unet_inference: bool = Field(default=True)
    bcs_pc_stac_api_url: str = Field(default="https://planetarycomputer.microsoft.com/api/stac/v1")
    bcs_unet_resolution_m: int = Field(default=10, ge=10, le=30)
    bcs_s1_window_days: int = Field(default=30, ge=1, le=90)
    bcs_clear_water_max_scenes: int = Field(default=8, ge=3, le=60)

    @property
    def storage_root(self) -> Path:
        """Resolved private local storage root."""
        p = Path(self.bcs_storage_dir)
        if not p.is_absolute():
            p = (REPO_ROOT / p).resolve()
        return p

    @property
    def gmw_reference_root(self) -> Path:
        """Private ignored storage directory for Global Mangrove Watch v4.1.12 reference files."""
        return self.storage_root / "reference" / "gmw" / "v4.1.12"

    @property
    def murray_reference_root(self) -> Path:
        """Private ignored storage directory for Murray et al. (2022) tidal probability rasters."""
        return self.storage_root / "reference" / "murray" / "v1.0.1"

    @property
    def cors_origins_list(self) -> list[str]:
        """Return normalized allowed browser origins."""
        return [origin.strip().rstrip("/") for origin in self.bcs_cors_origins.split(",") if origin.strip()]

    @property
    def trusted_browser_origins(self) -> set[str]:
        """Allowed Origin header values for state-changing browser requests."""
        origins = set(self.cors_origins_list)
        origins.add(f"http://{self.bcs_api_host}:{self.bcs_api_port}")
        origins.add(f"http://localhost:{self.bcs_api_port}")
        origins.add(f"http://127.0.0.1:{self.bcs_api_port}")
        return origins


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
