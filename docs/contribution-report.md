# Contribution report

"How much of this proof is knowledge that was already there, and how much is new? And how much of the new part does
work for the target?" The contribution report answers this with counts. It makes no judgement of quality.

## What it counts

The report takes a project's place tables (ranks, roads, modules and, if you have them, kinds) and a **target**: the
theorem the project is about. Every place falls into one group:

| Group | Meaning |
|---|---|
| **Mathlib** | the place's module starts with `Mathlib.` |
| **Core** | Lean, Std, Batteries, Aesop and the other dependencies (add your own with `--dependency`) |
| **own, working** | a place of the project's own modules that the target stands on (it is in the target's closure) |
| **own, not used by the target** | a place of the project's own modules outside the closure: scaffolding, alternatives, other results, dead ends |
| **unknown** | a place with no module in the table |

With a kinds table, the project's own places are also split into **definitions** (`def`, `structure`, `class`,
`inductive`, `opaque`) and **lemmas** (`theorem`). The reused places of the closure get the same split.

Then, for each rank band (10 ranks by default):

- the places of the closure, how many are the project's own, and their share;
- the own definitions and lemmas in the band;
- the own places of the band that the target does not use;
- the **load-bearing** new places in the band.

A new place is **load-bearing** when it lies on the longest chain down from the target, or when it is among the 20 own
places with the most direct users inside the closure. The report lists those most used places with their number of
users and says which of them lie on the chain.

It also counts how many own places are used by nothing at all (the tops of the unused part), and how often the
working own places and the reused places are used inside the closure (1, 2 to 9, 10 to 99, 100 or more users).

## In the game

Open the console (the `` ` `` key) and type:

- `contribution`: the report for the Riemann hypothesis world;
- `contribution bands`: the share of new places per rank band;
- `contribution chain`: the project's own places on the longest chain, the most used first.

`lab contrib` prints the command that makes the report on your own machine.

## The Riemann hypothesis

Measured on the formalisation's main pin (ranks and roads of 25.11.2026, modules and kinds of 30.11.2026), target
`riemannHypothesis` (rank 344):

- **Places:** 1,010,172 in all; the target stands on 780,705 of them.
- **Reused:** Mathlib 102,936 and Core 2,832 places of the closure, together 105,768 (13.5 %).
- **New:** the project declares 715,453 places. 674,937 of them are in the target's closure (94.3 % of the project's
  places, 86.5 % of the closure); 40,516 are not used by the target.
- **Definitions and lemmas:** the working new places are 142,809 definitions and 532,128 lemmas; the unused ones
  11,963 definitions and 28,553 lemmas. The reused places of the closure are 19,346 definitions and 86,422 lemmas.
- **Per rank band:** the share of new places grows from 26.6 % (ranks 0-9) to 85.0 % (50-59) and over 92 % above
  rank 60 (with dips to 87-90 % at 100-109 and 120-149); from rank 270 up every place is new.
- **Use:** of the working new places (without the target), 338,269 have one user in the closure, 269,316 have 2 to 9,
  59,806 have 10 to 99 and 7,545 have 100 or more. The reused places: 31,060, 39,288, 20,808 and 14,612.
- **Load-bearing:** 141 new places: 121 of the 345 chain places are new, and the 20 most used new places (20,823 to
  93,521 direct users each) all lie off the chain. They are 38 definitions and 103 lemmas.
- **Folders:** Development 432,980 working and 26,569 unused, GroundTheory 46,663 and 2,618, Main 2 and 3, the other
  project modules together 195,292 and 11,326.

The roads table of the RH run covers only the target's closure, so for the 40,516 unused places the report cannot say
which of them use each other or are used by nothing (39,858 of them have a rank above 0 but no roads in the table).
The tool notices this and leaves that number out.

The RH formalisation has no licence, so nothing of it ships with the game: `rank/contribution-rh.json` holds only our
counts and the names of the places on the longest chain. The project's own modules are named only by their first
part, and only for the parts that hold a chain place (Development, GroundTheory, Main); the other project modules are
counted together as "RH project: other modules". Every other project place is counted, never named.

## Run it on your own project (local kit)

Everything below runs on your machine. Nothing is sent anywhere: the tools read your files and write tables and a JSON
file next to them. You need a working Lean project that depends on Mathlib and builds (`lake build`), and Python 3.11.

1. **Get the rank commands.** Copy `MathRank.lean` from this repository into your project's root and compile it once
   (it is written for Lean `v4.36.0` and the Mathlib of `lake-manifest.json` here; an older Mathlib may need small
   changes). Compiling it also measures the IVT world as a check and writes `rank/ivt-world*` files, so make the folder
   first:

   ```
   mkdir -p rank .lake/build/lib/lean
   lake env lean -o .lake/build/lib/lean/MathRank.olean -i .lake/build/lib/lean/MathRank.ilean MathRank.lean
   ```

2. **Write the tables.** Put this file next to it as `ContributionKit.lean`. Replace `MyProject` with your project's
   root module, `MyProject.mainTheorem` with your target and `out/` with a folder that exists:

   ```lean
   import MathRank
   import MyProject

   open Lean Elab Command

   namespace MathRank

   def kitKind (env : Environment) (n : Name) (ci : ConstantInfo) : String :=
     match ci with
     | .defnInfo _ => if isClass env n then "class" else "def"
     | _ => kindOf env n ci

   elab "#place_kinds_modules " kinds:str modules:str : command => do
     let env ← getEnv
     let job : M (Array (String × String × String)) := do
       let mut out : Array (String × String × String) := #[]
       for (n, ci) in env.constants.toList do
         if (← roleOf env n) == .place then
           let m := match env.getModuleIdxFor? n with
             | some i => (env.header.moduleNames[i.toNat]?.getD .anonymous).toString
             | none => ""
           out := out.push (n.toString, kitKind env n ci, m)
       return out
     let (rows, _) ← (job.run {} : IO _)
     let hk ← IO.FS.Handle.mk kinds.getString .write
     let hm ← IO.FS.Handle.mk modules.getString .write
     hk.putStrLn "name\tkind"
     for (n, k, m) in rows do
       hk.putStrLn s!"{n}\t{k}"
       hm.putStrLn s!"{n}\t{m}"
     hk.flush
     hm.flush
     logInfo m!"{rows.size} places with kinds and modules"

   end MathRank

   #place_kinds_modules "out/kinds.tsv" "out/modules.tsv"

   set_option maxHeartbeats 0 in
   #math_rank "out/ranks.tsv" "out/summary.json" MyProject.mainTheorem

   set_option maxHeartbeats 0 in
   #place_edges "out/edges.tsv"
   ```

   Run it with `lake env lean ContributionKit.lean`. It ranks every place of Mathlib and of your project, so it takes
   a while and several GB of memory (about 18 minutes on a desktop PC for Mathlib and a small project). `out/summary.json` gives the target's rank and its longest chain.

3. **Make the report.** From a copy of this repository:

   ```
   py -3 -I world/contribution.py table --label myproject --project MyProject --ranks out/ranks.tsv --edges out/edges.tsv --modules out/modules.tsv --kinds out/kinds.tsv --top MyProject.mainTheorem --out out/contribution.json
   ```

   (`python3` instead of `py -3` on Linux and macOS.) It prints the report and writes the JSON. Useful options:
   `--width 5` for narrower bands, `--most 50` for a longer most-used list, `--dependency PrimeNumberTheoremAnd` to
   count another library you depend on as reused rather than as your own, `--chain FILE` to use a longest chain you
   already have (one `rank name` per line), and `--name-only-chain` to name only chain places in the output (for a
   report you want to share without your other names).

4. **Try it on a toy first.** `world/contribution.py toy FILE.toml TOP` reads a toy model in the format of
   `docs/aphorism-specs.md`, with an extra `[kinds]` table (`name = "def"` or `"theorem"`); the `folder` of a place
   is its module.

**A run on this repository's own Lean project** (`MathRPGLean`, 01.12.2026, Windows, Lean 4.36.0): the Lean file
took 1,088 s in all (kinds and modules, then 260 s for the ranks and 408 s for the roads of 295,033 places), and the
report 55 s. With target `MathRPG.EpsDelta.sum_continuous_at_two` (rank 82) and `--width 5`: the closure has 2,416
places, 2,409 of them reused (Mathlib 1,330, Core 1,079); the project's 23 places split into 7 working (3
definitions, 4 lemmas) and 16 not used by this target, 7 of which nothing uses (the other targets of the file and
`hello`). The most used new places are `linearDelta` and `squareDelta` (3 users each).

## Reading the numbers

- "Own" means "declared in a module that is not Mathlib's or a dependency's". A project that copies a Mathlib lemma
  into its own files counts it as own.
- Instances, auto-generated names and structure members are not places (the rank rules, `rank/RULES.md`), so they are
  not counted anywhere.
- "Not used by the target" is not "useless": other results, alternative routes and work towards later targets are
  in that group too.
- "Most used" counts direct users inside the target's closure only.
