# The Jaccard layout: a meaning for horizontal distance (MR-0038)

Decision P6, 23.11.2026 (`records/design/mathrpg/provenance-and-papers.md`). Code: `world/metric_layout.py`;
tests: `world/test_metric_layout.py`; the IVT layout and its numbers: `world/fixtures/metric/ivt-jaccard-layout.json`.

## The metric

Height is the rank and stays the rank. Until now left-right and depth were layout only. With this method they carry
one meaning: **two places are near when they stand on the same foundations.**

For a place `x`, `C(x)` is everything `x` stands on, directly or through other places, and `x` itself. For two places

    d(a, b) = 1 − |C(a) ∩ C(b)| / |C(a) ∪ C(b)|

This is the Jaccard distance, a true metric (0 for the same closure, 1 for closures with nothing in common, and the
triangle inequality holds). The order is the one `world/topology.py` uses: cycles merged, plumbing folded.

## The method

1. **Closures** as bitsets, built rank by rank (a place's closure is its own bit or-ed with its supports' closures).
2. **Exact `d`** for every pair in small worlds (IVT: 36 places, 630 pairs).
3. **MinHash** for large worlds: `k = 256` hash functions `(a·x + b) mod (2^61 − 1)`, `a` and `b` derived from a fixed
   seed by blake2b, so every machine gets the same numbers. A place's signature is the element-wise minimum of its own
   hashes and its supports' signatures; no closure is ever listed.
4. **Embedding into 2D.** Classical (Torgerson) MDS up to 200 places; above that pivot MDS (Brandes and Pich) with
   50 pivots, chosen farthest-first from the top place (ties: the lower place in the canonical order). Eigenvectors
   come from the cyclic Jacobi method, which has no random start. The canonical order of places is rank, then name.
5. **Canonical sign.** On each axis the coordinate of largest magnitude is positive (among near-ties, the first place
   in the canonical order decides). Axis 1 (the larger eigenvalue) is `x`, axis 2 is `z`. Height stays the rank.
   The result is the same on every run and does not depend on the order of the input.

## The numbers on IVT (`intermediate_value_Icc`, `ivt-cone.json`)

| Quantity | Value |
|---|---|
| Places, Hasse edges | 36, 70 |
| `d` over 630 pairs | min 0.143, max 1.000 |
| Top MDS eigenvalues | 3.041, 1.707, then 1.122, 0.974 |
| Negative eigenvalue mass (how far `d` is from Euclidean) | 1.1 % |
| **Kruskal stress-1**, raw: `√(Σ(d − e)² / Σe²)` | **0.724** |
| **Kruskal stress-1** after the best uniform scale (×1.682) | **0.335** |
| **Spearman** correlation between `d` and the embedded distance `e` | **0.734** |
| Road crossings, front view (x against height), same rank pair | **metric 24**, barycentre 50 |
| Road crossings, front view, edges spanning one rank only | metric 17, barycentre 44 |
| Road crossings, side view (z against height), same rank pair | metric 52 |
| MinHash error (k = 256) against exact `d`, 630 pairs | mean 0.013, rms 0.018, 95 % below 0.039, max 0.077 |

Notes on the numbers:

* *Stress.* Classical MDS projects, so it shrinks every distance; the raw stress-1 counts that shrinking as error.
  The picture's scale is free (it is fitted to the world anyway), so the scaled value, 0.335, is the fair one. By
  Kruskal's old scale that is still "poor": two dimensions keep the coarse structure, not every pair. The third and
  fourth eigenvalues (1.12, 0.97) are not small; a 2D picture of this metric loses real information.
* *Spearman 0.73.* If one pair is farther apart than another in `d`, the picture shows it farther apart about three
  times in four.
* *Crossings.* The barycentre layout was built to reduce crossings; the metric layout was not, yet it has fewer
  in the front view (24 against 50). Places that share foundations stand side by side, so their roads run side by
  side. The count is the one `world/topology.py` prints (two Hasse edges between the same pair of ranks cross when
  their ends swap order; the barycentre count reproduces its 50). The side view (`z`) crosses more: depth is the
  second, weaker axis.
* *MinHash.* The standard error of one estimate is at most `1/(2√256) = 0.031`; the measured mean error, 0.013, is
  well inside that. MinHash is used only by pivot MDS in large worlds; IVT is laid out from the exact `d`.

## What a reader can read from the picture (legend text)

* **Height is the rank**, exactly, as before.
* **Horizontal nearness means shared foundations.** Two places close together across the ground stand mostly on the
  same places; two far apart stand on mostly different ones.
* **Left and right have no meaning of their own.** The axes are the directions in which foundations differ most;
  "left" is not "more algebraic" or anything else. The sign is fixed only so the picture is the same every time.
* The layout is the same on every run and on every machine.

## What a reader cannot read from the picture

* **Not every distance is true.** Two dimensions hold the coarse structure (Spearman 0.73, scaled stress 0.34 on IVT).
  Two places may look close and still differ; the exact `d` is in the data.
* **The centre is not "the middle of mathematics".** A place whose closure shares almost nothing with the others is
  at distance about 1 from all of them, and MDS puts such a place near the centre (on IVT, `DenselyOrdered`, rank 0,
  sits at the origin). Small foundations at the centre mean "unlike everyone", not "like everyone".
* **Distance is not effort or difficulty.** It says nothing about how long a proof is or how hard a step is.
* **Depth (`z`) is weaker than left-right (`x`).** It carries the second axis only.
* **Roads are not drawn by distance.** A road joins a place to what it stands on directly; its length on the ground
  is a consequence of the layout, not a measure.

## The real worlds (MR-0040)

The layouts of the two 3D scenes: `topology/ivt-metric.json` and `topology/reciprocity-metric.json` (`mathrpg-layout/1`, made by `python3 world/metric_layout.py scene …`).

**Foundations** are taken in the **full** Mathlib graph (`rank/mathlib-edges.tsv`), not only inside the scene. Two Reciprocity places that both stand on groups and fields are near even though groups and fields are not in the scene. Every closure lies in the world closure `C(W)` (MR-0031); closures are exact bitsets over it.

**Scale.** The coordinates are scaled so that their spread (95th percentile of the distance from the centre) and their centre equal the old layout's, so the camera and the labels still fit.

| | IVT world | Reciprocity |
|---|---|---|
| places (not places in the scene) | 375 (104: bedrock, axioms) | 7,043 (13: district anchors) |
| `C(W)` | 982 | 62,662 |
| closures | exact bitsets | exact bitsets |
| embedding | classical MDS (orthogonal iteration, 15 sweeps; top eigenvalues 24.30, 14.20) | pivot MDS, 50 pivots |
| pairs measured | all 70,125 | 200,000 sampled (`random.Random(40)`) |
| mean `d` | 0.922 | 0.779 |
| Kruskal stress-1, raw / after the best scale | 1.266 / **0.474** | 8.318 / **0.401** |
| Spearman (`d`, embedded) | **0.336** | **0.791** |
| road crossings, same rank pair, front view (old → metric) | 1,528 → **1,137** | 227,047 → **181,751** |
| road crossings, adjacent ranks only (old → metric) | 983 → **641** | 51,256 → **16,547** |
| road crossings, side view `z` (old → metric) | 1,571 → 930 | 223,339 → 168,987 |
| place pairs closer than 0.5 % of the spread (old → metric) | 48 → 184 | 5,538 → **111,765** |
| edges skipped as cycles while building closures | 0 | 105 |
| wall time, peak RSS (VM, one process) | 9.2 s, 393 MiB | 17.0 s, 526 MiB |

The raw stress compares `d` (0 to 1) with distances in MDS units; only the scaled figure is comparable between worlds.

**What the numbers say**
- **IVT.** IVT's places stand on nearly the same foundations, so two axes keep the coarse order but not the fine one (Spearman 0.34).
- **Reciprocity.** Its places differ more, and two axes keep most of the order (Spearman 0.79).
- **Roads.** Crossings between adjacent ranks fall by a third on IVT and by two thirds on Reciprocity.

**District cohesion (Reciprocity).** For each district: the mean `d` between two of its places, divided by the mean `d` to places of other districts (5,000 sampled pairs each, seed 41), and the same ratio for the distance on the ground. **Every ratio is below 1:** the districts appear by themselves in the metric picture, although the metric knows nothing of modules.

| district | places | `d` ratio | ground ratio |
|---|---|---|---|
| Representations | 1,935 | 0.79 | 0.70 |
| Number fields | 1,483 | 0.72 | 0.62 |
| Modular forms | 901 | 0.81 | 0.76 |
| Local fields, p-adics | 677 | 0.76 | 0.58 |
| L-series | 639 | 0.61 | 0.53 |
| Galois theory | 392 | 0.89 | 0.77 |
| Cyclotomic | 253 | 0.71 | 0.67 |
| Characters | 229 | 0.87 | 0.80 |
| Ramification | 201 | 0.82 | 0.80 |
| Quadratic reciprocity | 173 | 0.69 | 0.60 |
| bridge | 62 | 0.60 | 0.51 |
| Fermat (FLT) | 43 | 0.89 | 0.84 |
| Gauss and Jacobi sums | 34 | 0.85 | 0.84 |
| Hecke rings | 21 | 0.65 | 0.69 |

**Overlap.** On Reciprocity many places land on almost the same spot (111,765 pairs within 0.5 % of the spread, against 5,538 before). Most of them stand on nearly the same foundations, so the metric is right to put them together. They are still hard to pick one by one. A separation rule is needed before or with MR-0041; it must report the stress it adds and never move a place farther than the radius.

## Corners and composition (MR-0042)

**Area.** Every place's area is its module's first two components (`Mathlib.Topology.Order.Basic` → `Mathlib.Topology`). Modules outside Mathlib (Init, Batteries, Lean, …) count as `Core`.

**Composition.** `x`'s composition is the share of each area among everything it stands on, `C(x)`. The counts are exact and come from the full graph. Data: `topology/<world>-composition.json` (`mathrpg-composition/1`), made by `world/composition.py`.

### What each world rests on (composition of the world closure C(W))

| world | C(W) | areas |
|---|---|---|
| IVT | 982 places, 8 areas | Order 50 %, Topology 19 %, Core 14 %, Data 13 %, Logic 2 %, Basic 1 % |
| Reciprocity | 62,662 places, 24 areas | Algebra 18 %, Analysis 12 %, Topology 10 %, NumberTheory 8 %, Data 8 %, RingTheory 7 % |

### The corners

The corners are found by the same rule as the 23.11 probe: the extremes in 36 directions of the MR-0040 layout, then the largest-area triangle.

| world | corner | rank | \|C\| | composition of the corner itself | its 40 nearest places | Spearman of distance to it vs log \|C\| |
|---|---|---|---|---|---|---|
| IVT | `DistribLattice` | 4 | 6 | Order 100 % | order lemmas (`inf_le_left`, `le_inf`) | +0.34 |
| IVT | `TopologicalSpace` | 2 | 5 | Data 60 %, Order 20 %, Topology 20 % | open and closed sets | +0.68 |
| IVT | `isOpen_iff_nhds` | 24 | 296 | Order 63 %, Data 13 %, Core 12 %, Topology 7 % | continuity, `tendsto` | −0.63 |
| Reciprocity | Dedekind zeta (`NumberField.tendsto_sub_one_mul_dedekindZeta_nhdsGT`) | 263 | 32,835 | Algebra 19 %, Analysis 12 %, Topology 12 %, Order 10 % (mixedness 0.76) | Number fields (40 of 40) | **−0.94** |
| Reciprocity | `Rep` | 14 | 192 | Algebra 70 %, Core 22 % | Representations (40 of 40) | +0.82 |
| Reciprocity | `jacobiSum_one_nontrivial` | 59 | 2,693 | Core 38 %, Data 20 %, Algebra 17 %, Order 15 % | Galois theory 14, Gauss and Jacobi sums 13 | +0.29 |

- **Inside the triangle** (2 % slack): IVT 94.4 %, Reciprocity 85.8 %.
- **A third axis matters.** Its share of the variance of the first three MDS axes is 0.22 for IVT (0.49 / 0.29 / 0.22) and 0.21 for Reciprocity (0.50 / 0.29 / 0.21). The triangle is a real feature of the 2D picture, but the picture leaves about a fifth of the three-axis variance out.
- **Composition is by module, not by subject.** `TopologicalSpace` itself is in `Mathlib.Topology`, but most of what it stands on (sets) lives in `Mathlib.Data`.
- **Mixedness** (normalised entropy of the shares) has median 0.31 in IVT and 0.59 in Reciprocity.

### Plain reading

- **IVT rests on order theory and topology.** Its triangle has two small corners, the order-theoretic base (`DistribLattice`) and the topological base (`TopologicalSpace`). The third corner is where they meet (`isOpen_iff_nhds`, continuity). Order theory is half of everything IVT stands on.
- **Reciprocity rests on algebra, analysis and topology, then number theory.** One corner is its deepest analytic number theory: the Dedekind zeta results stand on 32,835 places from many areas. The two others are small algebraic bases: representation theory (`Rep`) and finite-field characters (Jacobi and Gauss sums, much of whose ground is Lean's own core arithmetic). Distance from the deep corner is almost exactly "how much a place stands on" (Spearman −0.94).

### Honesty note

- The triangle is a **measured observation of a 2D projection**, not a theorem.
- Classical MDS of gradient-like data has a known arch effect, and a third axis carries about a fifth of the three-axis variance.
- The corners are **places that exist**. The "archetype" reading (every place as a mixture of the corners) is an interpretation. The exact statement is the overlap: the share of a place's foundations that each corner also stands on, stored per place in the composition file.

## Giving the axes a meaning: four methods (MR-0043)

Distance alone fixes a layout only up to a turn and a mirror, so the ground axes of the MDS picture mean nothing by themselves. MR-0043 tries four ways to tie them to facts. Height stays the rank in all of them.

- **Code and data.** The code is `world/layout_methods.py`. The layout files are `topology/<world>-layout-{aligned,compass,residual,polar}.json` (`mathrpg-layout/1`), and the compass is `world/data/compass.json`.
- **Scale.** Every layout is scaled to the classic layout's centre and p95 spread.

### The compass (`world/data/compass.json`; awaits review)

**25 directions:** the 24 areas that each hold at least 0.5 % of Mathlib's 292,159 places, plus one "other".

**Order.** It comes from how often areas occur together in closures across all of Mathlib (1,588 distinct closure area sets). The similarity is co-occurrence over union, and the order is the Fiedler vector of the similarity's Laplacian (spectral seriation). Directions are evenly spaced, counter-clockwise from east:

> RepresentationTheory, AlgebraicTopology, Probability, AlgebraicGeometry, NumberTheory, Geometry, CategoryTheory, MeasureTheory, Combinatorics, FieldTheory, RingTheory, Analysis, LinearAlgebra, Topology, SetTheory, GroupTheory, other, Algebra, Logic, Order, Basic, Data, Core, Computability, ModelTheory

**Caveats.**
- Seriation orders areas on a line, and the circle then joins its two ends: ModelTheory sits next to RepresentationTheory only because of that.
- Some neighbours are debatable, for example RepresentationTheory and AlgebraicTopology.
- The order is reviewed before it is shown. A different order changes only this file and the layout files, not the code.

### Measures (pairs: all 70,125 for IVT; the MR-0040 sample of 200,000 for Reciprocity)

| world | layout | Spearman vs Jaccard d | stress-1 (scaled) | crossings, adjacent ranks | near pairs (0.5 % of spread) | districts cohesive on the ground |
|---|---|---|---|---|---|---|
| IVT | shared foundations (MR-0040) | 0.336 | 0.474 | 641 | 184 | — |
| IVT | aligned | 0.336 | 0.474 | 510 | 184 | — |
| IVT | **compass** | **0.445** | 0.555 | **258** | 2,660 | — |
| IVT | residual | 0.340 | 0.438 | 772 | 113 | — |
| IVT | **polar** | **0.463** | 0.471 | 287 | 2,722 | — |
| Reciprocity | shared foundations (MR-0040) | **0.791** | 0.401 | 16,547 | 111,765 | 14 of 14 |
| Reciprocity | aligned | **0.791** | 0.401 | 18,535 | 111,764 | 14 of 14 |
| Reciprocity | compass | 0.483 | 0.485 | 19,006 | **58,049** | 13 of 14 |
| Reciprocity | residual | 0.455 | 0.436 | **15,886** | 116,241 | 14 of 14 |
| Reciprocity | polar | 0.533 | 0.564 | 21,325 | 245,029 | 12 of 14 |

Crossings count the front view (x) only, as in MR-0040. "Aligned" turns the same picture, so only its crossings change.

**Residual regression** (d on |Δrank| and |Δlog |C||):
- IVT: coefficients 0.837 + −0.0067·|Δrank| + 0.069·|Δlog |C||, R² = 0.21.
- Reciprocity: 0.595 + 0.0005·|Δrank| + 0.082·|Δlog |C||, R² = 0.49.

Rank adds almost nothing once foundation size is known. Foundation size alone explains about half of Reciprocity's distances.

**Area directions.** The angle error of each area's share-weighted centre against its compass direction, weighted mean:

| layout | IVT | Reciprocity |
|---|---|---|
| aligned | 44.8° | 58.3° |
| compass | 65.3° | **26.2°** |
| residual | 48.9° | 75.8° |
| polar | 68.3° | 46.6° |

**A correction to the MR-0043 task text.** The task said the cross-world angle difference "is 0 for `compass` by construction". That holds for the directions themselves: each area has the same direction in every world. It does not hold for area centres measured from each world's own centroid. A world leans towards the areas it rests on, IVT towards Order for instance, and that lean shifts every centroid-relative angle. Measured cross-world differences of area centres (IVT − Reciprocity) for the 7 shared areas:
- compass: Order −9°, Topology −7°, Core 49°, Logic 71°, Data 74°, Algebra −101°, Basic 142°;
- for the other methods the differences are larger and have no pattern.

The fair statement: in `compass` and `polar` the directions are the same in every world. The positions of whole worlds differ, because the worlds rest on different things.

### What each method lets a reader see

- **Shared foundations / aligned.** Near means similar foundations (best on Reciprocity, Spearman 0.79). "Aligned" only turns the picture so that the areas lean towards their compass directions, and with a band-shaped world that lean is weak (45–58° off).
- **Composition compass.** Direction means "what it rests on", with the same compass for every world. On IVT it keeps distances better than MDS (0.45 against 0.34) and halves the road crossings. On Reciprocity the areas land closest to their directions (26°) and fewer places pile up, but distances are kept less well (0.48).
- **Beyond rank (residual).** It shows what depth and foundation size do not already say. On Reciprocity half of the distance is foundation size, and this view takes it out.
- **Dominant area (polar).** The angle is the main area and the edge means "one area only". It is easy to read but crowded: places with the same main area and the same mixedness coincide (245,029 near pairs on Reciprocity).

No single method wins everywhere. The viewer offers them all (MR-0044), and they are judged by eye.

## Legend paragraph (shown by the viewer, MR-0041)

> Height is the rank. Distance on the ground means shared foundations: two places are close when they stand mostly on the same places of Mathlib, and far apart when they stand on mostly different ones. Left, right and depth have no meaning of their own, and two dimensions keep only the coarse picture, so a short distance is a hint, not a proof; the exact distance is in the data.

## Not yet done

- **On the map.** The viewer still shows the old layouts; MR-0041 wires the metric positions and a layout switch into the scene generators and the page.
- **Overlap.** The separation rule above is not built yet.
- **Cycles.** The 105 cycle edges skipped in Reciprocity's closures are counted, not shown. Those few closures may miss a few places.
