# How the game works

This page answers the question "how does this game work?". It is written for a player, and for an AI assistant that
a player asks. An assistant should answer from this page and the code it names, in the game's own words, and should
not add claims that are not here or in the code.

## In one paragraph

MathRPG draws the formal mathematics of [Mathlib](https://github.com/leanprover-community/mathlib4) as a landscape.
Every definition and theorem is a **place**. A **road** joins two places when one stands on the other. A place's
height is its **rank**: the length of the longest chain of places below it. A **world** is one well-known result with
everything it stands on, and the **atlas** is the map of all worlds. You walk the maps, read place cards, play short
games about limits, and, with a check provider, write proofs that Lean checks. **Only the Lean kernel decides what is
proved.** The game shows, plays and teaches; a picture, a video, a game won or an AI answer is never a proof.

## The words

| Word | What it means | Where in the code |
|---|---|---|
| **Place** | One declaration of a Lean library (a definition, theorem or structure), as Lean checked it. Lean's own logic and core types are the **ground** below rank 0; a structure's constructor and projections are **members** of its place; instances and other auto-generated names are **plumbing** and are folded away. | `MathRank.lean` header, `world/rank.py` |
| **Road** | "Stands on": the upper place's statement or proof uses the lower place directly (through plumbing, never through ground). On the atlas, a road joins two worlds that share places. | `#place_edges` in `MathRank.lean` |
| **Rank** | 1 + the largest rank of the places a place stands on; 0 when it stands on nothing but ground. It is the length of the **longest chain** down, not a measure of difficulty. | `MathRank.lean`, `world/rank.py` |
| **World** | A well-known result of mathematics with every place it stands on, cut at a fixed depth (6 steps of Lean's dependencies; a cone of more than 20,000 declarations is cut lower). Each world is one page, `worlds/<id>-world-3d.html` or `topology/<id>-world-3d.html`. | `world/worlds.py`, `worlds/manifest.json` |
| **Atlas** | The map of all worlds. Each disc is a world; worlds that stand on much the same places lie close. M opens it. | `web/world3d/atlas.js`, `world/catalogue.py` |
| **Gateway** | A place two worlds share. Go through it to reach the same place in the other world. | `web/world3d/renderer.js` (`travel`) |
| **Fog** | In a world: a place whose proof contains a placeholder (`sorry`). A dashed outline marks a place proved using a fogged place. On the atlas: a statement whose proof is not in Mathlib at the pinned version. | `web/play/help.js`, `atlasFacts` in `renderer.js` |
| **Quest** | An open place of a big proof: a place that rests directly on `sorry` or on an extra axiom. Closing it turns the places above it into proved places. | `world/raid.py` |
| **Raid** | A big formal proof with open quests, shown as a layer of its world's map (the **raid board**). The board counts the target and everything it stands on (`realm` in the data files); **assumed** places stand on a quest; **land** is the part proved from the three standard axioms only. | `world/raid.py`, `web/world3d/raid.js` |
| **Frame** | A choice we made and could have made otherwise: a rotation or reflection of a map, the depth where a cone is cut, a tie-break between equally long chains, a threshold. | `world/aphorism_lab.py` |
| **Invariant** | A statement whose verdict is the same in every frame tried. The aphorism cards say "Invariant: …" or "Frame: …" for this. | `web/play/stories.js` |

## Six kinds of statement

Every sentence the game, the notes and this repository say about mathematics is one of these, and we try to say
which. The line between the first and the rest is the line between what Lean decides and what we add.

| Kind | What it is | Who decides |
|---|---|---|
| **Lean-checked** | a theorem the Lean kernel accepted, with the axioms `#print axioms` lists (re-checked with `leanchecker` where `world/data/recheck.json` says so) | the kernel |
| **Computed** | a number our tools compute from data Lean produced at a pinned version (rank, closure, roads, shares, distances), or our own code on stated objects outside Lean (labelled "computed outside Lean") | our code, reproducible from the commands |
| **Translation** | one precise, measurable version of an informal claim ("near" read as distance in the plane, "long" read as source lines); a claim can have several; a claim is **clear** when all its translations agree and **vague** when they do not | we choose it, and say so; in story mode the player chooses |
| **Frame** | a choice of presentation that should not matter: a rotation of a map, a cut depth, a tie-break, a threshold | we choose it, and test whether the verdict survives a change |
| **Known** | a result from the literature, with its source | its authors |
| **Reading** | an interpretation or analogy: plausible, useful for ideas, neither measured nor proved (the gauge analogy, "the romantic era") | nobody; it is labelled as such |

"Reading" in this table means interpretation. When a claim is made measurable we call that a translation, not a
reading, so the two are never confused.

## What the kernel decides, and what the game only shows

- **Decided by Lean:** that a theorem is proved, what axioms it uses (`#print axioms`), the declaration kind on a
  place card, and the result of every Check on the workbench. Rank and roads are computed from Lean's own data by
  the commands in `MathRank.lean`.
- **Chosen by us (frames):** where a place sits left or right, the depth of a row, colours, the atlas positions, the
  cut depth of a world, which results are worlds. The **Map facts** block in the top-left corner of every map says,
  for the current view, what height, left-right and colour mean, and when they mean nothing by themselves.
- **Shown, not proved:** encounters' pictures, scene videos (they carry the banner "picture, not proof") and every
  explanation, including this one.
- **AI suggestions:** an AI suggestion never counts as a counterpart of a claim until Lean has passed it (the
  declaration exists, the statement elaborates, "the same statement" is definitional equality). The planned story
  mode is built on this rule: `design/story-mode.md`.

## The parts of the game

The title screen has **Play** (the atlas; after a visit it says "Continue" and returns to the last place on the map, never to a Learn or My work screen), **Learn**, **My work** and, on the demo site, **Site**.

- **Atlas.** The map of the worlds, grouped into islands: by the Mathlib folder of each world's own statement
  (the default) or by the Mathlib group most of its places come from. Inside an island, worlds lie by classical MDS
  of the shared-places distance; two dimensions keep only part of it, so nearness is a hint. 2D is the flat map; 3D
  raises each disc to the rank of its own statement, and only 3D has a draw distance. Roads: each world's strongest
  two by default (the Roads menu), and all roads of the selected world. Islands come from
  `world/atlas_islands.py` (`topology/atlas-islands.json`). The raid strip lists the raids.
- **Worlds.** Height is rank. Select a place to read its **place card**: its rank, kind, foundations and, when the
  place texts are present, its Lean docstring and statement. Double-click to enter a place; Backspace goes back.
  Layouts (View) arrange the same places in other ways; height keeps its meaning. The IVT, Reciprocity, FLT and
  Riemann hypothesis worlds are committed in `topology/`; the catalogue worlds are generated pages in `worlds/`.
- **Whole-proof mode.** A world with a whole-proof file (today only the Riemann hypothesis) can add every place its
  top stands on as small dim points without roads: 765,870 places, an 11.4 MB download, loaded only after you say
  Load (View › Whole proof, or World detail in Settings).
- **Proof anatomy.** Which areas a proof uses at which depth, and where each comes in. Key › Proof anatomy (on every
  world page) takes the world's top places and everything they stand on, cuts it into **blocks**: a band of ranks
  (10 ranks by default) times a **folder** (the place's module, shortened: `Mathlib.Algebra`; `Core` for Lean, Std,
  Batteries and the other dependencies; for FLT its own modules the same way: `FLT.AutomorphicForm`). For each folder it gives
  its places, its lowest and highest rank, its fullest band, and its **entry points**: the places outside the folder
  that use it directly, lowest rank first. "By band" lists the largest folders of each band. The band width is a
  frame, so the panel says whether the order of the main folders (1 % of the places or more, ordered by their fullest
  band) stays the same with bands of 5 and of 20. The numbers are exact and come from `rank/anatomy-worlds.json`
  (Mathlib's tables) and, for the Riemann hypothesis, `rank/anatomy-rh.json`: there each place's folder is its real
  module in the formalisation; Mathlib folders are named, the project's own modules only for the parts that hold a
  place of the longest chain, and its other places are counted, never named. A place card has its own Proof anatomy,
  counted inside the map only (the places drawn there, with the place's district as its folder). The console command
  `anatomy [place]` prints the same. Made by `world/anatomy.py` (`toy`, `place`, `worlds`, `table`).
- **Statement audit.** A place card's Statement audit gives the place's form as Lean writes it (Πn or Σn, hidden
  leaves, quantifiers over functions or sets), its percentile in Mathlib and in its area, and what could refute or
  prove it. On the Riemann hypothesis map it adds the formalisation's distribution against Mathlib's; only the
  longest chain's places are named. Made by `world/statement_audit.py`; the console command
  `statement [place|level|rh]` prints the same.
- **Contribution report.** For the Riemann hypothesis world: reused places (Mathlib and Core) against the project's
  own, working or not used by the target, new definitions and lemmas, the share of new places per rank band and the
  load-bearing new places (`docs/contribution-report.md`). The console command `contribution [bands|chain]` prints it.
- **Raids.** The FLT raid board shows open quests on the FLT map; Raids lists the raids, including boards without a
  world. A quest card loads the statement to prove from the check provider and opens it in the workbench; without
  a provider it says that no provider answered.
- **Lessons.** Six short guided steps: move and look, read a place card, play an ε–δ encounter, take a gateway and
  open the atlas, read fog and find a quest, and check your first proof (the last one needs a check provider).
- **Encounters.** ε–δ games: play the Prover or the Refuter on a limit claim. Each encounter's winner is fixed by a
  Lean certificate; the page's number engine matches `world/encounter.py` through shared test vectors.
- **Workbench.** A Lean editor (symbols, brackets, abbreviations such as `\to`), LaTeX notes with a browser preview,
  and an argument-scene editor with a preview. **Check** (Lean), **Typeset PDF** (real LaTeX) and **Render video**
  (Manim) run on a **check provider**: `server/play.py`, a separate program that runs untrusted proofs inside an
  isolated sandbox (`AGENTS.md` section 5). Without a provider everything else works, and you can download your files.
  A quest's statement is locked; only the proof may change.
- **Journal.** The proofs a provider saved for you, and this browser tab's scratch work.
- **Aphorisms and frames.** Short claims about mathematics, measured on the data: for example "Near on the map means
  similar foundations" or "Height on the map is the rank". Each claim becomes a number per context (a world, a pair
  of worlds) and a verdict at a threshold, and is evaluated under every frame of a declared family. Each card shows:
  - **frame invariance**: the share of contexts whose verdict is the same under every frame;
  - **universality**: the share of contexts where the verdict holds in the frame the game uses;
  - the same with the threshold moved by ±0.1 (a threshold is a frame too).

  A last card compares three translations of "which of two results is deeper?" (rank in Mathlib, number of foundations,
  height on the world's own map). It reports the **disagreement**: the share of pairs on which two translations give
  opposite answers, and the triples whose majority order is a cycle (each translation is an order on its own; the
  majority merge is what fails). Every number on a card comes from `rank/aphorism-lab.json`, made by
  `world/aphorism_lab.py`. The cards use the words of the table in "Six kinds of statement" above: a
  translation is a measurable version of a claim, a frame a presentation choice, and a reading only an interpretation.
  Each card also opens a **frame grid**: one cell per frame, green where the claim holds and red where it fails (for
  a story over many worlds, the share of worlds where it holds); the reference frame is outlined.
- **Aphorism lab** (Learn › Aphorism lab, `#/lab`). Your own claim, tested the same way without writing code: pick
  measures and a threshold in a form (or write the TOML of `docs/aphorism-specs.md`), and run it on Mathlib or on a
  toy model you draw by clicking places. Everything runs in your browser (`web/play/aphorism/`, the same numbers as
  `world/aphorism_spec.py`, checked by `world/test_aphorism_web.py`). The result shows the verdict, the frame grid,
  each world in the reference frame, and for translations a ρ heatmap and two translations side by side. **Look for a
  model** asks for a toy model where the claim fails, holds, or depends on the frame: "smallest first" tries every
  model with 2, 3, … places (complete up to the size it reaches, so "none found" is a finite result), "change the toy"
  mutates your toy at random. **Proofs** measures how many checkpoints a fixed closer needs to reach a theorem; it
  runs Lean on a check provider (`world/aphorism_proof.py`, `design/aphorism-proofs.md`). A lab result is a
  computation, not one of the project's claims. Mathlib in the browser needs the pack `rank/aphorism-web/`
  (`py -3 -I world/aphorism_pack.py`, about 7 MB, not in the repository); toy models need nothing.
- **Console.** The key left of 1 (or Settings › Open the console) opens a command line on every screen. It runs only
  the commands in `web/play/console.js`: `help`, `open <screen>`, `go <world>`, `find <text>`, `where`, `facts`,
  `camera orbit|roam`, `draw <distance>`, `view 2d|3d`, `regions folder|group`, `roads <count>|all`, `anatomy [place]`, `statement [place|level|rh]`, `contribution [bands|chain]`, `lab [tool]`, `history`, `clear`. Nothing typed is evaluated
  as code. `lab` prints the local command for a lab tool, for your own terminal or AI assistant; it runs nothing.
- **Help** and **Settings**: controls, shapes and colours, fog, gateways, layouts, run categories (Human,
  AI-assisted, Automated: who did the work; Lean checks it in every category) and sources.

In Turkish the site and the game use: yer (place), yol (road), rank (kept as it is), dünya (world), atlas, geçit
(gateway), sis (fog), görev (quest), baskın (raid), çerçeve (frame), değişmez (invariant).

### Controls, in short

M opens the atlas. Drag turns the map, the wheel zooms; Tab switches to free roam (W A S D, Q and E down and up,
Shift faster). Click a place to read its card, double-click to enter it, Backspace goes back. View holds the camera,
layout, colours, Whole proof and Map facts; the Key (L or I) says what shapes and colours mean. Help › Controls has
the full list.

## What needs Lean, and what does not

| You want to | You need |
|---|---|
| Play: the atlas, the worlds, whole-proof mode, raids, lessons 1–5, encounters, stories, help, the workbench editor and previews | Python 3.11+ and a browser (`py -3 -I tools/serve.py`) |
| Read Mathlib's docstring and statement on a place card | the place-text shards `web/texts/*.json` (generated by `world/place_texts.py export`, which needs Lean; about 179 MB) |
| Check a proof, lesson 6, PDF notes, videos | a check provider with Lean and Mathlib (and TeX Live, Manim). Without one, lesson 6 and the Check button say that no check provider answered; you can still write the proof and download it. |
| Recompute ranks, worlds or texts | elan, Lean v4.36.0, the Mathlib cache (several GB) and time; see the README's optional section |

## Where the numbers come from

Lean and Mathlib are pinned: `lean-toolchain` (Lean v4.36.0) and `lake-manifest.json` (the Mathlib commit). The
rank tables come from `lake env lean MathRank.lean` (`#math_rank`, `#place_edges`, `#place_modules`); the world
cones from `world/worlds.py export` (`Export.lean`, `ExportBatch.lean`); the maps from the Python tools in `world/`,
which use the standard library only. Committed results live in `rank/`, `topology/` and `worlds/manifest.json`, each
with its source and pin. A different Mathlib gives different numbers.

## Limits

- Rank counts the **longest chain**, not difficulty, length of proof or importance. A short proof can stand on a long
  chain.
- A world is cut at a fixed depth, so a world's rank is counted **inside its map** and runs lower than in all of
  Mathlib. The Height line of Map facts gives both numbers.
- Left-right and depth on a map are **frames**: in the layered maps left-right is only the order that makes roads
  cross less, and in the ring maps a place's spot on its disc means nothing. Read Map facts before reading meaning
  into a position.
- Atlas distances are a two-dimensional picture of a higher-dimensional distance: nearness is a hint, not a proof.
- Places come from one pinned Mathlib. A statement in fog is not in Mathlib at this pin; it may be proved elsewhere.
