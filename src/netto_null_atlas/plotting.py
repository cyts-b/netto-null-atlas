"""Map figures of the storage-barrier complexes and their overlap.

Requires the optional ``viz`` dependencies (Matplotlib, Cartopy). The analytical modules never
import this module. Figures are built on ``matplotlib.figure.Figure`` objects without pyplot, so
rendering needs no display and no interactive backend.

All reprojection, overlay and selection performed here acts on temporary plotting copies; the
analytical datasets are read, never modified or written.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import cartopy.crs as ccrs
import geopandas as gpd
import matplotlib as mpl
import numpy as np
import pyproj
import shapely
from matplotlib.figure import Figure
from matplotlib.patches import Patch, Rectangle
from shapely.geometry.base import BaseGeometry

from .config import Config
from .layers import InputDataError
from .workflow import Paths, read_gpkg

FIGURES = ("permanent_complexes", "temporary_complexes", "combined_footprints", "spatial_overlap")
STYLES = ("atlas", "publication")
FORMATS = ("png", "pdf", "svg")
DEFAULT_DISPLAY_CRS = "EPSG:31467"

ATTRIBUTION_BGR = (
    "Complexes derived from the BGR Speicher-Kataster Deutschland (Müller & Reinhold 2011)."
)
ATTRIBUTION_BKG = (
    "Boundaries: VG2500 © BKG (2025) dl-de/by-2-0, data modified; sources:\n"
    "https://sgx.geodatenzentrum.de/web_public/gdz/datenquellen/datenquellen_vg_nuts.pdf"
)

# VG2500: national land area (GF = 9 excludes Lake Constance and coastal waters) and the line
# layer, in which AGZ = 2 marks state (Land) boundaries.
LAND_LAYER, LINE_LAYER = "vg2500_sta", "vg2500_li"
STATE_BOUNDARY_AGZ = 2


# --- Styles -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Style:
    """Visual conventions of one figure style. Colours are keyed by storage-type name."""

    name: str
    land: str
    coast: str | None  # national outline colour; None = no outline
    coast_width: float
    states: str | None  # state boundary colour; None = not drawn
    type_colour: dict[str, str]
    type_label: dict[str, str]
    both_colour: str
    both_label: str
    overlap_cmap: dict[str, str]
    # Fraction of the colour map used for n = 1 … N. None reproduces k/N sampling.
    cmap_range: tuple[float, float] | None
    gridlines: bool
    scale_bar: bool
    rc: dict = field(default_factory=dict)
    panel_title_size: float = 8.0
    label_size: float = 6.0
    attribution_size: float = 5.0
    attribution_colour: str = "#666666"
    edge_width: float = 0.15  # pt; same-colour edge that closes antialiasing seams


_COMMON_RC = {
    "font.family": "DejaVu Sans",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
    "svg.hashsalt": "netto-null-atlas",
    "path.simplify": False,
}

PUBLICATION = Style(
    name="publication",
    land="#ebebeb",
    coast="#6e6e6e",
    coast_width=0.4,
    states="#ffffff",
    # Okabe–Ito-derived hues: blue vs orange stays distinct under the common colour-vision
    # deficiencies; the overlap class is separated from both by lightness.
    type_colour={"Permanent": "#2f6faa", "Temporary": "#e69f00"},
    type_label={
        "Permanent": "Permanent (storage and barrier > 800 m)",
        "Temporary": "Temporary (storage < 800 m)",
    },
    both_colour="#3b2a4f",
    both_label="Permanent and temporary",
    overlap_cmap={"Permanent": "Blues", "Temporary": "YlOrBr"},
    cmap_range=(0.35, 0.95),
    gridlines=True,
    scale_bar=True,
    rc={**_COMMON_RC, "font.size": 7.0, "legend.fontsize": 7.0, "legend.title_fontsize": 7.0},
)

# Conventions of the established Netto-Null Atlas maps: purple-tinted land, red = permanent,
# green = temporary, Reds/Greens sampled at k/N for exactly k complexes.
_ATLAS_LAND = (0.37254902, 0.16078431, 0.3254902)


def _over_white(rgb: Sequence[float], alpha: float) -> str:
    return mpl.colors.to_hex([alpha * c + (1 - alpha) for c in rgb])


ATLAS = Style(
    name="atlas",
    land=_over_white(_ATLAS_LAND, 0.2),
    coast=None,
    coast_width=0.5,
    states=None,
    type_colour={"Permanent": "#ff0000", "Temporary": "#008000"},
    type_label={"Permanent": "Permanent (>800m)", "Temporary": "Temporary (<800m)"},
    both_colour="#804000",
    both_label="Permanent and temporary",
    overlap_cmap={"Permanent": "Reds", "Temporary": "Greens"},
    cmap_range=None,
    gridlines=False,
    scale_bar=False,
    rc={**_COMMON_RC, "font.size": 9.0, "legend.fontsize": 9.0, "legend.title_fontsize": 9.0},
    panel_title_size=9.0,
    label_size=6.0,
)
# Overview maps of the atlas style use a lighter land tint with a dark national outline.
_ATLAS_OVERVIEW_LAND = _over_white(_ATLAS_LAND, 0.1)
_ATLAS_OUTLINE = mpl.colors.to_hex((0.3, 0.3, 0.3))

STYLE_BY_NAME = {s.name: s for s in (ATLAS, PUBLICATION)}


def overlap_colours(style: Style, storage_type: str, n_levels: int) -> list[str]:
    """Colours for exactly 1 … n_levels complexes, light to dark."""
    cmap = mpl.colormaps[style.overlap_cmap[storage_type]]
    if n_levels <= 0:
        return []
    if style.cmap_range is None:
        pos = np.arange(1, n_levels + 1) / n_levels
    else:
        lo, hi = style.cmap_range
        pos = np.linspace(lo, hi, n_levels) if n_levels > 1 else np.array([(lo + hi) / 2])
    return [mpl.colors.to_hex(cmap(p)) for p in pos]


def count_label(n: int) -> str:
    return f"{n} SBK" if n == 1 else f"{n} SBKs"


# --- Geometry preparation (plotting copies only) --------------------------------------------


def polygonal(geom: BaseGeometry | None) -> BaseGeometry:
    """Polygonal parts of a geometry; zero-area parts (contact lines, points) are dropped."""
    if geom is None or geom.is_empty:
        return shapely.MultiPolygon()
    parts = [p for p in shapely.get_parts(geom) if p.geom_type in ("Polygon", "MultiPolygon")]
    parts = [q for p in parts for q in shapely.get_parts(p) if q.area > 0]
    return shapely.MultiPolygon(parts) if parts else shapely.MultiPolygon()


def overlap_classes(overlaps: gpd.GeoDataFrame, exact: bool = False) -> gpd.GeoDataFrame:
    """Display classes n = 1 … N from the cumulative overlap levels Lₙ (≥ n complexes).

    Levels must be numbered 1 … K without gaps. N is the highest level with positive area;
    zero-area contact geometry is never a displayed class.

    With ``exact=False`` the geometry of class n is Lₙ itself. Because Lₙ₊₁ ⊆ Lₙ, drawing the
    classes in ascending order, each in its own colour, leaves exactly the region
    Eₙ = Lₙ \\ Lₙ₊₁ visible in colour n. This keeps vector exports at about half the size of
    drawing Eₙ, whose boundary repeats that of Lₙ₊₁. ``exact=True`` returns Eₙ explicitly.
    """
    levels = overlaps.sort_values("overlap_level")
    numbers = [int(v) for v in levels["overlap_level"]]
    if numbers != list(range(1, len(numbers) + 1)):
        raise ValueError(f"overlap levels must be 1 … K without gaps, got {numbers}")
    geoms = [polygonal(g) for g in levels.geometry]
    n_max = max((n for n, g in zip(numbers, geoms, strict=True) if g.area > 0), default=0)
    out = geoms[:n_max]
    if exact:
        out = [
            polygonal(g.difference(geoms[n])) if n < n_max else g
            for n, g in enumerate(out, start=1)
        ]
    return gpd.GeoDataFrame(
        {"n": list(range(1, n_max + 1)), "label": [count_label(n) for n in range(1, n_max + 1)]},
        geometry=out,
        crs=overlaps.crs,
    )


def footprint_classes(
    overlaps: dict[str, gpd.GeoDataFrame], types: Sequence[str]
) -> gpd.GeoDataFrame:
    """Footprints covered by only the first, only the second, or both storage types.

    The footprint of a storage type is its overlap level 1 (the union of its complexes).
    """
    a_name, b_name = types
    fp = {}
    for name in types:
        lv = overlaps[name]
        level1 = lv.loc[lv["overlap_level"] == 1, "geometry"]
        fp[name] = polygonal(level1.iloc[0]) if len(level1) else shapely.MultiPolygon()
    a, b = fp[a_name], fp[b_name]
    crs = overlaps[a_name].crs
    return gpd.GeoDataFrame(
        {"class": [f"{a_name} only", f"{b_name} only", "both"]},
        geometry=[polygonal(a.difference(b)), polygonal(b.difference(a)), polygonal(a & b)],
        crs=crs,
    )


@dataclass
class MapData:
    """Plotting copies of all map inputs, in the display CRS."""

    crs: pyproj.CRS
    types: tuple[str, ...]
    land: BaseGeometry
    states: list[BaseGeometry]
    complexes: dict[str, gpd.GeoDataFrame]
    overlaps: dict[str, gpd.GeoDataFrame]  # cumulative display classes, drawn ascending
    footprints: gpd.GeoDataFrame
    extent: tuple[float, float, float, float]  # x0, x1, y0, y1

    def projection(self) -> ccrs.Projection:
        """Cartopy projection of the display CRS, bounded by the map extent.

        Bounds from the CRS area of use (Gauss-Krüger zone 3 covers only 7.5–10.5° E) would
        clip the map; the common map extent is used instead.
        """
        proj = ccrs.Projection(self.crs.to_wkt())
        x0, x1, y0, y1 = self.extent
        proj.bounds = self.extent
        proj.threshold = min(x1 - x0, y1 - y0) / 1000.0
        return proj


def prepare_map_data(
    complexes: dict[str, gpd.GeoDataFrame],
    overlaps: dict[str, gpd.GeoDataFrame],
    land: gpd.GeoDataFrame,
    state_lines: gpd.GeoDataFrame | None = None,
    display_crs: str = DEFAULT_DISPLAY_CRS,
    pad: float = 0.03,
) -> MapData:
    """Derive display classes and reproject copies of all inputs to the display CRS."""
    crs = pyproj.CRS.from_user_input(display_crs)
    if not crs.is_projected:
        raise ValueError(f"display CRS must be projected: {display_crs}")
    types = tuple(complexes)
    if len(types) != 2 or set(types) != set(overlaps):
        raise ValueError("expected complexes and overlaps of the same two storage types")
    classes = {t: overlap_classes(overlaps[t]).to_crs(crs) for t in types}
    footprints = footprint_classes(overlaps, types).to_crs(crs)
    comp = {t: complexes[t].to_crs(crs) for t in types}
    land_geom = polygonal(land.to_crs(crs).union_all())
    states = [] if state_lines is None else list(state_lines.to_crs(crs).geometry)
    bounds = [land_geom.bounds] + [
        tuple(g.total_bounds) for g in comp.values() if not g.geometry.is_empty.all()
    ]
    bounds = [b for b in bounds if np.all(np.isfinite(b))]
    if not bounds:
        raise ValueError("no geometry to display")
    b = np.array(bounds)
    x0, y0, x1, y1 = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
    dx, dy = (x1 - x0) * pad, (y1 - y0) * pad
    extent = (float(x0 - dx), float(x1 + dx), float(y0 - dy), float(y1 + dy))
    return MapData(crs, types, land_geom, states, comp, classes, footprints, extent)


def load_map_data(paths: Paths, cfg: Config, display_crs: str = DEFAULT_DISPLAY_CRS) -> MapData:
    """Read the processed analytical datasets and the VG2500 boundaries (read-only)."""
    names = [st.name for st in cfg.storage_types]
    needed = [paths.complexes_file(n) for n in names] + [paths.overlap_file(n) for n in names]
    missing = [str(p) for p in needed if not p.exists()]
    if missing:
        raise InputDataError(
            "missing analytical outputs (run `netto-null-atlas run` first): " + ", ".join(missing)
        )
    if not paths.borders_file().exists():
        raise InputDataError(f"missing VG2500 boundary dataset: {paths.borders_file()}")
    land = gpd.read_file(paths.borders_file(), layer=LAND_LAYER, engine="pyogrio")
    land = land[land["GF"] == 9]
    lines = gpd.read_file(paths.borders_file(), layer=LINE_LAYER, engine="pyogrio")
    lines = lines[lines["AGZ"] == STATE_BOUNDARY_AGZ]
    return prepare_map_data(
        {n: read_gpkg(paths.complexes_file(n)) for n in names},
        {n: read_gpkg(paths.overlap_file(n)) for n in names},
        land,
        lines,
        display_crs,
    )


# --- Map elements -----------------------------------------------------------------------------


def _geoms(gdf_or_geom) -> list[BaseGeometry]:
    single = isinstance(gdf_or_geom, BaseGeometry)
    items = [gdf_or_geom] if single else list(gdf_or_geom.geometry)
    return [g for g in items if g is not None and not g.is_empty]


def _fill(ax, proj, geom, colour: str, style: Style, zorder: float) -> None:
    geoms = _geoms(geom)
    if geoms:
        ax.add_geometries(
            geoms,
            crs=proj,
            facecolor=colour,
            edgecolor=colour,
            linewidth=style.edge_width,
            zorder=zorder,
        )


def _map_axes(fig: Figure, rect, data: MapData, proj, style: Style, land: str | None = None):
    ax = fig.add_axes(rect, projection=proj)
    ax.set_extent(data.extent, crs=proj)
    ax.spines["geo"].set_visible(style.gridlines)
    ax.spines["geo"].set_linewidth(0.4)
    ax.spines["geo"].set_edgecolor("#9a9a9a")
    ax.add_geometries([data.land], crs=proj, facecolor=land or style.land, edgecolor="none")
    return ax


def _boundaries(ax, data: MapData, proj, style: Style, coast: str | None, width: float) -> None:
    """Boundaries drawn above the data: state lines (subtle) and the national outline."""
    if style.states and data.states:
        ax.add_geometries(
            data.states,
            crs=proj,
            facecolor="none",
            edgecolor=style.states,
            linewidth=0.3,
            alpha=0.8,
            zorder=5,
        )
    if coast:
        ax.add_geometries(
            [data.land.boundary],
            crs=proj,
            facecolor="none",
            edgecolor=coast,
            linewidth=width,
            zorder=6,
        )


def _gridlines(ax, style: Style, labels: bool) -> None:
    if not style.gridlines:
        return
    gl = ax.gridlines(
        crs=ccrs.PlateCarree(),
        draw_labels=labels,
        xlocs=range(-10, 30, 2),
        ylocs=range(40, 62, 2),
        linewidth=0.3,
        color="#9a9a9a",
        alpha=0.5,
        x_inline=False,
        y_inline=False,
        zorder=4,
    )
    if labels:
        gl.top_labels = gl.right_labels = False
        gl.xlabel_style = gl.ylabel_style = {"size": style.label_size, "color": "#555555"}
        gl.xpadding = gl.ypadding = 2


def scale_factor(crs: pyproj.CRS, x: float, y: float) -> float:
    """Ground distance (geodesic, m) per display unit along the x axis at (x, y)."""
    to_geo = pyproj.Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    step = 1000.0
    lon0, lat0 = to_geo.transform(x, y)
    lon1, lat1 = to_geo.transform(x + step, y)
    return pyproj.Geod(ellps="WGS84").inv(lon0, lat0, lon1, lat1)[2] / step


def _nice_length(km: float) -> int:
    for v in (500, 400, 300, 200, 100, 50, 20, 10, 5):
        if v <= km:
            return v
    return 1


def scale_bar(ax, data: MapData, style: Style, frac=(0.04, 0.93), max_frac=0.25) -> float:
    """Draw a two-segment scale bar calibrated geodesically at its own location.

    Returns the bar length in km. The scale of the display projection varies slightly across
    the map; the bar is exact at its position.
    """
    x0, x1, y0, y1 = data.extent
    xs, ys = x0 + frac[0] * (x1 - x0), y0 + frac[1] * (y1 - y0)
    k = scale_factor(data.crs, xs, ys)
    km = _nice_length(max_frac * (x1 - x0) * k / 1000.0)
    length = km * 1000.0 / k
    h = 0.008 * (y1 - y0)
    for i, colour in enumerate(("#333333", "#ffffff")):
        ax.add_patch(
            Rectangle(
                (xs + i * length / 2, ys),
                length / 2,
                h,
                facecolor=colour,
                edgecolor="#333333",
                linewidth=0.4,
                zorder=7,
            )
        )
    for pos, text in ((0, "0"), (length, f"{km:g} km")):
        ax.text(
            xs + pos,
            ys + 1.8 * h,
            text,
            ha="center",
            va="bottom",
            fontsize=style.label_size,
            color="#333333",
            zorder=7,
        )
    return km


def _attribution(fig: Figure, style: Style, y: float, x: float = 0.02) -> None:
    text = f"{ATTRIBUTION_BGR}\n{ATTRIBUTION_BKG}"
    fig.text(
        x,
        y,
        text,
        ha="left",
        va="bottom",
        fontsize=style.attribution_size,
        color=style.attribution_colour,
        linespacing=1.3,
    )


class _Layout:
    """Absolute (inch) layout of equally sized map panels, converted to figure fractions."""

    def __init__(
        self,
        width: float,
        panel_w: float,
        aspect: float,
        rows: int,
        cols: int,
        left: float,
        top: float,
        bottom: float,
        wgap: float,
        hgap: float,
    ):
        self.panel_w, self.panel_h = panel_w, panel_w * aspect
        self.width = width
        self.height = top + rows * self.panel_h + (rows - 1) * hgap + bottom
        self.left, self.top, self.bottom, self.wgap, self.hgap = left, top, bottom, wgap, hgap

    def rect(self, row: int, col: int) -> list[float]:
        x = self.left + col * (self.panel_w + self.wgap)
        y = self.height - self.top - (row + 1) * self.panel_h - row * self.hgap
        return [
            x / self.width,
            y / self.height,
            self.panel_w / self.width,
            self.panel_h / self.height,
        ]

    def fy(self, inches: float) -> float:
        return inches / self.height

    def fx(self, inches: float) -> float:
        return inches / self.width


def _aspect(data: MapData) -> float:
    x0, x1, y0, y1 = data.extent
    return (y1 - y0) / (x1 - x0)


def _legend(target, handles, labels, style: Style, **kw):
    kw.setdefault("frameon", False)
    kw.setdefault("handlelength", 1.2)
    kw.setdefault("handleheight", 1.0)
    kw.setdefault("handletextpad", 0.6)
    return target.legend(handles, labels, **kw)


def _patch(colour: str) -> Patch:
    return Patch(facecolor=colour, edgecolor="none")


# --- Figure families ------------------------------------------------------------------------


def _unit_label(row) -> str:
    storage = " + ".join(str(row["storage"]).split("/"))
    return f"Storage: {storage}\nBarrier: {row['barrier']}"


def _panel_heading(ax, title: str, subtitle: str, style: Style, align: str) -> None:
    """Identifier above a two-line unit label, offset in points so they never collide."""
    x = 0.0 if align == "left" else 0.5
    common = dict(
        xy=(x, 1.0),
        xycoords="axes fraction",
        textcoords="offset points",
        ha=align,
        va="bottom",
        annotation_clip=False,
    )
    ax.annotate(
        subtitle,
        xytext=(0, 3),
        fontsize=style.label_size,
        color="#444444",
        linespacing=1.15,
        **common,
    )
    lines = subtitle.count("\n") + 1
    ax.annotate(
        title,
        xytext=(0, 5 + lines * 1.2 * 1.15 * style.label_size),
        fontsize=style.panel_title_size,
        fontweight="bold" if style is PUBLICATION else "normal",
        **common,
    )


def figure_complexes(data: MapData, storage_type: str, style: Style) -> Figure:
    """3 × 3 panels, one storage-barrier complex each, at identical extent and scale."""
    gdf = data.complexes[storage_type]
    if len(gdf) > 9:
        raise ValueError(f"at most 9 complexes fit the 3 × 3 layout, got {len(gdf)}")
    proj = data.projection()
    pub = style is PUBLICATION
    title_h = 0.5
    lay = _Layout(
        width=6.9 if pub else 6.4,
        panel_w=2.1 if pub else 1.95,
        aspect=_aspect(data),
        rows=3,
        cols=3,
        left=0.15,
        top=title_h,
        bottom=0.78,
        wgap=0.15 if pub else 0.18,
        hgap=title_h,
    )
    colour = style.type_colour[storage_type]
    with mpl.rc_context(style.rc):
        fig = Figure(figsize=(lay.width, lay.height))
        for i in range(9):
            r, c = divmod(i, 3)
            ax = _map_axes(fig, lay.rect(r, c), data, proj, style)
            if i >= len(gdf):
                ax.set_visible(False)
                continue
            row = gdf.iloc[i]
            geom = polygonal(row.geometry)
            _fill(ax, proj, geom, colour, style, zorder=2)
            _boundaries(ax, data, proj, style, style.coast, 0.3)
            _gridlines(ax, style, labels=False)
            if geom.is_empty:
                ax.text(
                    0.5,
                    0.5,
                    "no mapped footprint",
                    transform=ax.transAxes,
                    ha="center",
                    va="center",
                    fontsize=style.label_size,
                    color="#555555",
                )
            _panel_heading(
                ax, str(row["name"]), _unit_label(row), style, "left" if pub else "center"
            )
            if style.scale_bar and i == 0:
                scale_bar(ax, data, style)
        _legend(
            fig,
            [_patch(colour)],
            [style.type_label[storage_type] + " — storage-barrier complex footprint"],
            style,
            loc="lower left",
            bbox_to_anchor=(lay.fx(lay.left), lay.fy(0.42)),
            borderaxespad=0,
        )
        _attribution(fig, style, lay.fy(0.08), x=lay.fx(lay.left))
    return fig


def figure_footprints(data: MapData, style: Style) -> Figure:
    """National overview: footprint of only one storage type, or of both."""
    proj = data.projection()
    a, b = data.types
    pub = style is PUBLICATION
    lay = _Layout(
        width=5.0,
        panel_w=3.9 if pub else 4.0,
        aspect=_aspect(data),
        rows=1,
        cols=1,
        left=0.55 if pub else 0.5,
        top=0.15,
        bottom=1.35 if pub else 1.3,
        wgap=0,
        hgap=0,
    )
    colours = [style.type_colour[a], style.type_colour[b], style.both_colour]
    if pub:
        labels = [f"{a} only", f"{b} only", style.both_label]
    else:
        labels = [f"{style.type_label[a]} only", f"{style.type_label[b]} only", style.both_label]
    land = style.land if pub else _ATLAS_OVERVIEW_LAND
    coast = style.coast if pub else _ATLAS_OUTLINE
    with mpl.rc_context(style.rc):
        fig = Figure(figsize=(lay.width, lay.height))
        ax = _map_axes(fig, lay.rect(0, 0), data, proj, style, land=land)
        for colour, geom in zip(colours, data.footprints.geometry, strict=True):
            _fill(ax, proj, geom, colour, style, zorder=2)
        _boundaries(ax, data, proj, style, coast, style.coast_width)
        _gridlines(ax, style, labels=pub)
        if style.scale_bar:
            scale_bar(ax, data, style)
        _legend(
            ax,
            [_patch(c) for c in colours],
            labels,
            style,
            loc="upper left",
            bbox_to_anchor=(0.0, -0.06 if pub else -0.01),
            borderaxespad=0,
            ncols=3 if pub else 1,
            title="Storage footprint" if pub else None,
            alignment="left",
            columnspacing=1.2,
        )
        if pub:
            note = "; ".join(
                f"{t}: {style.type_label[t].split('(')[1].rstrip(')')}" for t in (a, b)
            )
            fig.text(
                lay.fx(lay.left),
                lay.fy(0.5),
                note,
                ha="left",
                va="bottom",
                fontsize=style.label_size,
                color="#444444",
            )
        _attribution(fig, style, lay.fy(0.08), x=lay.fx(0.2))
    return fig


def figure_overlap(data: MapData, style: Style) -> Figure:
    """Side-by-side maps of the number of overlapping complexes (exactly n) per storage type."""
    proj = data.projection()
    pub = style is PUBLICATION
    # The atlas layout places temporary storage left, legends centre, permanent right.
    order = list(data.types) if pub else list(reversed(data.types))
    if pub:
        lay = _Layout(
            width=6.9,
            panel_w=3.0,
            aspect=_aspect(data),
            rows=1,
            cols=2,
            left=0.4,
            top=0.3,
            bottom=1.3,
            wgap=0.45,
            hgap=0,
        )
    else:
        lay = _Layout(
            width=10.0,
            panel_w=3.9,
            aspect=_aspect(data),
            rows=1,
            cols=2,
            left=0.1,
            top=0.1,
            bottom=0.55,
            wgap=2.0,
            hgap=0,
        )
    land = style.land if pub else _ATLAS_OVERVIEW_LAND
    coast = style.coast if pub else _ATLAS_OUTLINE
    with mpl.rc_context(style.rc):
        fig = Figure(figsize=(lay.width, lay.height))
        legends = []  # atlas: drawn together in the central column
        for col, st in enumerate(order):
            classes = data.overlaps[st]
            colours = overlap_colours(style, st, len(classes))
            ax = _map_axes(fig, lay.rect(0, col), data, proj, style, land=land)
            # Ascending order: the visible colour at a point is that of exactly n complexes.
            for n, (colour, geom) in enumerate(zip(colours, classes.geometry, strict=True)):
                _fill(ax, proj, geom, colour, style, zorder=2 + n * 1e-3)
            _boundaries(ax, data, proj, style, coast, style.coast_width)
            _gridlines(ax, style, labels=pub)
            handles = [_patch(c) for c in colours]
            labels = list(classes["label"])
            if not handles:
                handles, labels = [_patch(land)], ["no overlapping complexes"]
            if pub:
                ax.set_title(
                    f"{'ab'[col]}   {st} storage",
                    loc="left",
                    fontsize=style.panel_title_size,
                    fontweight="bold",
                    pad=4,
                )
                if col == 0 and style.scale_bar:
                    scale_bar(ax, data, style)
                _legend(
                    ax,
                    handles,
                    labels,
                    style,
                    loc="upper left",
                    bbox_to_anchor=(0.0, -0.075),
                    ncols=max(1, min(len(handles), 5)),
                    title="Number of overlapping complexes",
                    alignment="left",
                    columnspacing=1.0,
                )
            else:
                legends.append((handles, labels, st))
        if not pub:
            # Stacked legends in the central column, as in the established maps.
            x_mid = lay.fx(lay.left + lay.panel_w + lay.wgap / 2)
            y = 0.62
            for handles, labels, st in legends:
                _legend(
                    fig,
                    handles,
                    labels,
                    style,
                    loc="upper center",
                    bbox_to_anchor=(x_mid, y),
                    title=f"Number of SBKs for\n{st} gas storage",
                    handlelength=1.0,
                    handletextpad=1.0,
                )
                y -= lay.fy(0.42 + 0.19 * (len(labels) + 1))
        _attribution(fig, style, lay.fy(0.08), x=lay.fx(0.2 if pub else lay.left))
    return fig


def make_figure(name: str, data: MapData, style: Style) -> Figure:
    if name == "permanent_complexes":
        return figure_complexes(data, data.types[0], style)
    if name == "temporary_complexes":
        return figure_complexes(data, data.types[1], style)
    if name == "combined_footprints":
        return figure_footprints(data, style)
    if name == "spatial_overlap":
        return figure_overlap(data, style)
    raise ValueError(f"unknown figure {name!r}; choose from {', '.join(FIGURES)}")


_METADATA = {
    "png": {"Software": "netto-null-atlas"},
    "pdf": {"Creator": "netto-null-atlas", "Producer": None, "CreationDate": None},
    "svg": {"Creator": "netto-null-atlas", "Date": None},
}


def save_figure(fig: Figure, stem: Path, formats: Iterable[str], dpi: int = 300) -> list[Path]:
    """Write `stem.<fmt>` for every format; vector formats keep geometry and text as vectors."""
    stem.parent.mkdir(parents=True, exist_ok=True)
    out = []
    for fmt in formats:
        if fmt not in FORMATS:
            raise ValueError(f"unsupported format {fmt!r}; choose from {', '.join(FORMATS)}")
        path = stem.with_suffix(f".{fmt}")
        with mpl.rc_context(
            {"svg.fonttype": "none", "svg.hashsalt": "netto-null-atlas", "pdf.fonttype": 42}
        ):
            fig.savefig(path, format=fmt, dpi=dpi, facecolor="white", metadata=_METADATA[fmt])
        out.append(path)
    return out


def render(
    data: MapData,
    figure_dir: Path,
    styles: Sequence[str] = STYLES,
    figures: Sequence[str] = FIGURES,
    formats: Sequence[str] = FORMATS,
    dpi: int = 300,
) -> list[Path]:
    """Render the requested figures to `figure_dir/<style>/<figure>.<format>`."""
    written = []
    for s in styles:
        style = STYLE_BY_NAME[s]
        for name in figures:
            fig = make_figure(name, data, style)
            written += save_figure(fig, Path(figure_dir) / style.name / name, formats, dpi)
    return written
