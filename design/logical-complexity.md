# Logical complexity of statements (MR-0047)

Gate (23.11.2026): evaluate this as a measure on a new axis. Do not present it as an analogy to anything else.
This note does not make any such comparison.

Files: `MathLogic.lean` (the measure, run in Lean), `rank/mathlib-logic.tsv` (git-ignored, one line per place),
`world/logic.py` → `rank/mathlib-logic.json` (summary), `world/test_logic.py` with `world/fixtures/logic/`
(`LogicFixture.lean`: 17 statements checked by hand).

## 1. Definition

The measure is syntactic. It reads the statement exactly as Lean elaborates it and never unfolds a definition. The
reading starts with positive polarity at the top:

| Lean term | Reading |
|---|---|
| `∀ x : α, B`, α not a Prop | universal quantifier (existential under negative polarity) |
| `∀ h : P, B`, P a Prop (an implication) | P read with the polarity flipped, B with the same polarity |
| `Exists p`, `ExistsUnique p` (`∃ x ∈ s, …` is already `∃ x, x ∈ s ∧ …`) | existential quantifier (universal under negative polarity) |
| `Not P`, `P → False` | P with the polarity flipped |
| `And`, `Or` | both sides, same polarity, no block of their own |
| `Iff A B` | two implications: A and B are each read in both polarities |
| anything else | a leaf: atoms, `=`, and every defined predicate (`Continuous f`, `a ≤ b`, `a ≠ b`, `Tendsto …`) |

**Level.** The quantifiers along a path from the top to a leaf form blocks of one kind. n is the largest number of
blocks on any path. The kind is the outermost block of that path: `Π` universal, `Σ` existential, `0` for no
quantifier. A quantifier in a hypothesis counts with the flipped polarity, as in prenex normal form.

**Choices I made where the task left room (marked as mine):**
- *Defs.* "Measured on their type" taken literally gives nothing for a predicate: the type of
  `Continuous` is `(X → Y) → Prop` and has no logical content. So a def whose type is a Prop (a proof stated as a def) is
  read on its type, and a def whose type is a Prop-valued predicate `… → Prop` is read on **its own formula**: its
  value under the parameters' `fun`s, with the parameters not counted (source `value`, 1,992 places). Its own head
  constants are still not unfolded. Everything else (data, types, structures, classes, inductive predicates) gets no
  level (`-`, source `none`).
- *`∃ h : P, Q` with P a Prop* is read as `P ∧ Q`. This mirrors `∀ h : P, Q` being an implication.
- *Ties.* Paths of the same length can start with different kinds, for example `(∀ n, …) ↔ (∃ m, …)` at the top. The kind
  is then written `Π` and the TSV column `mixed` is 1. n stays the path count, although in prenex form such a statement
  is Σ(n+1) and Π(n+1). This happens for exactly 1 place in Mathlib.
- *Binders.* Type and instance binders (`{α : Type*} [Group α]`) are universal quantifiers, because their domain is not
  a Prop. They join the outer `∀` block, so they never raise n above 1 on their own.
- *Hidden* counts the leaves whose head could hide quantifiers if unfolded: a `def` or projection with a Prop-valued
  type, or a Prop-valued `structure` (`Continuous` is a structure in this Mathlib). Each leaf counts once. In `↔`, each
  side counts once even though it is read twice.

Hand-checked fixture (`world/fixtures/logic/LogicFixture.lean`): ∀∃ → Π2; ¬∀ → Σ1; ¬∃ → Π1; `(∀…) → False` → Σ1;
`(∃ n, …) → …` → Π1 (the hypothesis flips); `(∀ n, …) → ∃ m, …` → Σ1; `Continuous id` → 0 with 1 hidden;
`∀ x, (x ≠ 0 ↔ ∃ m, …)` → Π2; top-level `(∀…) ↔ (∃…)` → Π1 mixed; `∃ x ∈ s, …` → Σ1; `∃!` → Σ1;
ε-δ → Π3 with 4 hidden; group binders → Π1; `∃ _ : (∀ n, …), …` → Π1; a def `Unbounded f := ∀ b, ∃ n, …` → Π2
(value); `Unbounded Nat.succ` → 0 with 1 hidden (no unfolding). All 17 pass.

## 2. Numbers (this sandbox, Mathlib v4.36.0, 23.11.2026)

Run: `timeout 30m lake env lean -o .lake/build/lib/lean/MathLogic.olean -i … MathLogic.lean`. One process, 33–37 s
for the pass, peak RSS (VmHWM) 7.0 GB including the mmapped Mathlib oleans, RssAnon 0.36 GB. There were no reading
errors.

| Level | Places | Share of levelled |
|---|---:|---:|
| 0 | 4,533 | 1.8 % |
| Π1 | 212,884 | 85.6 % |
| Σ1 | 202 | 0.08 % |
| Π2 | 28,145 | 11.3 % |
| Σ2 | 63 | 0.03 % |
| Π3 | 2,553 | 1.0 % |
| Σ3 | 3 | — |
| Π4 | 359 | 0.14 % |
| Π5 | 26 | — |
| Π9 | 1 (`Submodule.basis_of_pid_aux`) | — |
| no level (`-`) | 43,390 | (data, types, structures) |

- 292,159 places, the same set as MathRank and MathKinds. 248,769 have a level: 246,777 read on their type and
  1,992 on their value. Mean n is 1.12; the median number of quantifiers is 6.
- 166,833 levelled places (67 %) have at least one hidden leaf, so unfolding one definition could change their level.
- **Rank.** Spearman ρ(n, MR-0030 rank) = **0.027** over 248,769 places, and 0.023 over statements only. The ranks
  were recomputed in this sandbox with `#math_rank` (143 s; git-ignored `rank/mathlib.tsv`).
- ρ(n, number of quantifiers) = 0.27.
- **Areas (MR-0042).** Mean n ranges from 0.90 (InformationTheory) to 1.40 (Condensed). The largest areas lie
  between 1.10 and 1.20: Topology 1.20, Probability 1.20, MeasureTheory 1.19, Order 1.17, Algebra 1.10,
  CategoryTheory 1.10, NumberTheory 1.04. The share of n ≥ 2 runs from 5 % (Core) to 18–20 % (Topology,
  MeasureTheory, Probability). Σ statements are 0.0–1.6 % in every area.
- **Scenes** (`--scene`; layouts in `topology/`):

| World | Levelled | ρ with rank | ρ with closure size | ρ with layout x / y (metric, aligned, compass, polar, residual) |
|---|---|---:|---:|---|
| IVT | 269 / 375 | 0.17 | 0.17 | 0.18/0.09, −0.21/0.04, 0.01/0.15, −0.11/0.19, 0.12/0.06 |
| Reciprocity | 5,817 / 7,043 | −0.06 | −0.05 | −0.04/−0.04, 0.05/−0.04, 0.04/−0.07, −0.01/−0.04, −0.00/−0.03 |

  The highest levels in IVT are `Filter.HasBasis.tendsto_iff` (Π4), `continuousOn_iff'`, `isOpen_prod_iff` and
  `order_separated` (Π3).

## 3. What the measure can and cannot say

**Can:**
- How many quantifier alternations the statement *as written* asks a reader to hold. This is a real reading
  difficulty: ε-δ statements are Π3, Zorn variants are Π4, Cauchy criteria are Π3–Π4, and Rado selection and the p-adic
  completeness statements are Π5.
- That Mathlib states almost everything as a universal statement. Most theorems are "for all inputs, an equation or a
  defined property": Π1.

**Cannot:**
- **It is syntactic.** Unfolding a definition can raise the level. `Continuous f` reads as level 0, but unfolded it
  is Π1. `Tendsto f l l'` hides a ∀∃∀ in its filters. Two thirds of the levelled places have such a hidden leaf.
  Mathlib's style (name a concept, then state theorems about it) keeps the written level low on purpose. The level
  therefore partly measures how much was packaged into definitions, and only partly the mathematics.
- **It is not the true level.** Equivalent statements can have different written levels. The least level over all
  equivalent statements is not computable in general: deciding equivalence of first-order statements is already
  undecidable. The number is an upper bound for the statement *as written*, relative to the chosen leaves. It is not
  a property of the theorem.
- **Π1 is a floor, not information.** Any variable or instance binder makes a statement Π1. So the useful signal is
  only n ≥ 2 (12.5 % of levelled places) and the rare Σ statements (0.1 %).
- **Defs read on their value** carry the same caveat one level down. `IsGLB` reads as 0 because its value is another
  definition (`IsGreatest (lowerBounds s)`).

## 4. Recommendation

- **Not an axis.** It is nearly independent of rank (ρ 0.03) and of every layout axis (|ρ| ≤ 0.21 in IVT, ≤ 0.07 in
  Reciprocity). That independence would be welcome in an axis, but 86 % of places sit on one value (Π1) and 98 % on
  three values. A position axis would stack almost the whole world on a single line.
- **Not a full colour scale** for the same reason: one colour would cover the map.
- **Worth keeping as a card field and an optional highlight.** Show "Π3" or "Σ2" on a place card next to the kind, and
  offer a two-class "many alternations" highlight (n ≥ 3, about 1.2 % of places; ε-δ, compactness and completeness
  statements). In that form it is cheap: one 35 s Lean pass.
- If it is ever used more strongly, the next step would be a variant that unfolds a fixed, short list of Mathlib's
  quantifier-hiding definitions (`Continuous`, `Tendsto`, `≤` on sets, …). That variant is not part of this task and
  changes what the number means.
