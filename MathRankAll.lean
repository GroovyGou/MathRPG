/-
MathRPG: the mathematical rank of every declaration in the environment (21.11.2026; records/design/mathrpg/atlas.md §1).

Roles (the same rules as world/rank.py, with Lean's own projection table instead of a guess):
  ground    logic and Lean's meta data (Eq, And, Iff, Classical, propext, Lean.*, autoParam, …) and the core library's
            data types: not ranked (Mathlib's own List, Option, PUnit, Unit, Array and Char declarations are places)
  member    a structure's constructor, recursors, auxiliary eliminators and field projections: part of its place
  plumbing  internal and auto-generated names, instances, parent projections X.toY, notation classes: contracted away
  place     everything else
The rank of a place is 1 + the largest rank reachable from it (or from its members) through plumbing; 0 when nothing.
A real dependency cycle (rare: mutual definitions) is cut where it is met. Ties in the chain pointer go to the
smaller name, so the result is the same on every run.

  #math_rank "out.tsv" "summary.json" [names…]
writes one line per place (name, rank, next place on a longest chain) and a summary with the given names' chains.

  #place_modules "out.tsv"
writes each place's module (the districts of the map) and what it rests on directly beyond the three standard
axioms: `sorry` or another axiom (FLT's `knownin1980s`), comma-separated, empty when nothing.

  #place_edges "out.tsv" [names…]
writes the contracted "stands on" graph: one line per place, the place and then every place it stands on directly
(through plumbing, never through ground), tab-separated. With names: only their closure; without: every place.
-/
import Mathlib

open Lean Elab Command

namespace MathRank

def logicHeads : List String :=
  ["Eq", "HEq", "Iff", "And", "Or", "Not", "Exists", "True", "False", "Classical", "PUnit", "Unit", "Decidable", "Lean",
   -- programming infrastructure of the core library: data, not mathematics
   "Array", "List", "String", "Char", "Option", "Std", "IO", "EStateM", "ByteArray", "Substring", "UInt8", "UInt16",
   "UInt32", "UInt64", "USize", "Float", "Except", "ExceptT", "StateT", "ReaderT", "Id", "Task", "Thunk", "Mathlib", "Aesop",
   "Batteries", "Qq", "ProofWidgets", "Plausible", "ImportGraph", "LeanSearchClient", "Init",
   -- this file's own definitions
   "MathRank"]
/-- Heads of the core library's data types that Mathlib also uses for mathematics of its own (28.11.2026): a name
under one of these heads is ground only when it is not declared in a Mathlib module. Mathlib's `List.Perm`, `List.Vector`,
`Option`, `PUnit` and `Unit` lemmas (about 3,400 declarations) and its `Char.card_pow_card` (characteristic, GaussSum)
are places; the core library's own `List`, `Array`, `Char` … stay ground. -/
def mathlibDataHeads : List String := ["List", "Option", "PUnit", "Unit", "Array", "Char"]

def declaredInMathlib (env : Environment) (n : Name) : Bool :=
  match env.getModuleIdxFor? n with
  | some i => (env.header.moduleNames[i.toNat]?.getD .anonymous).toString.startsWith "Mathlib."
  | none => false

def logicNames : List String :=
  ["propext", "Quot.sound", "Quot", "Quot.mk", "Quot.lift", "Quot.ind", "congrArg", "congrFun", "congrFun'", "congr", "id",
   "outParam", "optParam", "autoParam", "semiOutParam", "eq_true", "of_eq_true", "iff_self", "true_and", "and_true", "absurd",
   "rfl", "trivial", "eq_self", "of_eq_false", "eq_false", "ne_eq", "not_false_eq_true", "Nat", "String", "Char", "List",
   "Array", "Option", "Prop", "Function.comp", "cast", "Subsingleton.elim", "proof_irrel", "Bool", "Ne", "PProd", "Prod",
   "Sigma", "PSigma", "Subtype", "Sum", "PSum", "Inhabited", "Nonempty", "Empty", "PEmpty", "ULift", "PLift", "Fin", "UInt64"]
def notationNames : List String :=
  ["LE", "LT", "GE", "GT", "Membership", "Max", "Min", "SupSet", "InfSet", "HasSubset", "HasSSubset", "Compl", "HAdd",
   "HMul", "HSub", "HDiv", "HPow", "HMod", "Add", "Mul", "Sub", "Div", "Mod", "Neg", "Inv", "Zero", "One", "OfNat",
   "Singleton", "Insert", "EmptyCollection", "Union", "Inter", "SDiff", "Dist", "Norm", "NNNorm", "SMul", "HSMul", "VAdd",
   "HVAdd", "Max", "Top", "Bot", "Pow", "NatCast", "IntCast", "RatCast", "HAnd", "HOr", "HXor", "AndOp", "OrOp", "Xor",
   "Append", "HAppend", "Dvd", "Membership.mem", "LE.le", "LT.lt", "GE.ge", "GT.gt", "BEq", "DecidableEq", "Hashable", "Repr", "ToString"]
def memberShort : List String :=
  ["mk", "rec", "recOn", "casesOn", "brecOn", "binductionOn", "below", "ibelow", "noConfusion", "noConfusionType", "ofPred",
   "injEq", "inj", "sizeOf_spec", "mk.injEq", "mk.inj", "mk.sizeOf_spec", "ctorIdx", "toCtorIdx"]
def autoPrefixes : List String := ["match_", "proof_", "eq_", "_", "sizeOf", "instDecidableEq", "unfold", "fun_"]

inductive Role where
  | ground | plumbing | place
  | member (owner : Name)
  deriving BEq, Inhabited

def shortStr : Name → String
  | .str _ s => s
  | .num _ k => toString k
  | .anonymous => ""

def firstStr (n : Name) : String := match n.components with
  | c :: _ => c.toString
  | [] => ""

def classify (env : Environment) (n : Name) (ci : ConstantInfo) : Role := Id.run do
  let s := n.toString
  let sh := shortStr n
  let own := n.getPrefix
  if n.isInternal || (match n with | .num .. => true | _ => false) then return .plumbing
  if logicNames.contains s then return .ground
  if logicHeads.contains (firstStr n) &&
      !(mathlibDataHeads.contains (firstStr n) && declaredInMathlib env n) then return .ground
  if notationNames.contains s || notationNames.contains own.toString then return .plumbing
  if autoPrefixes.any (sh.startsWith ·) || ["go", "loop", "aux", "impl", "spec"].contains sh then return .plumbing
  if sh.startsWith "inst" || (s.splitOn ".inst").length > 1 then return .plumbing
  if sh.startsWith "to" && sh.length > 2 && (sh.toList.getD 2 ' ').isUpper then return .plumbing
  let ctorOrRec := match ci with | .ctorInfo _ => true | .recInfo _ => true | _ => false
  if ctorOrRec || memberShort.contains sh || (env.getProjectionFnInfo? n).isSome then
    return if env.contains own then .member own else .plumbing
  return .place

structure State where
  roles : Std.HashMap Name Role := {}
  rank : Std.HashMap Name (Int × Name) := {}     -- place → (rank, next place on a longest chain)
  pval : Std.HashMap Name (Int × Name) := {}     -- plumbing → (best rank reachable, that place)
  busy : Std.HashSet Name := {}
  members : Std.HashMap Name (Array Name) := {}
  reach : Std.HashMap Name (Array Name) := {}   -- plumbing → the places it reaches through plumbing only

abbrev M := StateT State IO

def roleOf (env : Environment) (n : Name) : M Role := do
  if let some r := (← get).roles[n]? then return r
  let r := match env.find? n with
    | some ci => classify env n ci
    | none => Role.ground
  -- a member whose owner is not a place is plumbing
  let r ← match r with
    | .member o => do
        let ro := match env.find? o with | some co => classify env o co | none => Role.ground
        pure (if ro == Role.place then r else Role.plumbing)
    | _ => pure r
  modify fun st => { st with roles := st.roles.insert n r }
  return r

/-- The place a constant belongs to, if any. -/
def placeOf (env : Environment) (n : Name) : M (Option Name) := do
  match ← roleOf env n with
  | .place => return some n
  | .member o => return some o
  | _ => return none

def usedOf (env : Environment) (n : Name) : List Name :=
  match env.find? n with
  | some ci => ci.getUsedConstantsAsSet.toList
  | none => []

/-- Inputs of a node: for a place, everything its group uses outside the group; for plumbing, what it uses. -/
def inputs (env : Environment) (n : Name) (isPlace : Bool) : M (List Name) := do
  if !isPlace then return usedOf env n
  let group := #[n] ++ ((← get).members[n]?.getD #[])
  let mut out : List Name := []
  for g in group do
    for c in usedOf env g do
      if c != n then
        match ← placeOf env c with
        | some q => if q != n then out := c :: out
        | none => out := c :: out
  return out

/-- What an input contributes: (rank, place) or none. Also reports whether it still needs computing. -/
def contrib (env : Environment) (c : Name) : M (Option (Int × Name) × Option (Name × Bool)) := do
  let st ← get
  match ← placeOf env c with
  | some q =>
      match st.rank[q]? with
      | some (r, _) => return (some (r, q), none)
      | none => return (none, if st.busy.contains q then none else some (q, true))
  | none =>
      match ← roleOf env c with
      | .plumbing =>
          match st.pval[c]? with
          | some v => return (if v.1 < 0 then none else some v, none)
          | none => return (none, if st.busy.contains c then none else some (c, false))
      | _ => return (none, none)

def better (a b : Int × Name) : Bool := a.1 > b.1 || (a.1 == b.1 && Name.lt a.2 b.2)

def solve (env : Environment) (start : Name) : M Unit := do
  let mut stack : Array (Name × Bool × Bool) := #[(start, true, false)]   -- (node, isPlace, expanded)
  while h : stack.size > 0 do
    let (k, isPlace, expanded) := stack.back
    stack := stack.pop
    let st ← get
    let done := if isPlace then st.rank.contains k else st.pval.contains k
    if done then continue
    if !expanded then
      if st.busy.contains k then continue
      modify fun st => { st with busy := st.busy.insert k }
      stack := stack.push (k, isPlace, true)
      for c in ← inputs env k isPlace do
        let (_, need) ← contrib env c
        if let some (d, dp) := need then stack := stack.push (d, dp, false)
    else
      let mut best : Int × Name := (-1, .anonymous)
      for c in ← inputs env k isPlace do
        let (v, _) ← contrib env c
        if let some v := v then
          if better v best then best := v
      if isPlace then
        modify fun st => { st with rank := st.rank.insert k (best.1 + 1, best.2), busy := st.busy.erase k }
      else
        modify fun st => { st with pval := st.pval.insert k best, busy := st.busy.erase k }

def chainOf (st : State) (n : Name) : List Name := Id.run do
  let mut out := [n]
  let mut cur := n
  for _ in [0:100000] do
    match st.rank[cur]? with
    | some (_, nxt) => if nxt.isAnonymous then break else out := out ++ [nxt]; cur := nxt
    | none => break
  return out

def runRank (tsvPath summaryPath : String) (names : List Name) (all : Bool) : CommandElabM Unit := do
  let env ← getEnv
  let t0 ← IO.monoMsNow
  let consts := env.constants.toList
  let job : M (Nat × Nat × Nat × Nat) := do
    -- members by owner, and roles
    for (n, _) in consts do
      if let .member o ← roleOf env n then
        modify fun st => { st with members := st.members.insert o ((st.members[o]?.getD #[]).push n) }
    let mut g := 0; let mut p := 0; let mut pl := 0; let mut m := 0
    for (n, _) in consts do
      match ← roleOf env n with
      | .ground => g := g + 1
      | .plumbing => pl := pl + 1
      | .member _ => m := m + 1
      | .place => p := p + 1; if all then solve env n
    if !all then
      for n in names do
        if (← placeOf env n).isSome then solve env ((← placeOf env n).getD n)
    return (g, p, pl, m)
  let ((g, p, pl, m), st) ← (job.run {} : IO _)
  let t1 ← IO.monoMsNow
  -- one line per place
  let h ← IO.FS.Handle.mk tsvPath .write
  let mut hist : Std.HashMap Int Nat := {}
  let mut maxR : Int := 0
  for (n, (r, nxt)) in st.rank.toList do
    h.putStrLn s!"{n}\t{r}\t{nxt}"
    hist := hist.insert r ((hist[r]?.getD 0) + 1)
    if r > maxR then maxR := r
  let deepest := (st.rank.toList.filter (fun (_, (r, _)) => r ≥ maxR - 2)).map (fun (n, (r, _)) => Json.arr #[toJson n.toString, toJson r])
  let asked := names.map fun n =>
    match st.rank[n]? with
    | some (r, _) => Json.mkObj [("name", toJson n.toString), ("rank", toJson r),
        ("chain", toJson ((chainOf st n).map (·.toString)))]
    | none => Json.mkObj [("name", toJson n.toString), ("rank", Json.null),
        ("role", toJson (match st.roles[n]? with
          | some .ground => "ground" | some .plumbing => "plumbing" | some (.member o) => s!"member of {o}"
          | some .place => "place" | none => "unknown"))]
  let histJ := (hist.toList.toArray.qsort (fun a b => a.1 < b.1)).map (fun (r, c) => Json.arr #[toJson r, toJson c])
  let doc := Json.mkObj [("lean", toJson Lean.versionString), ("constants", toJson consts.length),
    ("ground", toJson g), ("places", toJson p), ("plumbing", toJson pl), ("members", toJson m),
    ("max_rank", toJson maxR), ("seconds", toJson ((t1 - t0) / 1000)), ("histogram", Json.arr histJ),
    ("deepest", Json.arr deepest.toArray), ("asked", Json.arr asked.toArray)]
  IO.FS.writeFile summaryPath (doc.pretty ++ "\n")
  logInfo m!"{consts.length} constants: {p} places, {pl} plumbing, {m} members, {g} ground; ranked {st.rank.size}; max rank {maxR}; {(t1 - t0) / 1000} s"

/-- Rank every place in the environment. -/
elab "#math_rank " tsv:str summary:str names:ident* : command =>
  runRank tsv.getString summary.getString (names.toList.map (·.getId)) true

/-- Rank only what the given names stand on (their whole closure, down to the ground). -/
elab "#math_rank_of " tsv:str summary:str names:ident* : command =>
  runRank tsv.getString summary.getString (names.toList.map (·.getId)) false

/-- Places reachable from a plumbing node through plumbing only (memoised; a plumbing cycle is cut where it is met). -/
def plumbReach (env : Environment) (start : Name) : M (Array Name) := do
  if let some r := (← get).reach[start]? then return r
  let mut stack : Array (Name × Bool) := #[(start, false)]
  while h : stack.size > 0 do
    let (k, expanded) := stack.back
    stack := stack.pop
    if (← get).reach.contains k then continue
    if !expanded then
      if (← get).busy.contains k then continue
      modify fun st => { st with busy := st.busy.insert k }
      stack := stack.push (k, true)
      for c in usedOf env k do
        if (← placeOf env c).isNone && (← roleOf env c) == .plumbing then
          let st ← get
          if !st.reach.contains c && !st.busy.contains c then stack := stack.push (c, false)
    else
      let mut out : Std.HashSet Name := {}
      for c in usedOf env k do
        match ← placeOf env c with
        | some q => out := out.insert q
        | none =>
          if (← roleOf env c) == .plumbing then
            for q in (← get).reach[c]?.getD #[] do out := out.insert q
      modify fun st => { st with reach := st.reach.insert k out.toArray, busy := st.busy.erase k }
  return (← get).reach[start]?.getD #[]

/-- The places a place stands on directly: what it and its members use, with plumbing contracted. -/
def placeEdges (env : Environment) (p : Name) : M (Array Name) := do
  let group := #[p] ++ ((← get).members[p]?.getD #[])
  let mut out : Std.HashSet Name := {}
  for g in group do
    for c in usedOf env g do
      match ← placeOf env c with
      | some q => if q != p then out := out.insert q
      | none =>
        if (← roleOf env c) == .plumbing then
          for q in ← plumbReach env c do
            if q != p then out := out.insert q
  return out.toArray

def runEdges (path : String) (names : List Name) : CommandElabM Unit := do
  let env ← getEnv
  let t0 ← IO.monoMsNow
  let consts := env.constants.toList
  let h ← IO.FS.Handle.mk path .write
  let job : M (Nat × Nat) := do
    for (n, _) in consts do
      if let .member o ← roleOf env n then
        modify fun st => { st with members := st.members.insert o ((st.members[o]?.getD #[]).push n) }
    let mut todo : Array Name := #[]
    if names.isEmpty then
      for (n, _) in consts do
        if (← roleOf env n) == .place then todo := todo.push n
    else
      for n in names do
        if let some q ← placeOf env n then todo := todo.push q
    let mut seen : Std.HashSet Name := {}
    let mut nv := 0; let mut ne := 0
    while hh : todo.size > 0 do
      let p := todo.back
      todo := todo.pop
      if seen.contains p then continue
      seen := seen.insert p
      let es ← placeEdges env p
      h.putStrLn (String.intercalate "\t" (p.toString :: (es.toList.map (·.toString))))
      nv := nv + 1; ne := ne + es.size
      if !names.isEmpty then
        for q in es do
          if !seen.contains q then todo := todo.push q
    return (nv, ne)
  let ((nv, ne), _) ← (job.run {} : IO _)
  let t1 ← IO.monoMsNow
  logInfo m!"{nv} places, {ne} edges (stands on, plumbing contracted); {(t1 - t0) / 1000} s"

/-- The contracted graph of the given names' closure, or of every place when no name is given. -/
elab "#place_edges " path:str names:ident* : command =>
  runEdges path.getString (names.toList.map (·.getId))

/-- One line per place: its name, the module that declares it (districts of the map), and what it rests on directly
beyond the three standard axioms (`sorry`, or another axiom such as FLT's `knownin1980s`), comma-separated. -/
elab "#place_modules " path:str : command => do
  let env ← getEnv
  let h ← IO.FS.Handle.mk path.getString .write
  let job : M Nat := do
    for (n, _) in env.constants.toList do
      if let .member o ← roleOf env n then
        modify fun st => { st with members := st.members.insert o ((st.members[o]?.getD #[]).push n) }
    let mut k := 0
    for (n, _) in env.constants.toList do
      if (← roleOf env n) == .place then
        let m := match env.getModuleIdxFor? n with
          | some i => (env.header.moduleNames[i.toNat]?.getD .anonymous).toString
          | none => "(this file)"
        let group := #[n] ++ ((← get).members[n]?.getD #[])
        let mut flags : Array String := #[]
        for g in group do
          for c in usedOf env g do
            let isAxiom := match env.find? c with | some (.axiomInfo _) => true | _ => false
            if c == ``sorryAx then
              if !flags.contains "sorry" then flags := flags.push "sorry"
            else if isAxiom && !([``propext, ``Quot.sound, ``Classical.choice].contains c) then
              let f := s!"axiom:{c}"
              if !flags.contains f then flags := flags.push f
        h.putStrLn s!"{n}\t{m}\t{String.intercalate "," flags.toList}"
        k := k + 1
    return k
  let (k, _) ← (job.run {} : IO _)
  logInfo m!"{k} places with their modules"

end MathRank

set_option maxHeartbeats 0 in
#math_rank "rank/mathlib.tsv" "rank/mathlib.json" intermediate_value_Icc isPreconnected_Icc irrational_sqrt_two Nat.exists_infinite_primes Function.cantor_surjective Finset.sum_range_id_mul_two ZMod.wilsons_lemma Cardinal.not_countable_real Complex.exists_root legendreSym.quadratic_reciprocity Nat.Prime.two_le zorn_le Real.pi_gt_three

set_option maxHeartbeats 0 in
#place_edges "rank/mathlib-edges.tsv"

/-
Tail: statement keys for routes (MR-0005; world/routes.py). It stands *after* the commands above on purpose: the
summary JSON counts every constant in the environment, so definitions placed in the head would change
`rank/ivt-world.json` ("constants", "ground"). Copied as it is to the end of MathRankAll.lean.

  #statement_keys "out.tsv"
writes one line per place that is a theorem whose statement hash is shared with another theorem (singletons cannot form
a route group and are not printed): name, `ci.type.hash`, the statement printed on one line (every binder
renamed `x_<depth>`, so the text too is the same up to renaming of bound variables; cut at 300 characters), the
module, and the module's index in Lean's import order (a module comes after everything it imports). `Expr.hash`
ignores binder names but not universe names, so `u` against `u_1` is a different key.
-/
namespace MathRank

/-- Every binder renamed to `x_<depth>`: printing is then the same up to renaming of bound variables. -/
partial def canonBinders (d : Nat) : Expr → Expr
  | .forallE _ t b bi => .forallE (Name.mkSimple s!"x_{d}") (canonBinders d t) (canonBinders (d + 1) b) bi
  | .lam _ t b bi => .lam (Name.mkSimple s!"x_{d}") (canonBinders d t) (canonBinders (d + 1) b) bi
  | .letE _ t v b nd => .letE (Name.mkSimple s!"x_{d}") (canonBinders d t) (canonBinders d v) (canonBinders (d + 1) b) nd
  | .app f a => .app (canonBinders d f) (canonBinders d a)
  | .mdata m b => .mdata m (canonBinders d b)
  | .proj s i b => .proj s i (canonBinders d b)
  | e => e

/-- Whitespace runs (newlines, tabs) collapsed to one space; at most `cut` characters. -/
def oneLine (s : String) (cut : Nat) : String := Id.run do
  let mut out := ""
  let mut k := 0
  let mut sp := false
  for c in s.toList do
    if k ≥ cut then break
    if c == ' ' || c == '\n' || c == '\t' || c == '\r' then
      if !sp && k > 0 then
        out := out.push ' '
        k := k + 1
      sp := true
    else
      out := out.push c
      k := k + 1
      sp := false
  return out

def ppLine (e : Expr) : MetaM String := do
  try
    let f ← Meta.ppExpr e
    return f.pretty 100000
  catch _ =>
    return toString e

/-- One line per theorem that is a place: name, statement hash, statement, module, module index. -/
elab "#statement_keys " path:str : command => do
  let env ← getEnv
  let t0 ← IO.monoMsNow
  let h ← IO.FS.Handle.mk path.getString .write
  let job : M (Array Name) := do
    let mut out : Array Name := #[]
    for (n, ci) in env.constants.toList do
      if let .thmInfo _ := ci then
        if (← roleOf env n) == .place then out := out.push n
    return out
  let (all, _) ← (job.run {} : IO _)
  -- Only a statement shared by two or more theorems can form a route group, so only those are printed: printing all
  -- ~200k statements took more than 50 minutes (integration, 22.11), printing the shared ones takes a fraction.
  let mut count : Std.HashMap UInt64 Nat := {}
  for n in all do
    if let some ci := env.find? n then
      count := count.insert ci.type.hash ((count[ci.type.hash]?.getD 0) + 1)
  let todo := all.filter fun n => match env.find? n with
    | some ci => (count[ci.type.hash]?.getD 0) ≥ 2
    | none => false
  logInfo m!"{all.size} theorems; {todo.size} share a statement hash with another"
  let k : Nat ← liftTermElabM do
    let mut k : Nat := 0
    for n in todo do
      if let some ci := env.find? n then
        let (m, mi) := match env.getModuleIdxFor? n with
          | some i => ((env.header.moduleNames[i.toNat]?.getD .anonymous).toString, i.toNat)
          | none => ("(this file)", env.header.moduleNames.size)
        let s ← ppLine (canonBinders 0 ci.type)
        h.putStrLn s!"{n}\t{ci.type.hash}\t{oneLine s 300}\t{m}\t{mi}"
        k := k + 1
    return k
  let t1 ← IO.monoMsNow
  logInfo m!"{k} theorems with their statement keys; {(t1 - t0) / 1000} s"

end MathRank

set_option maxHeartbeats 0 in
#statement_keys "rank/mathlib-keys.tsv"
