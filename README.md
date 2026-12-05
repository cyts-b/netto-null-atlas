# Netto-Null Atlas: storage-barrier complexes in Germany

`netto-null-atlas` maps where underground **storage-barrier complexes** (SBK, *Speicher-Barriere-Komplexe*) occur in Germany. It also counts how many complexes overlap at each location. A storage-barrier complex is a porous storage horizon sealed by an overlying barrier horizon. The results were produced for the *Netto-Null Atlas* of the Helmholtz Climate Initiative.

The analysis builds on the Speicher-Kataster Deutschland of the Federal Institute for Geosciences and Natural Resources (BGR) and the state geological surveys:

> Müller, C. & Reinhold, K. (eds.) (2011): *Geologische Charakterisierung tiefliegender Speicher- und Barrierehorizonte in Deutschland – Speicher-Kataster Deutschland.* Schriftenr. dt. Ges. Geowiss., Heft 74, Hannover. ISSN 1860-1782.

The Speicher-Kataster assessed **permanent** storage, meaning thick horizons deeper than 800 m. This project derives the same nine complexes for permanent storage and adds a second class, **temporary** storage, from the shallower and thinner map classes (< 800 m).

> **Footprints are not capacities.** The maps show where a storage horizon and a barrier horizon of the required classes are both mapped. They do not represent CO₂ or gas storage capacity, injectivity, structural closure, or suitability at any specific site. Overlap counts show how many complexes are stacked at a location, not how much can be stored there.

## Method in brief

1. **Layers.** Each digitised map layer (geological unit × colour class) is dissolved into a single geometry and repaired (`buffer(0)`) in EPSG:31467.
2. **Complexes.** For each of the nine complexes, SBK = (SK₁ ∪ … ∪ SKₘ) ∩ BK:
   - permanent storage combines thick barrier (green) with thick deep storage (kaki);
   - temporary storage combines thin and/or shallow barrier (red) with thick shallow storage (beige).
3. **Overlap.** Cumulative levels Lₙ give the area covered by **at least n** complexes. The area covered by exactly n complexes is Lₙ \ Lₙ₊₁.
4. **Areas.** Areas are reported in the equal-area projection EPSG:3035.

See [docs/methodology.md](docs/methodology.md) for definitions, mathematics, validation and limitations, and [docs/data_provenance.md](docs/data_provenance.md) for sources and licensing.

## Installation

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync            # creates .venv with runtime and development dependencies from uv.lock
uv sync --extra viz   # additionally Matplotlib and Cartopy, for map figures
```

## Usage

```bash
uv run netto-null-atlas run          # layers → complexes → overlap → area report
uv run netto-null-atlas validate     # compare outputs with the reference datasets
```

You can also run the stages individually: `layers`, `complexes`, `overlap`, `areas`.

### Map figures

```bash
uv run --extra viz netto-null-atlas plot                       # both styles, PNG + PDF + SVG
uv run --extra viz netto-null-atlas plot --style publication --figure spatial_overlap --format pdf
```

`plot` reads the processed outputs and draws four figures in two styles into `figures/<style>/`, below the output directory:

| Figure | Content |
|---|---|
| `permanent_complexes`, `temporary_complexes` | 3 × 3 panels, one complex each, with its storage and barrier units |
| `combined_footprints` | permanent only, temporary only, and both |
| `spatial_overlap` | number of overlapping complexes (exactly n), permanent and temporary side by side |

- **Styles.** `atlas` follows the established Netto-Null Atlas maps (red/green). `publication` is a restrained, colour-vision-safe design (blue/orange, sequential overlap scales, graticule, scale bar).
- **Projection and extent.** All maps use EPSG:31467 and one common extent. Geometries are not clipped to the national boundary.
- **Attribution.** Every figure carries the BGR Speicher-Kataster and BKG VG2500 attribution.

See [docs/figures.md](docs/figures.md) for options, colour and overlap semantics, cartographic choices and export details.

| Option | Default | Meaning |
|---|---|---|
| `--data-dir DIR` | `$NETTO_NULL_ATLAS_DATA`, else `./data` | input root containing `raw/` and `reference/` |
| `--output-dir DIR` | the data directory | output root; writes `interim/` and `processed/` |
| `--config FILE` | bundled `sbk.toml` | geological definitions |
| `--style`, `--figure`, `--format`, `--dpi`, `--figure-dir`, `--display-crs` | | `plot` only; see [docs/figures.md](docs/figures.md) |

The command works from any directory, for example:

```bash
netto-null-atlas run --data-dir ~/atlas/data --output-dir /tmp/atlas-out
```

Outputs are never written into `raw/` or `reference/`. A missing or invalid input stops the run with a message naming the file.

### Outputs

All geometry outputs are GeoPackages in EPSG:31467, with one layer per file named after the file.

| File | Content |
|---|---|
| `interim/speicherkataster_layers.gpkg` | dissolved layers (`unit`, `colour`, `type` = SK/BK) |
| `processed/{permanent,temporary}_complexes.gpkg` | SBK1–SBK9 (`name`, `storage`, `barrier`) |
| `processed/{permanent,temporary}_overlap.gpkg` | cumulative levels (`overlap_level` = n, meaning ≥ n complexes) |
| `processed/areas.csv` | areas in EPSG:31467 and EPSG:3035, including exactly-n areas |
| `processed/validation.json` | per-feature comparison with the reference datasets (from `validate`) |
| `figures/{atlas,publication}/*.{png,pdf,svg}` | map figures (from `plot`) |

## Input data

| Location | Content | In Git |
|---|---|---|
| `data/raw/speicherkataster/` | 46 digitised Speicher-Kataster shapefiles | yes |
| `data/raw/borders/` | BKG VG2500 administrative boundaries (dl-de/by-2-0), for maps | yes |
| `data/reference/2021/` | scientific reference GeoPackages (2021 results) and `manifest.json` | yes |
| `data/figures/` | map figures generated from the current outputs | yes |

The intermediate and processed outputs (`data/interim/`, `data/processed/`) are reproducible and not tracked.

See [data/README.md](data/README.md) for the expected files and checksums.

## Tests

```bash
uv run --extra viz pytest                    # unit, plotting and regression tests
uv run --extra viz pytest -m "not regression"  # synthetic tests only (no geological data needed)
NETTO_NULL_ATLAS_FULL_VALIDATION=1 uv run --extra viz pytest   # full scientific validation
uv run ruff check . && uv run ruff format --check .
```

- **Regression tests** run the full workflow and compare it with the reference datasets.
  - If the geological or reference data are absent, they are skipped, and pytest reports the reason.
  - With `NETTO_NULL_ATLAS_FULL_VALIDATION=1`, absent data are an error instead, so a full validation cannot pass by skipping.
- **Plotting tests** use synthetic geometries. They are skipped if the `viz` dependencies are not installed.
- **Continuous integration** (`.github/workflows/ci.yml`) runs Ruff and the synthetic unit and plotting tests on Python 3.12.

## Status

- **Software licence:** not yet applied (pending confirmation of rights).
- **Data:** the redistribution terms of the Speicher-Kataster-derived datasets and figures have not yet been confirmed by BGR. The repository is private.

See [docs/data_provenance.md](docs/data_provenance.md).
