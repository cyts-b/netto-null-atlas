# Data

```text
data/
├── raw/
│   ├── speicherkataster/        46 digitised shapefiles (local only; see below)
│   └── borders/
│       └── bkg_vg2500_2025-12-31/   DE_VG2500.gpkg + BKG licence terms (tracked)
├── reference/
│   └── 2021/                    5 reference GeoPackages (local only) + manifest.json (tracked)
├── interim/                     generated: dissolved layer table (not tracked)
└── processed/                   generated: complexes, overlaps, areas, validation (not tracked)
```

## Restricted datasets

Redistribution of the Speicher-Kataster-derived data has not been cleared with BGR (see `docs/data_provenance.md`). These files must be present locally to run the workflow, and they are excluded from Git by `.gitignore`.

### `raw/speicherkataster/`

- **Files:** one shapefile set (`.shp`, `.shx`, `.dbf`, `.cpg`; `.prj` and `.qpj` for `BK_Zech_*`) per layer, named `{unit}_{code}.shp`.
- **Storage units** (`SK_UnK_ObK`, `SK_Zech`, `SK_Bunt`, `SK_MJ`, `SK_MK`, `SK_Musch-Ob`, `SK_Musch-Unt_Mit`, `SK_ObK-UJ`, `SK_OJ`, `SK_Perm`):
  - codes `bei`, `pi` and `ka`;
  - `SK_OJ` has no `pi`.
- **Barrier units** (`BK_Bunt`, `BK_Kreide`, `BK_MK`, `BK_Musch`, `BK_Rot`, `BK_U-MK`, `BK_UnJ-UnMJ`, `BK_Zech`, `BK-ObMJ-ObJ`):
  - codes `dgr` and `dr`;
  - `BK_U-MK` has no `dgr`.

### `reference/2021/`

The files are `speicherkataster_layers.gpkg`, `Permanent_SBKs.gpkg`, `Temporary_SBKs.gpkg`, `Permanent_SBK_overlap.gpkg` and `Temporary_SBK_overlap.gpkg`.

Their SHA-256 checksums and per-feature geometry hashes are in `manifest.json`. Check them with:

```bash
uv run pytest tests/test_regression.py -k unmodified
```

Treat these files as read-only. The workflow refuses to write into `raw/` or `reference/`.
