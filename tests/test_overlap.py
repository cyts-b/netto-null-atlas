from __future__ import annotations

import itertools
import random

import geopandas as gpd
import pytest
import shapely
from conftest import square
from shapely.geometry import Polygon, box

from netto_null_atlas.overlap import build_overlaps, cumulative_overlaps, exactly_n_areas
from netto_null_atlas.validation import area_identity_error, nesting_excess


def brute_force_levels(geoms):
    """L_n as the union of all n-wise intersections, by explicit enumeration."""
    levels = []
    for n in range(1, len(geoms) + 1):
        parts = [shapely.intersection_all(c) for c in itertools.combinations(geoms, n)]
        u = shapely.union_all(parts)
        if u.is_empty:
            break
        levels.append(u)
    return levels


def assert_invariants(levels, geoms):
    assert len(levels) <= len(geoms)
    assert all(e <= 1e-12 for e in nesting_excess(levels))
    assert area_identity_error(levels, geoms) <= 1e-12
    assert all(a >= -1e-9 for a in exactly_n_areas([g.area for g in levels]))


def test_no_inputs():
    assert cumulative_overlaps([]) == []


def test_disjoint():
    geoms = [square(0, 0), square(2, 0), square(4, 0)]
    levels = cumulative_overlaps(geoms)
    assert len(levels) == 1
    assert levels[0].area == pytest.approx(3)


def test_two_overlapping():
    a, b = square(0, 0, 2), square(1, 1, 2)
    levels = cumulative_overlaps([a, b])
    assert [g.area for g in levels] == pytest.approx([7, 1])
    assert levels[1].equals(a.intersection(b))
    assert_invariants(levels, [a, b])


def test_nested():
    big, small = square(0, 0, 10), square(2, 2, 3)
    levels = cumulative_overlaps([big, small])
    assert levels[0].equals(big)
    assert levels[1].equals(small)


def test_identical_polygons_reach_every_level():
    geoms = [square(0, 0)] * 4
    levels = cumulative_overlaps(geoms)
    assert len(levels) == 4
    assert all(g.equals(square(0, 0)) for g in levels)
    assert exactly_n_areas([g.area for g in levels]) == pytest.approx([0, 0, 0, 1])


def test_staggered_squares_known_counts():
    # Strips [0,3], [1,4], [2,5], [2.5,3.5] along x, height 1.
    geoms = [box(0, 0, 3, 1), box(1, 0, 4, 1), box(2, 0, 5, 1), box(2.5, 0, 3.5, 1)]
    levels = cumulative_overlaps(geoms)
    assert [g.area for g in levels] == pytest.approx([5, 3, 1.5, 0.5])
    assert exactly_n_areas([g.area for g in levels]) == pytest.approx([2, 1.5, 1, 0.5])
    assert_invariants(levels, geoms)


def test_empty_pairwise_intersections_are_pruned():
    geoms = [square(0, 0), square(5, 5), square(0.5, 0.5)]
    levels = cumulative_overlaps(geoms)
    assert len(levels) == 2
    assert levels[1].area == pytest.approx(0.25)


def test_boundary_contact_yields_zero_area_level():
    levels = cumulative_overlaps([square(0, 0), square(1, 0)])
    assert len(levels) == 2
    assert levels[1].area == 0
    assert levels[1].geom_type == "LineString"


def test_empty_input_geometry_contributes_nothing():
    levels = cumulative_overlaps([square(0, 0), Polygon(), square(0.5, 0)])
    assert [g.area for g in levels] == pytest.approx([1.5, 0.5])


@pytest.mark.parametrize("seed", range(5))
def test_matches_brute_force_on_random_rectangles(seed):
    rng = random.Random(seed)
    geoms = []
    for _ in range(7):
        x, y = rng.uniform(0, 10), rng.uniform(0, 10)
        geoms.append(box(x, y, x + rng.uniform(1, 6), y + rng.uniform(1, 6)))
    levels = cumulative_overlaps(geoms)
    expected = brute_force_levels(geoms)
    assert len(levels) == len(expected)
    for got, exp in zip(levels, expected, strict=True):
        assert shapely.symmetric_difference(got, exp).area <= 1e-9 * exp.area
    assert_invariants(levels, geoms)


def test_build_overlaps_schema():
    gdf = gpd.GeoDataFrame(geometry=[square(0, 0, 2), square(1, 1, 2)], crs="EPSG:31467")
    out = build_overlaps(gdf)
    assert list(out.overlap_level) == [1, 2]
    assert out.crs.to_epsg() == 31467


def test_exactly_n():
    assert exactly_n_areas([10, 4, 1]) == [6, 3, 1]
    assert exactly_n_areas([]) == []
