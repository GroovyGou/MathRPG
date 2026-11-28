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

  #place_modules "out.tsv" [names…]
writes each place's module (the districts of the map), what it rests on directly beyond the three standard
axioms (`sorry`, `native_decide`, `trustCompiler` or another axiom such as FLT's `knownin1980s`, comma-separated,
empty when nothing) and, fourth, its transitive axioms (what `#print axioms` lists, comma-separated, sorted).
With names: only those places' lines (MR-0010, world/trust.py).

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
  -- transitive axioms (#place_modules' fourth column): the memo, and Tarjan's bookkeeping for cycles
  ax : Std.HashMap Name (Array String) := {}
  tIndex : Std.HashMap Name Nat := {}
  tLow : Std.HashMap Name Nat := {}
  tOn : Std.HashSet Name := {}
  tStack : Array Name := #[]
  tNext : Nat := 0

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

/-- The only axioms that count as land (records/design/mathrpg/raid-and-entry.md §2.2). Everything else is
scaffolding: `sorryAx`, `Lean.ofReduceBool` (`native_decide`), `Lean.trustCompiler`, project axioms. -/
def landAxioms : List Name := [``propext, ``Quot.sound, ``Classical.choice]

/-- The label of a scaffolding axiom in `#place_modules`' third column. -/
def flagOf (c : Name) : String :=
  if c == ``sorryAx then "sorry"
  else if c == `Lean.ofReduceBool || c == `Lean.ofReduceNat then "native_decide"
  else if c == `Lean.trustCompiler then "trustCompiler"
  else s!"axiom:{c}"

def isAxiomConst (env : Environment) (c : Name) : Bool :=
  match env.find? c with
  | some (.axiomInfo _) => true
  | _ => false

/-- What Lean's `collectAxioms` visits from one constant (Lean.CollectAxioms.collect): the type and the value; for
an inductive type also its constructors; for a constructor or recursor only the type; nothing for an axiom. -/
def axiomDeps (env : Environment) (c : Name) : Array Name :=
  match env.find? c with
  | some (.defnInfo v) => v.type.getUsedConstants ++ v.value.getUsedConstants
  | some (.thmInfo v) => v.type.getUsedConstants ++ v.value.getUsedConstants
  | some (.opaqueInfo v) => v.type.getUsedConstants ++ v.value.getUsedConstants
  | some (.ctorInfo v) => v.type.getUsedConstants
  | some (.recInfo v) => v.type.getUsedConstants
  | some (.inductInfo v) => v.type.getUsedConstants ++ v.ctors.toArray
  | _ => #[]

def axVisit (env : Environment) (w : Name) (frames : Array (Name × Array Name × Nat)) :
    M (Array (Name × Array Name × Nat)) := do
  -- fields on their own lines: a continued field list must start at or right of the first field's column
  modify fun st => { st with
    tIndex := st.tIndex.insert w st.tNext, tLow := st.tLow.insert w st.tNext,
    tNext := st.tNext + 1, tStack := st.tStack.push w, tOn := st.tOn.insert w }
  return frames.push (w, axiomDeps env w, 0)

/-- The transitive axioms of one constant, sorted: the same set as `collectAxioms`, but memoised over the whole
constant graph, so a pass over every place visits each constant once (calling `collectAxioms` per place re-walks
the shared closure every time and is far too slow for 290,000 places). Cycles (mutual inductives, unsafe recursion)
are strongly connected components (Tarjan, iterative): every member gets the component's union. -/
def axiomsOf (env : Environment) (root : Name) : M (Array String) := do
  if let some r := (← get).ax[root]? then return r
  let mut frames ← axVisit env root #[]
  while h : frames.size > 0 do
    let (v, deps, i) := frames.back
    if hi : i < deps.size then
      frames := frames.pop.push (v, deps, i + 1)
      let w := deps[i]
      let st ← get
      if st.ax.contains w then continue
      match st.tIndex[w]? with
      | some iw =>
        if st.tOn.contains w && decide (iw < st.tLow[v]?.getD 0) then
          modify fun st => { st with tLow := st.tLow.insert v iw }
      | none =>
        frames ← axVisit env w frames
    else
      frames := frames.pop
      let st ← get
      if st.tLow[v]?.getD 0 == st.tIndex[v]?.getD 0 then
        -- v is the root of a component: pop the component, give every member the same axioms
        let mut comp : Array Name := #[]
        let mut stk := st.tStack
        while h2 : stk.size > 0 do
          let x := stk.back
          stk := stk.pop
          comp := comp.push x
          if x == v then break
        let mut inComp : Std.HashSet Name := {}
        for x in comp do
          inComp := inComp.insert x
        let mut acc : Std.HashSet String := {}
        for x in comp do
          if isAxiomConst env x then acc := acc.insert x.toString
          for d in axiomDeps env x do
            if !inComp.contains d then
              for a in st.ax[d]?.getD #[] do
                acc := acc.insert a
        let res := acc.toArray.qsort (· < ·)
        let mut onStk := st.tOn
        let mut memo := st.ax
        for x in comp do
          onStk := onStk.erase x
          memo := memo.insert x res
        modify fun st => { st with tStack := stk, tOn := onStk, ax := memo }
      if let some (u, _, _) := frames.back? then
        let st ← get
        let lv := st.tLow[v]?.getD 0
        if lv < st.tLow[u]?.getD 0 then
          modify fun st => { st with tLow := st.tLow.insert u lv }
  return (← get).ax[root]?.getD #[]

/-- One line per place: its name, the module that declares it (districts of the map), what it rests on directly
beyond the three standard axioms (`sorry`, `native_decide`, `trustCompiler`, or another axiom such as FLT's
`knownin1980s`), comma-separated, and its transitive axioms (`#print axioms`), comma-separated and sorted.
With names: only the lines of those places. -/
elab "#place_modules " path:str names:ident* : command => do
  let env ← getEnv
  let t0 ← IO.monoMsNow
  let h ← IO.FS.Handle.mk path.getString .write
  let asked : List Name := names.toList.map (·.getId)
  let job : M (Nat × Nat) := do
    for (n, _) in env.constants.toList do
      if let .member o ← roleOf env n then
        modify fun st => { st with members := st.members.insert o ((st.members[o]?.getD #[]).push n) }
    let todo : List Name := if asked.isEmpty then env.constants.toList.map (·.1) else asked
    let mut k := 0
    let mut scaffold := 0
    for n in todo do
      if (← roleOf env n) == .place then
        let m := match env.getModuleIdxFor? n with
          | some i => (env.header.moduleNames[i.toNat]?.getD .anonymous).toString
          | none => "(this file)"
        let group := #[n] ++ ((← get).members[n]?.getD #[])
        let mut flags : Array String := #[]
        for g in group do
          for c in usedOf env g do
            if isAxiomConst env c && !(landAxioms.contains c) then
              let f := flagOf c
              if !flags.contains f then flags := flags.push f
        let ax ← axiomsOf env n
        if ax.any (fun a => !(["propext", "Quot.sound", "Classical.choice"].contains a)) then scaffold := scaffold + 1
        h.putStrLn s!"{n}\t{m}\t{String.intercalate "," flags.toList}\t{String.intercalate "," ax.toList}"
        k := k + 1
    return (k, scaffold)
  let ((k, scaffold), _) ← (job.run {} : IO _)
  let t1 ← IO.monoMsNow
  logInfo m!"{k} places with their modules; {scaffold} with an axiom beyond the three; {(t1 - t0) / 1000} s"

end MathRank

set_option maxHeartbeats 0 in
#math_rank_of "rank/ivt-world.tsv" "rank/ivt-world.json" intermediate_value_Icc

set_option maxHeartbeats 0 in
#place_edges "rank/ivt-world-edges.tsv" intermediate_value_Icc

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

/-
Tail: place texts (MR-0016; world/place_texts.py). After everything else for the same reason as the statement keys:
nothing above changes, so ranks and exports stay as they are. Self-contained apart from the head's roles, so
world/place_texts.py can run it as MathRank.lean's head plus this block.

  #place_texts "dir" [names…]
writes, for every place (or only the given names' places), Mathlib's docstring as written (`null` when there is
none), the statement (`ppExpr` of the type with Lean's default options: universe levels and implicit binders as Lean
shows them) and the declaring module (`null` for this file) into `dir/<k>.json`, where `k` is the first two hex
digits of the name's FNV-1a 32-bit hash over its UTF-8 bytes (`Name.toString`), so 256 shards. A shard is one JSON
object, one place per line, sorted by name, UTF-8 with LF: the same bytes on every run.

  #place_texts_part "dir" lo hi
the same for every place, but only the shards lo..hi (0..255, inclusive), so a full export can be split into runs
of a few minutes. Every shard in the range is written, `{}` when it is empty.
-/
namespace MathRank

/-- FNV-1a, 32 bits, over the UTF-8 bytes: easy to repeat in Python and JavaScript. -/
def fnv1a32 (s : String) : UInt32 :=
  s.toUTF8.foldl (fun h b => (h ^^^ b.toUInt32) * 16777619) 2166136261

def hex2 (k : Nat) : String :=
  let d := "0123456789abcdef".toList
  String.mk [d.getD (k / 16 % 16) '0', d.getD (k % 16) '0']

def shardOf (n : Name) : Nat := (fnv1a32 n.toString >>> 24).toNat

def textStatement (e : Expr) : MetaM String := do
  try
    return toString (← Meta.ppExpr e)
  catch _ =>
    return toString e

/-- The extra fields of one place's entry: `roundTrip` and `statementExplicit` (MR-0018, `#statement_round_trip`);
none by default. Set by the round-trip tail below, which runs after this one. -/
abbrev Extra := Name → ConstantInfo → String → TermElabM (List (String × Json))

/-- Write the texts of `todo` (places) into their shards; with `range`, every shard in it, `{}` when empty. -/
def writeTexts (dir : String) (todo : Array Name) (range : Option (Nat × Nat))
    (extra : Extra := fun _ _ _ => pure []) : CommandElabM Nat := do
  let env ← getEnv
  IO.FS.createDirAll dir
  let mut byShard : Std.HashMap Nat (Array Name) := {}
  for n in todo do
    let k := shardOf n
    byShard := byShard.insert k ((byShard[k]?.getD #[]).push n)
  let shards : List Nat := match range with
    | some (lo, hi) => (List.range (hi + 1)).filter (· ≥ lo)
    | none => (byShard.toList.map (·.1)).toArray.qsort (· < ·) |>.toList
  let mut k := 0
  for s in shards do
    let names := (byShard[s]?.getD #[]).qsort (fun a b => a.toString < b.toString)
    let lines : Array String ← liftTermElabM do
      let mut out : Array String := #[]
      for n in names do
        if let some ci := env.find? n then
          let doc ← findDocString? env n
          let stmt ← textStatement ci.type
          let m : Json := match env.getModuleIdxFor? n with
            | some i => toJson (env.header.moduleNames[i.toNat]?.getD .anonymous).toString
            | none => Json.null
          let more ← extra n ci stmt
          let v := Json.mkObj ([("doc", match doc with | some d => toJson d | none => Json.null),
            ("statement", toJson stmt), ("module", m)] ++ more)
          out := out.push s!"{(toJson n.toString).compress}:{v.compress}"
      return out
    let body := if lines.isEmpty then "{}\n" else "{\n" ++ String.intercalate ",\n" lines.toList ++ "\n}\n"
    IO.FS.writeFile s!"{dir}/{hex2 s}.json" body
    k := k + lines.size
  return k

def placesIn (env : Environment) (names : List Name) (range : Option (Nat × Nat)) : IO (Array Name) := do
  let job : M (Array Name) := do
    let mut out : Array Name := #[]
    if names.isEmpty then
      for (n, _) in env.constants.toList do
        let inRange := match range with
          | some (lo, hi) => let s := shardOf n; lo ≤ s && s ≤ hi
          | none => true
        if inRange && (← roleOf env n) == .place then out := out.push n
    else
      for n in names do
        if let some q ← placeOf env n then
          if !out.contains q then out := out.push q
    return out
  let (r, _) ← job.run {}
  return r

/-- Docstring, statement and module of every place (or of the given names' places), in 256 hashed shards. -/
elab "#place_texts " dir:str names:ident* : command => do
  let t0 ← IO.monoMsNow
  let todo ← placesIn (← getEnv) (names.toList.map (·.getId)) none
  let k ← writeTexts dir.getString todo none
  let t1 ← IO.monoMsNow
  logInfo m!"place texts: {k} places; {t1 - t0} ms"

/-- `#place_texts` for every place in the shards lo..hi only. -/
elab "#place_texts_part " dir:str lo:num hi:num : command => do
  let t0 ← IO.monoMsNow
  let range := (lo.getNat, min hi.getNat 255)
  let todo ← placesIn (← getEnv) [] (some range)
  let k ← writeTexts dir.getString todo (some range)
  let t1 ← IO.monoMsNow
  logInfo m!"place texts: {k} places; {t1 - t0} ms"

end MathRank

/-
Tail: statement round trip (MR-0018; world/place_texts.py `round-trip`). After the place texts, which it extends;
nothing above runs differently, so ranks and exports stay as they are.

The statement in a shard is Lean's pretty print of the type: a view that hides implicit and instance arguments,
coercions, proofs and deep terms (`⋯`). This checks the view against the kernel's term. For every place:
  1. print the type with the default options (exactly the shard's `statement`);
  2. parse that text as a term and elaborate it as a type, in the scope the printer used (the command's namespace and
     `open`s, i.e. the runner's root namespace with `open Lean Elab Command`; the printer writes names relative to that
     scope, never relative to the place's own namespace, so the place's source `open`s are not needed and could not be
     recovered from the .olean anyway), with the place's universe names, no error recovery (`sorry`), no
     metavariable left, and a budget of `rtHeartbeats` per text;
  3. compare the result with the place's type, after the outer binders' kinds (explicit, implicit, instance) agree:
     `syntactic` (equal up to bound-variable names), `instances` (equal except instance arguments, which must be
     definitionally equal unfolding instances only), `reducible` (`isDefEq` with reducible transparency);
  3a. (MR-0021) if the text leaves metavariables, the same text against the sort of the type (`+sort`), then the
     `pp.analyze` print (`+analyze`, kept as `statementAnalyzed`), each compared as in 3; see `recoverMVars`;
  4. if that fails, print again with `pp.explicit`, `pp.coercions.types` and `pp.proofs.withType` (under the same
     budget), and round-trip that text the same way, except that an omitted proof `(⋯ : P)` is read as a hole
     `(_ : P)`: P is still fixed by the text, and which proof fills it does not change the statement (proof
     irrelevance). Only such proof holes may stay open after elaboration, and only the comparison may fill them; the
     check is then reported as `<check>+proof-holes`. (`pp.proofs` and `pp.deepTerms` were tried as well: printing a
     proof term expands its shared subterms, and on Mathlib some prints ran for more than 25 minutes.)
A text with a bare `⋯` is never parsed: it is `truncated`. Outcome: `ok` (the default text round-trips), `explicit`
(only the explicit text does) or `failed`, with the reason of the default text (and of the explicit one when failed).

  #statement_round_trip "dir" "tally.tsv" [names…]
  #statement_round_trip_part "dir" "tally.tsv" lo hi
are `#place_texts` / `#place_texts_part` whose entries also carry `roundTrip` ({outcome, check | reason,
explicitReason, explicitLength}) and, when not `ok`, `statementExplicit` (only when it has at most `explicitCap`
characters, see there). `tally.tsv` gets one line per place, flushed at once: name, kind, outcome, check, reason,
explicit reason, explicit length (0 when ok). The last message is
`round trip: N places; ok A, explicit B, failed C; T ms`.

  #statement_round_trip_text "out.tsv" "text" name
round-trips one given text against `name`'s type and writes `outcome\tcheck-or-reason` (for tests: a text must not
compare equal to a different term).
-/
namespace MathRank

/-- Everything the default print hides, shown (proofs stay `(⋯ : P)`). -/
def explicitOpts (o : Options) : Options :=
  o |>.setBool `pp.explicit true |>.setBool `pp.coercions.types true |>.setBool `pp.proofs.withType true

/-- Budget per text, in Lean's `maxHeartbeats` units (Lean's default for a declaration). -/
def rtHeartbeats : Nat := 200000

partial def stripMData : Expr → Expr
  | .mdata _ b => stripMData b
  | .forallE n t b bi => .forallE n (stripMData t) (stripMData b) bi
  | .lam n t b bi => .lam n (stripMData t) (stripMData b) bi
  | .letE n t v b nd => .letE n (stripMData t) (stripMData v) (stripMData b) nd
  | .app f a => .app (stripMData f) (stripMData a)
  | .proj s i b => .proj s i (stripMData b)
  | e => e

/-- Binder kinds of the outer `∀` spine: `{x}`, `(x)` and `[x]` say different things to a reader. -/
def spineInfos : Expr → List BinderInfo
  | .forallE _ _ b bi => bi :: spineInfos b
  | _ => []

open Meta in
/-- Structural equality up to bound-variable names; with `inst`, an argument in an instance-implicit position may
differ when the two instances are definitionally equal unfolding instances only. -/
partial def eqStruct (inst : Bool) (a b : Expr) : MetaM Bool := do
  if a == b then return true
  match a, b with
  | .forallE n t₁ b₁ bi, .forallE _ t₂ b₂ bi₂ =>
    if bi != bi₂ then return false
    if !(← eqStruct inst t₁ t₂) then return false
    withLocalDecl n bi t₁ fun x => eqStruct inst (b₁.instantiate1 x) (b₂.instantiate1 x)
  | .lam n t₁ b₁ bi, .lam _ t₂ b₂ _ =>
    if !(← eqStruct inst t₁ t₂) then return false
    withLocalDecl n bi t₁ fun x => eqStruct inst (b₁.instantiate1 x) (b₂.instantiate1 x)
  | .app .., .app .. =>
    let fa := a.getAppFn
    let xs := a.getAppArgs
    let ys := b.getAppArgs
    if xs.size != ys.size then return false
    if !(← eqStruct inst fa b.getAppFn) then return false
    let info? ← if inst then (try some <$> getFunInfoNArgs fa xs.size catch _ => pure none) else pure none
    for i in [0:xs.size] do
      if !(← eqStruct inst xs[i]! ys[i]!) then
        let isInst := match info? with
          | some info => (info.paramInfo[i]?.map (·.isInstImplicit)).getD false
          | none => false
        if !isInst then return false
        if !(← withTransparency .instances (isDefEq xs[i]! ys[i]!)) then return false
    return true
  | .proj s i x, .proj s' i' y => if s == s' && i == i' then eqStruct inst x y else return false
  | _, _ => return false

open Meta in
/-- Which comparison shows the elaborated text `e` equal to the type `t`, if one does. -/
def compareTypes (e t : Expr) : MetaM (Option String) := do
  let e := stripMData e
  let t := stripMData t
  if spineInfos e != spineInfos t then return none
  if ← eqStruct false e t then return some "syntactic"
  if ← eqStruct true e t then return some "instances"
  if ← withTransparency .reducible (isDefEq e t) then return some "reducible"
  return none

inductive RT where
  | ok (check : String)
  | fail (reason : String)

/-- One line (whitespace runs as one space), at most `cut` characters. (The statement-keys tail has `oneLine`, but
world/place_texts.py runs only the head and the tails from the place texts on.) -/
def rtLine (s : String) (cut : Nat) : String := Id.run do
  let mut out : List Char := []
  let mut k := 0
  let mut sp := false
  for c in s.toList do
    if k ≥ cut then break
    if c == ' ' || c == '\n' || c == '\t' || c == '\r' then
      if !sp && k > 0 then
        out := ' ' :: out
        k := k + 1
      sp := true
    else
      out := c :: out
      k := k + 1
      sp := false
  return String.ofList out.reverse

def msgLine (m : MessageData) : IO String := do
  return rtLine (← m.toString) 200

/-- The reason the recovery steps of MR-0021 answer (see `roundTripPlace`). -/
def rtMVarsLeft : String := "elaboration error: metavariables left (the text does not fix every argument)"

open Meta Term in
/-- Parse `text` as a term, elaborate it as a type in the current scope and compare it with `ci`'s type. Nothing it
does stays: metavariables, caches and messages are restored. With `proofHoles` (the explicit text), `(⋯ : P)` is
read as the hole `(_ : P)` (see the header). With `expected` (a sort), the text is elaborated against that sort
instead of as some type (MR-0021's `sort` step). -/
def roundTripText (text : String) (ci : ConstantInfo) (proofHoles : Bool := false) (expected : Option Expr := none) :
    TermElabM RT := do
  let text := if proofHoles then text.replace "(⋯ :" "(_ :" else text
  if text.contains '⋯' then return .fail "truncated: ⋯ in the text"
  let stx ← match Parser.runParserCategory (← getEnv) `term text with
    | .ok s => pure s
    | .error e => return .fail s!"parse error: {rtLine e 200}"
  let saved ← saveState
  let msgs ← Core.getMessageLog
  Core.resetMessageLog
  try
    tryCatchRuntimeEx
      (withTheReader Core.Context (fun c => { c with maxHeartbeats := rtHeartbeats * 1000 }) <|
        withCurrHeartbeats do
          -- no info trees: they would outlive `saved.restore`, grow with every text and let command-end linters
          -- (internalConstructors) report the round trip's own syntax as errors of the runner
          let e ← Elab.withEnableInfoTree false <| withoutErrToSorry <| withLevelNames ci.levelParams do
            let e ← match expected with
              | none => elabType stx
              | some s => elabTermEnsuringType stx s
            synthesizeSyntheticMVarsNoPostponing
            instantiateMVars e
          let log ← Core.getMessageLog
          if let some m := log.toList.find? (·.severity == .error) then
            return .fail s!"elaboration error: {← msgLine m.data}"
          if e.hasSorry then return .fail "elaboration error: sorry in the result"
          let left := rtMVarsLeft
          if e.hasLevelMVar then return .fail left
          let holes ← getMVars e
          if !holes.isEmpty then
            if !proofHoles then return .fail left
            for m in holes do
              if !(← isProp (← m.getType)) then return .fail left
          match ← compareTypes e ci.type with
          | some c =>
            if holes.isEmpty then return .ok c
            -- every proof hole must have been filled by the comparison itself
            if (← instantiateMVars e).hasExprMVar then return .fail "mismatch: a proof hole stays open"
            return .ok s!"{c}+proof-holes"
          | none => return .fail "mismatch: elaborates to a different term")
      (fun ex => do
        if ex.isMaxHeartbeat then return .fail s!"timeout: over {rtHeartbeats} heartbeats"
        if ex.isRuntime then return .fail s!"timeout: {← msgLine ex.toMessageData}"
        return .fail s!"elaboration error: {← msgLine ex.toMessageData}")
  finally
    saved.restore
    modifyThe Core.State fun s => { s with messages := msgs }

def kindOf (env : Environment) (n : Name) : ConstantInfo → String
  | .thmInfo _ => "theorem"
  | .defnInfo _ => "definition"
  | .opaqueInfo _ => "opaque"
  | .axiomInfo _ => "axiom"
  | .inductInfo _ => if isClass env n then "class" else if isStructure env n then "structure" else "inductive"
  | _ => "other"

/-- Longest explicit text kept in a shard, in characters. The explicit print of a Mathlib statement is often long
(shard 00: median 1.4k characters, longest 125k with proofs printed; all of them 1.7 MB against MR-0016's 1 MB per
shard). A longer one is still round-tripped in full; the shard then has only its length, `roundTrip.explicitLength`. -/
def explicitCap : Nat := 2000

/-- `ci`'s type printed with `opts`, under the same budget as an elaboration; `.error` when it runs over. -/
def printUnder (opts : Options → Options) (ci : ConstantInfo) (what : String) : TermElabM (Except String String) :=
  tryCatchRuntimeEx
    (withTheReader Core.Context (fun c => { c with maxHeartbeats := rtHeartbeats * 1000 }) <|
      withCurrHeartbeats do
        let f ← withOptions opts (Meta.ppExpr ci.type)
        return Except.ok (toString f))
    (fun ex => do return .error s!"timeout: printing the {what} text: {← msgLine ex.toMessageData}")

/-- MR-0021: two recovery steps for a default text that leaves metavariables, tried in order before the explicit print.
  `sort`: the same text, elaborated against the sort of the place's type (`Prop` for a theorem) instead of as some
    type; the shard's `statement` is then exactly the text that was checked.
  `analyze`: the type printed with `pp.analyze` (the printer adds the annotations it finds necessary to elaborate the
    text back), round-tripped against the same sort; the checked text is then `statementAnalyzed`, not `statement`.
A step counts only when the comparison passes, as for the default text; the check is reported as `<check>+sort` or
`<check>+analyze`. The result: the step's check and, for `analyze`, the checked text; `none` when neither step passes. -/
def recoverMVars (ci : ConstantInfo) (stmt : String) : TermElabM (Option (String × Option String)) := do
  let s? ← try some <$> Meta.inferType ci.type catch _ => pure none
  let some s := s? | return none
  if let .ok c ← roundTripText stmt ci (expected := some s) then return some (s!"{c}+sort", none)
  let .ok an ← printUnder (fun o => o.setBool `pp.analyze true) ci "analyzed" | return none
  if an == stmt then return none  -- the analysis added nothing: the sort step has already tried this text
  if let .ok c ← roundTripText an ci (expected := some s) then return some (s!"{c}+analyze", some an)
  return none

/-- One place: its `roundTrip` (and `statementExplicit` or `statementAnalyzed`) fields, its outcome and its tally line. -/
def roundTripPlace (n : Name) (ci : ConstantInfo) (stmt : String) :
    TermElabM (List (String × Json) × String × String) := do
  let kind := kindOf (← getEnv) n ci
  let line (o c r r2 : String) (len : Nat) := s!"{n}\t{kind}\t{o}\t{c}\t{r}\t{r2}\t{len}"
  let first ← roundTripText stmt ci
  let mut recovered : Option (String × Option String) := none
  if let .fail r := first then
    if r == rtMVarsLeft then
      recovered ← recoverMVars ci stmt
  if let some (c, an) := recovered then
    let shown : List (String × Json) := match an with
      | some t => [("statementAnalyzed", toJson t)]
      | none => []
    return (("roundTrip", Json.mkObj [("outcome", "ok"), ("check", toJson c), ("reason", toJson rtMVarsLeft)]) ::
      shown, "ok", line "ok" c "" "" 0)
  match first with
  | .ok c =>
    return ([("roundTrip", Json.mkObj [("outcome", "ok"), ("check", toJson c)])], "ok", line "ok" c "" "" 0)
  | .fail r =>
    -- The explicit print under the same budget as an elaboration; when it runs over, there is no explicit text.
    let ex? ← printUnder explicitOpts ci "explicit"
    if let .error r2 := ex? then
      return ([("roundTrip", Json.mkObj [("outcome", "failed"), ("reason", toJson r), ("explicitReason", toJson r2)])],
        "failed", line "failed" "" r r2 0)
    let ex := match ex? with
      | .ok ex => ex
      | .error _ => ""
    let shown : List (String × Json) := if ex.length ≤ explicitCap then [("statementExplicit", toJson ex)] else []
    match ← roundTripText ex ci (proofHoles := true) with
    | .ok c =>
      return (("roundTrip", Json.mkObj [("outcome", "explicit"), ("check", toJson c), ("reason", toJson r),
        ("explicitLength", toJson ex.length)]) :: shown, "explicit", line "explicit" c r "" ex.length)
    | .fail r2 =>
      return (("roundTrip", Json.mkObj [("outcome", "failed"), ("reason", toJson r), ("explicitReason", toJson r2),
        ("explicitLength", toJson ex.length)]) :: shown, "failed", line "failed" "" r r2 ex.length)

def runRoundTrip (dir tally : String) (todo : Array Name) (range : Option (Nat × Nat)) : CommandElabM Unit := do
  let t0 ← IO.monoMsNow
  let h ← IO.FS.Handle.mk tally .write
  let counts ← IO.mkRef ((0, 0, 0) : Nat × Nat × Nat)
  let extra : Extra := fun n ci stmt => do
    let (fields, o, l) ← roundTripPlace n ci stmt
    h.putStrLn l
    h.flush  -- a place that hangs is then the one after the tally's last line
    counts.modify fun (a, b, c) => if o == "ok" then (a + 1, b, c) else if o == "explicit" then (a, b + 1, c) else (a, b, c + 1)
    return fields
  let k ← writeTexts dir todo range extra
  let (a, b, c) ← counts.get
  let t1 ← IO.monoMsNow
  logInfo m!"round trip: {k} places; ok {a}, explicit {b}, failed {c}; {t1 - t0} ms"

/-- `#place_texts` with each place's statement round-tripped (see above). -/
elab "#statement_round_trip " dir:str tally:str names:ident* : command => do
  let todo ← placesIn (← getEnv) (names.toList.map (·.getId)) none
  runRoundTrip dir.getString tally.getString todo none

/-- `#statement_round_trip` for every place in the shards lo..hi only. -/
elab "#statement_round_trip_part " dir:str tally:str lo:num hi:num : command => do
  let range := (lo.getNat, min hi.getNat 255)
  let todo ← placesIn (← getEnv) [] (some range)
  runRoundTrip dir.getString tally.getString todo (some range)

/-- Round-trip one given text against `name`'s type (proof holes on: a default print never has `(⋯ :`). -/
elab "#statement_round_trip_text " out:str text:str name:ident : command => do
  let some ci := (← getEnv).find? name.getId | throwError "unknown constant {name.getId}"
  let r ← liftTermElabM (roundTripText text.getString ci (proofHoles := true))
  let line := match r with
    | .ok c => s!"ok\t{c}"
    | .fail r => s!"failed\t{r}"
  IO.FS.writeFile out.getString (line ++ "\n")

end MathRank
