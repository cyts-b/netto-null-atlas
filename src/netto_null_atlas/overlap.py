"""Cumulative overlap of storage-barrier complexes.

For complexes G_1 … G_N, overlap level n is the region covered by at least n complexes:

    L_n = ⋃ { G_i1 ∩ … ∩ G_in : i1 < … < in }

L_1 is the union of all complexes. Higher levels are found by a depth-first enumeration of index
combinations in ascending order. A combination is extended only while its running intersection
still intersects the next complex, so empty branches are pruned. Intersections are formed between
zero-buffered (repaired) operands. Consequently L_{n+1} ⊆ L_n, and

    Σ_n area(L_n) = Σ_i area(G_i),

because every point covered by exactly k complexes is counted once in each of L_1 … L_k.

Note: complexes that touch only along their boundary intersect, so their (zero-area) contact
geometry is part of the next level.
"""

from __future__ import annotations

from collections.abc import Sequence

import geopandas as gpd
import shapely
from shapely.geometry.base import BaseGeometry

OVERLAP_COLUMNS = ["overlap_level"]


def cumulative_overlaps(geometries: Sequence[BaseGeometry]) -> list[BaseGeometry]:
    """Return [L_1, L_2, …], where L_n is covered by at least n of the input geometries.

    The list ends at the highest level with a non-empty intersection test, so its length never
    exceeds the number of inputs.
    """
    geoms = list(geometries)
    if not geoms:
        return []
    levels: list[BaseGeometry] = [shapely.union_all(geoms)]

    def extend(shape: BaseGeometry, candidates: Sequence[int], level: int) -> None:
        # `level` is the 0-based index of the level the next intersection contributes to.
        for pos, j in enumerate(candidates):
            other = geoms[j]
            if not shape.intersects(other):
                continue
            part = shape.buffer(0).intersection(other.buffer(0))
            if level < len(levels):
                levels[level] = shapely.union_all([levels[level].buffer(0), part])
            else:
                levels.append(part)
            extend(part, candidates[pos + 1 :], level + 1)

    for i, g in enumerate(geoms):
        extend(g, range(i + 1, len(geoms)), 1)
    return levels


def build_overlaps(complexes: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Cumulative overlap levels of a set of complexes, in their row order."""
    levels = cumulative_overlaps(list(complexes.geometry))
    return gpd.GeoDataFrame(
        {"overlap_level": list(range(1, len(levels) + 1))}, geometry=levels, crs=complexes.crs
    )


def exactly_n_areas(level_areas: Sequence[float]) -> list[float]:
    """Area covered by exactly n inputs: area(L_n) − area(L_{n+1})."""
    a = list(level_areas)
    return [a[k] - (a[k + 1] if k + 1 < len(a) else 0.0) for k in range(len(a))]
