"""Map figures on synthetic geometries (requires the optional `viz` dependencies)."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, box

pytest.importorskip("cartopy")
pytest.importorskip("matplotlib")

from matplotlib.backends.backend_agg import FigureCanvasAgg

import netto_null_atlas
from netto_null_atlas import cli
from netto_null_atlas import plotting as pl
from netto_null_atlas import workflow as wf
from netto_null_atlas.overlap import build_overlaps, exactly_n_areas

CRS = "EPSG:31467"
X0, Y0 = 3_450_000.0, 5_550_000.0
KM = 1000.0


def sq(dx_km: float, dy_km: float, size_km: float):
    return box(
        X0 + dx_km * KM, Y0 + dy_km * KM, X0 + (dx_km + size_km) * KM, Y0 + (dy_km + size_km) * KM
    )


def complexes(geoms) -> gpd.GeoDataFrame:
    n = len(geoms)
    return gpd.GeoDataFrame(
        {
            "name": [f"SBK{i + 1}" for i in range(n)],
            "storage": ["SK_A/SK_B" if i == 0 else "SK_A" for i in range(n)],
            "barrier": ["BK_X"] * n,
        },
        geometry=list(geoms),
        crs=CRS,
    )


def land_and_states():
    land = gpd.GeoDataFrame(
        {"GF": [9, 8]},
        geometry=[sq(-150, -250, 500), sq(400, 400, 10)],  # the GF = 8 water area is ignored
        crs=CRS,
    ).to_crs("EPSG:25832")
    states = gpd.GeoDataFrame(
        {"AGZ": [2, 4]},
        geometry=[
            LineString([(X0, Y0 - 250 * KM), (X0, Y0 + 250 * KM)]),
            LineString([(X0 - 150 * KM, Y0), (X0 + 350 * KM, Y0)]),
        ],
        crs=CRS,
    ).to_crs("EPSG:25832")
    return land, states


# Permanent: three nested squares (levels 1–3) plus one disjoint square.
PERMANENT = [sq(0, 0, 200), sq(50, 50, 100), sq(75, 75, 50), sq(250, 200, 40)]
# Temporary: two partly overlapping squares; complex 3 is empty.
TEMPORARY = [sq(-100, -200, 150), sq(-50, -150, 200), shapely.Polygon()]


def make_inputs(perm=PERMANENT, temp=TEMPORARY):
    c = {"Permanent": complexes(perm), "Temporary": complexes(temp)}
    o = {k: build_overlaps(v) for k, v in c.items()}
    return c, o


@pytest.fixture(scope="module")
def data() -> pl.MapData:
    c, o = make_inputs()
    land, states = land_and_states()
    return pl.prepare_map_data(c, o, land, states[states["AGZ"] == 2])


@pytest.fixture
def data_dir(tmp_path, cfg) -> Path:
    """A complete synthetic data directory with processed outputs and boundaries."""
    paths = wf.Paths.create(tmp_path / "data")
    c, o = make_inputs()
    for st in cfg.storage_types:
        wf.write_gpkg(c[st.name], paths.complexes_file(st.name), paths)
        wf.write_gpkg(o[st.name], paths.overlap_file(st.name), paths)
    land, states = land_and_states()
    paths.borders_file().parent.mkdir(parents=True)
    land.to_file(paths.borders_file(), layer=pl.LAND_LAYER, engine="pyogrio")
    states.to_file(paths.borders_file(), layer=pl.LINE_LAYER, engine="pyogrio")
    return paths.data_dir


def digest(directory: Path) -> dict[str, str]:
    return {
        str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(directory.rglob("*"))
        if p.is_file() and "figures" not in p.parts
    }


# --- Overlap and footprint classes ------------------------------------------------------------


def test_overlap_classes_cumulative_and_exact():
    _, o = make_inputs()
    cum = pl.overlap_classes(o["Permanent"])
    exact = pl.overlap_classes(o["Permanent"], exact=True)
    assert list(cum["n"]) == [1, 2, 3]
    assert list(cum["label"]) == ["1 SBK", "2 SBKs", "3 SBKs"]
    level_areas = [g.area for g in o["Permanent"].sort_values("overlap_level").geometry]
    assert np.allclose(cum.area, level_areas)
    # Exactly n: 200² − 100² + 40², 100² − 50², 50² (km²).
    assert np.allclose(exact.area / KM**2, [40000 - 10000 + 1600, 7500, 2500])
    assert np.allclose(exact.area, exactly_n_areas(level_areas))
    # Exact classes are disjoint and cover L1.
    assert shapely.union_all(exact.geometry).symmetric_difference(cum.geometry[0]).area < 1e-6


@pytest.mark.parametrize("n_complexes", [1, 5, 7])
def test_dynamic_maximum_level(n_complexes):
    geoms = [sq(i * 10, 0, 100) for i in range(n_complexes)]  # staggered: max level = n
    cls = pl.overlap_classes(build_overlaps(complexes(geoms)))
    assert list(cls["n"]) == list(range(1, n_complexes + 1))
    assert cls["label"].iloc[-1] == pl.count_label(n_complexes)
    for style in (pl.ATLAS, pl.PUBLICATION):
        colours = pl.overlap_colours(style, "Permanent", n_complexes)
        assert len(set(colours)) == n_complexes
        lum = [np.mean(pl.mpl.colors.to_rgb(c)) for c in colours]
        assert lum == sorted(lum, reverse=True)  # darker = more complexes


def test_atlas_colours_sample_colour_map_at_k_over_n():
    cmap = pl.mpl.colormaps["Reds"]
    expected = [pl.mpl.colors.to_hex(cmap(k / 4)) for k in range(1, 5)]
    assert pl.overlap_colours(pl.ATLAS, "Permanent", 4) == expected


def test_zero_area_contact_is_not_a_class():
    # Two squares touching along an edge: level 2 is a zero-area line.
    o = build_overlaps(complexes([sq(0, 0, 10), sq(10, 0, 10)]))
    assert len(o) == 2
    cls = pl.overlap_classes(o)
    assert list(cls["n"]) == [1]


def test_overlap_level_gaps_rejected():
    o = build_overlaps(complexes([sq(0, 0, 10), sq(5, 0, 10)]))
    o["overlap_level"] = [1, 3]
    with pytest.raises(ValueError, match="without gaps"):
        pl.overlap_classes(o)


def test_empty_overlap_has_no_classes():
    o = build_overlaps(complexes([shapely.Polygon()]))
    assert len(pl.overlap_classes(o)) == 0


def test_footprint_classes():
    _, o = make_inputs()
    fp = pl.footprint_classes(o, ("Permanent", "Temporary"))
    perm = shapely.union_all(PERMANENT)
    temp = shapely.union_all(TEMPORARY)
    assert list(fp["class"]) == ["Permanent only", "Temporary only", "both"]
    assert np.isclose(fp.area[0], perm.difference(temp).area)
    assert np.isclose(fp.area[1], temp.difference(perm).area)
    assert np.isclose(fp.area[2], perm.intersection(temp).area)
    assert fp.area[2] > 0


def test_plotting_copies_leave_inputs_unchanged():
    c, o = make_inputs()
    before = {
        k: list(v.geometry.to_wkb())
        for k, v in {**c, **{k + "_o": v for k, v in o.items()}}.items()
    }
    land, states = land_and_states()
    data = pl.prepare_map_data(c, o, land, states, display_crs="EPSG:3035")
    after = {
        k: list(v.geometry.to_wkb())
        for k, v in {**c, **{k + "_o": v for k, v in o.items()}}.items()
    }
    assert before == after
    assert data.complexes["Permanent"].crs.to_epsg() == 3035
    assert c["Permanent"].crs.to_epsg() == 31467


def test_extent_contains_all_geometry(data):
    x0, x1, y0, y1 = data.extent
    for gdf in data.complexes.values():
        bx0, by0, bx1, by1 = gdf.total_bounds
        assert x0 < bx0 and bx1 < x1 and y0 < by0 and by1 < y1


def test_geographic_display_crs_rejected():
    c, o = make_inputs()
    land, _ = land_and_states()
    with pytest.raises(ValueError, match="projected"):
        pl.prepare_map_data(c, o, land, display_crs="EPSG:4326")


# --- Figures ----------------------------------------------------------------------------------


def legend_texts(fig) -> list[str]:
    legends = list(fig.legends) + [ax.get_legend() for ax in fig.axes if ax.get_legend()]
    return [t.get_text() for leg in legends for t in leg.get_texts()]


def all_texts(fig) -> str:
    return "\n".join(t.get_text() for t in fig.findobj(pl.mpl.text.Text))


@pytest.mark.parametrize("style", [pl.ATLAS, pl.PUBLICATION], ids=lambda s: s.name)
@pytest.mark.parametrize("name", pl.FIGURES)
def test_figure_families(data, style, name):
    fig = pl.make_figure(name, data, style)
    text = all_texts(fig)
    assert "Speicher-Kataster" in text and "© BKG" in text and "data modified" in text
    maps = [ax for ax in fig.axes if hasattr(ax, "projection")]
    if name.endswith("_complexes"):
        assert sum(ax.get_visible() for ax in maps) == (4 if name.startswith("perm") else 3)
        assert "SBK1" in text and "Storage: SK_A + SK_B" in text and "Barrier: BK_X" in text
    elif name == "combined_footprints":
        assert len(maps) == 1
        assert legend_texts(fig)[2] == style.both_label
        assert any("Permanent" in t and "only" in t for t in legend_texts(fig))
    else:
        assert len(maps) == 2
        labels = legend_texts(fig)
        assert labels.count("1 SBK") == 2 and "3 SBKs" in labels and "4 SBKs" not in labels
    # Identical extents in every map panel.
    for ax in maps:
        assert np.allclose(ax.get_extent(), data.extent)
    if style.scale_bar:
        assert " km" in text


def test_empty_complex_panel(data):
    fig = pl.figure_complexes(data, "Temporary", pl.PUBLICATION)
    assert "no mapped footprint" in all_texts(fig)


def test_overlap_without_classes():
    c, o = make_inputs(temp=[sq(-100, -200, 50), sq(0, -200, 50)])  # disjoint: one level
    land, _ = land_and_states()
    data = pl.prepare_map_data(c, o, land)
    o_empty = {
        "Permanent": o["Permanent"],
        "Temporary": build_overlaps(complexes([shapely.Polygon()])),
    }
    data_empty = pl.prepare_map_data(c, o_empty, land)
    assert legend_texts(pl.figure_overlap(data, pl.PUBLICATION)).count("1 SBK") == 2
    assert "no overlapping complexes" in legend_texts(pl.figure_overlap(data_empty, pl.ATLAS))


def pixel(fig, ax, canvas, x, y) -> str:
    rgba = np.asarray(canvas.buffer_rgba())
    px, py = ax.transData.transform((x, y))
    return pl.mpl.colors.to_hex(rgba[rgba.shape[0] - round(py), round(px)][:3] / 255)


@pytest.mark.parametrize("style", [pl.ATLAS, pl.PUBLICATION], ids=lambda s: s.name)
def test_rendered_colour_is_exact_overlap_count(data, style):
    """A point covered by exactly k complexes is drawn in the colour of class k."""
    fig = pl.figure_overlap(data, style)
    canvas = FigureCanvasAgg(fig)
    canvas.draw()
    ax = [a for a in fig.axes if hasattr(a, "projection")][0 if style is pl.PUBLICATION else 1]
    colours = pl.overlap_colours(style, "Permanent", 3)
    # Centres of the exactly-1, exactly-2 and exactly-3 regions; plus the disjoint square.
    for (dx, dy), k in [((25, 25), 1), ((60, 60), 2), ((100, 100), 3), ((270, 220), 1)]:
        assert pixel(fig, ax, canvas, X0 + dx * KM, Y0 + dy * KM) == colours[k - 1]


def test_scale_factor_and_bar(data):
    # Gauss-Krüger zone 3 is true to scale on its central meridian (9° E).
    import pyproj

    t = pyproj.Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    assert abs(pl.scale_factor(pyproj.CRS(CRS), *t.transform(9.0, 51.0)) - 1) < 1e-5
    fig = pl.figure_footprints(data, pl.PUBLICATION)
    km = pl.scale_bar(fig.axes[0], data, pl.PUBLICATION)
    assert km in (50, 100, 200)


# --- Exports and CLI --------------------------------------------------------------------------


def test_save_formats(data, tmp_path):
    fig = pl.make_figure("spatial_overlap", data, pl.PUBLICATION)
    out = pl.save_figure(fig, tmp_path / "x" / "spatial_overlap", pl.FORMATS, dpi=50)
    assert [p.name for p in out] == [
        "spatial_overlap.png",
        "spatial_overlap.pdf",
        "spatial_overlap.svg",
    ]
    assert out[0].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert out[1].read_bytes()[:5] == b"%PDF-"
    svg = out[2].read_text("utf-8")
    assert "<text" in svg and "<image" not in svg  # text and geometry stay vector
    with pytest.raises(ValueError, match="unsupported format"):
        pl.save_figure(fig, tmp_path / "y", ["jpg"])


def test_svg_pdf_deterministic(data, tmp_path):
    fig = pl.make_figure("combined_footprints", data, pl.ATLAS)
    a = pl.save_figure(fig, tmp_path / "a" / "f", ["svg", "pdf"])
    b = pl.save_figure(fig, tmp_path / "b" / "f", ["svg", "pdf"])
    for p, q in zip(a, b, strict=True):
        assert p.read_bytes() == q.read_bytes()


def test_cli_plot_all(data_dir, tmp_path, capsys):
    before = digest(data_dir)
    fig_dir = tmp_path / "figs"
    rc = cli.main(
        ["plot", "--data-dir", str(data_dir), "--figure-dir", str(fig_dir), "--dpi", "40"]
    )
    assert rc == 0, capsys.readouterr().err
    for style in pl.STYLES:
        for name in pl.FIGURES:
            for fmt in pl.FORMATS:
                assert (fig_dir / style / f"{name}.{fmt}").stat().st_size > 0
    assert digest(data_dir) == before  # analytical inputs untouched


def test_cli_plot_selection_default_dir(data_dir):
    rc = cli.main(
        [
            "plot",
            "--data-dir",
            str(data_dir),
            "--style",
            "atlas",
            "--figure",
            "spatial_overlap",
            "--format",
            "png",
            "--dpi",
            "40",
        ]
    )
    assert rc == 0
    written = sorted(p.relative_to(data_dir) for p in (data_dir / "figures").rglob("*.*"))
    assert written == [Path("figures/atlas/spatial_overlap.png")]


def test_cli_plot_missing_outputs(tmp_path, capsys):
    assert cli.main(["plot", "--data-dir", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert "missing analytical outputs" in err and "netto-null-atlas run" in err


def test_cli_plot_missing_borders(data_dir, capsys):
    wf.Paths.create(data_dir).borders_file().unlink()
    assert cli.main(["plot", "--data-dir", str(data_dir)]) == 2
    assert "VG2500" in capsys.readouterr().err


def test_cli_plot_without_viz_dependencies(monkeypatch, data_dir, capsys):
    monkeypatch.setitem(sys.modules, "cartopy", None)
    monkeypatch.delitem(sys.modules, "netto_null_atlas.plotting")
    monkeypatch.delattr(netto_null_atlas, "plotting")
    assert cli.main(["plot", "--data-dir", str(data_dir)]) == 2
    assert "--extra viz" in capsys.readouterr().err


def test_headless_from_outside_repository(data_dir, tmp_path):
    env = {
        k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "MPLBACKEND")
    }
    work = tmp_path / "elsewhere"
    work.mkdir()
    r = subprocess.run(
        [
            sys.executable,
            "-m",
            "netto_null_atlas.cli",
            "plot",
            "--data-dir",
            str(data_dir),
            "--figure",
            "combined_footprints",
            "--style",
            "publication",
            "--format",
            "png",
            "--dpi",
            "40",
            "--figure-dir",
            "out",
        ],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert r.returncode == 0, r.stderr
    assert (work / "out" / "publication" / "combined_footprints.png").exists()


def test_analysis_does_not_import_visualisation():
    code = (
        "import sys, netto_null_atlas.cli, netto_null_atlas.workflow;"
        "print(any(m.split('.')[0] in ('matplotlib', 'cartopy') for m in sys.modules))"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert r.stdout.strip() == "False"
