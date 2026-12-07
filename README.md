# Netto-Null Atlas: storage-barrier complexes in Germany

`netto-null-atlas` maps where underground **storage-barrier complexes** (SBK, *Speicher-Barriere-Komplexe*) occur in Germany, and counts how many of them overlap at each location. A storage-barrier complex is a porous storage horizon sealed by an overlying barrier horizon. The results were produced for the *Netto-Null Atlas* of the Helmholtz Climate Initiative.

The analysis builds on the Speicher-Kataster Deutschland of the Federal Institute for Geosciences and Natural Resources (BGR) and the state geological surveys (Müller & Reinhold, 2011).

- The Speicher-Kataster assessed **permanent** storage: thick horizons deeper than 800 m.
- This project reconstructs its nine complexes and adds a second class, **temporary** storage, derived from the shallower and thinner map classes.

> **Footprints are not capacities.** The maps show where a storage horizon and a barrier horizon of the required classes are both mapped. They do not represent CO₂ or gas storage capacity, injectivity, structural closure or suitability at any specific site.

<p align="center">
  <img src="data/figures/publication/combined_footprints.png" width="48%" alt="Footprints of permanent and temporary storage-barrier complexes in Germany">
</p>
<p align="center">
  <img src="data/figures/publication/spatial_overlap.png" width="96%" alt="Number of overlapping storage-barrier complexes for permanent and temporary storage">
</p>

## Method

1. **Layers.** Each digitised Speicher-Kataster map layer (geological unit × colour class) is dissolved into one valid geometry, in EPSG:31467.
2. **Complexes.** Each of the nine complexes is formed as SBK = (SK₁ ∪ … ∪ SKₘ) ∩ BK.
   - **Permanent storage** pairs a thick barrier (green, > 20 m, > 800 m) with thick deep storage (kaki, > 10 m, > 800 m).
   - **Temporary storage** pairs a thin and/or shallow barrier (red) with thick shallow storage (beige, > 10 m, < 800 m).
3. **Overlap.** Cumulative levels Lₙ give the area covered by **at least n** complexes; the area covered by **exactly n** complexes is Lₙ \ Lₙ₊₁.
4. **Areas.** Areas are reported in the equal-area projection EPSG:3035.

The complex definitions are in [`src/netto_null_atlas/sbk.toml`](src/netto_null_atlas/sbk.toml). Definitions, mathematics, validation criteria and known limitations are documented in [docs/methodology.md](docs/methodology.md).

## Results

Footprint areas (km², EPSG:3035):

| | Permanent | Temporary |
|---|---:|---:|
| At least one complex | 155,963 | 63,542 |
| Exactly 1 complex | 48,308 | 52,555 |
| Exactly 2 complexes | 54,962 | 10,347 |
| Exactly 3 complexes | 41,682 | 640 |
| Exactly 4 complexes | 11,011 | — |

- **Combined footprint.** 185,235 km² in total: 121,692 km² permanent only, 29,271 km² temporary only and 34,271 km² both.
- **Largest complexes.** The permanent complexes SBK2 (`SK_Perm`/`BK_Zech`, 122,166 km²) and SBK4 (`SK_Bunt`/`BK_Bunt`, 104,535 km²) dominate. Permanent complexes are concentrated in the North German Basin. Four stacked permanent complexes occur there and in the Molasse Basin near Lake Constance.
- **Overlap.** No location has more than four permanent or three temporary complexes.
- **Per-complex areas** are listed in [docs/methodology.md](docs/methodology.md) §7.

The complexes are reproduced from the digitised inputs and validated against the 2021 reference datasets. The maximum relative area difference is below 10⁻¹⁴, and the topology is identical (methodology §6).

## Installation

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync                 # runtime and development dependencies from uv.lock
uv sync --extra viz     # additionally Matplotlib and Cartopy, for map figures
```

## Usage

```bash
uv run netto-null-atlas run                     # layers → complexes → overlap → area report
uv run netto-null-atlas validate                # compare outputs with the reference datasets
uv run --extra viz netto-null-atlas plot        # map figures, both styles, PNG + PDF + SVG
```

The stages can also be run individually: `layers`, `complexes`, `overlap`, `areas`. The command works from any directory:

```bash
netto-null-atlas run --data-dir ~/atlas/data --output-dir /tmp/atlas-out
netto-null-atlas plot --data-dir ~/atlas/data --output-dir /tmp/atlas-out --style publication --format pdf
```

| Option | Default | Meaning |
|---|---|---|
| `--data-dir DIR` | `$NETTO_NULL_ATLAS_DATA`, else `./data` | input root containing `raw/` and `reference/` |
| `--output-dir DIR` | the data directory | output root for `interim/`, `processed/` and `figures/` |
| `--config FILE` | bundled `sbk.toml` | geological definitions |
| `--style`, `--figure`, `--format`, `--dpi`, `--figure-dir`, `--display-crs` | | `plot` only; see [docs/figures.md](docs/figures.md) |

The workflow never writes into `raw/` or `reference/`. A missing or invalid input stops the run with a message naming the file.

### Outputs

All geometry outputs are GeoPackages in EPSG:31467, one layer per file, named after the file.

| File | Content |
|---|---|
| `interim/speicherkataster_layers.gpkg` | dissolved layers (`unit`, `colour`, `type` = SK/BK) |
| `processed/{permanent,temporary}_complexes.gpkg` | SBK1–SBK9 (`name`, `storage`, `barrier`) |
| `processed/{permanent,temporary}_overlap.gpkg` | cumulative levels (`overlap_level` = n, meaning ≥ n complexes) |
| `processed/areas.csv` | areas in EPSG:31467 and EPSG:3035, including exactly-n areas |
| `processed/validation.json` | per-feature comparison with the reference datasets (from `validate`) |
| `figures/{atlas,publication}/*.{png,pdf,svg}` | map figures (from `plot`) |

### Figures

| Figure | Content |
|---|---|
| `permanent_complexes`, `temporary_complexes` | 3 × 3 panels, one complex each, with its storage and barrier units |
| `combined_footprints` | permanent only, temporary only, and both |
| `spatial_overlap` | number of overlapping complexes (exactly n), permanent and temporary side by side |

- **Styles.** `publication` is a restrained, colour-vision-safe design: blue/orange, sequential overlap scales, graticule and scale bar. `atlas` follows the established Netto-Null Atlas maps (red/green).
- **Projection.** All maps are drawn in EPSG:31467 at one common extent, without clipping to the national boundary.
- **Details.** See [docs/figures.md](docs/figures.md) for colour and overlap semantics, cartography and exports.

## Reproducibility and testing

```bash
NETTO_NULL_ATLAS_FULL_VALIDATION=1 uv run --extra viz pytest   # full suite, strict
uv run --extra viz pytest -m "not regression"                  # synthetic tests only
uv run ruff check . && uv run ruff format --check .
```

- **Unit and plotting tests** use synthetic geometries.
- **Regression tests** run the complete workflow in a temporary directory. They compare every product with the reference datasets: identifiers, relative area, relative symmetric difference, maximum disagreement width and topology. They also check the reference checksums.
  - Without the input or reference data, the regression tests are skipped.
  - With `NETTO_NULL_ATLAS_FULL_VALIDATION=1`, absent data are an error instead.
- **Locked versions.** Dependency versions are pinned in `uv.lock`.
- **Deterministic figures.** Repeated `plot` runs produce byte-identical PDF and SVG files.
- **Continuous integration.** [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs Ruff and the synthetic tests on Python 3.12.

## Repository structure

```text
├── src/netto_null_atlas/
│   ├── sbk.toml          geological definitions of the complexes
│   ├── layers.py         reading and dissolving the digitised layers
│   ├── sbk.py            storage-barrier complexes
│   ├── overlap.py        cumulative overlap levels
│   ├── areas.py          equal-area reporting
│   ├── validation.py     comparison criteria and invariants
│   ├── workflow.py       paths, stages, I/O
│   ├── plotting.py       map figures (optional `viz` extra)
│   └── cli.py            command-line interface
├── tests/                unit, plotting and regression tests
├── docs/                 methodology, figures, data provenance
└── data/
    ├── raw/speicherkataster/   46 digitised Speicher-Kataster layers
    ├── raw/borders/            BKG VG2500 administrative boundaries
    ├── reference/2021/         reference GeoPackages and checksum manifest
    ├── figures/                generated map figures
    └── interim/, processed/    generated outputs (not tracked)
```

See [data/README.md](data/README.md) for the expected input files.

## Software authorship

Christopher Yeates developed the scientific analysis and software for Netto-Null Atlas. Cite the software using [CITATION.cff](CITATION.cff).

## References and data attribution

- Müller, C. & Reinhold, K. (eds.) (2011): *Geologische Charakterisierung tiefliegender Speicher- und Barrierehorizonte in Deutschland – Speicher-Kataster Deutschland.* Schriftenr. dt. Ges. Geowiss., Heft 74, Hannover. ISSN 1860-1782.
- Speicher-Kataster Deutschland: © BGR and the state geological surveys. The input layers were digitised from its map application.
- Administrative boundaries: VG2500 © BKG (2025), dl-de/by-2-0, data modified. Data sources: <https://sgx.geodatenzentrum.de/web_public/gdz/datenquellen/datenquellen_vg_nuts.pdf>

Data provenance and licences are documented in [docs/data_provenance.md](docs/data_provenance.md).
