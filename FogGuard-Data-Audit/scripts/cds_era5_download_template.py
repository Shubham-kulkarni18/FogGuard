"""Standalone template to download a small North India ERA5 sample via Copernicus CDS API.

Prerequisites (see README.md for full Windows PowerShell instructions):
1. Register a free account at https://cds.climate.copernicus.eu/
2. Accept the Copernicus Licence to Use Copernicus Products on the dataset page:
   https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels
3. Copy your API token from https://cds.climate.copernicus.eu/profile and create
   %USERPROFILE%\.cdsapirc containing:
     url: https://cds.climate.copernicus.eu/api
     key: <YOUR-PERSONAL-ACCESS-TOKEN>
4. Install cdsapi: pip install cdsapi>=0.7.0
"""

from __future__ import annotations

from pathlib import Path


def download_era5_sample(out_nc: Path) -> None:
    try:
        import cdsapi  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "cdsapi is not installed. Run: pip install cdsapi>=0.7.0"
        ) from exc

    cdsapirc = Path.home() / ".cdsapirc"
    if not cdsapirc.exists():
        raise SystemExit(
            f"Missing CDS credentials file at {cdsapirc}. "
            "Follow https://cds.climate.copernicus.eu/how-to-api to create .cdsapirc."
        )

    client = cdsapi.Client()
    request = {
        "product_type": ["reanalysis"],
        "variable": [
            "2m_temperature",
            "2m_dewpoint_temperature",
            "boundary_layer_height",
            "total_cloud_cover",
            "10m_u_component_of_wind",
            "10m_v_component_of_wind",
        ],
        "year": ["2026"],
        "month": ["12"],
        "day": ["01", "02", "03"],
        "time": [f"{h:02d}:00" for h in range(24)],
        "data_format": "netcdf",
        "download_format": "unarchived",
        # North, West, South, East bounding box covering Delhi - UP - Bihar - Howrah corridors
        "area": [30.5, 76.5, 22.0, 89.0],
    }
    out_nc.parent.mkdir(parents=True, exist_ok=True)
    client.retrieve("reanalysis-era5-single-levels", request, str(out_nc))
    print(f"Downloaded ERA5 NetCDF sample to {out_nc}")


if __name__ == "__main__":
    dest = Path(__file__).resolve().parent.parent / "data_cache" / "era5_cds_sample_2026_12.nc"
    download_era5_sample(dest)
