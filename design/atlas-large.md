# The large atlas: 222 worlds from the 1000+ theorems list (MR-0048)

Data: `topology/catalogue.json` (`mathrpg-catalogue/1`) and `topology/atlas-large.json` (`mathrpg-atlas/2`), built by `world/catalogue.py` on 24.11.2026.

Inputs:
- the full Mathlib graph at `fc4f59e5` (292,159 places, 34,360,795 edges);
- Mathlib's `docs/1000.yaml` at the same pin.

The run takes 316 s and is byte-identical on a second run.

## 1. What is in it

**The list**
- 1,199 entries.
- 218 are formalised (`decl` or `decls`).
- One entry, Fermat's Last Theorem, gives a `statement` instead.

**The worlds**
- 218 theorem worlds;
- 2 scene worlds (IVT and Reciprocity, from their committed scenes);
- 2 statement worlds: `FermatLastTheorem` from the list, and `RiemannHypothesis` added by name.

That is 222 worlds, 214 of them with places.

**Only what the file says is copied:** the entry id (a Wikidata id), the title and the names. Authors, dates and comments are not copied, and no credit is inferred.

**Unmapped: 11 entries**, listed in the catalogue, never dropped.
- 5 are in Mathlib's `Archive` (`Theorems100.*`), which is not part of our graph.
- 6 names are not places of the rank table at this pin: `AbelRuffini.exists_not_solvable_by_rad`, `EuclideanDomain.instIsPrincipalIdealRing`, `Pell.eq_pell`, `Polynomial.eq_centerMass_of_eval_derivative_eq_zero`, `InnerProductSpace.toDual`, `Ballot.ballot_problem`.

  Why each is missing (archive, renamed, an instance not ranked) is not inferred here.
- The scene worlds' unmapped names are the known non-places: Lean's core names in the IVT scene and the district anchors of Reciprocity.

## 2. Sizes

| | Places in the closure |
|---|---|
| smallest | 4 (Cantor's theorem: its foundations are in Lean's core, which the rank table does not hold) |
| quartiles | 2,168 / 6,212 / 9,045 |
| largest | 62,662 (Reciprocity); the largest theorem world is the Prime number theorem (35,741) |
| over 20,000 places | 27 worlds |
| under 500 places | 16 worlds |

**Dominant area** (the area with most places in the closure):
- Algebra 111;
- Core 49;
- Order 41;
- Data 11;
- Category theory 2.

Algebra dominates because Mathlib's analysis and number theory stand on its algebraic hierarchy.

## 3. Statement worlds (the four summits)

**RiemannHypothesis**
- 25,820 places of land.
- Its nearest worlds are Fourier, Fourier inversion and Mellin inversion (Jaccard distance about 0.07), then Fernique and Plancherel.
- That is the analytic road to the zeta function, and it is computed, not chosen.

**FermatLastTheorem**
- 60 places: the statement needs very little.
- Its proof lives in the FLT project, our dominion, which is a separate environment.

**What Lean says about them.** A Lean run over the whole Mathlib environment (24.11, `env.constants`, exact type match) found **no constant whose type is `RiemannHypothesis` and none whose type is `FermatLastTheorem`**.
- The catalogue also reports the partial check in `rank/mathlib-keys.tsv`.
- "No Mathlib theorem has this type" is therefore checked for exactly these two names.
- It is a check on the syntactic type, not up to unfolding.

**P vs NP** is not in Mathlib and is not added.

## 4. Pairs, gateways and positions

**Pairs.** All 22,791 pairs, with |C(A) ∩ C(B)| and the Jaccard distance.
- Only 7 pairs share nothing; all involve the tiny core-only worlds.
- **Closest pairs:**
  - Fourier theorem and Fourier inversion (distance 0, the same closure);
  - Intermediate value theorem and our IVT scene (0, a sanity check);
  - Fourier and Mellin inversion (0.002);
  - Hadamard three-lines and Phragmén–Lindelöf (0.005).
- **IVT's nearest worlds:** Extreme value (0.53), Tychonoff (0.54), Heine–Cantor (0.54).
- **Reciprocity's nearest worlds:** Prime number theorem (0.43), Dirichlet's theorem (0.47), Dirichlet's unit theorem (0.51), then RiemannHypothesis (0.59).

**Gateways** (MR-0031 definition, the first 10 listed per pair) are computed for 1,009 pairs:
- each world's 4 nearest;
- every pair with IVT or Reciprocity.

**Positions.** Classical MDS of the world distances, with height = median rank.
- **Stress-1 is 0.757: two dimensions do not hold this metric.** Most worlds share the same algebraic base, so the distances are compressed and many worlds are almost equally far apart.
- What this means for MR-0050:
  - the atlas positions are an overview only;
  - travel should follow the gateway graph, not the plane;
  - "nearest worlds" should be read from the pairs, not from the picture.

## 5. The world-type question (23.11 hypothesis)

**The hypothesis:** "no layout method wins everywhere because cones and federations differ."

**The measured world types:**

| Tops (maximal declared places) | Worlds |
|---|---|
| 1 (a cone) | 192 |
| 2 | 13 |
| 3 | 6 |
| 5 (Darboux's theorem, 10 declarations) | 1 |
| 2,225 (Reciprocity, a federation of 7,043 places) | 1 |

- The median nestedness (|C(x)| / |C(W)|, sampled at 16 places) is 0.05.
- **Almost every catalogue world is a cone.** The multi-declaration worlds are small families of related statements, not federations.
- **Reciprocity is the only federation.**

**What follows:**
1. The hypothesis cannot be confirmed with these worlds; there is only one federation to compare.
2. It can be refuted. If, after MR-0049 builds a scene for each catalogue world, the layout methods (metric, compass, residual, polar) still disagree on which is best **among cones**, then the world type is not the reason.
3. The test, to be run after MR-0049: the MR-0043 measures for every catalogue scene, grouped by tops = 1 versus more.

## 6. Limits

- **One environment.** The FLT dominion is a different environment and is not in this atlas. The MR-0031 atlas (`topology/atlas.json`) keeps it.
- **Sampled nestedness** (16 places per world). Its sample is fixed, so it is deterministic.
- **The core is not ranked.** Worlds that live in Lean's core look tiny.
