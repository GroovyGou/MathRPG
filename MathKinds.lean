/-
MathRPG: the declaration kind of every place (MR-0030, 23.11.2026; visual grammar v2: one shape per kind).

  #place_kinds "out.tsv"
writes one line per place, `name\tkind`, sorted by name, with a header line `name\tkind`. The places are exactly
those of MathRank.lean (`MathRank.roleOf … == .place`): this file imports MathRank and calls its role rules, it does
not repeat them. The kind comes from the `ConstantInfo`, through MathRank's `kindOf`:
  theorem    `thmInfo`
  def        `defnInfo` (MathRank's `kindOf` says "definition"); `class` when `isClass` holds (a class defined as a def)
  opaque     `opaqueInfo`
  axiom      `axiomInfo`
  inductive  `inductInfo`; `structure` when `isStructure` holds, `class` when `isClass` holds (class wins)
A place of another kind (none is expected: constructors and recursors are members, quotients are ground) is written
as `other` and counted, so nothing is hidden. The last message gives the counts per kind.

Run (one Lean process at a time; MathRank's module must be compiled first, it is not a target of the lakefile):
  mkdir -p .lake/build/lib/lean
  timeout 30m lake env lean -o .lake/build/lib/lean/MathRank.olean -i .lake/build/lib/lean/MathRank.ilean MathRank.lean
  timeout 30m lake env lean MathKinds.lean
Compiling MathRank.lean also runs its two IVT commands: they rewrite rank/ivt-world.tsv and rank/ivt-world-edges.tsv
(git-ignored) and the tracked rank/ivt-world.json, whose "seconds", "constants", "ground" and "plumbing" then differ
(23 more constants in the environment when compiled with -o, 23.11.2026); put it back with
`git checkout -- rank/ivt-world.json`. The places, ranks and chains are the same.
-/
import MathRank

open Lean Elab Command

namespace MathRank

/-- The kind of a place for the scene: MathRank's `kindOf`, with `def` for "definition" and a def that is a class
marked `class`. -/
def placeKind (env : Environment) (n : Name) (ci : ConstantInfo) : String :=
  match ci with
  | .defnInfo _ => if isClass env n then "class" else "def"
  | _ => kindOf env n ci

/-- The kinds the scene knows, in the order of the summary line. -/
def placeKindOrder : List String := ["theorem", "def", "opaque", "inductive", "structure", "class", "axiom", "other"]

def runKinds (path : String) : CommandElabM Unit := do
  let env ← getEnv
  let t0 ← IO.monoMsNow
  let job : M (Array (String × String)) := do
    let mut out : Array (String × String) := #[]
    for (n, ci) in env.constants.toList do
      if (← roleOf env n) == .place then out := out.push (n.toString, placeKind env n ci)
    return out
  let (rows, _) ← (job.run {} : IO _)
  let rows := rows.qsort (fun a b => a.1 < b.1)
  let h ← IO.FS.Handle.mk path .write
  h.putStrLn "name\tkind"
  let mut count : Std.HashMap String Nat := {}
  for (n, k) in rows do
    h.putStrLn s!"{n}\t{k}"
    count := count.insert k ((count[k]?.getD 0) + 1)
  h.flush
  let t1 ← IO.monoMsNow
  let parts := placeKindOrder.map fun k => s!"{k} {count[k]?.getD 0}"
  logInfo m!"place kinds: {rows.size} places; {String.intercalate ", " parts}; {t1 - t0} ms"

/-- One line per place of MathRank.lean: its name and declaration kind. -/
elab "#place_kinds " path:str : command => runKinds path.getString

end MathRank

set_option maxHeartbeats 0 in
#place_kinds "rank/mathlib-kinds.tsv"
