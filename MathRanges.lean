/-
MathRPG MR-0034: where every place of MathRank.lean stands in the source (layer B of the provenance design,
records/design/mathrpg/provenance-and-papers.md).

The places are MathRank's own: this file imports MathRank and calls its `roleOf`, it does not repeat the role rules.
(MathRank is not a lake target: compile it first with
  timeout 30m lake env lean -o .lake/build/lib/lean/MathRank.olean MathRank.lean
which also rewrites the tracked rank/ivt-world.json; put that back from HEAD.)

  #place_ranges "out.tsv"
writes one line per place, sorted by name: name, declaring module, start line and end line of the declaration as
Lean records them (`findDeclarationRanges?`, the whole command including its doc comment and attributes; 1-based,
inclusive), and the line of the declaration's name (`selectionRange`). The three numbers are empty when Lean has no
range for the place. The last message is
  place ranges: N places; with a range R; without S; T ms

Run:
  timeout 30m lake env lean MathRanges.lean        (writes rank/mathlib-ranges.tsv, git-ignored)
-/
import MathRank

open Lean Elab Command

namespace MathRanges

elab "#place_ranges " path:str : command => do
  let env ← getEnv
  let t0 ← IO.monoMsNow
  let job : MathRank.M (Array Name) := do
    let mut out : Array Name := #[]
    for (n, _) in env.constants.toList do
      -- this file's own command is not a place of the library (MathRank's rules know `MathRank`, not this namespace)
      if env.getModuleIdxFor? n |>.isNone then continue
      if (← MathRank.roleOf env n) == .place then out := out.push n
    return out
  let (places, _) ← (job.run {} : IO _)
  let places := places.qsort (fun a b => a.toString < b.toString)
  let h ← IO.FS.Handle.mk path.getString .write
  let mut withR := 0
  for n in places do
    let m := match env.getModuleIdxFor? n with
      | some i => (env.header.moduleNames[i.toNat]?.getD .anonymous).toString
      | none => ""
    match ← liftCoreM (findDeclarationRanges? n) with
    | some r =>
      withR := withR + 1
      h.putStrLn s!"{n}\t{m}\t{r.range.pos.line}\t{r.range.endPos.line}\t{r.selectionRange.pos.line}"
    | none =>
      h.putStrLn s!"{n}\t{m}\t\t\t"
  let t1 ← IO.monoMsNow
  logInfo m!"place ranges: {places.size} places; with a range {withR}; without {places.size - withR}; {t1 - t0} ms"

end MathRanges

set_option maxHeartbeats 0 in
#place_ranges "rank/mathlib-ranges.tsv"
