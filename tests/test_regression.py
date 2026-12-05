"""Regression against the 2021 scientific reference datasets (EPSG:31467).

Runs the complete workflow through the command-line interface into a temporary directory and
compares every product with its reference dataset using the criteria in
`netto_null_atlas.validation`. Skipped when the restricted input or reference data are absent.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import geopandas as gpd
import pytest
import shapely

from netto_null_atlas import cli
from netto_null_atlas import workflow as wf
from netto_null_atlas.areas import overlap_area_table
from netto_null_atlas.overlap import exactly_n_areas
from netto_null_atlas.validation import (
    MAX_REL_AREA_DIFF,
    MAX_REL_SYMDIFF,
    MAX_WIDTH_M,
    PASS,
    area_identity_error,
    compare_datasets,
    nesting_excess,
)

DATA_DIR = Path(
    os.environ.get("NETTO_NULL_ATLAS_DATA", Path(__file__).resolve().parents[1] / "data")
)
REF = DATA_DIR / "reference" / wf.REFERENCE_EDITION
MANIFEST_FILE = REF / "manifest.json"
MANIFEST = (
    json.loads(MANIFEST_FILE.read_text("utf-8")) if MANIFEST_FILE.exists() else {"datasets": []}
)
REF_FILES = [d["file"] for d in MANIFEST["datasets"]]
# The identity Σ area(L_n) = Σ area(G_i) is exact in real arithmetic; deviations are overlay
# round-off (observed ~1e-15). The same bound as the relative area criterion is applied.
IDENTITY_TOL = 1e-9

DATA_AVAILABLE = (
    (DATA_DIR / "raw" / "speicherkataster").is_dir()
    and bool(MANIFEST["datasets"])
    and all((REF / f).exists() for f in REF_FILES)
)
# A full scientific validation must not pass by skipping: with this variable set, absent data
# is an error instead of a skip.
if os.environ.get("NETTO_NULL_ATLAS_FULL_VALIDATION") == "1" and not DATA_AVAILABLE:
    pytest.fail(
        f"NETTO_NULL_ATLAS_FULL_VALIDATION=1 but the restricted input or reference datasets "
        f"are missing under {DATA_DIR}",
        pytrace=False,
    )

pytestmark = [
    pytest.mark.regression,
    pytest.mark.skipif(
        not DATA_AVAILABLE,
        reason="restricted Speicher-Kataster or reference datasets not available locally",
    ),
]

PRODUCTS = [
    "speicherkataster_layers",
    "permanent_complexes",
    "temporary_complexes",
    "permanent_overlap",
    "temporary_overlap",
]


@pytest.fixture(scope="session")
def outputs(tmp_path_factory, cfg) -> wf.Paths:
    out = tmp_path_factory.mktemp("outputs")
    assert cli.main(["run", "--data-dir", str(DATA_DIR), "--output-dir", str(out)]) == 0
    return wf.Paths.create(DATA_DIR, out)


@pytest.fixture(scope="session")
def comparisons(outputs, cfg):
    specs = wf.reference_specs(cfg)
    files = wf.candidate_products(outputs, cfg)
    return {
        name: compare_datasets(
            name,
            wf.read_reference(outputs, specs[name]),
            wf.read_gpkg(files[name]),
            list(specs[name].id_columns),
        )
        for name in PRODUCTS
    }


# --- Reference integrity ------------------------------------------------------------------------


def test_reference_files_unmodified():
    assert wf.verify_reference_checksums(wf.Paths.create(DATA_DIR)) == []


@pytest.mark.parametrize("entry", MANIFEST["datasets"], ids=lambda d: d["layer"])
def test_reference_geometries_unmodified(entry):
    g = gpd.read_file(REF / entry["file"], layer=entry["layer"])
    hashes = [hashlib.sha256(shapely.to_wkb(x)).hexdigest() for x in g.geometry]
    assert hashes == [f["wkb_sha256"] for f in entry["features"]]


def test_reference_crs_status_is_recorded():
    status = {d["layer"]: d["crs_status"] for d in MANIFEST["datasets"]}
    assert status["Permanent_SBK_overlap"] == status["Temporary_SBK_overlap"] == "assigned"
    assert {status[k] for k in ("speicherkataster_layers", "Permanent_SBKs", "Temporary_SBKs")} == {
        "stored"
    }


# --- Equivalence with the reference ------------------------------------------------------------


@pytest.mark.parametrize("name", PRODUCTS)
def test_dataset_level_identity(comparisons, name):
    """Identical CRS, feature count and identifier set (incl. overlap levels)."""
    assert comparisons[name].issues == []


@pytest.mark.parametrize("name", PRODUCTS)
def test_candidate_geometries_valid(comparisons, name):
    assert all(f.candidate_valid for f in comparisons[name].features)


@pytest.mark.parametrize("name", PRODUCTS)
def test_geometric_equivalence(comparisons, name):
    for f in comparisons[name].features:
        assert f.rel_area_diff <= MAX_REL_AREA_DIFF, f.id
        assert f.rel_symdiff <= MAX_REL_SYMDIFF, f.id
        assert f.max_width_m <= MAX_WIDTH_M, f.id


@pytest.mark.parametrize("name", PRODUCTS)
def test_topology_equal_or_flagged_for_review(comparisons, name):
    mismatches = [
        f for f in comparisons[name].features if f.topology_reference != f.topology_candidate
    ]
    assert not mismatches, "topology differs, manual review required: " + "; ".join(
        f"{f.id}: {f.topology_candidate} vs {f.topology_reference}" for f in mismatches
    )


@pytest.mark.parametrize("name", PRODUCTS)
def test_overall_status(comparisons, name):
    assert comparisons[name].status == PASS


def test_cli_validate(outputs):
    args = ["validate", "--data-dir", str(DATA_DIR), "--output-dir", str(outputs.output_dir)]
    assert cli.main(args) == 0
    assert json.loads((outputs.processed / "validation.json").read_text())["overall"] == PASS


# --- Mathematical invariants on the generated outputs ------------------------------------------


@pytest.mark.parametrize("storage_type", ["Permanent", "Temporary"])
def test_overlap_invariants(outputs, storage_type):
    complexes = wf.read_gpkg(outputs.complexes_file(storage_type))
    overlap = wf.read_gpkg(outputs.overlap_file(storage_type)).sort_values("overlap_level")
    levels, geoms = list(overlap.geometry), list(complexes.geometry)
    assert list(overlap.overlap_level) == list(range(1, len(levels) + 1))
    assert len(levels) <= len(geoms)
    assert max(nesting_excess(levels)) <= 1e-12
    assert area_identity_error(levels, geoms) <= IDENTITY_TOL
    assert min(exactly_n_areas([g.area for g in levels])) >= 0


# --- Area reporting (EPSG:3035) -----------------------------------------------------------------


def test_area_report_handles_invalid_reprojected_reference(cfg):
    """The reference Permanent ≥3 level self-intersects after reprojection to EPSG:3035.

    The repair applies only to the temporary reporting geometry and its effect is negligible.
    """
    ref = gpd.read_file(REF / "Permanent_SBK_overlap.gpkg")
    ref["overlap_level"] = ref["layer"] + 1
    t = overlap_area_table(ref, cfg.area_crs).set_index("overlap_level")
    assert list(t.index[~t.valid_after_reprojection]) == [3]
    assert abs(t.loc[3, "repair_delta_km2"]) / t.loc[3, "area_km2"] < 1e-12
    assert ref.geometry.is_valid.all()


@pytest.mark.parametrize("storage_type", ["Permanent", "Temporary"])
def test_reported_areas_match_reference(outputs, cfg, storage_type):
    ref = gpd.read_file(REF / f"{storage_type}_SBK_overlap.gpkg")
    ref["overlap_level"] = ref["layer"] + 1
    a = overlap_area_table(ref, cfg.area_crs)["area_km2"]
    b = overlap_area_table(wf.read_gpkg(outputs.overlap_file(storage_type)), cfg.area_crs)[
        "area_km2"
    ]
    assert ((a - b).abs() / a).max() <= MAX_REL_AREA_DIFF
