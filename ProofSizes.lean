/-
ProofSizes.lean (28.11.2026): how long is a proof in Lean, in the senses the meme lab compares (world/meme_lab.py,
data in world/data/proof-sizes.json)? For each named declaration it prints:
  * the proof term's size as a tree (shared subterms counted every time) and as a DAG (distinct subterms);
  * transitively: how many constants its type and proof use, down to Lean's core (plumbing included, nothing folded),
    and the distinct subterms of all their definitions and proofs.
The source length is read from the Mathlib file; the place-level rank and closure come from rank/mathlib.tsv and
rank/mathlib-edges.tsv. Run: `lake env lean ProofSizes.lean` (imports Mathlib; about a minute with a warm cache).
Writes nothing.
-/
import Mathlib
open Lean Elab Command

/-- Nodes of an expression as a tree (shared subterms counted every time), capped. -/
partial def treeSize (e : Expr) (cap : Nat := 100000000) : StateM Nat Unit := do
  if (← get) ≥ cap then return
  modify (· + 1)
  match e with
  | .app f a => do treeSize f cap; treeSize a cap
  | .lam _ t b _ | .forallE _ t b _ => do treeSize t cap; treeSize b cap
  | .letE _ t v b _ => do treeSize t cap; treeSize v cap; treeSize b cap
  | .mdata _ b | .proj _ _ b => treeSize b cap
  | _ => pure ()

/-- Distinct subterms (the term as a DAG, as Lean stores it). -/
partial def dagSize (e : Expr) : StateM (Std.HashSet UInt64) Unit := do
  let h := hash e
  if (← get).contains h then return
  modify (·.insert h)
  match e with
  | .app f a => do dagSize f; dagSize a
  | .lam _ t b _ | .forallE _ t b _ => do dagSize t; dagSize b
  | .letE _ t v b _ => do dagSize t; dagSize v; dagSize b
  | .mdata _ b | .proj _ _ b => dagSize b
  | _ => pure ()

def valueOf (ci : ConstantInfo) : Expr :=
  match ci with
  | .thmInfo t => t.value
  | _ => ci.value?.getD ci.type

def proofSizes (n : Name) : CommandElabM Unit := do
  let env ← getEnv
  let some ci := env.find? n | throwError "no {n}"
  let v := valueOf ci
  let ((), tree) := (treeSize v).run 0
  let ((), dag) := (dagSize v).run {}
  -- every constant the type or value uses, transitively, down to Lean's core (no folding of plumbing)
  let mut seen : Std.HashSet Name := {}
  let mut stack : Array Name := #[n]
  let mut totalDag : Nat := 0
  while h : stack.size > 0 do
    let c := stack.back
    stack := stack.pop
    if seen.contains c then continue
    seen := seen.insert c
    if let some cc := env.find? c then
      let ((), d) := (dagSize (valueOf cc)).run {}
      totalDag := totalDag + d.size
      for u in cc.getUsedConstantsAsSet.toList do
        if !seen.contains u then stack := stack.push u
  logInfo m!"{n}: proof term {tree} nodes as a tree, {dag.size} distinct subterms; transitively {seen.size} constants (all of Lean's, plumbing included), {totalDag} distinct subterms in their definitions and proofs"

run_cmd proofSizes `one_add_one_eq_two
theorem nat_one_add_one : (1 + 1 : ℕ) = 2 := rfl
run_cmd proofSizes `nat_one_add_one
run_cmd proofSizes `two_add_two_eq_four
run_cmd proofSizes `Real.pi_gt_three
