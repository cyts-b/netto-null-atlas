"""Geometric equivalence of generated datasets with scientific reference datasets.

Features are matched by scientific identifier, never by row position. For each matched pair
(reference A, candidate A′), in the analysis CRS (EPSG:31467):

* relative area difference         |area(A′) − area(A)| / area(A)
* relative symmetric difference    area(A △ A′) / area(A)
* maximum disagreement width       2 × the largest maximum-inscribed-circle radius over the
                                   polygons of A △ A′ (the widest local disagreement; zero-area
                                   spikes contribute nothing)
* topology                         number of polygon parts and interior rings
* vertex Hausdorff distance        diagnostic only; sensitive to zero-area spikes

A feature passes if the three metric thresholds are met and its topology is equal. A topology
difference with otherwise passing metrics is reported as requiring manual review.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from itertools import pairwise

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry.base import BaseGeometry

MAX_REL_AREA_DIFF = 1e-9
MAX_REL_SYMDIFF = 1e-9
MAX_WIDTH_M = 1e-3
# Convergence tolerance of the maximum-inscribed-circle search (m). The returned radius is
# within this distance of the true radius, two orders of magnitude below MAX_WIDTH_M.
WIDTH_TOLERANCE_M = 1e-5

PASS, REVIEW, FAIL = "pass", "review", "fail"


def topology(geom: BaseGeometry) -> tuple[int, int]:
    """(number of polygon parts, number of interior rings)."""
    parts = [p for p in shapely.get_parts(geom) if p.geom_type == "Polygon" and not p.is_empty]
    return len(parts), int(sum(len(p.interiors) for p in parts))


def max_disagreement_width(diff: BaseGeometry, tolerance: float = WIDTH_TOLERANCE_M) -> float:
    """Twice the largest maximum-inscribed-circle radius over the polygons of `diff`."""
    polys = [p for p in shapely.get_parts(diff) if p.geom_type == "Polygon" and p.area > 0]
    if not polys:
        return 0.0
    return 2.0 * max(shapely.maximum_inscribed_circle(p, tolerance).length for p in polys)


def _segments(geom: BaseGeometry) -> shapely.STRtree:
    rings = shapely.get_rings(shapely.get_parts(geom))
    segs = []
    for ring in rings:
        c = shapely.get_coordinates(ring)
        segs.append(np.stack([c[:-1], c[1:]], axis=1))
    return shapely.STRtree(shapely.linestrings(np.concatenate(segs)))


def vertex_hausdorff(a: BaseGeometry, b: BaseGeometry) -> float:
    """Largest distance from a vertex of either geometry to the boundary of the other."""
    if a.is_empty or b.is_empty:
        return 0.0 if a.is_empty and b.is_empty else math.inf

    def directed(x: BaseGeometry, y: BaseGeometry) -> float:
        pts = shapely.points(shapely.get_coordinates(x))
        _, d = _segments(y).query_nearest(pts, return_distance=True, all_matches=False)
        return float(d.max())

    return max(directed(a, b), directed(b, a))


def _relative(value: float, reference_area: float) -> float:
    """Relative metric; zero reference area gives 0 for zero value and inf otherwise."""
    if reference_area > 0:
        return value / reference_area
    return 0.0 if value == 0 else math.inf


@dataclass
class FeatureComparison:
    id: str
    area_reference_m2: float
    area_candidate_m2: float
    rel_area_diff: float
    rel_symdiff: float
    max_width_m: float
    hausdorff_m: float
    topology_reference: tuple[int, int]
    topology_candidate: tuple[int, int]
    candidate_valid: bool
    status: str = PASS
    issues: list[str] = field(default_factory=list)


def compare_geometries(feature_id: str, ref: BaseGeometry, cand: BaseGeometry) -> FeatureComparison:
    """Compare one candidate geometry with its reference geometry."""
    a, b = ref.area, cand.area
    diff = shapely.symmetric_difference(shapely.make_valid(ref), shapely.make_valid(cand))
    fc = FeatureComparison(
        id=feature_id,
        area_reference_m2=a,
        area_candidate_m2=b,
        rel_area_diff=_relative(abs(b - a), a),
        rel_symdiff=_relative(diff.area, a),
        max_width_m=max_disagreement_width(diff),
        hausdorff_m=vertex_hausdorff(ref, cand),
        topology_reference=topology(ref),
        topology_candidate=topology(cand),
        candidate_valid=bool(cand.is_valid),
    )
    if not fc.candidate_valid:
        fc.issues.append("candidate geometry invalid")
    if fc.rel_area_diff > MAX_REL_AREA_DIFF:
        fc.issues.append(f"relative area difference {fc.rel_area_diff:.2e} > {MAX_REL_AREA_DIFF}")
    if fc.rel_symdiff > MAX_REL_SYMDIFF:
        fc.issues.append(f"relative symmetric difference {fc.rel_symdiff:.2e} > {MAX_REL_SYMDIFF}")
    if fc.max_width_m > MAX_WIDTH_M:
        fc.issues.append(f"disagreement width {fc.max_width_m:.2e} m > {MAX_WIDTH_M} m")
    if fc.issues:
        fc.status = FAIL
    elif fc.topology_reference != fc.topology_candidate:
        fc.status = REVIEW
        fc.issues.append(
            f"topology (parts, holes) {fc.topology_candidate} differs from reference "
            f"{fc.topology_reference}: manual review required"
        )
    return fc


@dataclass
class DatasetComparison:
    name: str
    status: str
    issues: list[str]
    features: list[FeatureComparison]

    def summary(self) -> dict:
        f = self.features
        return {
            "name": self.name,
            "status": self.status,
            "issues": self.issues,
            "n_features": len(f),
            "max_rel_area_diff": max((x.rel_area_diff for x in f), default=0.0),
            "max_rel_symdiff": max((x.rel_symdiff for x in f), default=0.0),
            "max_width_m": max((x.max_width_m for x in f), default=0.0),
            "max_hausdorff_m": max((x.hausdorff_m for x in f), default=0.0),
            "features": [asdict(x) for x in f],
        }


def _keys(gdf: gpd.GeoDataFrame, id_columns: list[str]) -> list[str]:
    return ["|".join(str(v) for v in row) for row in gdf[id_columns].itertuples(index=False)]


def compare_datasets(
    name: str,
    reference: gpd.GeoDataFrame,
    candidate: gpd.GeoDataFrame,
    id_columns: list[str],
) -> DatasetComparison:
    """Compare two datasets whose identifier columns have the same names.

    Dataset-level requirements: identical CRS, feature count and identifier set; unique
    identifiers. Per-feature comparison follows `compare_geometries`.
    """
    issues: list[str] = []
    if reference.crs is None or candidate.crs is None or not reference.crs.equals(candidate.crs):
        issues.append(f"CRS differs: reference {reference.crs}, candidate {candidate.crs}")
    if len(reference) != len(candidate):
        issues.append(
            f"feature count differs: reference {len(reference)}, candidate {len(candidate)}"
        )
    ref_keys, cand_keys = _keys(reference, id_columns), _keys(candidate, id_columns)
    if len(set(ref_keys)) != len(ref_keys) or len(set(cand_keys)) != len(cand_keys):
        issues.append("identifiers are not unique")
    if set(ref_keys) != set(cand_keys):
        issues.append(
            f"identifier sets differ: missing {sorted(set(ref_keys) - set(cand_keys))}, "
            f"unexpected {sorted(set(cand_keys) - set(ref_keys))}"
        )
    cand_by_key = dict(zip(cand_keys, candidate.geometry, strict=True))
    features = [
        compare_geometries(k, g, cand_by_key[k])
        for k, g in zip(ref_keys, reference.geometry, strict=True)
        if k in cand_by_key
    ]
    statuses = {f.status for f in features}
    if issues or FAIL in statuses:
        status = FAIL
    elif REVIEW in statuses:
        status = REVIEW
    else:
        status = PASS
    return DatasetComparison(name, status, issues, features)


# --- Mathematical invariants of cumulative overlap levels -------------------------------------


def nesting_excess(levels: list[BaseGeometry]) -> list[float]:
    """For each n ≥ 2: area(L_n \\ L_{n-1}) / area(L_n); zero if L_n ⊆ L_{n-1}."""
    out = []
    for prev, cur in pairwise(levels):
        out.append(_relative(shapely.difference(cur, prev).area, cur.area))
    return out


def area_identity_error(levels: list[BaseGeometry], complexes: list[BaseGeometry]) -> float:
    """Relative deviation |Σ area(L_n) − Σ area(G_i)| / Σ area(G_i)."""
    total = sum(g.area for g in complexes)
    return _relative(abs(sum(g.area for g in levels) - total), total)
