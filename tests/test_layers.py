from __future__ import annotations

import dataclasses

import geopandas as gpd
import pyproj
import pytest
import shapely
from conftest import square, toy_config, write_shapefile
from shapely.geometry import MultiPolygon, Point, Polygon

from netto_null_atlas.config import load_config
from netto_null_atlas.layers import InputDataError, build_layer_table, dissolve, resolve_crs

GK3 = "EPSG:31467"


# --- Configuration ------------------------------------------------------------------------------


def test_bundled_definitions(cfg):
    assert cfg.analysis_crs == "EPSG:31467"
    assert cfg.area_crs == "EPSG:3035"
    assert [c.id for c in cfg.complexes] == [f"SBK{i}" for i in range(1, 10)]
    multi = {c.id: c.storage for c in cfg.complexes if len(c.storage) > 1}
    assert multi == {
        "SBK5": ("SK_Bunt", "SK_Musch-Unt_Mit"),
        "SBK9": ("SK_MJ", "SK_OJ", "SK_UnK_ObK"),
    }
    pairs = {s.name: (s.barrier_colour, s.storage_colour) for s in cfg.storage_types}
    assert pairs == {"Permanent": ("green", "kaki"), "Temporary": ("red", "beige")}


def test_config_rejects_unknown_unit(tmp_path, cfg):
    from netto_null_atlas.config import DEFAULT_CONFIG

    text = DEFAULT_CONFIG.read_text("utf-8").replace('barrier = "BK_Rot"', 'barrier = "BK_None"')
    (tmp_path / "bad.toml").write_text(text, "utf-8")
    with pytest.raises(ValueError, match="unknown barrier unit"):
        load_config(tmp_path / "bad.toml")


# --- Dissolve -----------------------------------------------------------------------------------


def test_dissolve_merges_overlapping_and_disjoint_parts():
    s = gpd.GeoSeries([square(0, 0, 2), square(1, 1, 2), square(10, 10)])
    g = dissolve(s)
    assert g.is_valid
    assert g.area == pytest.approx(4 + 4 - 1 + 1)
    assert len(shapely.get_parts(g)) == 2


def test_dissolve_discards_null_and_empty():
    s = gpd.GeoSeries([square(0, 0), None, Polygon(), square(5, 5)])
    assert dissolve(s).area == pytest.approx(2)


def test_dissolve_flattens_multipolygon_features():
    s = gpd.GeoSeries([MultiPolygon([square(0, 0), square(3, 0)]), square(6, 0)])
    assert len(shapely.get_parts(dissolve(s))) == 3


def test_dissolve_repairs_invalid_and_degenerate_geometry():
    ring_with_spike = Polygon([(0, 0), (2, 0), (2, 2), (2, 3), (2, 2), (0, 2)])
    zero_area = Polygon([(5, 5), (6, 6), (7, 7)])
    assert not ring_with_spike.is_valid
    g = dissolve(gpd.GeoSeries([ring_with_spike, zero_area]))
    assert g.is_valid
    assert g.area == pytest.approx(4)


def test_dissolve_of_nothing_is_empty():
    assert dissolve(gpd.GeoSeries([None, Polygon()])).is_empty


def test_dissolve_rejects_non_polygons():
    with pytest.raises(InputDataError, match="non-polygon"):
        dissolve(gpd.GeoSeries([square(0, 0), Point(5, 5)]))


def test_dissolve_preserves_z():
    pz = Polygon([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)])
    assert dissolve(gpd.GeoSeries([pz])).has_z


# --- CRS ----------------------------------------------------------------------------------------


def test_missing_crs_is_assigned():
    assert resolve_crs(None, GK3).to_epsg() == 31467


def test_equivalent_declared_crs_is_accepted():
    esri = pyproj.CRS(31467).to_wkt(pyproj.enums.WktVersion.WKT1_ESRI)
    assert resolve_crs(pyproj.CRS(esri), GK3).to_epsg() == 31467


def test_different_declared_crs_is_rejected():
    with pytest.raises(InputDataError, match="does not match"):
        resolve_crs(pyproj.CRS(4326), GK3, "x.shp")


# --- Layer table from shapefiles ----------------------------------------------------------------


@pytest.fixture
def toy_dir(tmp_path):
    d = tmp_path / "speicherkataster"
    d.mkdir()
    write_shapefile(d, "SK_A_ka", [square(0, 0, 2), square(1, 0, 2)])
    write_shapefile(d, "SK_A_bei", [square(0, 5)])
    write_shapefile(d, "SK_B_ka", [square(4, 0)], crs=GK3)
    write_shapefile(d, "BK_X_dgr", [square(0, 0, 10)])
    write_shapefile(d, "BK_X_dr", [square(0, 5, 10)])
    write_shapefile(d, "BK_Y_dr", [square(0, 0, 10)])
    return d


def test_layer_table_order_and_schema(toy_dir, cfg):
    t = build_layer_table(toy_dir, toy_config(cfg))
    assert list(zip(t["unit"], t["colour"], t["type"], strict=True)) == [
        ("SK_A", "beige", "SK"),
        ("SK_A", "kaki", "SK"),
        ("SK_B", "kaki", "SK"),
        ("BK_X", "green", "BK"),
        ("BK_X", "red", "BK"),
        ("BK_Y", "red", "BK"),
    ]
    assert t.crs.to_epsg() == 31467
    assert t.loc[1, "geometry"].area == pytest.approx(6)


def test_layer_table_rejects_foreign_crs(toy_dir, cfg):
    write_shapefile(toy_dir, "SK_B_bei", [square(0, 0)], crs="EPSG:4326")
    with pytest.raises(InputDataError, match=r"SK_B_bei\.shp"):
        build_layer_table(toy_dir, toy_config(cfg))


def test_layer_table_reports_missing_unit(toy_dir, cfg):
    c = dataclasses.replace(toy_config(cfg), storage_units=("SK_A", "SK_B", "SK_C"))
    with pytest.raises(InputDataError, match="SK_C"):
        build_layer_table(toy_dir, c)


def test_layer_table_reports_missing_directory(tmp_path, cfg):
    with pytest.raises(InputDataError, match="not found"):
        build_layer_table(tmp_path / "absent", cfg)
