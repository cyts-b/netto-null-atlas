"""Construction of storage-barrier complexes (SBK).

The footprint of a complex is the area where a storage complex and its overlying barrier
complex are both mapped in the colour classes of a storage type:

    SBK = (SK_1 ∪ … ∪ SK_m) ∩ BK

For a single storage unit the dissolved layer is used directly; for several units their union
is formed first.
"""

from __future__ import annotations

import geopandas as gpd
import shapely
from shapely.geometry.base import BaseGeometry

from .config import Complex, Config, StorageType
from .layers import InputDataError

COMPLEX_COLUMNS = ["name", "storage", "barrier"]


def layer_geometry(layers: gpd.GeoDataFrame, unit: str, colour: str) -> BaseGeometry:
    """Return the dissolved geometry of one unit in one colour class."""
    match = layers[(layers["unit"] == unit) & (layers["colour"] == colour)]
    if len(match) != 1:
        raise InputDataError(f"layer {unit} ({colour}) is required but {len(match)} rows exist")
    return match.geometry.iloc[0]


def storage_geometry(layers: gpd.GeoDataFrame, units: tuple[str, ...], colour: str) -> BaseGeometry:
    """Storage complex geometry: the layer itself, or the union of several layers."""
    geoms = [layer_geometry(layers, u, colour) for u in units]
    return geoms[0] if len(geoms) == 1 else shapely.union_all(geoms)


def complex_geometry(
    layers: gpd.GeoDataFrame, spec: Complex, storage_type: StorageType
) -> BaseGeometry:
    """Footprint of one storage-barrier complex for one storage type."""
    sk = storage_geometry(layers, spec.storage, storage_type.storage_colour)
    bk = layer_geometry(layers, spec.barrier, storage_type.barrier_colour)
    return sk.intersection(bk)


def build_complexes(layers: gpd.GeoDataFrame, cfg: Config, storage_type: str) -> gpd.GeoDataFrame:
    """Build all configured complexes for one storage type, in configuration order."""
    st = cfg.storage_type(storage_type)
    rows = [
        {
            "name": spec.id,
            "storage": spec.storage_label,
            "barrier": spec.barrier,
            "geometry": complex_geometry(layers, spec, st),
        }
        for spec in cfg.complexes
    ]
    return gpd.GeoDataFrame(rows, columns=[*COMPLEX_COLUMNS, "geometry"], crs=cfg.analysis_crs)
