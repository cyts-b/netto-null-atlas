from __future__ import annotations

import geopandas as gpd
import pytest
from conftest import square, toy_config

from netto_null_atlas.layers import InputDataError
from netto_null_atlas.sbk import build_complexes, storage_geometry


@pytest.fixture
def layers():
    rows = [
        ("SK_A", "kaki", "SK", square(0, 0, 4)),
        ("SK_B", "kaki", "SK", square(2, 0, 4)),
        ("SK_A", "beige", "SK", square(0, 0, 1)),
        ("SK_B", "beige", "SK", square(20, 20)),
        ("BK_X", "green", "BK", square(1, 0, 2)),
        ("BK_Y", "green", "BK", square(0, 0, 10)),
        ("BK_X", "red", "BK", square(10, 10)),
        ("BK_Y", "red", "BK", square(0, 0, 1)),
    ]
    return gpd.GeoDataFrame(
        rows, columns=["unit", "colour", "type", "geometry"], geometry="geometry", crs="EPSG:31467"
    )


def test_single_unit_complex_is_intersection(layers, cfg):
    sbk = build_complexes(layers, toy_config(cfg), "Permanent").set_index("name")
    expected = square(0, 0, 4).intersection(square(1, 0, 2))
    assert sbk.loc["SBK1", "geometry"].equals(expected)


def test_multi_unit_storage_is_union_before_intersection(layers, cfg):
    sbk = build_complexes(layers, toy_config(cfg), "Permanent").set_index("name")
    g = sbk.loc["SBK2", "geometry"]
    # (A ∪ B) ∩ Y: A = [0,4]², B = [2,6]×[0,4]; overlapping units are not double counted.
    assert g.area == pytest.approx(24)
    assert g.equals(square(0, 0, 4).union(square(2, 0, 4)))
    assert sbk.loc["SBK2", "storage"] == "SK_A/SK_B"


def test_single_unit_geometry_is_used_unchanged(layers):
    g = layers.geometry.iloc[0]
    assert storage_geometry(layers, ("SK_A",), "kaki") is g


def test_colour_pairing_selects_storage_type(layers, cfg):
    temp = build_complexes(layers, toy_config(cfg), "Temporary").set_index("name")
    assert temp.loc["SBK2", "geometry"].area == pytest.approx(1)


def test_empty_intersection_keeps_feature(layers, cfg):
    temp = build_complexes(layers, toy_config(cfg), "Temporary").set_index("name")
    assert temp.loc["SBK1", "geometry"].is_empty
    assert temp.loc["SBK3", "geometry"].is_empty
    assert len(temp) == 3


def test_output_order_schema_and_crs(layers, cfg):
    sbk = build_complexes(layers, toy_config(cfg), "Permanent")
    assert list(sbk.columns) == ["name", "storage", "barrier", "geometry"]
    assert list(sbk.name) == ["SBK1", "SBK2", "SBK3"]
    assert sbk.crs.to_epsg() == 31467


def test_missing_layer_is_an_error(layers, cfg):
    with pytest.raises(InputDataError, match="SK_B"):
        build_complexes(layers[layers.unit != "SK_B"], toy_config(cfg), "Permanent")
