# Dominions

A **dominion** is an outside Lean project that a raid targets: FLT now, a claimed proof (for example of RH) later.
We measure a dominion the way FLT was measured by hand (`FLTRank.lean`, `rank/flt.json`): its places, their ranks,
the "stands on" graph, the modules (districts) and what rests on `sorry` or an extra axiom.

Building a Lean project **runs its code** (macros, `#eval`, `initialize`, tactics). An untrusted claim must therefore
never build on Windows (a decision of the reference setup). Everything of a dominion is built and run inside the agent VM; only
four exported data files come back.

## One file per dominion: `dominions/<name>.toml`

| Key | Required | What | Checked by `world/dominion.py` |
|---|---|---|---|
| `name` | yes | the dominion's name, equal to the file name | `[a-z][a-z0-9-]*`, at most 32 |
| `title` | no | one line for people | one line |
| `repository` | yes | where it is cloned from | plain `https://host/path` (letters, digits, `. _ ~ / -`), no `..` |
| `commit` | yes | **the pin**; a branch or tag is refused | 7 to 40 lower-case hex digits; 40 allows a depth-1 clone |
| `toolchain` | yes | the project's `lean-toolchain` | `leanprover/lean4:vX.Y.Z[-rcN]`; the build compares it with the clone |
| `licence` | yes | SPDX licence | equal to the licence column of its THIRD_PARTY.md row |
| `third_party` | yes | the first column of its row in `THIRD_PARTY.md` | the row must exist (approval comes first) |
| `imports` | yes | modules loaded after `import Mathlib` | Lean names |
| `landmarks` | yes | names ranked with their chains in the summary | Lean names |
| `roots` | no | module roots whose second components are the districts | single components; default: the imports' roots |
| `[estimate]` | no | `download_gb`, `disk_gb`, `minutes` for the plan | numbers ≥ 0 |
| `[expected]` | no | `places`, `flagged`, `assumed` a re-measure must reproduce | numbers ≥ 0 |

Unknown keys are refused. Every value is data: none of it is ever put into a shell or into the build script's text.

## Commands

    py -3 world/dominion.py plan flt       # what will be downloaded and built, the size and the commands; runs nothing
    py -3 world/dominion.py build flt      # in the reference sandbox VM as the user agent; copies back the exports
    py -3 world/dominion.py measure flt    # districts, flagged and assumed places; compares with [expected]
    py -3 world/test_dominion.py           # the tests (no VM, no network)

`build` options: `--distro` (default: `distro` in the untracked `local.toml` [sandbox], else `mathrpg-sandbox`), `--user` (default `agent`), `--out` (default
`rank/dominion-<name>/`), `--in-vm` (run the script directly, when the caller already is inside the VM; refused on
Windows). `measure` options: `--in` (the exports' folder), `--out` (default `<in>/<name>-measure.json`).

## How a build runs

1. Windows writes the runner `~agent/dominions/<name>/MathRankRunner.lean` through `\\wsl.localhost\<distro>\…`.
   The runner is `MathRank.lean` up to its first `end MathRank` (the definitions, no commands), the dominion's imports
   after `import Mathlib`, and three commands: `#math_rank` (with the landmarks), `#place_edges`, `#place_modules`,
   writing into `../out/`. For FLT it is `FLTRank.lean` with other output paths (a test checks this).
2. `wsl.exe --distribution <distro> --user agent --exec /bin/bash -s -- <name> <url> <commit> <toolchain>`,
   with the fixed script `BUILD_SCRIPT` (in `world/dominion.py`) on stdin. `--exec` starts bash without a shell on
   either side; the values are `$1..$4` and only used quoted.
3. In the VM: the toolchain must already be installed (`elan toolchain list`; the build does not install one);
   `git fetch --depth 1` at the pin (or a blobless fetch and checkout for a short pin), HEAD checked against the pin,
   `lean-toolchain` checked against the TOML; `lake exe cache get`; `lake build`; `lake env lean` on the runner.
   Network use: the git clone (with the project's lake dependencies) and the Mathlib cache, nothing else.
4. Back to Windows: only `<name>.tsv`, `<name>.json`, `<name>-edges.tsv`, `<name>-modules.tsv`, each a regular file
   (links and folders refused), into `rank/dominion-<name>/`. The built tree stays in the VM.

## Measure

`measure` reads the four exports. A district is a top-level module directory of the dominion (`FLT.Patching`,
`FLT.GaloisRepresentation`, …; the root module itself is `FLT._root`). **Flagged** places rest directly on `sorry` or
on an axiom beyond `propext`, `Quot.sound` and `Classical.choice` (`#place_modules`' third column); **assumed** places
are the flagged ones and everything standing on them. The district analysis is `world/reciprocity.py`'s `analyse`
(sizes, median ranks, bridges, bridges made only of proved places). The counts are compared with `[expected]`; the
command exits 1 when they differ.

## Dominions

| Name | Commit | Toolchain | Expected | Status |
|---|---|---|---|---|
| `flt` | `019805815d7d` (short pin; the full SHA is 019805815d7da565ed1e9f427b6fbd0cbc9d00d3) | v4.35.0 | 291,500 places, 49 flagged, 113 assumed | measured by hand (rank/flt.json); the VM re-measure is pending |

## Design

The design source is the research notebook's `raid-and-entry.md` §2.1, outside this repository
(not reachable from the agent sandbox when this pipeline was written, so not copied into `design/`).
