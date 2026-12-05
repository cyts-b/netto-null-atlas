from __future__ import annotations

import dataclasses
from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import box

from netto_null_atlas.config import Complex, Config, load_config

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def square(x: float, y: float, size: float = 1.0):
    return box(x, y, x + size, y + size)


@pytest.fixture(scope="session")
def cfg() -> Config:
    return load_config()


def toy_config(base: Config) -> Config:
    """Two storage units, two barrier units and three complexes (one multi-unit)."""
    return dataclasses.replace(
        base,
        storage_units=("SK_A", "SK_B"),
        barrier_units=("BK_X", "BK_Y"),
        complexes=(
            Complex("SBK1", ("SK_A",), "BK_X"),
            Complex("SBK2", ("SK_A", "SK_B"), "BK_Y"),
            Complex("SBK3", ("SK_B",), "BK_X"),
        ),
    )


def write_shapefile(directory: Path, name: str, geoms, crs=None) -> Path:
    path = directory / f"{name}.shp"
    gpd.GeoDataFrame({"id": list(range(len(geoms)))}, geometry=geoms, crs=crs).to_file(
        path, engine="pyogrio"
    )
    return path
