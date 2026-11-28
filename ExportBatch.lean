/-
MathRPG MR-0049 (24.11.2026): the cone exports of every catalogue world, in one Lean process.

The list `worlds/batch.tsv` is written by `world/worlds.py batch` from `topology/catalogue.json`: one line per world,
`<file stem> TAB <root> <root> …` (the world's places, the mapped declarations). Every world gets
`worlds/<stem>.cone.json` in Export.lean's format (`coneOf` from all roots at distance 0, `coneDeclarations`), with
the extra fields `world`, `roots`, `missing`, `requestedDepth`, `sizes` (declarations at depth 0, 1, …) and `cut`.

Depth rule: the IVT cone's depth 6, so the scenes are comparable. A cone of more than `cap` declarations is cut to
the largest depth whose cone fits (never below 1): BFS distances are shortest distances, so the cone at depth d is
exactly the declarations at distance ≤ d. The cut is recorded in the file (`depth` < `requestedDepth`, `cut: true`).

Needs Export.olean (see Export.lean), then, from the project root:

  timeout 60m lake env lean ExportBatch.lean

`world/worlds.py export` does both steps and measures time and memory.
-/
import Export

open Lean Elab Command

/-- A name as `Name.toString` prints it (French quotes for escaped parts). -/
def parseDeclName (s : String) : Name :=
  if s.any (· == '«') then
    match Syntax.decodeNameLit ("`" ++ s) with
    | some n => n
    | none => s.toName
  else s.toName

elab "#export_cones " list:str dir:str depth:num cap:num : command => do
  let requested := depth.getNat
  let lines ← IO.FS.lines list.getString
  let stdout ← IO.getStdout
  let start ← IO.monoMsNow
  let mut count : Nat := 0
  for line in lines do
    if line.isEmpty || line.startsWith "#" then continue
    let some (stem, rootText) := (match line.splitOn "\t" with
      | [a, b] => some (a, b)
      | _ => none) | throwError "bad line in {list.getString}: {line}"
    let t0 ← IO.monoMsNow
    let env ← getEnv
    let wanted := (rootText.splitOn " ").filter (!·.isEmpty) |>.map parseDeclName |>.toArray
    let roots := wanted.filter env.contains
    let missing := wanted.filter (!env.contains ·)
    let full := coneOf env roots requested
    let sizes := (List.range (requested + 1)).map fun d => (full.filter (·.2 ≤ d)).size
    let mut used := requested
    while used > 1 && (full.filter (·.2 ≤ used)).size > cap.getNat do
      used := used - 1
    let items := if used == requested then full else full.filter (·.2 ≤ used)
    let decls ← coneDeclarations items used
    let path := s!"{dir.getString}/{stem}.cone.json"
    let root := roots[0]?.getD Name.anonymous
    writeCone path root used decls [
      ("world", toJson stem),
      ("roots", toJson (roots.map (·.toString))),
      ("missing", toJson (missing.map (·.toString))),
      ("requestedDepth", toJson requested),
      ("sizes", toJson sizes),
      ("cut", toJson (used != requested))]
    count := count + 1
    let t1 ← IO.monoMsNow
    stdout.putStrLn s!"world {count} {stem}: roots {roots.size} missing {missing.size} depth {used} declarations {decls.size} ms {t1 - t0} total {t1 - start}"
    stdout.flush
  logInfo m!"exported {count} worlds to {dir.getString}"

set_option maxHeartbeats 0 in
#export_cones "worlds/batch.tsv" "worlds" 6 20000
