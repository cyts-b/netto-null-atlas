# Map figures

`netto-null-atlas plot` draws map figures from the processed analytical outputs. It reads `processed/{permanent,temporary}_{complexes,overlap}.gpkg` and the VG2500 boundaries; it does not recompute or modify any dataset.

## Installation

The figures need the optional `viz` dependencies (Matplotlib, Cartopy), which the analysis does not import:

```bash
uv sync --extra viz                     # or: pip install 'netto-null-atlas[viz]'
uv run --extra viz netto-null-atlas run # once, to create the processed outputs
uv run --extra viz netto-null-atlas plot --style publication
```

Without these dependencies, `plot` stops with an installation hint (exit code 2). Rendering uses Matplotlib's non-interactive Agg backend and needs neither a display nor internet access: all map content comes from the local VG2500 GeoPackage.

## Options

| Option | Default | Meaning |
|---|---|---|
| `--style {atlas,publication,all}` | `all` | figure style |
| `--figure NAME` (repeatable) | all four | `permanent_complexes`, `temporary_complexes`, `combined_footprints`, `spatial_overlap` |
| `--format {png,pdf,svg}` (repeatable) | all three | output formats |
| `--dpi N` | 300 | raster resolution (PNG) |
| `--figure-dir DIR` | `<output-dir>/figures` | figures are written to `DIR/<style>/<figure>.<format>` |
| `--display-crs CRS` | `EPSG:31467` | projected CRS of the maps |

`--data-dir` and `--output-dir` work as for the other stages. Examples:

```bash
netto-null-atlas plot --style atlas --figure spatial_overlap --format png
netto-null-atlas plot --data-dir ~/atlas/data --figure-dir /tmp/maps --format pdf --format svg
```

## Figures

| File | Content |
|---|---|
| `permanent_complexes` | 3 × 3 panels: footprint of each permanent complex SBK1–SBK9, with storage and barrier units |
| `temporary_complexes` | the same for temporary storage |
| `combined_footprints` | national overview: permanent only, temporary only, and both |
| `spatial_overlap` | side by side: number of overlapping complexes for permanent and temporary storage |

All map panels of all figures share one geographical extent: the union of the national land area and all complexes of both storage types, plus a 3 % margin. Geometries are not clipped to the national boundary; complexes extending offshore or across the border are shown in full.

## Styles

**Publication.** White background, light grey land (`#ebebeb`), subtle state boundaries (white) and national outline (grey), longitude/latitude graticule, scale bar, DejaVu Sans at 7 pt.

- Permanent storage is blue, temporary storage orange. These hues (after Okabe & Ito) stay distinct under the common colour-vision deficiencies and in greyscale print.
- In `combined_footprints`, the overlap of both types is a dark violet that differs from both in lightness.
- In `spatial_overlap`, the classes are sampled evenly from the 35–95 % range of the ColorBrewer sequential maps *Blues* (permanent) and *YlOrBr* (temporary).

**Atlas.** The conventions of the established Netto-Null Atlas maps:

- purple-tinted land;
- red for permanent and green for temporary storage;
- for overlap, Matplotlib *Reds*/*Greens* sampled at k/N for exactly k of N levels;
- temporary map on the left, permanent map on the right, legends in between.

In `combined_footprints`, the overlap of both types is brown. The atlas style has no graticule or scale bar. Its red–green contrast is **not** safe for colour-vision deficiencies; use the publication style where accessibility matters.

## Overlap semantics

`spatial_overlap` shows, at each location, the number of complexes of one storage type that are present there: the class "n SBKs" means **exactly n**. It is derived from the cumulative levels Lₙ (≥ n complexes; see [methodology](methodology.md) §4):

- Eₙ = Lₙ \ Lₙ₊₁ is the region of exactly n complexes.
- The levels are drawn in ascending order, each in the colour of class n. Because Lₙ₊₁ ⊆ Lₙ, the visible colour at every point is that of Eₙ. Drawing Lₙ instead of Eₙ halves the size of vector exports. A test samples rendered pixels to confirm that a point of exactly k complexes appears in colour k.
- The number of classes N is determined from the data: it is the highest level with positive area. Zero-area contact geometry (complexes touching along a boundary) is never shown as a class.
- Levels must be numbered 1 … K without gaps; otherwise plotting stops with an error.

`combined_footprints` uses level L₁ (the union of all complexes) of each storage type and shows L₁ᴾ \ L₁ᵀ, L₁ᵀ \ L₁ᴾ and L₁ᴾ ∩ L₁ᵀ.

## Cartography

- **Projection.** Maps are drawn in EPSG:31467 (DHDN / 3-degree Gauss-Krüger zone 3), the analysis CRS. The analytical geometries are therefore displayed without transformation. Cartopy would limit the projection to the official zone-3 area of use (7.5–10.5° E); the map frame is instead set to the common extent.
- **Scale.** Gauss-Krüger is true to scale on 9° E and enlarges distances towards the edges of Germany, by up to 0.22 % at 15° E. The scale bar is calibrated geodesically (WGS 84 ellipsoid) at its own position in the north-western corner of the map, and is therefore exact there and within 0.3 % anywhere on the map. Its length is a round number of kilometres.
- **North arrow.** None is drawn. Grid north departs from true north by up to about 5° at the eastern border. The graticule in the publication style shows the true orientation.
- **Other display CRS.** `--display-crs` accepts any projected CRS. Reprojection, overlay and selection for display operate on temporary copies; the analytical datasets are never altered.

## Exports

- **PNG** at 300 dpi by default.
- **PDF and SVG** keep geometry and text as vectors: fonts are embedded in PDF and text remains text in SVG.
- **No geometry simplification.** Matplotlib's path simplification is disabled, so every analytical vertex is written. Vector exports are therefore 2–4 MB (PDF) and 5–10 MB (SVG).
- **Deterministic output.** Date metadata is omitted and SVG identifiers use a fixed salt, so identical inputs give byte-identical PDF and SVG files.

## Attribution

Every figure carries this attribution:

> Storage-barrier complexes derived from the BGR Speicher-Kataster Deutschland (Müller & Reinhold, 2011).
> Boundaries: VG2500 © BKG (2025), dl-de/by-2-0, data modified.

"Data modified" is the modification notice required by dl-de/by-2-0. It applies because the boundaries are reprojected and selected. The full references, source URLs and licence terms are in [data_provenance.md](data_provenance.md).

## Limitations

The figures show mapped footprints, not storage capacity (see [methodology](methodology.md) §1 and §8). Their positional accuracy is limited by the digitised 1:1,000,000 source maps. At national scale, narrow features may be thinner than the line widths of the map.
