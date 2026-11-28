/-
MathRPG: the logical complexity of every place's statement as Lean writes it (MR-0047, 23.11.2026), evaluated as a
candidate axis of the map. Syntactic only: no definition is unfolded (design/logical-complexity.md).

  #place_logic "out.tsv"
writes one line per place, sorted by name, with a header line:
  name  kind  n  quantifiers  hidden  mixed  source  module
The places are exactly those of MathRank.lean (`MathRank.roleOf … == .place`): this file imports MathRank and calls
its role rules, it does not repeat them.

  #logic_expect name "Π" 2 0
checks one constant's level and hidden count against values known by hand; a mismatch is an error.
world/fixtures/logic/LogicFixture.lean uses it.

The reading (the task's definition). A statement `T : Prop` is read with a polarity, positive at the top:
  `∀ x : α, B`, α not a Prop      a universal quantifier (an existential under negative polarity)
  `∀ h : P, B`, P a Prop          an implication: P is read with the polarity flipped, B with the same polarity
  `Exists p`, `ExistsUnique p`    an existential quantifier (a universal under negative polarity); `∃ x ∈ s, …` is
                                  already `Exists` in Lean 4. `∃ h : P, Q` with P a Prop is read as `P ∧ Q`, the
                                  same way `∀ h : P, Q` is read as an implication.
  `Not P` (and `P → False`)       P with the polarity flipped
  `And`, `Or`                     both sides with the same polarity (no block of their own)
  `Iff A B`                       two implications: A and B are each read with both polarities
  anything else                   a leaf: atoms, `Eq`, and every defined predicate (`Continuous f`, `a ≤ b`, `Ne`, …)
Level: along every path from the top to a leaf, the quantifiers met form blocks of the same (polarity-adjusted) kind;
the level n is the largest number of blocks on a path, and the kind is that path's outermost block: `Π` universal,
`Σ` existential, `0` when there is no quantifier (Σ0 = Π0). When paths of n blocks start with both kinds (possible only
under a top-level `∧`, `∨`, `↔` or implication) the kind is written `Π` and `mixed` is 1; such a statement is Σ(n+1)
and Π(n+1) in prenex form, but the task's level is the path count, so n is kept.

Columns:
  kind, n       the level; `-` and empty n when the place gets no level (see source)
  quantifiers   the number of quantifier binders met (every path, each binder once)
  hidden        leaves whose head constant is a `def` (definition or projection) with Prop-valued type, or a Prop-valued
                `structure`: places where unfolding *could* add quantifiers (`Continuous`, `LE.le`, `Ne`,
                `Filter.Tendsto`, …), counted per leaf
  mixed         1 when the deepest paths disagree on the outermost kind (above)
  source        what was read: `type` (theorems, axioms, opaques and defs whose type is a Prop: the statement),
                `value` (a def whose type is a Prop-valued predicate `… → Prop`: the predicate's own formula, its value
                under the parameters' `fun`s; its head is not unfolded further), `none` (no level: data, types,
                structures, classes, inductive types and inductive predicates), `error` (an exception while reading)
  module        the place's module (for the per-area counts of world/logic.py)

Run (one Lean process at a time; MathRank's module must be compiled first, see MathKinds.lean). Compiling this file to
an olean also writes the TSV, and the olean is what the fixture imports:
  timeout 30m lake env lean -o .lake/build/lib/lean/MathLogic.olean -i .lake/build/lib/lean/MathLogic.ilean MathLogic.lean
  timeout 30m lake env lean world/fixtures/logic/LogicFixture.lean
The last message gives the counts per level, the wall time and the process's peak memory (VmHWM: resident set
including the mmapped Mathlib oleans; RssAnon: Lean's own heap), read from /proc/self/status.
-/
import MathRank

open Lean Meta Elab Command

namespace MathRank

/-- What a formula contributes: the deepest path whose outermost block is existential (`s`) or universal (`p`), in
blocks (0: no such path), and the counts. -/
structure Lv where
  s : Nat := 0
  p : Nat := 0
  q : Nat := 0
  h : Nat := 0
  err : Nat := 0
  deriving Inhabited

def Lv.join (a b : Lv) : Lv :=
  { s := max a.s b.s, p := max a.p b.p, q := a.q + b.q, h := a.h + b.h, err := a.err + b.err }

/-- Put a universal quantifier in front: every path now starts with a universal block. -/
def Lv.univ (a : Lv) : Lv := { a with p := max a.p (max (a.s + 1) 1), s := 0, q := a.q + 1 }

/-- Put an existential quantifier in front. -/
def Lv.exist (a : Lv) : Lv := { a with s := max a.s (max (a.p + 1) 1), p := 0, q := a.q + 1 }

/-- The level: kind (`Σ`, `Π`, `0`), n, and whether the deepest paths disagree on the kind. -/
def Lv.level (a : Lv) : String × Nat × Bool :=
  let n := max a.s a.p
  if n == 0 then ("0", 0, false)
  else if a.s == a.p then ("Π", n, true)
  else if a.p > a.s then ("Π", n, false) else ("Σ", n, false)

/-- A constant that is a `def` (definitions and projections) with a Prop-valued type: unfolding it could add
quantifiers. -/
def hidesQuantifiers (env : Environment) (c : Name) : Bool :=
  match env.find? c with
  | some (.defnInfo d) => d.type.getForallBody.isProp
  -- a Prop-valued `structure` (`Continuous`, `IsOpenMap`, …) hides its fields' quantifiers the same way
  | some (.inductInfo d) => isStructure env c && d.type.getForallBody.isProp
  | _ => false

/-- `isProp`, with an exception counted instead of thrown. -/
def isPropSafe (e : Expr) : MetaM (Bool × Nat) := do
  try return (← isProp e, 0) catch _ => return (false, 1)

/-- The reading of the task's definition (header of this file). `pos`: the polarity. -/
partial def readFormula (env : Environment) (pos : Bool) (e : Expr) : MetaM Lv := do
  let e := e.consumeMData
  match e with
  | .forallE n d b bi =>
    let (dProp, err) ← isPropSafe d
    let body ← withLocalDecl n bi d fun x => readFormula env pos (b.instantiate1 x)
    if dProp then
      let hyp ← readFormula env (!pos) d
      return { hyp.join body with err := hyp.err + body.err + err }
    else
      let r := if pos then body.univ else body.exist
      return { r with err := r.err + err }
  | _ =>
    let args := e.getAppArgs
    match e.getAppFn.consumeMData with
    | .const c _ =>
      if c == ``Not && args.size == 1 then
        readFormula env (!pos) args[0]!
      else if (c == ``Exists || c == ``ExistsUnique) && args.size == 2 then
        let α := args[0]!
        let body ← match args[1]!.consumeMData with
          | .lam n d b bi => withLocalDecl n bi d fun x => readFormula env pos (b.instantiate1 x)
          | p => withLocalDeclD `x α fun x => readFormula env pos (mkApp p x)
        let (aProp, err) ← isPropSafe α
        if aProp then
          let lhs ← readFormula env pos α
          return { lhs.join body with err := lhs.err + body.err + err }
        else
          let r := if pos then body.exist else body.univ
          return { r with err := r.err + err }
      else if (c == ``And || c == ``Or) && args.size == 2 then
        return (← readFormula env pos args[0]!).join (← readFormula env pos args[1]!)
      else if c == ``Iff && args.size == 2 then
        -- both sides in both polarities for the level; the counts once per side (each binder and leaf is one)
        let a := args[0]!
        let b := args[1]!
        let (ap, an, bp, bn) := (← readFormula env pos a, ← readFormula env (!pos) a,
          ← readFormula env pos b, ← readFormula env (!pos) b)
        let r := (ap.join an).join (bp.join bn)
        return { r with q := ap.q + bp.q, h := ap.h + bp.h }
      else
        return { h := if hidesQuantifiers env c then 1 else 0 }
    | _ => return {}

/-- What a constant is read on: its type (a statement), its value (a Prop-valued predicate) or nothing. -/
def readPlace (env : Environment) (ci : ConstantInfo) : MetaM (String × Lv) := do
  let atType : MetaM (String × Lv) := do
    let (tProp, err) ← isPropSafe ci.type
    if err > 0 then return ("error", { err })
    if tProp then return ("type", ← readFormula env true ci.type)
    return ("none", {})
  match ci with
  | .thmInfo _ | .axiomInfo _ | .opaqueInfo _ => atType
  | .defnInfo d =>
    let r ← atType
    if r.1 != "none" then return r
    if !d.type.getForallBody.isProp then return ("none", {})
    -- a predicate: read the formula it is defined as, under its parameters' `fun`s (not unfolded further)
    let lv ← lambdaTelescope d.value fun _ body => readFormula env true body
    return ("value", lv)
  | _ => return ("none", {})

/-- One TSV row (without the name) for a constant. -/
def logicRow (env : Environment) (n : Name) (ci : ConstantInfo) : CoreM (String × String) := do
  let (src, lv) ← try (readPlace env ci).run' catch _ => pure ("error", ({ err := 1 } : Lv))
  let src := if lv.err > 0 then "error" else src
  let modName := match env.getModuleIdxFor? n with
    | some i => (env.header.moduleNames[i.toNat]?.getD .anonymous).toString
    | none => ""
  if src == "none" || src == "error" then
    let k := if src == "error" then "?" else "-"
    return (k, s!"{k}\t\t\t\t\t{src}\t{modName}")
  let (k, lvl, mixed) := lv.level
  return (if k == "0" then "0" else s!"{k}{lvl}", s!"{k}\t{lvl}\t{lv.q}\t{lv.h}\t{if mixed then 1 else 0}\t{src}\t{modName}")

/-- `VmHWM` and `RssAnon` of this process, from /proc/self/status (empty when not on Linux). -/
def memoryLine : IO String := do
  try
    let txt ← IO.FS.readFile "/proc/self/status"
    let pick (key : String) : String :=
      ((txt.splitOn "\n").find? (·.startsWith key)).map (fun l => ((l.drop key.length).trimAscii).toString) |>.getD "?"
    return s!"peak RSS (VmHWM) {pick "VmHWM:"}, RssAnon {pick "RssAnon:"}"
  catch _ => return "memory: /proc/self/status not readable"

def runLogic (path : String) : CommandElabM Unit := do
  let env ← getEnv
  let t0 ← IO.monoMsNow
  let job : M (Array (Name × ConstantInfo)) := do
    let mut out := #[]
    for (n, ci) in env.constants.toList do
      if (← roleOf env n) == .place then out := out.push (n, ci)
    return out
  let (places, _) ← (job.run {} : IO _)
  let places := places.qsort (fun a b => a.1.toString < b.1.toString)
  let h ← IO.FS.Handle.mk path .write
  h.putStrLn "name\tkind\tn\tquantifiers\thidden\tmixed\tsource\tmodule"
  let mut count : Std.HashMap String Nat := {}
  for (n, ci) in places do
    let (lvl, row) ← liftCoreM (logicRow env n ci)
    h.putStrLn s!"{n}\t{row}"
    count := count.insert lvl ((count[lvl]?.getD 0) + 1)
  h.flush
  let t1 ← IO.monoMsNow
  let keys := count.toList.map (·.1) |>.toArray.qsort (· < ·)
  let parts := keys.toList.map fun k => s!"{k} {count[k]?.getD 0}"
  logInfo m!"place logic: {places.size} places; {String.intercalate ", " parts}; {t1 - t0} ms; {← memoryLine}"

/-- One line per place of MathRank.lean: the logical level of its statement. -/
elab "#place_logic " path:str : command => runLogic path.getString

/-- Check one constant's level against a value known by hand. -/
elab "#logic_expect " id:ident kind:str lvl:num hid:num : command => do
  let env ← getEnv
  let n := id.getId
  let some ci := env.find? n | throwError "unknown constant {n}"
  let (src, lv) ← liftCoreM ((readPlace env ci).run')
  let (k, got, mixed) := lv.level
  let ok := k == kind.getString && got == lvl.getNat && lv.err == 0 && lv.h == hid.getNat
  let lab (k : String) (v : Nat) : String := if k == "0" then "0" else s!"{k}{v}"
  let msg := m!"{n}: {lab k got} hidden {lv.h} (source {src}, quantifiers {lv.q}, mixed {mixed}); expected {lab kind.getString lvl.getNat} hidden {hid.getNat}"
  if ok then logInfo m!"logic ok {msg}" else logError m!"logic FAIL {msg}"

end MathRank

set_option maxHeartbeats 0 in
#place_logic "rank/mathlib-logic.tsv"
