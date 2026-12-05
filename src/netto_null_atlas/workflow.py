"""Processing stages, file layout and comparison with the scientific reference datasets."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import pandas as pd

from .areas import area_report
from .config import Config
from .layers import InputDataError, build_layer_table
from .overlap import build_overlaps
from .sbk import build_complexes
from .validation import PASS, DatasetComparison, compare_datasets

REFERENCE_EDITION = "2021"
BORDERS_EDITION = "bkg_vg2500_2025-12-31"
LAYERS = "speicherkataster_layers"


@dataclass(frozen=True)
class Paths:
    """Input and output locations. Inputs live under `data_dir`, outputs under `output_dir`."""

    data_dir: Path
    output_dir: Path

    @classmethod
    def create(cls, data_dir: Path, output_dir: Path | None = None) -> Paths:
        data_dir = Path(data_dir).expanduser().resolve()
        out = Path(output_dir).expanduser().resolve() if output_dir else data_dir
        return cls(data_dir, out)

    @property
    def speicherkataster(self) -> Path:
        return self.data_dir / "raw" / "speicherkataster"

    @property
    def reference(self) -> Path:
        return self.data_dir / "reference" / REFERENCE_EDITION

    @property
    def interim(self) -> Path:
        return self.output_dir / "interim"

    @property
    def processed(self) -> Path:
        return self.output_dir / "processed"

    @property
    def figures(self) -> Path:
        return self.output_dir / "figures"

    def borders_file(self) -> Path:
        """BKG VG2500 administrative boundaries (used for maps only)."""
        return self.data_dir / "raw" / "borders" / BORDERS_EDITION / "DE_VG2500.gpkg"

    def layers_file(self) -> Path:
        return self.interim / f"{LAYERS}.gpkg"

    def complexes_file(self, storage_type: str) -> Path:
        return self.processed / f"{storage_type.lower()}_complexes.gpkg"

    def overlap_file(self, storage_type: str) -> Path:
        return self.processed / f"{storage_type.lower()}_overlap.gpkg"

    def protected(self) -> list[Path]:
        return [self.data_dir / "raw", self.data_dir / "reference"]


def write_gpkg(gdf: gpd.GeoDataFrame, path: Path, paths: Paths) -> Path:
    """Write one layer (named after the file stem) to a new GeoPackage, replacing a prior output."""
    path = path.resolve()
    for p in paths.protected():
        if path.is_relative_to(p.resolve()):
            raise InputDataError(f"refusing to write into protected input directory: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    gdf.to_file(path, layer=path.stem, driver="GPKG", engine="pyogrio", promote_to_multi=False)
    return path


def read_gpkg(path: Path, layer: str | None = None) -> gpd.GeoDataFrame:
    if not path.exists():
        raise InputDataError(f"missing dataset: {path} (run the preceding stage first)")
    return gpd.read_file(path, layer=layer or path.stem, engine="pyogrio")


# --- Stages -----------------------------------------------------------------------------------


def stage_layers(paths: Paths, cfg: Config) -> gpd.GeoDataFrame:
    layers = build_layer_table(paths.speicherkataster, cfg)
    write_gpkg(layers, paths.layers_file(), paths)
    return layers


def stage_complexes(
    paths: Paths, cfg: Config, layers: gpd.GeoDataFrame | None = None
) -> dict[str, gpd.GeoDataFrame]:
    layers = read_gpkg(paths.layers_file()) if layers is None else layers
    out = {}
    for st in cfg.storage_types:
        out[st.name] = build_complexes(layers, cfg, st.name)
        write_gpkg(out[st.name], paths.complexes_file(st.name), paths)
    return out


def stage_overlaps(
    paths: Paths, cfg: Config, complexes: dict[str, gpd.GeoDataFrame] | None = None
) -> dict[str, gpd.GeoDataFrame]:
    out = {}
    for st in cfg.storage_types:
        c = read_gpkg(paths.complexes_file(st.name)) if complexes is None else complexes[st.name]
        out[st.name] = build_overlaps(c)
        write_gpkg(out[st.name], paths.overlap_file(st.name), paths)
    return out


def stage_areas(
    paths: Paths,
    cfg: Config,
    complexes: dict[str, gpd.GeoDataFrame] | None = None,
    overlaps: dict[str, gpd.GeoDataFrame] | None = None,
) -> pd.DataFrame:
    names = [st.name for st in cfg.storage_types]
    complexes = complexes or {n: read_gpkg(paths.complexes_file(n)) for n in names}
    overlaps = overlaps or {n: read_gpkg(paths.overlap_file(n)) for n in names}
    report = area_report(complexes, overlaps, cfg.area_crs)
    paths.processed.mkdir(parents=True, exist_ok=True)
    report.to_csv(paths.processed / "areas.csv", index=False, float_format="%.6f")
    return report


# --- Reference datasets -----------------------------------------------------------------------


@dataclass(frozen=True)
class ReferenceSpec:
    """How a reference dataset maps onto a generated product."""

    file: str
    id_columns: tuple[str, ...]
    rename: dict


def reference_specs(cfg: Config) -> dict[str, ReferenceSpec]:
    specs = {
        LAYERS: ReferenceSpec(
            f"{LAYERS}.gpkg", ("unit", "colour"), {"Layer": "unit", "Color": "colour"}
        )
    }
    for st in cfg.storage_types:
        specs[f"{st.name.lower()}_complexes"] = ReferenceSpec(
            f"{st.name}_SBKs.gpkg",
            ("name", "storage", "barrier"),
            {"SK": "storage", "BK": "barrier"},
        )
        specs[f"{st.name.lower()}_overlap"] = ReferenceSpec(
            f"{st.name}_SBK_overlap.gpkg", ("overlap_level",), {}
        )
    return specs


def read_reference(paths: Paths, spec: ReferenceSpec) -> gpd.GeoDataFrame:
    """Read a reference dataset and express its identifiers in the product schema.

    Overlap references number levels from 0 ("layer" k = at least k+1 complexes).
    """
    path = paths.reference / spec.file
    if not path.exists():
        raise InputDataError(f"missing reference dataset: {path}")
    gdf = gpd.read_file(path, engine="pyogrio").rename(columns=spec.rename)
    if "layer" in gdf.columns and "overlap_level" in spec.id_columns:
        gdf["overlap_level"] = gdf["layer"] + 1
    return gdf


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_reference_checksums(paths: Paths) -> list[str]:
    """Compare reference files with the SHA-256 checksums in the reference manifest."""
    manifest = json.loads((paths.reference / "manifest.json").read_text("utf-8"))
    problems = []
    for entry in manifest["datasets"]:
        p = paths.reference / entry["file"]
        if not p.exists():
            problems.append(f"missing: {p}")
        elif sha256(p) != entry["sha256"]:
            problems.append(f"checksum mismatch: {p}")
    return problems


def candidate_products(paths: Paths, cfg: Config) -> dict[str, Path]:
    out = {LAYERS: paths.layers_file()}
    for st in cfg.storage_types:
        out[f"{st.name.lower()}_complexes"] = paths.complexes_file(st.name)
        out[f"{st.name.lower()}_overlap"] = paths.overlap_file(st.name)
    return out


def stage_validate(paths: Paths, cfg: Config) -> list[DatasetComparison]:
    """Compare every generated product with its reference dataset; write validation.json."""
    specs = reference_specs(cfg)
    results = []
    for name, path in candidate_products(paths, cfg).items():
        spec = specs[name]
        ref = read_reference(paths, spec)
        cand = read_gpkg(path)
        results.append(compare_datasets(name, ref, cand, list(spec.id_columns)))
    report = {
        "reference_checksums": verify_reference_checksums(paths) or "ok",
        "overall": PASS if all(r.status == PASS for r in results) else "not passed",
        "datasets": [r.summary() for r in results],
    }
    paths.processed.mkdir(parents=True, exist_ok=True)
    (paths.processed / "validation.json").write_text(json.dumps(report, indent=1, default=str))
    return results
