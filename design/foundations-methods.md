# MathRPG: primitives, the ladder revisited, and proof methods (accepted 21.11.2026)

Questions (21.11, night):
- Can we build ASCII art styles like ascii-magic.com ourselves, clean-room, without a dependency?
- What are the simplest building blocks of the program?
- Is the A1 ladder right?
- Which proof methods exist, from direct proof to diagonalization and forcing; how do they enter the game; and does Lean detect them by itself?

## 1. ASCII art: our own, clean-room

- We did not study the site. It is blocked in the browser pane here, and its terms of use would apply to any study (clean-room rule: online services need a maintainers' decision before study).
- We do not need the site. The usual techniques are public ideas from papers and textbooks. We implement them ourselves, in our own code, with no library:

| Technique | Idea | Use in MathRPG |
|---|---|---|
| Luminance ramp | a character per brightness band (` .:-=+*#%@`) | shading of relief faces, terrain |
| Ordered or error-diffusion dithering | spread the rounding error to neighbours | smooth gradients with few characters |
| Shape matching | pick the glyph whose shape best fits the local edge direction | outlines of figures; crisp art |
| Half blocks `▀▄` with two colours | two pixels per character cell | pixel art at double vertical resolution |
| Braille cells `⠁…⣿` | 2×4 dots per character | plots and curves (ε-δ pictures, function graphs) |
| Box drawing | line art on a grid | frames, roads, diagrams (already the grammar) |
| 3D: projection and ray casting into a character grid | a z-buffer of cells; shade = surface normal · light | the Hasse relief in true isometric 3D; rotating models of objects (a torus, a Möbius band) |
| Big letters | glyphs drawn from blocks | titles of worlds |

- **Rule (visual grammar §1):** art techniques may draw geometry and scenery. Only the grammar may carry mathematical meaning.
- **Implementation:** one small renderer module, pure functions from a grid of values to characters, tested with our own fixtures.
- **If we want one of the site's specific looks:** a maintainer opens the site, we check its terms, and we write a study note (`docs/research/tools/ascii-magic.md`) before any code.

## 2. The primitives (everything else is built from these)

| # | Primitive | Comes from | Note |
|---|---|---|---|
| 1 | **Declaration** (anchor): name, kind, type, value hash, axioms | Lean, exported | the only source of mathematical truth |
| 2 | **Stands on** (an edge) | Lean: the constants a declaration uses | condensed over cycles (a structure and its constructor) |
| 3 | **Binding**: an author's reading (kind word, words, roads, scenery) | the author, checked (V1–V6) | adds attributes, never truth |
| 4 | **Encounter**: the game reading of one statement | the engine plus Lean certificates | L6 |
| 5 | **Route**: one proof of one statement | Lean (a proof term) | a theorem may have many |
| 6 | **Verdict**: kernel check, signed | the checker | the only way something becomes proven |
| 7 | **Record**: who did what (authorship, audit, objection) | people, logged | credit lives here, never in play |
| 8 | **Renderer**: world → frames | our code | lossy, replaceable, never asserts |

Everything else is a composition of these:
- a world = declarations + edges + binding + encounters + records;
- a theory = a structure declaration + the routes over it;
- a map = a renderer applied to a quotient of the edges.

## 3. The A1 ladder, revisited

A1 drew seven levels as one tower. Two corrections:

1. **Not a single line.** Theories are special definitions (a `class` whose fields are axioms). A model is an `instance`: a definition plus proofs that it satisfies the theory's axioms. So models and theories interleave with theorems in the "stands on" order.
   - Example: ℝ's `ConditionallyCompleteLinearOrder` instance stands on many theorems about ℝ.
   - The ladder is therefore a ladder of **kinds and abstraction**, not of depth. Depth stays the rank, measured separately.
2. **Missing levels and axes:**
   - **L0 Foundation**, below the axioms: the kernel's type theory (dependent types, universes, inductive types), and the choice of foundation (Lean's type theory, not ZFC). This is where "what does a proof mean" lives.
   - **Constructions**, beside definitions: objects built from others (ℝ from Cauchy sequences, ℂ, quotients). Every model starts as a construction.
   - **Examples and counterexamples** as their own kind, beside theorems. They exist and are checked, and they are what defeated variants are made of.
   - **Status**, an axis rather than a level: proven, claimed (`sorry`), fog, refuted. Every level can carry it.
   - **Methods**, an axis (§4): each route carries the methods it uses.
   - **Fields or areas** between theories and programs: the 13 undergraduate areas of the atlas.

Proposed ladder:
- **Levels:** L0 foundation · L1 axioms · L2 definitions and constructions · L3 lemmas · L4 theorems with routes, plus examples and counterexamples · L5 theories · L6 models · L7 fields · L8 programs.
- **Axes:** status · method · review · rank.

## 4. Proof methods

**Does Lean detect them?** No. Lean has no notion of "proof by contradiction"; it only checks terms. But many methods leave a **signature** in the proof term's constants, and our export already sees them.

Example: `isPreconnected_Icc_aux`, on the IVT's route, uses `Classical.byContradiction` (contradiction).

*Correction, 21.11 night:* an earlier draft said this term also uses `csSup` and `IsLUB` (a least-upper-bound argument). It does not. Those constants occur only in type-class infrastructure, such as `ConditionallyCompleteLattice.toConditionallyCompletePartialOrder`. Its supremum-like step is presumably inside `IsClosed.Icc_subset_of_forall_mem_nhdsWithin`, a "continuous induction" lemma that this export did not open. A1's "route 2 by least upper bound" therefore stays a route of its own.

**Lesson:** a method lives in the whole route, not only in the top term. Mathlib proves √2 irrational by citing `Nat.Prime.irrational_sqrt`, so the top term is "direct". One level down the detector sees only computation (`Nat.prime_two`); wherever the contradiction is, it is deeper than one level. Detection therefore reports both: methods in the term itself, and methods reached through the lemmas it cites.

The method layer is **our work**, built from three sources:

1. **Signatures** in the term (automatic): constants, recursors, axioms.
2. **Tactic syntax** (automatic, from elaboration info), for methods the kernel term no longer shows clearly. A tactic like `omega` or `simp` is "machine" work.
3. **Author tags** in the binding (`method = "contradiction"`). The checker **verifies** a tag against the signature: a tag that contradicts the term is refused, for example "constructive" on a term that uses `Classical.choice`.

| Method | Signature in Lean (names checked in the pinned Mathlib or core) | Game form |
|---|---|---|
| Direct proof | applications chaining lemmas | walk the roads forward |
| Contrapositive | `mt`, `not_imp_not` | walk a road backwards in a mirror |
| Contradiction ◆ | `Classical.byContradiction`, `absurd`, `False.elim` | enter the mirror realm where ¬P holds; win by reaching False |
| Cases | `Or.elim`, `*.casesOn`, `Decidable.byCases` | split the party; every branch must win |
| Construction (witness) | `Exists.intro` with an explicit term | forge the object; the Prover's ∃ move |
| Non-constructive existence ◆ | `Classical.choice`, `Classical.choose`, excluded middle | "I win, but won't show how": a marked move |
| Induction | `Nat.rec`, `Nat.le_induction`, `Nat.strong_induction_on`, `T.rec` | the ladder: win the base rung and the step, and the whole ladder is yours |
| Well-founded descent | `WellFounded.fix`, `WellFounded.induction` | a staircase that must end |
| Counterexample | a witness refuting ∀ | Refuter wins (§4.5); the ruin |
| Computation | `decide`, `norm_num`; `native_decide` (flagged: `Lean.ofReduceBool`) | a machine room; native code flagged |
| Pigeonhole | `Fintype.exists_ne_map_eq_of_card_lt`, `Finset.exists_ne_map_eq_of_card_lt_of_maps_to` | rooms and pigeons |
| Double counting, bijection | `Finset.sum_comm`, `Fintype.card_congr` | count a room two ways |
| Extremal principle, least upper bound | `Nat.find`, `WellFounded.min`, `csSup`, `IsLUB` | take the smallest or the largest; the IVT's hidden move |
| ε-δ estimates | limit lemmas | today's encounters |
| Compactness | `IsCompact` lemmas | gather finitely many guards |
| Diagonalization | `Function.cantor_surjective`, `Function.cantor`, `ComputablePred.halting_problem` | the mirror-of-lists trap: the row that differs from every row |
| Zorn and transfinite induction ◆ | `zorn_le`, ordinal induction | a chain that climbs past every bound; needs choice |
| Baire category | `dense_iInter_of_isOpen` | the generic point no countable army can avoid |
| Fixed points | `OrderHom.lfp` (Knaster–Tarski), `Function.IsFixedPt` | the place every road returns to |
| Logical compactness | `FirstOrder.Language.Theory.isSatisfiable_iff_isFinitelySatisfiable` | worlds from finite pieces |
| Ultraproducts | `FirstOrder.Language.Ultraproduct` (Łoś), hyperreals | voting worlds into one |
| **Forcing** | **not in Mathlib.** Mathlib's model theory cites the Lean 3 project Flypitch (independence of the continuum hypothesis, through Boolean-valued models) | fog: a far frontier; a raid-sized lift |

**One proof mixes methods.** Mathlib's proof that there are infinitely many primes (`Nat.exists_infinite_primes`) is a construction (the smallest prime factor of n! + 1) with a small contradiction inside (`le_of_not_ge`). Routes therefore carry a **set** of methods, with a main one chosen by the author.

**In the game:**
- Methods are the **skill tree**: you master a method by winning its encounters on known theorems. Skills come from methods, not from statistics.
- A **new proof** of a known theorem means a different set of places or a different main method. Example drills: √2 by contradiction, primes by construction, the IVT by supremum.
- Each method has its own **encounter form**: mirror realm, ladder, forge, split party.
- **Research:** methods not yet formalised (forcing) are fog at the frontier of the method tree.

## 5. Decisions (accepted 21.11)

- **ASCII art:** our own renderer module, built from public techniques, with no library. Nobody studies ascii-magic.com unless a maintainer opens it and its terms allow; any study goes through a clean-room note first.
- **Primitives:** the eight in §2.
- **Ladder:** L0 foundation through L8 programs, with four axes: status, method, review and rank (§3).
- **Methods:** detected from term signatures and tactic syntax, plus author tags that the checker verifies (§4). Methods form the skill tree.

## 6. First detections (world/methods.py over Lean exports, 21.11)

| Theorem | In its own term | Through the lemmas it cites |
|---|---|---|
| `intermediate_value_Icc` | direct | cases (`isPreconnected_Icc`) |
| `isPreconnected_Icc_aux` | **contradiction**, cases, construction (weak), limits (weak) | — |
| `Nat.exists_infinite_primes` (Euclid) | construction (weak) | induction, cases, contradiction (weak) |
| `irrational_sqrt_two` | direct (cites `Nat.Prime.irrational_sqrt`) | computation (`Nat.prime_two`) |
| `Function.cantor_surjective` | diagonalization (weak: `iff_not_self`, the P ↔ ¬P step) | — |
| `Finset.sum_range_id_mul_two` (Gauss) | **reflection** (`Finset.sum_range_reflect`): Gauss's pairing, *not* induction | — |
| `ZMod.wilsons_lemma` | construction (weak) | choice, induction, cases |
| `Cardinal.not_countable_real` | direct | — |

**Reading the table:**
- Signatures find real methods. Mathlib's Gauss sum is the pairing trick, not induction.
- Many top-level proofs are "direct": they cite one strong lemma. Methods must be read along the route, deeper than one level.
- Weak signals need the author's tag or a deeper look.
