"""Reading and dissolving the digitised Speicher-Kataster map layers.

Each shapefile holds the polygons of one geological unit in one colour class. A layer is
dissolved into a single geometry by collecting all non-empty polygons into one MultiPolygon
and repairing it with a zero-distance buffer, which merges overlapping parts and resolves
self-intersections.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pyproj
import shapely
from shapely.geometry.base import BaseGeometry

from .config import ColourClass, Config

LAYER_COLUMNS = ["unit", "colour", "type"]


class InputDataError(RuntimeError):
    """Missing or invalid input data."""


def resolve_crs(declared: pyproj.CRS | None, analysis_crs: str, source: str = "") -> pyproj.CRS:
    """Return the analysis CRS for a layer, checking any declared CRS against it.

    Layers without a declared CRS are assigned the analysis CRS. A declared CRS must identify as
    the same EPSG code; no reprojection is ever performed.
    """
    target = pyproj.CRS.from_user_input(analysis_crs)
    if declared is None:
        return target
    declared = pyproj.CRS.from_user_input(declared)
    if declared.equals(target) or declared.to_epsg() == target.to_epsg():
        return target
    raise InputDataError(
        f"{source}: declared CRS {declared.name!r} does not match analysis CRS {analysis_crs}"
    )


def dissolve(geometries: gpd.GeoSeries) -> BaseGeometry:
    """Dissolve polygons into one repaired geometry: buffer(0) of their MultiPolygon.

    Null and empty geometries are discarded. Multi-part features contribute their parts in order.
    """
    geoms = geometries.to_numpy()
    geoms = geoms[~shapely.is_missing(geoms) & ~shapely.is_empty(geoms)]
    parts = shapely.get_parts(geoms)
    kinds = set(shapely.get_type_id(parts).tolist())
    if not kinds <= {shapely.GeometryType.POLYGON}:
        raise InputDataError("layer contains non-polygon geometries")
    return shapely.multipolygons(parts).buffer(0)


def read_layer(path: Path, analysis_crs: str) -> BaseGeometry:
    """Read one shapefile, validate its CRS and dissolve it into a single geometry."""
    try:
        gdf = gpd.read_file(path, engine="pyogrio")
    except Exception as exc:
        raise InputDataError(f"cannot read {path}: {exc}") from exc
    resolve_crs(gdf.crs, analysis_crs, source=path.name)
    try:
        return dissolve(gdf.geometry)
    except InputDataError as exc:
        raise InputDataError(f"{path.name}: {exc}") from exc


def _unit_rows(
    directory: Path, unit: str, classes: tuple[ColourClass, ...], kind: str, crs: str
) -> list[dict]:
    rows = []
    for cls in classes:
        path = directory / f"{unit}_{cls.file_code}.shp"
        if path.exists():
            rows.append(
                {
                    "unit": unit,
                    "colour": cls.colour,
                    "type": kind,
                    "geometry": read_layer(path, crs),
                }
            )
    if not rows:
        raise InputDataError(f"no shapefiles found for unit {unit} in {directory}")
    return rows


def build_layer_table(directory: Path, cfg: Config) -> gpd.GeoDataFrame:
    """Build the table of dissolved layers, one row per (unit, colour class).

    Rows follow the configured order: storage units, then barrier units; within each unit, the
    configured order of colour classes. Colour classes without a shapefile are skipped.
    """
    directory = Path(directory)
    if not directory.is_dir():
        raise InputDataError(f"Speicher-Kataster directory not found: {directory}")
    rows: list[dict] = []
    for unit in cfg.storage_units:
        rows += _unit_rows(directory, unit, cfg.storage_classes, "SK", cfg.analysis_crs)
    for unit in cfg.barrier_units:
        rows += _unit_rows(directory, unit, cfg.barrier_classes, "BK", cfg.analysis_crs)
    return gpd.GeoDataFrame(rows, columns=[*LAYER_COLUMNS, "geometry"], crs=cfg.analysis_crs)
