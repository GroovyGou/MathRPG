/-
MathRPG prototype F2 (21.11.2026): export the dependency cone of one declaration as JSON.

This is the reading side of the canonical encoder ι₀ (formal-foundations.md §2–3): for a root declaration and a
depth, it lists every declaration reachable through the constants used in types and values, with kind, statement,
direct dependencies, axioms and a structural hash. Declarations at the depth limit are listed as `frontier`, their own
dependencies are not followed.

MR-0049: the pieces are functions (`coneOf`, `coneDeclarations`, `writeCone`) so that `ExportBatch.lean` exports many
cones with the same rule in one process. A cone of several roots starts them all at distance 0. Used as a module:

  timeout 30m lake env lean -o .lake/build/lib/lean/Export.olean -i .lake/build/lib/lean/Export.ilean Export.lean

(this also runs the IVT line at the end and rewrites `ivt-cone.json`, byte-identical at the same pin).
-/
import Mathlib

open Lean Meta Elab Command

def kindOf : ConstantInfo → String
  | .thmInfo _ => "theorem"
  | .defnInfo _ => "definition"
  | .axiomInfo _ => "axiom"
  | .inductInfo _ => "inductive"
  | .ctorInfo _ => "constructor"
  | .recInfo _ => "recursor"
  | .opaqueInfo _ => "opaque"
  | .quotInfo _ => "quotient"

/-- Breadth-first cone of several roots (all at distance 0): name ↦ distance from the nearest root (internal
auxiliary names are skipped). With one root this is the F2 cone. -/
def coneOf (env : Environment) (roots : Array Name) (depth : Nat) : Array (Name × Nat) := Id.run do
  let mut seen : Std.HashMap Name Nat := {}
  let mut order : Array (Name × Nat) := #[]
  let mut queue : Array (Name × Nat) := roots.map (·, 0)
  let mut i := 0
  while i < queue.size do
    let (n, d) := queue[i]!
    i := i + 1
    if seen.contains n then continue
    seen := seen.insert n d
    order := order.push (n, d)
    if d < depth then
      if let some ci := env.find? n then
        for m in ci.getUsedConstantsAsSet.toList do
          if !m.isInternal && !seen.contains m then
            queue := queue.push (m, d + 1)
  return order

/-- Breadth-first cone: name ↦ distance from the root (internal auxiliary names are skipped). -/
def cone (env : Environment) (root : Name) (depth : Nat) : Array (Name × Nat) := coneOf env #[root] depth

/-- One JSON object per declaration of a cone (the F2 fields). -/
def coneDeclarations (items : Array (Name × Nat)) (depth : Nat) : CommandElabM (Array Json) := do
  let env ← getEnv
  let names : NameSet := items.foldl (fun s (n, _) => s.insert n) {}
  let mut out : Array Json := #[]
  for (n, d) in items do
    let some ci := env.find? n | continue
    let statement ← liftTermElabM do return toString (← ppExpr ci.type)
    let deps := ci.getUsedConstantsAsSet.toList.filter (fun m => !m.isInternal)
    let axioms ← liftCoreM (collectAxioms n)
    let valueHash := match ci.value? (allowOpaque := true) with   -- theorems too: the hash covers the proof
      | some v => toString v.hash
      | none => ""
    -- the body of a definition (pretty-printed, cut at 1500 characters), never a proof term
    let value ← match ci with
      | .defnInfo dv => liftTermElabM do
          let t := toString (← ppExpr dv.value)
          return if t.length > 1500 then String.ofList (t.toList.take 1500) ++ " …" else t
      | _ => pure ""
    -- constants of the proof or body only (not of the statement)
    let valueNames : List Name := match ci.value? (allowOpaque := true) with
      | some v => v.getUsedConstants.toList.filter (fun (m : Name) => !m.isInternal)
      | none => []
    let valueDeps : Array String := (valueNames.map (fun (m : Name) => m.toString)).toArray.qsort (· < ·)
    -- the fields of a structure or class, each with the type of its projection
    let mut fields : Array Json := #[]
    if isStructure env n then
      for f in getStructureFields env n do
        let proj := n ++ f
        if let some pci := env.find? proj then
          let ty ← liftTermElabM do return toString (← ppExpr pci.type)
          fields := fields.push (Json.mkObj [("field", toJson f.toString), ("type", toJson ty)])
    out := out.push <| Json.mkObj [
      ("name", toJson n.toString),
      ("kind", toJson (kindOf ci)),
      ("distance", toJson d),
      ("frontier", toJson (d == depth)),
      ("statement", toJson statement),
      ("deps", toJson (deps.map (·.toString) |>.toArray.qsort (· < ·))),
      ("depsInCone", toJson ((deps.filter names.contains).map (·.toString) |>.toArray.qsort (· < ·))),
      ("axioms", toJson (axioms.map (·.toString) |>.qsort (· < ·))),
      ("typeHash", toJson (toString ci.type.hash)),
      ("valueHash", toJson valueHash),
      ("value", toJson value),
      -- whether Lean itself calls it a projection
      ("valueDeps", toJson valueDeps),
      ("projection", toJson (env.getProjectionFnInfo? n).isSome),
      ("fields", Json.arr fields)]
  return out

/-- Write a cone document: `root`, `depth`, `lean`, `declarations`, plus any `extra` top-level fields. -/
def writeCone (path : String) (root : Name) (depth : Nat) (decls : Array Json)
    (extra : List (String × Json) := []) : IO Unit := do
  let doc := Json.mkObj ([("root", toJson root.toString), ("depth", toJson depth),
    ("lean", toJson Lean.versionString), ("declarations", Json.arr decls)] ++ extra)
  IO.FS.writeFile path (doc.pretty ++ "\n")

elab "#export_cone " root:ident depth:num path:str : command => do
  let rootName := root.getId
  let out ← coneDeclarations (cone (← getEnv) rootName depth.getNat) depth.getNat
  writeCone path.getString rootName depth.getNat out
  logInfo m!"exported {out.size} declarations to {path.getString}"

#export_cone intermediate_value_Icc 2 "ivt-cone.json"
