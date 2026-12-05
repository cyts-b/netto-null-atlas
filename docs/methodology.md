# Methodology

## 1. Scientific purpose

The aim is to identify where in Germany a porous **storage horizon** (SK, *Speicherkomplex*) lies beneath a sealing **barrier horizon** (BK, *Barrierekomplex*). Such a pair forms a storage-barrier complex (SBK). Where several complexes are stacked, several independent storage options exist at one location.

The analysis does this in two steps:

1. It reconstructs the nine SBK footprints of the Speicher-Kataster Deutschland (Müller & Reinhold, 2011) for **permanent** storage: thick horizons below 800 m, the depth range relevant to supercritical CO₂.
2. It derives equivalent footprints for **temporary** storage from the shallower and thinner map classes. Temporary storage is this project's own contribution; it was not part of the Speicher-Kataster.

## 2. Geological input

The Speicher-Kataster map application shows each stratigraphic unit in colour classes. The project author digitised these maps into one polygon layer per unit and colour class (2021).

| Colour | File code | Meaning |
|---|---|---|
| **Storage** | | |
| kaki | `ka` | thick storage horizon (> 10 m), depth > 800 m |
| beige | `bei` | thick storage horizon (> 10 m), depth < 800 m |
| pink | `pi` | thin storage horizon (< 10 m), depth not considered |
| **Barrier** | | |
| green | `dgr` | thick barrier horizon (> 20 m), depth > 800 m |
| red | `dr` | thin barrier horizon (< 20 m) and/or depth < 800 m |

The data contain 10 storage units and 9 barrier units, listed in `src/netto_null_atlas/sbk.toml`.

The SBK definitions use none of the pink layers, `SK_Musch-Ob` or `BK_U-MK`. These layers are still loaded into the layer table.

## 3. Storage-barrier complexes

| SBK | Storage complex (union) | Barrier complex |
|---|---|---|
| SBK1 | SK_Perm | BK_Rot |
| SBK2 | SK_Perm | BK_Zech |
| SBK3 | SK_Zech | BK_Zech |
| SBK4 | SK_Bunt | BK_Bunt |
| SBK5 | SK_Bunt ∪ SK_Musch-Unt_Mit | BK_Musch |
| SBK6 | SK_MK | BK_MK |
| SBK7 | SK_ObK-UJ | BK_UnJ-UnMJ |
| SBK8 | SK_MJ | BK-ObMJ-ObJ |
| SBK9 | SK_MJ ∪ SK_OJ ∪ SK_UnK_ObK | BK_Kreide |

| Storage type | Barrier class | Storage class |
|---|---|---|
| Permanent | green | kaki |
| Temporary | red | beige |

The steps, all in EPSG:31467:

1. **Dissolve.** For each shapefile, null and empty features are discarded. The remaining polygons (multi-part features contribute their parts in order) are combined into one MultiPolygon and repaired with a zero-distance buffer. This merges overlapping parts and resolves invalid rings. No simplification, snapping or precision reduction is applied.
2. **CRS.** Most shapefiles declare no CRS and are assigned EPSG:31467. A declared CRS must identify as EPSG:31467; otherwise the run stops. Data are never reprojected before analysis.
3. **Storage complex.** For a single unit, the dissolved layer is used as is. For several units, their union is used.
4. **Complex footprint.** SBK = storage complex ∩ barrier layer, in the colour classes of the storage type. An empty intersection is kept as an empty feature.

## 4. Cumulative overlap

For the complexes G₁ … G_N of one storage type (N = 9), overlap level n is

  Lₙ = ⋃ { G_{i₁} ∩ … ∩ G_{iₙ} : i₁ < … < iₙ },

the region covered by **at least n** complexes. L₁ is the union of all complexes.

**Algorithm.** The levels are computed by depth-first enumeration of index combinations in ascending order.

- A running intersection is extended with complex j only if it intersects G_j, so empty branches are pruned.
- Each new intersection is formed between zero-buffered operands and added to its level by union.
- The number of levels returned is the deepest non-empty combination, so it never exceeds N.
- Complexes that only touch along a boundary do intersect. Their zero-area contact geometry therefore enters the next level, without contributing area.

**Properties** (asserted by the tests):

- Nesting: Lₙ₊₁ ⊆ Lₙ.
- Area identity: Σₙ area(Lₙ) = Σᵢ area(Gᵢ), because a point covered by exactly k complexes lies in L₁ … L_k.
- Exactly n: the area covered by exactly n complexes is area(Lₙ) − area(Lₙ₊₁), and it is ≥ 0.
- Number of levels ≤ N.

When levels are drawn stacked (higher levels on top), the visible classes correspond to **exactly n** complexes.

## 5. Coordinate reference systems and areas

| Purpose | CRS |
|---|---|
| Analysis and regression comparison | EPSG:31467, DHDN / 3-degree Gauss-Krüger zone 3 |
| Area reporting | EPSG:3035, ETRS89-extended / LAEA Europe (equal-area) |

**Area distortion in EPSG:31467.** Away from the 9° E central meridian, Gauss-Krüger zone 3 overstates areas by 0.01–0.17 % across the study area. Area statements should therefore use EPSG:3035 values. EPSG:31467 remains the analysis CRS because the intersection results depend on it.

**Geometry invalidated by reprojection.** Reprojection can turn a valid geometry into an invalid one. The Permanent ≥ 3 level of the 2021 reference self-intersects after reprojection to EPSG:3035; it is valid in EPSG:31467. The area report handles this case explicitly:

- it applies `make_valid` to a temporary reporting copy only;
- it records `valid_after_reprojection` and `repair_delta_km2` (repaired area minus raw area) for every feature;
- the analytical and reference geometries are never altered.

For the reference geometry, the repair changes the area by 7.6×10⁻⁶ m², a relative change of 1.4×10⁻¹⁶. The geometry generated by this package stays valid after reprojection.

## 6. Scientific validation

The generated products are compared with the 2021 scientific reference datasets in EPSG:31467 (`netto-null-atlas validate`, `tests/test_regression.py`). Features are matched by scientific identifier:

| Product | Identifier |
|---|---|
| layers | unit and colour |
| complexes | name, storage, barrier |
| overlaps | level n (reference row k ↔ n = k + 1) |

**Dataset level (exact).** CRS, feature count, identifier set and number of overlap levels must be identical, and every candidate geometry must be valid.

**Per feature** (A = reference, A′ = candidate):

| Metric | Threshold |
|---|---|
| Relative area difference \|area(A′) − area(A)\| / area(A) | ≤ 1×10⁻⁹ |
| Relative symmetric difference area(A △ A′) / area(A) | ≤ 1×10⁻⁹ |
| Maximum disagreement width: 2 × the largest maximum-inscribed-circle radius over the polygons of A △ A′ | ≤ 0.001 m |
| Polygon part and hole counts | equal; a mismatch is reported as *requires manual review* |
| Vertex Hausdorff distance | diagnostic only |

**Edge cases.**

- Zero-area or empty references are handled explicitly. A relative metric is 0 when both values are zero and infinite otherwise.
- The inscribed-circle search converges to within 10⁻⁵ m (`WIDTH_TOLERANCE_M`), two orders of magnitude below the width threshold. This is a numerical tolerance of the search, not an acceptance criterion. The acceptance threshold is the 10⁻³ m width above (`MAX_WIDTH_M`).

**Justification of the thresholds.** There are two reference scales:

1. *Numerical noise:* the same computation on different GEOS versions (3.8 and 3.14).
2. *Smallest real perturbation measured:* a DHDN → WGS 84 → DHDN reprojection round trip of the overlap levels. Its smallest per-feature effects were a relative area difference of 8.3×10⁻⁸, a relative symmetric difference of 1.3×10⁻⁶ and a width of 1.0 m.

| Metric | Threshold | GEOS noise | Headroom above noise | Smallest real perturbation | Margin below perturbation |
|---|---|---|---|---|---|
| Relative area | 10⁻⁹ | 1.0×10⁻¹⁴ | 10⁵ | 8.3×10⁻⁸ | ≈ 80× (< 2 orders) |
| Relative symmetric difference | 10⁻⁹ | 1.6×10⁻¹⁷ | 10⁸ | 1.3×10⁻⁶ | ≈ 1,300× |
| Width | 10⁻³ m | 2.6×10⁻⁹ m | 4×10⁵ | 1.0 m | ≈ 1,000× |

How to read this table:

- The **relative area** criterion has the smallest margin. It is also the least sensitive measure, because gains and losses cancel. The symmetric-difference and width criteria are the discriminating tests, and both sit about three orders of magnitude below the smallest measured perturbation.
- For the smallest complex (temporary SBK5, 639 km²), a relative symmetric difference of 10⁻⁹ corresponds to 0.64 m².
- Hausdorff distance is excluded as a criterion because it responds to zero-area spikes. The temporary ≥ 2 reference level contains a 27 m zero-area spike that carries no area.
- Topology is not an automatic failure, because a different geometry engine may legitimately split a part at a touching vertex. A mismatch must nevertheless be reviewed.
- The thresholds test *software* equivalence. The positional accuracy of the digitised data is unknown and many orders of magnitude coarser.

**Current result.** All products pass with equal topology:

| Product | max rel. area | max rel. sym. diff. | max width |
|---|---|---|---|
| layers | 0 | 0 | 0 |
| permanent complexes | 5.4×10⁻¹⁵ | 0 | 0 |
| temporary complexes | 5.9×10⁻¹⁵ | 0 | 0 |
| permanent overlap | 1.0×10⁻¹⁴ | 1.6×10⁻¹⁷ | 2.6×10⁻⁹ m |
| temporary overlap | 2.4×10⁻¹⁵ | 3.5×10⁻¹⁸ | 1.9×10⁻⁹ m |

The layer geometries are byte-identical to the reference.

**Invariants on the generated outputs:**

- nesting excess ≤ 8×10⁻¹⁹;
- area-identity error 1.9×10⁻¹⁶ (permanent) and 2.0×10⁻¹⁵ (temporary), against a tolerance of 10⁻⁹. The identity is exact in real arithmetic; the deviation is overlay round-off.

Any change that deliberately alters the numerics, such as a different analysis CRS, must fail these tests. It then requires scientific sign-off and a new documented reference; the tolerances must not be relaxed.

## 7. Results (EPSG:3035)

| SBK | Permanent (km²) | Temporary (km²) |
|---|---|---|
| SBK1 | 3,298 | 1,569 |
| SBK2 | 122,166 | 12,892 |
| SBK3 | 3,988 | 5,617 |
| SBK4 | 104,535 | 25,667 |
| SBK5 | 6,770 | 639 |
| SBK6 | 4,545 | 1,521 |
| SBK7 | 54,113 | 9,440 |
| SBK8 | 5,567 | 3,641 |
| SBK9 | 22,342 | 14,183 |

| Complexes present | Permanent (km²) | Temporary (km²) |
|---|---|---|
| ≥ 1 | 155,963 | 63,542 |
| exactly 1 | 48,308 | 52,555 |
| exactly 2 | 54,962 | 10,347 |
| exactly 3 | 41,682 | 640 |
| exactly 4 | 11,011 | — |

## 8. Known limitations and open scientific questions

1. **Positional accuracy.** The polygons were digitised from screen captures of the map application. The screen resolution, georeferencing control points and digitising scale are not documented. Positional uncertainty is unknown, but it is certainly at the scale of the 1:1,000,000 source maps.
2. **Footprint ≠ capacity.** See §1. Thickness, porosity, permeability, structural traps, existing uses and regulatory constraints are not considered.
3. **Definition of temporary storage.** Red barrier means thin (< 20 m) *and/or* shallower than 800 m. Temporary complexes can therefore include thin barriers at any depth combined with thick shallow storage.
4. **SBK numbering.** SBK1–SBK9 are numbered in configuration order. A methodological note in the 2021 analysis describes the complex with "all the different combinations … given in the same SBK without differentiation with respect to the storage layer" as **SBK8**. That description fits the multi-unit complex that is numbered **SBK9** here (`SK_MJ ∪ SK_OJ ∪ SK_UnK_ObK` / `BK_Kreide`). One explanation is zero-based counting (position 8 = ninth complex). SBK5 is also multi-unit. Whether SBK1–SBK9 coincide with the numbering in Müller & Reinhold (2011) has not been verified against the publication. The definitions are unchanged.
5. **SBK2 and the saline facies.** The same note states that SBK2 (`SK_Perm`/`BK_Zech`) includes a larger area of the storage layer, namely horizons in the saline facies that the Speicher-Kataster did not include. No processing step implements this, so any such extension must already be part of the digitised `SK_Perm` (kaki) and/or `BK_Zech` (green) polygons. SBK1 and SBK2 use the same `SK_Perm` layer. Any extension embedded in `SK_Perm` therefore also enters SBK1 wherever `BK_Rot` is present, unless the extension was digitised only within the `BK_Zech` area. `BK_Zech` is the only unit whose shapefiles declare a CRS, which suggests it was processed separately. This cannot be verified without the digitisation records.
6. **Unused layers.** All pink layers, `SK_Musch-Ob` and `BK_U-MK` are digitised but used in no complex. Their exclusion is presumed intentional but is undocumented.
7. **Gauss-Krüger zone 3 for all of Germany.** Intersection results are unaffected by projection distortion, but planar areas in EPSG:31467 are not equal-area (§5).
