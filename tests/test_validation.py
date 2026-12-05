"""Behaviour of the geometric equivalence criteria on synthetic geometries."""

from __future__ import annotations

import math

import geopandas as gpd
import pytest
from conftest import square
from shapely.geometry import MultiPolygon, Polygon, box

from netto_null_atlas.areas import area_table
from netto_null_atlas.validation import (
    FAIL,
    PASS,
    REVIEW,
    compare_datasets,
    compare_geometries,
    max_disagreement_width,
    topology,
)
from netto_null_atlas.workflow import Paths, write_gpkg


def test_identical_geometries_pass():
    r = compare_geometries("a", square(0, 0, 1000), square(0, 0, 1000))
    assert r.status == PASS
    assert r.rel_area_diff == r.rel_symdiff == r.max_width_m == 0


def test_disagreement_width_of_a_strip():
    # A 0.01 m wide strip: inscribed circle diameter = strip width.
    assert max_disagreement_width(box(0, 0, 100, 0.01)) == pytest.approx(0.01, abs=2e-5)


def test_shifted_edge_fails():
    r = compare_geometries("a", box(0, 0, 1000, 1000), box(0, 0, 1000.01, 1000))
    assert r.status == FAIL
    assert r.max_width_m == pytest.approx(0.01, abs=2e-5)


def test_zero_area_spike_is_not_a_failure():
    ref = box(0, 0, 1000, 1000)
    spike = Polygon(
        [(0, 0), (1000, 0), (1000, 500), (1027, 500), (1000, 500), (1000, 1000), (0, 1000)]
    )
    r = compare_geometries("a", spike, ref)
    assert r.status == PASS
    assert r.hausdorff_m == pytest.approx(27)


def test_topology_mismatch_requires_review():
    ref = MultiPolygon([box(0, 0, 1, 1), box(1, 0, 2, 1)])  # two parts touching along an edge
    cand = box(0, 0, 2, 1)
    r = compare_geometries("a", ref, cand)
    assert topology(ref) == (2, 0)
    assert r.status == REVIEW
    assert "manual review" in r.issues[0]


def test_zero_area_reference_is_handled():
    empty = Polygon()
    assert compare_geometries("a", empty, empty).status == PASS
    r = compare_geometries("a", empty, square(0, 0))
    assert r.status == FAIL
    assert math.isinf(r.rel_area_diff)


def test_invalid_candidate_fails():
    bowtie = Polygon([(0, 0), (1, 1), (1, 0), (0, 1)])
    assert compare_geometries("a", bowtie, bowtie).status == FAIL


def gdf(names, geoms, crs="EPSG:31467"):
    return gpd.GeoDataFrame({"name": names}, geometry=geoms, crs=crs)


def test_features_are_matched_by_identifier_not_position():
    ref = gdf(["A", "B"], [square(0, 0), square(5, 5)])
    cand = gdf(["B", "A"], [square(5, 5), square(0, 0)])
    assert compare_datasets("x", ref, cand, ["name"]).status == PASS


def test_dataset_level_mismatches():
    ref = gdf(["A", "B"], [square(0, 0), square(5, 5)])
    r = compare_datasets("x", ref, gdf(["A", "C"], [square(0, 0), square(5, 5)]), ["name"])
    assert r.status == FAIL and "identifier sets differ" in r.issues[0]
    r = compare_datasets("x", ref, gdf(["A", "B"], list(ref.geometry), crs="EPSG:3035"), ["name"])
    assert r.status == FAIL and "CRS" in r.issues[0]
    r = compare_datasets("x", ref, ref.iloc[:1], ["name"])
    assert r.status == FAIL


def test_area_report_repairs_only_reporting_copy():
    bowtie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2)])
    g = gdf(["A"], [bowtie], crs="EPSG:3035")
    t = area_table(g, "name", "EPSG:3035")
    assert not t.loc[0, "valid_after_reprojection"]
    assert t.loc[0, "area_km2"] * 1e6 == pytest.approx(2)  # two triangles
    assert t.loc[0, "repair_delta_km2"] * 1e6 == pytest.approx(2)  # raw ring area cancels to 0
    assert not g.geometry.iloc[0].is_valid  # analytical geometry untouched


def test_outputs_never_written_into_inputs(tmp_path):
    paths = Paths.create(tmp_path)
    g = gdf(["A"], [square(0, 0)])
    from netto_null_atlas.layers import InputDataError

    for target in (tmp_path / "raw" / "x.gpkg", tmp_path / "reference" / "2021" / "x.gpkg"):
        with pytest.raises(InputDataError, match="protected"):
            write_gpkg(g, target, paths)
    assert write_gpkg(g, paths.processed / "x.gpkg", paths).exists()
