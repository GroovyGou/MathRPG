/-
MathRPG prototype F2 (21.11.2026): export the dependency cone of one declaration as JSON.

This is the reading side of the canonical encoder ι₀ (formal-foundations.md §2–3): for a root declaration and a
depth, it lists every declaration reachable through the constants used in types and values, with kind, statement,
direct dependencies, axioms and a structural hash. Declarations at the depth limit are listed as `frontier`, their own
dependencies are not followed.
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

/-- Breadth-first cone: name ↦ distance from the root (internal auxiliary names are skipped). -/
def cone (env : Environment) (root : Name) (depth : Nat) : Array (Name × Nat) := Id.run do
  let mut seen : Std.HashMap Name Nat := {}
  let mut order : Array (Name × Nat) := #[]
  let mut queue : Array (Name × Nat) := #[(root, 0)]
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

elab "#export_cone " root:ident depth:num path:str : command => do
  let env ← getEnv
  let rootName := root.getId
  let items := cone env rootName depth.getNat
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
      ("frontier", toJson (d == depth.getNat)),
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
  let doc := Json.mkObj [("root", toJson rootName.toString), ("depth", toJson depth.getNat),
    ("lean", toJson Lean.versionString), ("declarations", Json.arr out)]
  IO.FS.writeFile path.getString (doc.pretty ++ "\n")
  logInfo m!"exported {out.size} declarations to {path.getString}"

-- Landmarks for method detection (21.11.2026): depth 1 is enough, the root's own constants carry the signatures.
#export_cone irrational_sqrt_two 1 "landmarks/irrational_sqrt_two.json"
#export_cone Nat.exists_infinite_primes 1 "landmarks/exists_infinite_primes.json"
#export_cone Function.cantor_surjective 1 "landmarks/cantor_surjective.json"
#export_cone Cardinal.not_countable_real 1 "landmarks/not_countable_real.json"
#export_cone ZMod.wilsons_lemma 1 "landmarks/wilsons_lemma.json"
#export_cone Finset.sum_range_id_mul_two 1 "landmarks/sum_range_id_mul_two.json"
#export_cone isPreconnected_Icc_aux 1 "landmarks/isPreconnected_Icc_aux.json"
#export_cone Rat.instDenumerable 1 "landmarks/rat_denumerable.json"
