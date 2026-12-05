"""Command-line interface: `netto-null-atlas <stage>`."""

from __future__ import annotations

import argparse
import importlib.util
import os
import sys
import time
from pathlib import Path

from . import workflow as wf
from .config import load_config
from .layers import InputDataError
from .validation import PASS

STAGES = ("run", "layers", "complexes", "overlap", "areas", "validate", "plot")
# Mirrors netto_null_atlas.plotting, which is imported only for the plot stage.
FIGURES = ("permanent_complexes", "temporary_complexes", "combined_footprints", "spatial_overlap")
FORMATS = ("png", "pdf", "svg")
VIZ_HINT = (
    "figure generation requires the optional 'viz' dependencies (matplotlib, cartopy): "
    "run `uv sync --extra viz` or `pip install 'netto-null-atlas[viz]'`"
)


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="netto-null-atlas",
        description="Storage-barrier complexes and their cumulative overlap "
        "from the Speicher-Kataster.",
    )
    p.add_argument(
        "stage",
        choices=STAGES,
        help="run = layers + complexes + overlap + areas; validate compares outputs with the "
        "reference datasets; plot draws map figures from the processed outputs",
    )
    p.add_argument(
        "--data-dir",
        type=Path,
        default=Path(os.environ.get("NETTO_NULL_ATLAS_DATA", "data")),
        help="input data root containing raw/ and reference/ "
        "(default: $NETTO_NULL_ATLAS_DATA or ./data)",
    )
    p.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="output root for interim/ and processed/ (default: the data directory)",
    )
    p.add_argument("--config", type=Path, default=None, help="geological definitions (TOML)")
    g = p.add_argument_group("plot options")
    g.add_argument(
        "--style", choices=("atlas", "publication", "all"), default="all", help="figure style"
    )
    g.add_argument(
        "--figure",
        choices=(*FIGURES, "all"),
        action="append",
        default=None,
        help="figure to draw (repeatable; default: all)",
    )
    g.add_argument(
        "--figure-dir",
        type=Path,
        default=None,
        help="figure root; figures go to <dir>/<style>/ (default: <output-dir>/figures)",
    )
    g.add_argument(
        "--format",
        dest="formats",
        choices=FORMATS,
        action="append",
        default=None,
        help="output format (repeatable; default: png, pdf and svg)",
    )
    g.add_argument("--dpi", type=int, default=300, help="raster resolution (default: 300)")
    g.add_argument(
        "--display-crs",
        default="EPSG:31467",
        help="projected CRS of the maps (default: EPSG:31467)",
    )
    return p


def _log(msg: str, t0: float) -> None:
    print(f"[{time.perf_counter() - t0:6.1f}s] {msg}", flush=True)


def _plot(args: argparse.Namespace, cfg, paths: wf.Paths, t0: float) -> int:
    import matplotlib

    matplotlib.use("Agg", force=True)
    try:
        from . import plotting
    except ImportError as exc:
        print(f"error: {VIZ_HINT} ({exc})", file=sys.stderr)
        return 2
    styles = plotting.STYLES if args.style == "all" else (args.style,)
    figures = FIGURES if not args.figure or "all" in args.figure else tuple(args.figure)
    formats = tuple(dict.fromkeys(args.formats or FORMATS))
    if args.dpi <= 0:
        print("error: --dpi must be positive", file=sys.stderr)
        return 2
    figure_dir = args.figure_dir.expanduser().resolve() if args.figure_dir else paths.figures
    data = plotting.load_map_data(paths, cfg, args.display_crs)
    _log(f"plot: map data prepared ({args.display_crs})", t0)
    for path in plotting.render(data, figure_dir, styles, figures, formats, args.dpi):
        _log(f"plot: {path}", t0)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    t0 = time.perf_counter()
    try:
        cfg = load_config(args.config)
        paths = wf.Paths.create(args.data_dir, args.output_dir)
        stage = args.stage
        if stage == "plot":
            if importlib.util.find_spec("matplotlib") is None:
                print(f"error: {VIZ_HINT}", file=sys.stderr)
                return 2
            return _plot(args, cfg, paths, t0)
        layers = complexes = overlaps = None
        if stage in ("run", "layers"):
            layers = wf.stage_layers(paths, cfg)
            _log(f"layers: {len(layers)} dissolved layers -> {paths.layers_file()}", t0)
        if stage in ("run", "complexes"):
            complexes = wf.stage_complexes(paths, cfg, layers)
            for st, gdf in complexes.items():
                _log(f"complexes: {st} {len(gdf)} -> {paths.complexes_file(st)}", t0)
        if stage in ("run", "overlap"):
            overlaps = wf.stage_overlaps(paths, cfg, complexes)
            for st, gdf in overlaps.items():
                _log(f"overlap: {st} {len(gdf)} levels -> {paths.overlap_file(st)}", t0)
        if stage in ("run", "areas"):
            report = wf.stage_areas(paths, cfg, complexes, overlaps)
            repaired = int((~report["valid_after_reprojection"]).sum())
            _log(
                f"areas ({cfg.area_crs}) -> {paths.processed / 'areas.csv'}"
                f" ({repaired} reporting geometries repaired after reprojection)",
                t0,
            )
        if stage == "validate":
            results = wf.stage_validate(paths, cfg)
            for r in results:
                s = r.summary()
                print(
                    f"{r.name:24s} {r.status:6s} n={s['n_features']:2d} "
                    f"dA={s['max_rel_area_diff']:.1e} sym={s['max_rel_symdiff']:.1e} "
                    f"width={s['max_width_m']:.1e} m"
                )
                for issue in r.issues + [i for f in r.features for i in f.issues]:
                    print(f"    {issue}")
            _log(f"validation -> {paths.processed / 'validation.json'}", t0)
            return 0 if all(r.status == PASS for r in results) else 1
    except InputDataError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
