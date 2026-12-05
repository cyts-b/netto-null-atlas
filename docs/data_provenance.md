# Data provenance and licensing

## 1. Kinds of information

| Kind | Description | Owner / author |
|---|---|---|
| Original geological information | Speicher-Kataster Deutschland: report (Müller & Reinhold, 2011, Schriftenr. dt. Ges. Geowiss., Heft 74, ISSN 1860-1782) and its Acrobat Reader map application | BGR and the state geological surveys |
| Digitised input | Polygons digitised from the map application in 2021 (`data/raw/speicherkataster/`) | project author; derivative of BGR material |
| Derived results | SBK footprints and overlap levels (`data/reference/2021/`, and outputs of this package) | project author; derivative of the above |
| Boundaries (maps only) | BKG VG2500 (`data/raw/borders/`) | © BKG, dl-de/by-2-0 |

Report and map application: <https://www.bgr.bund.de/DE/Themen/Nutzung_tieferer_Untergrund_CO2Speicherung/Projekte/CO2-Speicherung+Nutzungspotenziale/Abgeschlossen/speicherkataster.html>

## 2. Digitised Speicher-Kataster layers

- **Content:** 46 shapefiles, named `{SK|BK}_{unit}_{colour code}.shp`.
  - 29 storage layers in the colour classes `ka`, `bei` and `pi`.
  - 17 barrier layers in the colour classes `dgr` and `dr`.
  - The only attribute is `id`.
- **Geometry:** Polygon or Polygon Z, with Z = 0 throughout. Many records have null geometry; these are discarded on reading.
- **CRS:** 44 files have no `.prj`. The two `BK_Zech_*` files declare DHDN / 3-degree Gauss-Krüger zone 3 (ESRI WKT), which identifies as EPSG:31467.
  - The coordinate ranges (x 3.29–3.92×10⁶ m, y 5.27–6.10×10⁶ m) match zone 3 over Germany.
  - EPSG:31467 is therefore assigned to all layers.
- **Digitising method:** not documented. The `.qpj` sidecar files indicate QGIS. The positional accuracy is unknown.

## 3. Scientific reference datasets (`data/reference/2021/`)

These are the results of the storage-barrier complex analysis computed in September 2021, serialised as GeoPackage.

- **Software:** Python 3.9, geopandas 0.9, Shapely 1.7.1, GEOS 3.8.
- **Fidelity:** each feature's geometry (WKB) is byte-identical to the 2021 result.
- **Integrity record:** `manifest.json` holds:
  - the file SHA-256;
  - per-feature WKB SHA-256 hashes;
  - native and EPSG:3035 areas;
  - part and hole counts;
  - the CRS status of each dataset.
- **Integrity checks:** the regression tests verify these hashes, so any modification of a reference file is detected.

| File | Features | Identifier | CRS status |
|---|---|---|---|
| `speicherkataster_layers.gpkg` | 46 | `Layer`, `Color` | stored |
| `Permanent_SBKs.gpkg` | 9 | `name`, `SK`, `BK` | stored |
| `Temporary_SBKs.gpkg` | 9 | `name`, `SK`, `BK` | stored |
| `Permanent_SBK_overlap.gpkg` | 4 | `layer` (k ⇒ ≥ k+1) | **assigned** |
| `Temporary_SBK_overlap.gpkg` | 3 | `layer` (k ⇒ ≥ k+1) | **assigned** |

**What the CRS status means.**

- *Stored:* EPSG:31467 was recorded with the 2021 result.
- *Assigned:* the 2021 overlap results carried no CRS, and the GeoPackages declare EPSG:31467 for four reasons:
  1. the overlaps were computed directly from the EPSG:31467 complexes, without reprojection;
  2. their bounds equal those of the complexes;
  3. the permanent overlap is geometrically identical to a separately stored copy that records EPSG:31467;
  4. the level areas sum exactly to the complex areas.

The geometries were not modified when the CRS was declared.

## 4. BKG VG2500 boundaries (`data/raw/borders/bkg_vg2500_2025-12-31/`)

- **Product:** *Verwaltungsgebiete 1:2 500 000* (VG2500), edition ("Aktualität") 31.12.2025, CRS EPSG:25832.
  - Source: <https://daten.gdz.bkg.bund.de/produkte/vg/vg2500/aktuell/vg2500_12-31.utm32s.gpkg.zip>, downloaded 2026-12-05.
  - Download zip MD5: `fc1f229ee475f4c74251b3074524243c`, verified against BKG's published checksum.
  - Extracted `DE_VG2500.gpkg` SHA-256: `9cdbf4496c3ec3437e4d944e79ca059352e98b57048c9850494e4c8ba4287ca2`.
- **Usage:** maps only, after reprojection to the display CRS (EPSG:31467 by default); not used in the analysis.
  - The layer `vg2500_sta` with `GF = 9` is the national land area.
  - Lines of `vg2500_li` with `AGZ = 2` are the state boundaries.
- **Licence:** Datenlizenz Deutschland – Namensnennung – Version 2.0 (dl-de/by-2-0). The terms are in `nutzungsbedingungen_vg2500.pdf`.
- **Required attribution:**

  > © BKG (2025) dl-de/by-2-0, Datenquellen: https://sgx.geodatenzentrum.de/web_public/gdz/datenquellen/datenquellen_vg_nuts.pdf

  - On web pages, link "BKG" to <https://www.bkg.bund.de> and "dl-de/by-2-0" to <https://www.govdata.de/dl-de/by-2-0>.
  - Add a modification notice ("Daten verändert") where reprojected or selected data are shown. The figures of this package use the English wording "data modified"; see `docs/figures.md`.

## 5. Availability and licensing status

| Item | Status |
|---|---|
| Digitised Speicher-Kataster shapefiles | Derived from copyrighted BGR publication and map content; redistribution terms not yet confirmed by BGR. Tracked in this private repository |
| Reference GeoPackages, generated outputs and figures | Inherit the status of the shapefiles. Reference GeoPackages and figures are tracked in this private repository |
| `data/reference/2021/manifest.json` | Checksums and summary metrics; tracked |
| BKG VG2500 | Open licence (dl-de/by-2-0); tracked in Git with attribution |
| Software | No licence applied yet. MIT is intended, pending confirmation of ownership and release rights by GFZ Helmholtz Centre for Geosciences |
