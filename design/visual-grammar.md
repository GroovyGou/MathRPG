# MathRPG: Army of Truth visual grammar, version 2 (21.11.2026 evening)

**Version 2 changes one thing.** Hue now carries the **area of mathematics**. The **kind** moves to lightness, frame and 3D shape. Everything else in version 1 below still holds, except its hue column (§1 "Hue", §2 "Family"), which version 2 replaces.

## v2.1 Channels

| Channel | Encodes | Values |
|---|---|---|
| **Hue** | area family; a shade per district | number theory *amber*; algebra *clay red*; analysis *river blue*; geometry and topology *green*; logic, sets and categories *violet*; bedrock and fog *stone* |
| **Lightness** | the layer: axiom → definition → lemma → theorem | axiom ~30 % (darkest), definition ~85 % (light tint), lemma and proposition ~65 %, theorem ~50 % at full saturation (the brightest accent), conjecture a ghost at ~40 % opacity |
| **Frame (2D) / shape (3D)** | the kind | Definition `┌─┐` cube; Lemma `┌┄┐` and Proposition `╭─╮` small sphere; Theorem `╔═╗` larger octahedron; Axiom `▓` slab at the floor; Conjecture `╌` dashed, hollow ring; Counterexample `┌─╳─┐` with a red ✗ glyph (only the glyph is red) |
| **Word** | the kind, always written | Definition, Lemma, Proposition, Theorem, Axiom, Conjecture, Counterexample |
| Height, width, review meter, ◆, shading, hash | as in version 1 §1 | unchanged |

**Reading.** A district looks like a lit mountain: dark bedrock at the floor, light definitions, bright theorems at the peaks. That follows the hierarchy axioms → definitions → lemmas → theorems. Height (rank) and lightness usually agree, but a high definition still reads as a definition, so the two channels do not repeat each other.

**Accessibility.** Hue never stands alone: each kind keeps its frame or shape and its word. Lightness steps differ by at least 15 %.

**Other v2 choices** (`playing-mathematics/visual-draft.html`, all option A):
- fog thickens with distance to the nearest formalised place;
- realms change with a fold-in;
- the ground screen is the enlarged card;
- cards become billboards up close in 3D.

---

## v2.2 Shapes in the 3D world (23.11.2026)

Each kind gets its own shape in the 3D world, not one sphere everywhere (MR-0029, MR-0030). Additions to §v2.1:
- **Kind from Lean only (23.11).** The kind word and the shape come only from the Lean declaration kind: `theorem` → "Theorem", small sphere; `def`, `opaque`, `inductive` → cube; `structure`, `class` → hexagonal prism; `axiom` → slab at the floor. Lean does not tell a lemma from a proposition or a theorem, and in theory they are the same thing, so the 3D world does not split them and does not guess. No "important theorem" rule.
- **Lemma, Proposition, Corollary** stay only where an author states them: the paper view of a binding (§2 of version 1), shown as the author's word. The 3D world never infers them.
- **Focus mode.** While a place is hovered or selected, places and roads outside its focus set fade. Roads in focus show their direction by colour and by pattern: "stands on" (down) and "used by" (up). Flow runs from the foundation to the result.

---

# MathRPG visual grammar, version 1 (decisions of 21.11.2026)

The rule: every visual property encodes one mathematical fact, or it is pure geometry (light and shade). Nothing is decoration with a hidden meaning, and nothing mathematical is drawn without a rule. The picture is lossy (§2.3), but it is never arbitrary.

Decisions of 21.11:
- the map is a Hasse relief;
- the character set is Unicode box drawing and blocks;
- kinds are shown by frame and colour family;
- numbering is paper-style, next to the Lean name.

## 1. Channels

| Channel | Encodes | Values |
|---|---|---|
| **Frame line** | environment kind (§2) | single, dotted, rounded, double, hanging, left rule with ∎, broken, dashed with fog, solid block |
| **Hue** | kind family | definitions *blue*; results (theorem, lemma, proposition, corollary) *amber*; proofs *ink*; open (conjecture, `sorry`, fog) *violet*; false (counterexample, defeated variant) *red*; ground (axioms) *stone grey*; infrastructure *dim* |
| **Height** in the relief | rank in the dependency order: the longest chain of dependencies down to the ground | integer `h ≥ 0`; ground and axioms at 0 |
| **Width** of a block | how much stands on it: the number of declarations in view that depend on it | 3 sizes |
| **Review meter** `▁▃▅█` | review state (§3.3) | kernel ▁, statement-audited ▃, understood ▅, canonical █ |
| **◆ mark** | the proof uses classical choice or excluded middle (§4.4) | shown or absent |
| **Shading** `░▒▓█` | geometry only: light from the upper left | top face light, front face mid, side face dark |
| **Hash** | tie-breaking in layout only (same input, same picture) | no visible meaning |

Hue never carries meaning alone. Every hue sits with its frame line and a kind word, so the picture reads in greyscale and for colour-blind players. The colours also differ in lightness, not only in hue.

## 2. Environments (the schematic kinds)

These are the environments mathematicians know from papers (`amsthm`):

| Kind | Frame | Family | Where it comes from |
|---|---|---|---|
| Definition | `┌─ ─┐` single line | blue | `def`, `structure`, `inductive`, `class` |
| Lemma | `┌┄ ┄┐` dotted | amber | a theorem the binding marks `lemma` (idea roads by default) |
| Proposition | `╭─ ─╮` rounded | amber | any other theorem, by default |
| Theorem | `╔═ ═╗` double | amber | the world's root, or a theorem the binding marks `theorem` |
| Corollary | `└─` hanging under its theorem | amber | a theorem the binding marks `corollary` of a named theorem |
| Proof | left rule `│`, ending `∎` | ink | the proof term, shown as the uses of its lemmas in order |
| Example | `┌· ·┐` | blue | an encounter that plays a definition |
| Counterexample | `┌─ ╳ ─┐` broken | red | a defeated variant (§4.5) |
| Conjecture | `┌╌ ╌┐` dashed, fog `░` inside | violet | `sorry`, or fog (§3.4) |
| Axiom | `▓▓▓` solid block | grey | `axiom`; drawn as bedrock under the ground |
| Instance or projection | not drawn; counted and folded | dim | infrastructure (binding) |

Lean itself has no lemma, proposition or corollary: all of them are `theorem` in the kernel. These names are the author's reading, so they come from the binding (binding language v2, the key `kind`). Without a binding, the root is a Theorem, idea roads are Lemmas and every other theorem is a Proposition.

## 3. Numbering and names

- Numbers follow the dependency order. *Section* = height `h`, and *item* = the position within the height, with ties broken by name, then by hash. So "Definition 0.3" stands on the ground, and "Theorem 2.1" sits at height 2.
- Each card's header reads `Kind n.m (author's name) · lean_name`. The Lean name is always on the card, in full.
- A reference inside a proof uses the number and is a link: "by Lemma 1.2".

## 4. The map: a Hasse relief

- The layout is a Hasse diagram of the dependency order: a layered drawing of the transitive reduction, with height = rank.
- Each place is a block standing on the ground plane. Its pillar height is `h`, its width is its width class, and its top face carries the kind word and the number.
- Roads are drawn from a higher block down to the blocks it stands on. A road never goes up.
- Ground (h = 0) is drawn `░`. Under it lies the bedrock of axioms, `▓`, labelled with the axioms the world's root uses.
- "You are here" is a `@` on your block's top face, plus the bearing line above the map: a breadcrumb and one sentence.
- Visited places show their review meter; places you have not visited show their outline only.
- Inside a world cone, heights are counted within the cone, and the frontier counts as h = 0. The label says so. True heights over all of Mathlib come with the full export.

## 5. Two views of one world

- **Relief** (the map): where things are, and what stands on what.
- **Paper** (the reading view): the same world as a numbered sequence of environments, read from the ground up, as in a paper. Each card links to its block, and each block to its card.
- Both views come from one layout. A number is the same in both.

## 6. Accessibility

- Contrast is 4.5:1 or better for text in both themes (night and paper).
- Kind is never shown by colour alone: frame and word always come with it.
- A pure ASCII fallback is a setting (frames `+-|=`, shading `.:#`), for old terminals and screen readers.

## 7. Findings from the first drawing (21.11)

- **The export is not a DAG.** In the IVT cone, 13 cycles join a structure and its constructor, for example `LE` and `LE.mk`. So rank is computed on the condensation: each strongly connected component (a structure together with its constructor) counts as one place. With that rule the IVT cone's ranks run from 0 to 10, and the root is at 10. Law L3 must speak of this condensation as well.
- **Definitions have no body in the export.** `Export.lean` writes a definition's type and its value hash, but not its value. A Definition card can therefore show its type and its words, but not "f is continuous on s iff …". Exporting printed values is a needed step.
- **The ◆ marks are checked.** `#print axioms` shows that both encounter certificates (`squareDelta_wins` and `step_refuter_wins`) use `propext`, `Classical.choice` and `Quot.sound`. Real analysis over ℝ is classical in Mathlib, so ◆ will be common there; it carries information mostly in constructive corners.
