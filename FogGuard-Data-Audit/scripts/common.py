"""Shared utilities for the FogGuard data audit scripts."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterable

import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_CACHE = PROJECT_ROOT / "data_cache"
DATA_CACHE.mkdir(parents=True, exist_ok=True)


def download_file(url: str, dest: Path, timeout: int = 120) -> Path:
    """Download a file to `dest` with streaming if it is not already cached."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return dest

    tmp_dest = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        with open(tmp_dest, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)
    tmp_dest.replace(dest)
    return dest


def fetch_json(url: str, dest: Path, timeout: int = 60) -> dict | list:
    """Download JSON to `dest` (if not cached) and return parsed object."""
    download_file(url, dest, timeout=timeout)
    with open(dest, "r", encoding="utf-8") as f:
        return json.load(f)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometers between two WGS84 points."""
    r_earth = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * r_earth * math.asin(min(1.0, math.sqrt(a)))


def haversine_vec(lat1, lon1, lat2_arr, lon2_arr):
    """Vectorized great-circle distance in km from one point to numpy arrays."""
    import numpy as np

    r_earth = 6371.0088
    phi1 = np.radians(lat1)
    phi2 = np.radians(lat2_arr)
    dphi = np.radians(lat2_arr - lat1)
    dlambda = np.radians(lon2_arr - lon1)
    a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlambda / 2.0) ** 2
    return 2.0 * r_earth * np.arcsin(np.minimum(1.0, np.sqrt(a)))


def clean_station_code(code: object) -> str:
    """Normalize station codes for cross-dataset matching."""
    if code is None:
        return ""
    return str(code).strip().upper()


def clean_train_number(train_no: object) -> str:
    """Normalize train numbers as zero-padded/trimmed strings."""
    if train_no is None:
        return ""
    s = str(train_no).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s


def save_json(obj: object, path: Path) -> None:
    """Write JSON neatly with UTF-8 encoding."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
