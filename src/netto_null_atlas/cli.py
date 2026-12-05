"""Command-line interface: `netto-null-atlas <stage>`."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from . import workflow as wf
from .config import load_config
from .layers import InputDataError
from .validation import PASS

STAGES = ("run", "layers", "complexes", "overlap", "areas", "validate")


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
        "reference datasets",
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
    return p


def _log(msg: str, t0: float) -> None:
    print(f"[{time.perf_counter() - t0:6.1f}s] {msg}", flush=True)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    t0 = time.perf_counter()
    try:
        cfg = load_config(args.config)
        paths = wf.Paths.create(args.data_dir, args.output_dir)
        stage = args.stage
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
