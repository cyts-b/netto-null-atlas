"""Area reporting in an equal-area projection.

Analysis is performed in EPSG:31467 (Gauss-Krüger zone 3), whose planar areas overstate true
areas by up to about 0.2 % across Germany. Scientific area statements use EPSG:3035 (LAEA
Europe). Reprojection can make a valid geometry invalid (e.g. a ring self-intersection at a
near-coincident vertex pair). Such a geometry is repaired with `make_valid` on a temporary
reporting copy only; the analytical geometry is never changed. The area before and after the
repair is reported, so its effect is visible.
"""

from __future__ import annotations

import geopandas as gpd
import pandas as pd
import shapely

from .overlap import exactly_n_areas

M2_PER_KM2 = 1e6


def area_table(gdf: gpd.GeoDataFrame, id_column: str, area_crs: str) -> pd.DataFrame:
    """Per-feature areas (km²) in the analysis CRS and in the equal-area reporting CRS."""
    projected = gdf.geometry.to_crs(area_crs)
    rows = []
    for fid, native, proj in zip(gdf[id_column], gdf.geometry, projected, strict=True):
        valid = bool(proj.is_valid)
        repaired = proj if valid else shapely.make_valid(proj)
        rows.append(
            {
                id_column: fid,
                "area_native_km2": native.area / M2_PER_KM2,
                "area_km2": repaired.area / M2_PER_KM2,
                "valid_after_reprojection": valid,
                "repair_delta_km2": (repaired.area - proj.area) / M2_PER_KM2,
            }
        )
    return pd.DataFrame(rows)


def overlap_area_table(overlaps: gpd.GeoDataFrame, area_crs: str) -> pd.DataFrame:
    """Areas of the cumulative levels (≥ n) and of exactly n overlapping complexes."""
    table = area_table(overlaps, "overlap_level", area_crs)
    table["area_exactly_n_km2"] = exactly_n_areas(table["area_km2"].tolist())
    return table


def area_report(
    complexes: dict[str, gpd.GeoDataFrame], overlaps: dict[str, gpd.GeoDataFrame], area_crs: str
) -> pd.DataFrame:
    """Long-format area report for all storage types, complexes and overlap levels."""
    frames = []
    for st, gdf in complexes.items():
        t = area_table(gdf, "name", area_crs).rename(columns={"name": "feature"})
        t.insert(0, "dataset", "complexes")
        t.insert(0, "storage_type", st)
        frames.append(t)
    for st, gdf in overlaps.items():
        t = overlap_area_table(gdf, area_crs)
        t["feature"] = [f">={n}" for n in t.pop("overlap_level")]
        t.insert(0, "dataset", "overlap")
        t.insert(0, "storage_type", st)
        frames.append(t)
    cols = [
        "storage_type",
        "dataset",
        "feature",
        "area_native_km2",
        "area_km2",
        "area_exactly_n_km2",
        "valid_after_reprojection",
        "repair_delta_km2",
    ]
    return pd.concat(frames, ignore_index=True).reindex(columns=cols)
