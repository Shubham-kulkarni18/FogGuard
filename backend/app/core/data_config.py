"""Configurable dataset path settings for FogGuard repositories (FG-009).

All paths default relative to the repository root so no machine-specific
paths are hardcoded. Override any path using environment variables:
- FOGGUARD_DATA_CACHE_DIR
- FOGGUARD_STATIONS_PATH
- FOGGUARD_TRAINS_PATH
- FOGGUARD_NTES_DELAYS_PATH
"""

from dataclasses import dataclass
import os
from pathlib import Path

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_CACHE_DIR = DEFAULT_REPO_ROOT / "FogGuard-Data-Audit" / "data_cache"


@dataclass(frozen=True)
class DataSettings:
    """Read-only filesystem locations for validated FogGuard datasets."""

    data_cache_dir: Path
    stations_path: Path
    trains_path: Path
    ntes_delays_path: Path

    @classmethod
    def from_env(cls) -> "DataSettings":
        """Build dataset path settings from environment variables or repo defaults."""
        cache_dir = Path(os.getenv("FOGGUARD_DATA_CACHE_DIR", str(DEFAULT_DATA_CACHE_DIR)))
        stations_path = Path(
            os.getenv(
                "FOGGUARD_STATIONS_PATH",
                str(cache_dir / "indian_railway_data" / "stations.json"),
            )
        )
        trains_path = Path(
            os.getenv(
                "FOGGUARD_TRAINS_PATH",
                str(cache_dir / "indian_railway_data" / "trains.json"),
            )
        )
        ntes_delays_path = Path(
            os.getenv(
                "FOGGUARD_NTES_DELAYS_PATH",
                str(cache_dir / "hf_delays" / "ntes_up_bihar_candidates.parquet"),
            )
        )
        return cls(
            data_cache_dir=cache_dir,
            stations_path=stations_path,
            trains_path=trains_path,
            ntes_delays_path=ntes_delays_path,
        )
