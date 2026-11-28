# MathRPG atlas: the world as one graph (draft, 21.11.2026)

Starting points (21.11):
- the game must serve education and research both;
- known theorems can be proved again, by known proofs and by new ones;
- the world is one big graph or Hasse diagram, with fog at its frontier;
- the hierarchy runs axioms → definitions → lemmas → theorems and their proofs → theories → models → programs;
- the map holds UI elements, art objects and real mathematical objects;
- start from proven theorems, and later give people places to present their own proofs.

## 1. What a rank is

- The **rank** of a place is the length of the longest chain of "stands on" below it.
- A place that stands on nothing in view has rank 0. Otherwise its rank is 1 plus the largest rank of what it stands on.
- In a Hasse diagram, rank is the height. A road never goes up.

**Lesson from the v2 relief.** In the IVT cone the summit had rank 10, but the longest chain under it is mostly plumbing. It runs from `intermediate_value_Icc` to `isPreconnected_Icc`, then to `isPreconnected_Icc_aux`, then down through four type-class projections and structures to `DirectedOn`, then to `Membership.mem`, `Membership` and `outParam`. So a raw rank measures *infrastructure depth*, not mathematical depth.

**Implemented (21.11, `world/rank.py`, 4 tests).** Every declaration gets one of four roles:
- **ground:** logic (`Eq`, `And`, `Iff`, `propext`, `congrArg`, …); not ranked;
- **member:** a structure's constructor, recursors and fields, merged into the structure's place;
- **plumbing:** instances, parent projections `X.toY`, notation classes and their operations; contracted away;
- **place:** everything else.

The rank is then the longest chain of places.

Result on the depth-2 IVT cone:
- Roles: 43 places, 23 ground, 12 members, 35 plumbing.
- The root's raw rank is 16; its mathematical rank is 7.
- The longest chain is now mathematical: `intermediate_value_Icc → IsPreconnected.intermediate_value → IsPreconnected.intermediate_value₂ → ContinuousOn → ContinuousWithinAt → TopologicalSpace → Set.Mem → Set`.
- Inside a cone, the frontier stands on nothing in view, so its ranks are lower bounds. Deeper exports give truer ranks (§1a).

### 1a. Ranks grow with depth: they are lower bounds

The same IVT root, exported deeper (Lean meta data such as `autoParam` and `Lean.Syntax` now counts as ground):

| Export depth | Declarations | Places | Raw rank | Mathematical rank |
|---|---|---|---|---|
| 2 | 113 | 43 | 16 | 7 |
| 4 | 442 | 208 | 40 | 15 |
| 6 | 818 | 455 | 53 | 23 |

At depth 6 the longest chain reads like a real descent: analysis, then topology, then filters, then lattices, then orders.

`intermediate_value_Icc → isPreconnected_Icc → isPreconnected_Icc_aux → IsClosed.Icc_subset_of_forall_mem_nhdsWithin` ("continuous induction") `→ … → nhds → Filter.sInf → Filter.principal → … → DistribLattice → Lattice → SemilatticeSup → PartialOrder → Preorder`.

The rank keeps growing because a cone stops somewhere. A true rank needs the whole closure down to the axioms. Plan: compute the mathematical rank once for the whole pinned Mathlib, inside Lean (a memoised pass over the environment), and store it with the export.

### 1b. The true rank, inside Lean, over all of Mathlib (21.11)

`MathRank.lean` applies the same role rules inside Lean, using Lean's own projection table, then ranks every place over the whole environment. The run is iterative and memoised, and ties break the same way every time. Commit: 8da9518.

**Whole Mathlib:**
- 807,185 constants: 292,159 places, 357,637 plumbing, 29,564 members, 127,825 ground (corrected 21.11: MathRank.lean's own definitions are ground now; no Mathlib rank changed).
- Highest rank 263 (Dedekind zeta and number fields); median 25; 90th percentile 119; 99th percentile 212.
- Time: 218 s.

**The IVT world** (the closure of `intermediate_value_Icc`) has 982 places and rank 39. The longest chain confirms the supremum argument inside route 1: `isPreconnected_Icc_aux → IsClosed.Icc_subset_of_forall_mem_nhdsWithin → IsClosed.Icc_subset_of_forall_mem_nhdsGT_of_Icc_subset → csSup_mem_closure → IsLUB.mem_closure → …`.

| Theorem | True rank | Why |
|---|---|---|
| Cantor (`Function.cantor_surjective`) | 1 | stands on sets only |
| two ≤ a prime (`Nat.Prime.two_le`) | 9 | |
| Zorn (`zorn_le`) | 23 | |
| Gauss sum | 33 | |
| Euclid (`Nat.exists_infinite_primes`) | 38 | |
| IVT | 39 | abstract: any complete dense order |
| Wilson | 60 | |
| quadratic reciprocity | 84 | |
| √2 irrational | 93 | through the construction of ℝ from ℚ |
| ℝ uncountable | 106 | |
| π > 3 | 131 | |
| fundamental theorem of algebra (`Complex.exists_root`) | 220 | Mathlib's route goes through Liouville's theorem |

**What the rank measures:** how much has to be built before a statement can be said and proved. Abstract results sit low; results about concrete constructed objects (ℝ, ℂ, number fields) sit high.

**A route has a rank too.** Each route has its own depth. A shorter route to a known theorem (an algebraic proof of the fundamental theorem of algebra, say) is a visible achievement on the map.

**Rule from now on.** The map uses the **mathematical rank**. It is computed after folding infrastructure: instances, projections, notation, and a structure together with its constructor.

## 2. The ladder (levels of the world)

| Level | In Lean | Frame (visual grammar) | IVT example |
|---|---|---|---|
| Axioms | `axiom` and the kernel's rules | bedrock `▓` | propext, Quot.sound, Classical.choice |
| Definitions | `def`, `structure`, `inductive` | `┌─┐` blue | `Set.Icc`, `ContinuousOn` |
| Lemmas | `theorem` (bound as lemma) | `┌┄┐` amber | `isPreconnected_Icc` |
| Theorems and proofs | `theorem`; each proof is a **route** | `╔═╗` amber, with routes numbered under it | route 1: Mathlib, through connectedness; route 2: by least upper bound (bisection), fog until a player proves it |
| Theories | a `class` or `structure` whose fields are axioms, together with the theorems proved over it | `┏━┓` teal, new | the theory of a conditionally complete, densely ordered line with its order topology (exactly the Crossing's conditions) |
| Models | an `instance`: a concrete object satisfying a theory | `╓─╖` teal, new | ℝ: `instance : ConditionallyCompleteLinearOrder ℝ` (Mathlib/Algebra/Order/Archimedean/Real/Basic.lean); ℚ is not a model, and the IVT fails there (a defeated variant) |
| Programs | a research programme: theories, bridges and conjectures, mostly informal | dashed continent, violet | the arithmetisation of analysis (building the continuum from ℚ), with the IVT as one cornerstone |

A theorem may have several routes:
- In Lean, routes are different proof terms of one statement.
- A route that uses different places counts as a **new proof**. We measure this by the set of places the route stands on, not by its text.

## 3. Scales (zoom levels)

Every level is a quotient of the one below it, so the order is respected at each scale:
- **Z0 Programs:** continents.
- **Z1 Areas:** for example, the 13 undergraduate areas.
- **Z2 Topics:** Mathlib's 67 undergraduate topics.
- **Z3 Landmarks:** named theorems; the 100-theorems list first.
- **Z4 The cone of one theorem:** the relief and the paper view of v2.

The vertical axis is always depth. At Z1–Z3 depth is measured by **Mathlib's import depth**: 8,712 modules, longest import chain 188. Mathlib's imports have no cycles, so this is a true rank. A topic is a range of depths, not a point.

Data source: `MathRPG-lean/world/atlas.py`, which reads the pinned Mathlib. It uses `docs/undergrad.yaml` and `docs/100.yaml`.
- **Undergraduate topics:** 569 entries in 67 topics over 13 areas.
  - 352 are in Mathlib.
  - 170 are fog: the list links to a web page, because Mathlib lacks them.
  - 47 were not matched to a file by name.
- **100 theorems:** 78 are in Mathlib, 22 are formalised elsewhere.

Areas and depth (min..max, with the median of the topic medians):

| Area | Depth | Median | Fog |
|---|---|---|---|
| Linear algebra | 21..153 | 115 | 10/60 |
| Group theory | 9..156 | 115 | 7/39 |
| Ring theory | 11..165 | 58 | 3/61 |
| Bilinear and quadratic forms | 38..135 | 119 | 7/39 |
| Affine and Euclidean geometry | 19..129 | 67 | 15/29 |
| Real analysis | 15..163 | 119 | 15/75 |
| Complex analysis | 87..165 | 163 | 14/30 |
| Topology | 15..162 | 107 | 3/44 |
| Multivariable calculus | 67..164 | 164 | 24/41 |
| Measure and integration | 47..170 | 156 | 4/38 |
| Probability | 47..177 | 141 | 9/38 |
| Distributions | 101..169 | 168 | 25/39 |
| Numerical analysis | 116..116 | 116 | 34/36 |

**Finding.** At the topic level, "stands on" made from imports is almost total: the 67 topics merge into 18 places, with a highest rank of 2. Topics are spread too widely in Mathlib's files for a topic graph built from imports to be a useful map. So the atlas places topics by depth ranges. Real roads are drawn between landmarks and between declarations, where they are exact.

## 4. Three layers on one map

| Layer | What | Rule |
|---|---|---|
| Mathematical objects | anchored places: every declaration, route, theory, model and landmark | drawn only with the visual grammar; inspectable in one action |
| UI | the cursor `@`, breadcrumbs, meters, panels, the zoom ruler | drawn in dim chrome; never uses an environment frame; never sits on top of a statement |
| Art | terrain, sky, rivers, scenery, characters (the free part) | derived from structure (an area's terrain texture, a river along a heavily used road), but asserts nothing (L4); can be switched off |

## 5. Education and research on the same map

**Education:**
- Landmarks are lit, so you can walk to every known theorem.
- Any theorem can be proved again. The statement is fixed, and the checker accepts a new route.
- A route through different places earns "new proof".
- Encounters teach the moves (ε-δ now, more fragments later).

**Research:**
- The fog is real.
- It starts with the 170 undergraduate entries that Mathlib lacks. Formalising them is real work, and the community can upstream it to Mathlib.
- Beyond them lie open conjectures (fog, violet) and raids on new claims (§12), such as the Riemann Hypothesis archive (plan §7).

**Credit** follows F6 and stays separate from play:
- authoring a route;
- lifting fog;
- auditing;
- replicating.

## 6. After the grammar settles: the workshop

- A place where people bring their own work, made of:
  - a package: Lean sources plus pins;
  - a binding;
  - an informal layer;
  - optional presentation hints.
- The checker in a box (§23) verifies the package. It then appears on the map as new routes, new places, or fog lifted.
- Authors keep working in their own tools; a browser editor is optional.
