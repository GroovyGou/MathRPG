# MathRPG: Army of Truth – Platonist Playground

A game about the shape of formal mathematics. Every definition and theorem of [Mathlib](https://github.com/leanprover-community/mathlib4) is a **place** on a map; a place's **rank** is the length of the longest chain of places it stands on, down to the axioms. What is proved is decided by the Lean kernel alone; the game only shows, plays and teaches it.

**Status: an experimental proposal to the Lean community, not a release.** What it offers, why, and the questions we want the community's opinion on: [`docs/proposal-lean-community.md`](docs/proposal-lean-community.md). The licences below are drafts.

**Play it online: [mathrpg.groovestudies.com](https://mathrpg.groovestudies.com)** (nothing to install), or run it locally below.

**Measured takes on X: [@aphorismlab](https://x.com/aphorismlab)** — short claims about mathematics, each measured in a stated frame, with a reproducible note and the verdict re-checked when the frame changes.

| | |
|---|---|
| ![The atlas: each disc is a famous theorem with everything it stands on, grouped into islands by Mathlib folder; in 3D a disc stands at its rank](docs/images/atlas.png) | ![The world of the intermediate value theorem: 375 places, the gold longest chain down to Lean's ground](docs/images/world-ivt.png) |
| **The atlas.** Each disc is a world: a famous theorem with everything it stands on. | **A world.** The intermediate value theorem and the 375 places below it. |
| ![The Riemann hypothesis world: 14,575 places and the longest chain of 344 steps down to rank 0](docs/images/world-rh.png) | ![Aphorisms and frames: short claims about mathematics, measured, and whether their verdict survives a change of frame](docs/images/aphorisms-and-frames.png) |
| **The Riemann hypothesis world.** 14,575 places and a longest chain of 344 steps down to rank 0. | **Aphorisms, claims and frames.** Claims and open conjectures about mathematics, measured in several frames, with the verdict re-checked when the frame changes. |

`MathRPG-lean` is the repository's name and `MathRPG` the Lean namespace (renaming them would change Lean names and every content hash).

## Play in the browser in 2 steps

You need only **Python 3.11 or newer** and a modern browser. You do not need Lean to play.

1. In the repository folder, start the local server:
   - Windows: `py -3 -I tools/serve.py`
   - macOS and Linux: `python3 -I tools/serve.py`
2. Open the address it prints (`http://127.0.0.1:8799/web/play/`). Stop the server with Ctrl+C.

What works in a fresh copy:

| Works with Python only | Needs generated data | Needs Lean (and a check provider) |
|---|---|---|
| The atlas and every world on it (IVT, Reciprocity, FLT, the Riemann hypothesis and the catalogue worlds, whose generated pages ship with the public copy; a copy without them shows a note instead), whole-proof mode, raids, lessons 1–5, encounters, Aphorisms and frames, the claims and open-conjecture registry, statement audits, world anatomy, the contribution report, the in-game console, Help, Settings, the workbench's Lean editor and its LaTeX and scene previews | Mathlib's docstring and statement on a place card: the place-text shards `web/texts/*.json` (about 179 MB, made by `world/place_texts.py export`, which needs Lean). Without them the card says "Place texts are unavailable." and shows the rest. | Check a proof, lesson 6, quest cards, saved proofs in the journal, PDF notes (TeX Live) and videos (Manim): see `AGENTS.md` section 5. Recomputing ranks, worlds or texts: see the optional section below. |

**How does the game work?** What places, roads, ranks, worlds, fog, quests, raids, frames and invariants are, what
the kernel decides and what the game only shows: [`docs/how-the-game-works.md`](docs/how-the-game-works.md) (also
Help › How the game works in the game).

## What is here

| Folder | What |
|---|---|
| `aphorisms/` | aphorism specs: claims about mathematics written as TOML files, and toy models to try them on (`docs/aphorism-specs.md`) |
| `*.lean`, `MathRPGLean/` | the rank commands (`#math_rank`, `#place_edges`, `#place_modules`) and the game's Lean side |
| `world/` | Python tools (standard library only) that turn Lean exports into worlds, maps, raid boards and trust ledgers; each has tests |
| `web/` | the game: static pages, no build step (`web/play/` is the game shell) |
| `topology/`, `rank/`, `worlds/`, `scenes/`, `landmarks/` | measured data and maps (`worlds/*-world-3d.html` are generated; a public copy ships them) |
| `server/` | the check provider behind the workbench's Check button (`docs/specs/play-api-1.md`) |
| `site/` | the demo site: pages in English and Turkish, and results as notes (`site/notes/<date>-<slug>/`) |
| `tools/` | `serve.py` (local server), `demo_site.py` (builds the site), `notes.py` (checks notes), `public_tree.py` (the reviewed public copy) |
| `design/`, `docs/` | design notes, file-format specifications, troubleshooting and how the game works |

## Tests

The tests need Python 3.11+; the JavaScript replays (`world/test_play.py` and others) and `tools/world_audit.py` also
need [Node.js](https://nodejs.org/). Set `MATHRPG_SKIP_LEAN=1` so that no test starts Lean. Without it, the Lean tests
run only when `lake` and the project's built Mathlib (`.lake/packages/mathlib`) are present; they never download it.

- Windows (PowerShell): `$env:MATHRPG_SKIP_LEAN = "1"`, then
  `py -3 -m unittest discover -s world -p "test_*.py"` and
  `py -3 -m unittest tools.test_notes tools.test_demo_site tools.test_public_tree tools.test_serve`
- macOS and Linux: `MATHRPG_SKIP_LEAN=1 python3 -m unittest discover -s world -p "test_*.py"`, and the same for `tools`.

Tests that need something absent are **skipped with a reason** (Lean, Manim, pdflatex, the place-text shards, the
full Mathlib tables, a git checkout). A skip is not a failure. Check the exit status, not only the last lines.

## Optional: Lean and Mathlib (to reproduce the numbers)

Only for recomputing ranks, worlds and place texts, or for running a check provider. It downloads several GB and can
take a long time, so decide first.

- Toolchain: [elan](https://github.com/leanprover/elan), installed from its release file (check its SHA-256; we do
  not pipe scripts into a shell). `lean-toolchain` pins Lean `v4.36.0`; `lake-manifest.json` pins Mathlib.
- `lake exe cache get` downloads Mathlib's compiled files (several GB of disk). Then `lake build` builds this project
  (without the cache it compiles Mathlib itself, which takes hours and a lot of memory).
- Rank tables: `lake env lean MathRank.lean` (see the file's header for the outputs).
- Catalogue world pages: `world/worlds.py export` (one Lean process, with 30- and 60-minute limits), then
  `world/worlds.py scenes`. `export` calls GNU `timeout`, so it runs under Linux or WSL, not in Windows PowerShell.
- Place texts: `world/place_texts.py export` (about 179 MB of shards; `rank/texts-manifest.json` records them).
- Do not run `lake update` unless you mean to move to a new Mathlib: every number would change.

The demo site: `py -3 tools/demo_site.py build --out ../mathrpg-site` (the folder must be outside the repository).

## Help, and working with an AI assistant

- Installation problems and every message the game and its tools print: `docs/troubleshooting.md`.
- `AGENTS.md` explains the project to AI coding assistants (and to people): a first run, the map of the code, the
  commands, the tests and the rules for changes. Claude Code also loads the `mathrpg` skill in `.claude/skills/`.

## Licences (drafts, not released)

Nothing here has been released yet. These are the terms we intend, and we want to settle them with the Lean community first ([proposal](docs/proposal-lean-community.md)); until then, please ask before reusing anything.

- Code: **Apache License 2.0** (`LICENSE`), proposed.
- Text, pictures, maps and the manifesto: **CC BY 4.0** (`LICENSE-CC-BY` says which files), proposed.
- Third parties: `NOTICE` and `THIRD_PARTY.md`. Data derived from Mathlib keeps Mathlib's licence (Apache 2.0). The Riemann hypothesis formalisation has no free licence: none of its files are included here. Our measurements, its chain's names and maps of it are shown with its author's permission (27 November 2026).

No warranty: see Apache 2.0 sections 7 and 8 and CC BY 4.0 section 5; the demo site's About page says it in plain words.
