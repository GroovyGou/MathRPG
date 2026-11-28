# An experimental proposal to the Lean community

**Status: experimental, not released.** This repository is a proposal. We are showing it to the Lean community to
ask whether its tools, definitions and words are useful, and how they should be shaped before anything is released.
The licences in this repository are drafts (see [Licences](#licences-drafts)): nothing here has been published under
them yet, and we want to settle them with you.

## Where we stand

Lean's kernel exists to hold mathematics that people worked out, compressed into a small core that checks every step.
Mathlib, FLT, the Riemann hypothesis formalisation and the other projects we measured are that knowledge in kernel
form. We built everything here knowing that this is the purpose, and that it is not ours: our tools only read what
the kernel has already accepted. They add maps, measures and words on top, so that a person can find a way into that
knowledge. They never decide what is proved, and a map or a story is never evidence. When a picture and the kernel
disagree, the kernel is right and the picture needs a fix.

## Why we built it as a game

Three things let us work quickly and keep the results checkable. We think they would help others in the same way.

1. **A shared vocabulary.** Place, road, rank, closure, frame and invariant are defined once (below). Every new
   question can then be asked in the same words. When another group publishes figures about a formalisation, we
   can translate its claims into these words and measure them.
2. **Small tools that compose.** The rank table, the road table, closures and the aphorism lab were built
   separately. A new question is usually an old set of tools in a new order. Comparing a published analysis of the
   Riemann hypothesis formalisation with our data took one script and under three minutes.
3. **The same rules for everyone.** The kernel decides what is proved. Every measurement is tied to a pinned version
   and written as commands, and every frame (layout, cut, tie-break, threshold) is declared. Anyone with the same
   data gets the same numbers, or says which frame they chose instead. We call it a game because of these shared
   rules, not to decorate the work.

## What is here

### Tools (Lean commands and Python tools; each file's header says how to run it)

| Tool | What it writes |
|---|---|
| `#math_rank` (`MathRank.lean`) | every place's rank and the next place on one longest chain below it |
| `#place_edges` | the contracted "stands on" graph: each place and the places it uses directly |
| `#place_modules` | each place's module, what it rests on beyond the three standard axioms (`sorry`, other axioms), and its transitive axioms |
| `Export.lean` | the cone of a declaration down to a given depth, for small exact maps |
| `world/raid.py` | a "raid board" for a large formalisation: open `sorry`s and extra axioms as quests, ordered by how much rests on them; a finished project gets a board with no quests from `#print axioms` |
| `world/gateways.py`, `world/summit_world.py`, `world/full_world.py` | closures, shared foundations between results, and 3D maps of a result with everything it stands on |
| `tools/world_audit.py` | checks that every map's texts match its data |

### Definitions (stated in `MathRank.lean`, mirrored in `world/rank.py`)

- **Roles.** A declaration is *ground* (logic, Lean's meta data and the core library's data types: `Eq`, `And`,
  `propext`, `Lean.*`, `List.map` …, not ranked; Mathlib's own lemmas under `List`, `Option`, `Char` … are places
  since 28 November 2026, `rank/RULES.md`),
  a *member* (constructors, recursors, projections: part of its structure's place), *plumbing* (generated names,
  instances, parent projections, notation classes: contracted away), or a **place** (everything else).
- **Stands on.** A place stands on another when its statement or proof uses it directly, through plumbing.
- **Rank.** 1 + the largest rank among the places it stands on; 0 when there is none. It is the length of the
  longest chain of places below. Rare dependency cycles are cut where they are met, and ties go to the smaller name,
  so every run gives the same result.
- **Closure.** Every place a result stands on, directly or not.
- **Fog / quest.** A place whose proof is not in the library at this pin (`sorry`, or an axiom beyond the standard
  three), and the work of removing it.
- **Frame and invariant.** Rank, closure size and axioms are properties of the library at a pin. Positions on a map
  (MDS, barycentre order, embeddings) are a frame we chose, fixed only up to rotation, reflection or reordering, and
  every map says which frame it uses.

### Maps and a game

`web/` turns these measurements into worlds you can walk, an atlas of 1000+ theorems from Mathlib's
`docs/1000.yaml`, lessons, and raid boards for FLT, the Riemann hypothesis formalisation and a formalisation of
Masullo's work. The game is a way in, not the point: every number shown in it has a command that produces it (the Riemann hypothesis numbers needed a machine with about 128 GB of memory, and those of RH, FLT and Masullo were measured with rank rule v1, `rank/RULES.md`); see the commands
above.

### Six kinds of statement

We mark every claim as one of: **Lean-checked** (the kernel accepted it; axioms listed), **computed** (our tools,
from data Lean produced at a pinned version), **translation** (one precise, measurable version of an informal claim;
a claim is clear when all its translations agree), **frame** (a presentation choice whose effect we test),
**known** (literature, with its source) or **reading** (an interpretation or analogy, neither measured nor proved).
`docs/how-the-game-works.md` has the table. Only the first kind is decided by Lean; we try never to let the others
pass for it.

## Why it might help

- **Finding a way into a large library.** A rank and one longest chain give a first route down from a result to
  its foundations, and a reading order. A longest chain is not the proof, and the maps say so.
- **Seeing what a large formalisation rests on.** A raid board lists what is still assumed (`sorry`, extra axioms)
  and how much rests on each item. A finished project's board is empty and says which axioms remain.
- **Comparing results.** Closures show how much two results share and where they meet (gateways).
- **Teaching.** Students meet Mathlib as places, roads and quests before they meet its file tree.
- **Stating measurements exactly.** Different tools give different "depths" for the same proof. Published figures
  for the Riemann hypothesis formalisation include a longest import chain of about 203 modules, a declaration chain
  of 158 counted before Mathlib, and our declaration-level rank of 344 (rule v1, before 28.11.2026), counted through Mathlib with the role rules
  above. They measure different things, and we would like the community to say which measures are worth keeping,
  and under which names.

## What we do not claim

We do not claim to be first, and we do not claim that a measurement of a library says more about mathematics than it
does. Many people have mapped Lean libraries and, in the week after it appeared, the Riemann hypothesis formalisation:

- **Maps of the Riemann hypothesis formalisation:**
  - M. Lžičař, *riemann-proof-map*, which includes a longest-path "structural stage";
  - W. Yin / Axiomatic, a Riemann atlas and its informalisation;
  - B. Naskręcki, *riemann-rev*, an atlas and blueprint;
  - pengowray, a module treemap;
  - S. Fazzio, *riemann-map*;
  - S. Cochran, *riemann-diagrams*;
  - C. Merten, *riemann-blueprint*;
  - sounkou-bioinfo, declaration-graph analysis;
  - DeepTheory-Labs, a 3D map of GRH.
- **Maps and measures of Mathlib:**
  - M. Bhattacharya, *Mathlib Graph*, which computes a declaration-level longest chain;
  - HOBBIT18, *mathlib-star-map*;
  - Li, Peng, Severini and Shafto, *The Network Structure of Mathlib*;
  - TheoremGraph / LeanGraph;
  - O. Dressler's theorem-level visualisation;
  - the Zulip thread "Visualizing/quantifying proof complexity";
  - LeanDepViz;
  - leanblueprint's dependency graphs.

The "aphorism lab" (`world/aphorism_lab.py`, `world/contextual_lab.py`) measures short claims about mathematics
against these data, under changes of frame. It builds on methods that already exist:
- testing informal claims about Mathlib on its network: Li, Peng, Severini and Shafto, *The Network Structure of
  Mathlib* (2026);
- testing mathematicians' folklore empirically: Inglis and Aberdein (2015);
- robustness across analysis choices: multiverse analysis (Steegen et al. 2016) and specification curves
  (Simonsohn, Simmons and Nelson 2020);
- representation invariance in visualisation: Kindlmann and Scheidegger (2014);
- supervaluation for vague and precise questions: Fine (1975);
- contextuality outside physics:
  - the sheaf-theoretic contextual fraction (Abramsky, Barbosa and Mansfield 2017);
  - Abramsky and Carù's theory of disagreement (2019);
  - Contextuality-by-Default (Dzhafarov and Kujala), and its use on language data (Lo, Sadrzadeh and Mansfield 2024).

If we have missed work we should credit, please tell us.

## What we would like your opinion on

1. Are the role rules (ground, member, plumbing, place) the right ones? Where do they misjudge a declaration?
2. Would any of the commands be useful outside this project? For example, as a script next to Mathlib's
   `ImportGraph`.
3. **Licences.** Are the drafts below right for a project built on Mathlib? This includes Mathlib's docstrings,
   which are quoted verbatim and marked as Mathlib's.
4. Names and maps of other people's formalisations. We show the Riemann hypothesis formalisation's measurements and
   chain names with its author's permission (27 November 2026). Should a project like this ask anyone else, or work
   differently?
5. What would make this useful to you, and what should be removed?

## Licences (drafts)

Not released. What we intend, pending your opinion:

- code (Lean, Python, JavaScript): Apache License 2.0 (`LICENSE`);
- texts, pictures and maps: CC BY 4.0 (`LICENSE-CC-BY`);
- data derived from Mathlib and other projects keeps their terms (`NOTICE`, `THIRD_PARTY.md`).

Until the terms are settled, please ask before reusing anything here. Reading it, running it and trying it on your
own machine is what it is shared for.

## Reproducing the numbers

Lean and Mathlib are pinned in `lean-toolchain` and `lake-manifest.json` (Lean v4.36.0). The commands:

```
lake exe cache get && lake build
lake env lean MathRank.lean          # see the file's header for the output paths and names
python3 -m unittest discover -s world -p "test_*.py"
python3 tools/world_audit.py
```

The README's Quick start runs the game locally.
