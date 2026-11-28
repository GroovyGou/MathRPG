# Rank rules: versions

The role rules (ground, member, plumbing, place) are stated in `MathRank.lean` and mirrored in `world/rank.py`
(and copied into `MathRankAll.lean`, `MathRankModules.lean`, `FLTRank.lean` and `Unfold.lean`). Every rank, place
count, closure and edge count depends on them. When they change, the version below changes, and every number
measured with an older version is labelled with it.

## Rule v1 (21.11.2026 – 28.11.2026)

A name whose first component is a core-library head (`List`, `Option`, `PUnit`, `Unit`, `Array`, `Char`, `String`,
`Std`, …; `logicHeads`) is ground, whoever declared it.

## Rule v2 (from 28.11.2026)

For six of those heads (`List`, `Option`, `PUnit`, `Unit`, `Array` and `Char`: `mathlibDataHeads`) a name is ground
only when it is **not** declared in a Mathlib module. Mathlib's own declarations under these heads (`List.Perm`,
`List.Vector`, the `Option`, `PUnit` and `Unit` lemmas, `Char.card_pow_card` in `Mathlib.NumberTheory.GaussSum`) are
places. The core library's `List`, `Array`, `Char` … stay ground.

`world/rank.py` sees no module in a cone export, so it reads "declared in Mathlib" from the whole-Mathlib table:
`rank/mathlib.tsv` or `rank/mathlib-modules.tsv` when they exist (git-ignored, made locally), else the committed
`rank/mathlib-data-places.txt` (the same 2,851 names: `py -3 world/rank.py data-places rank/mathlib.tsv
rank/mathlib-data-places.txt`). With none of them it falls back to rule v1.

**Why.** The aphorism lab (records/design/mathrpg/playing-mathematics/aphorism-lab-20261128.md §8.5, slogan U10b)
tested the Mathlib authors' sentence that quadratic reciprocity is "based on properties of quadratic Gauss sums". The
data said no place of `Mathlib.NumberTheory.GaussSum` was in its closure. The sentence was right and the data wrong:
`quadraticChar_card_card` uses `Char.card_pow_card`, which rule v1 put on the ground because of the core `Char` type.
Under rule v2, 9 of that module's 21 places are in the closure and the slogan agrees.

**What changed in Mathlib (fc4f59e5, Lean 4.36.0), 28.11.2026.**

| | rule v1 | rule v2 |
|---|---:|---:|
| constants | 807,191 | 807,193 |
| places | 292,159 | 295,010 (+2,851: List 2,670, Option 122, PUnit 53, Char 2, Array 2, Unit 2) |
| edges (stands on) | 34,360,795 | 34,449,362 |
| highest rank | 263 | 263 |
| places whose rank changed | | 45,330 (all upwards) |
| `legendreSym.quadratic_reciprocity` | 84 | **154** |
| `Finset.sum_range_id_mul_two` | 33 | 39 |
| IVT, √2, FTA, π > 3 | 39, 93, 220, 131 | unchanged |
| world tops (213 layered worlds) whose Mathlib rank changed | | 46 |
| IVT closure | 982 places | 1,012 places (rank 39 unchanged) |

The quadratic reciprocity jump comes entirely from the two `Char` theorems (`Char.card_pow_card`,
`Char.card_pow_char_pow`): with only those two made places, it is already 154.

**Regenerated with rule v2 (28.11.2026).** `rank/mathlib.tsv`, `mathlib.json`, `mathlib-edges.tsv`,
`mathlib-keys.tsv` (MathRankAll.lean); `rank/mathlib-modules.tsv` with the fourth column (`world/trust.py modules`)
and `rank/mathlib-axioms.tsv.gz` from it (`world/aphorism_more.py axioms`); `rank/ivt-world.*` (MathRank.lean);
`rank/mathlib-kinds.tsv`, `mathlib-ranges.tsv`, `mathlib-logic.tsv` and `mathlib-logic.json`; `rank/routes-mathlib.json`,
`fractal-mathlib.json`, `interval-dim-mathlib.json`, `aphorism-lab.json`, `aphorism-contextual.json`;
`topology/catalogue.json`, `atlas-large.json` and `world-heights.json` (with the height records of every world
page). `rank/mathlib-data-places.txt` is new.

## Measured with rule v1, not rerun

These were measured before 28.11.2026 and are labelled "rule v1 (before 28.11.2026)" where they are stated:

- **The Riemann hypothesis formalisation** (both pins: rank 344 on main, 346 on the original submission; 1,010,172
  places; `rank/raid-rh.json`, the whole-proof files, `topology/rh-world-3d.json`, the summit world, and the RH
  environment of `topology/atlas.json`). It was ranked on a rented machine that no longer exists; a 16 GB computer
  cannot load it in useful time. In that environment quadratic reciprocity stands at 84 (rule v1); in Mathlib's
  own table it is now 154.
- **FLT** (`rank/flt.json`, `raid-flt.json`, `reciprocity-flt.json`, `topology/flt-world-3d.json`,
  `flt-quests.json`, the FLT environment of `topology/atlas.json`, the note of 21.11). A rerun is possible here
  (`vendor/FLT` is built, nothing to download), but the pass with the four-column module table takes more than an
  hour on this PC (the Mathlib module pass alone took 2,541 s on 28.11), and the raid board, scene and quest cards
  would follow. `FLTRank.lean` already carries rule v2 for the next run.
- **Masullo's route** (`rank/raid-masullo.json`, records/design/mathrpg/masullo-20261127, the note of 27.11): the
  rank pass (about 15 min) and the four-column module pass over all places (2,750 s) in the vendor checkout, plus
  its layout and pictures: more than an hour, so not rerun.
- **The IVT and Reciprocity worlds' scenes and frames** (`topology/ivt-world-3d.html`, `reciprocity-world-3d.html`,
  `reciprocity-world.svg`, `rank/reciprocity.json`, `rank/homology-ivt.json`, the legacy gateway atlas
  `topology/atlas.json` (all three environments, each marked `rank_rule`), the `*-metric.json`, `*-layout-*.json`
  and `*-composition.json` files, `world/data/compass.json`) and the renderer fixtures built on them
  (`web/world3d/test_vectors_world3d.json`). Under rule v2 the IVT cone gains one place (`List.TFAE.out`) and the
  Reciprocity world two (`Char.card_pow_card`, `Char.card_pow_char_pow`); the layout frames have no position for
  them, and the fixtures pin node indices and coordinates. Rebuilding them is a separate task (scene, metric layout,
  composition, the four layouts, then the fixtures). Until then they are regenerated with rule v1:
  `MATHRPG_RANK_RULE=v1` makes `world/rank.py` ignore the Mathlib name list (world/test_world3d.py does this). Their
  height records are rule v2. Under rule v2 the IVT scene's names hold 376 places of Mathlib's table while the v1
  scene draws 375, so `atlas.json` was not recomputed (the audit would rightly report the difference). Measured with rule v2 for comparison (not committed):
  the Reciprocity districts' median ranks rise (Quadratic reciprocity 76 → 92), the Gauss and Jacobi sums district
  gains the two `Char` theorems (34 → 36 places), and the L-functions–modular forms bridge still has 490 places.
- **Research outputs that are long or need Mathlib's history**: `rank/provenance-mathlib.json` (full git pass),
  `rank/round-trip-mathlib.json` and `rank/texts-manifest.json` with the place texts in `web/texts/` (hours of Lean),
  and the early `rank/ivt-closure.json` (21.11). Their counts (292,159 places) are rule v1.
  **The 2,851 new places have no place texts** until `world/place_texts.py export` is run again.
- **The catalogue worlds' pages** (`worlds/*-world-3d.html`, git-ignored) were drawn from cone exports that are not
  kept on this machine. Their in-map ranks are rule v1; their height records (rank in all of Mathlib, closure size)
  were measured again with rule v2 (`world/world_heights.py measure` and `apply`).
