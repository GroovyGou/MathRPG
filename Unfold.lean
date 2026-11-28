/-
MathRPG MR-0013 (22.11.2026): statement fidelity. Unfold one statement down to Mathlib's definitions
(records/design/mathrpg/raid-and-entry.md §2.3), so that a reader can audit it and `world/fidelity.py goal` can match a
claim against a goal constant by name and by hash.

  #unfold_statement Name "out.json"        -- depth 3
  #unfold_statement Name "out.json" 5      -- any depth N

writes, for the constant `Name`:
  statement   its type, pretty-printed
  typeHash    the hash of that type's expression (`Expr.hash`, the same key as Export.lean's `typeHash`)
  typeConst   the constant the type is *literally* (`RiemannHypothesis` for `theorem t : RiemannHypothesis`), else null
  bodyHash    for a definition: the hash of its body (the expression a claim may state unfolded)
  declarations
              the root (distance 0), then every place it uses, breadth first, to distance N. Roles are those of
              MathRank.lean: ground (logic, core data) is left out; a member (constructor, projection, recursor) stands
              for its owner place; plumbing (instances, notation classes, auto-generated names) is listed under the
              entry that uses it and not followed. Each place carries its own body: a definition's value, an
              inductive's constructors with their types, a structure's fields. The root is followed through its
              statement only (never through a proof); a definition through its type and body.

The role rules below are those of MathRank.lean (`MathRank.classify`); MathRank.lean is not a library module, so it
cannot be imported. Keep the two in step (follow-up: move the classifier into MathRPGLean/ and import it from both).
-/
import Mathlib

open Lean Meta Elab Command

namespace Unfold

/-! ### Roles: the rules of MathRank.lean, unchanged -/

def logicHeads : List String :=
  ["Eq", "HEq", "Iff", "And", "Or", "Not", "Exists", "True", "False", "Classical", "PUnit", "Unit", "Decidable", "Lean",
   "Array", "List", "String", "Char", "Option", "Std", "IO", "EStateM", "ByteArray", "Substring", "UInt8", "UInt16",
   "UInt32", "UInt64", "USize", "Float", "Except", "ExceptT", "StateT", "ReaderT", "Id", "Task", "Thunk", "Mathlib", "Aesop",
   "Batteries", "Qq", "ProofWidgets", "Plausible", "ImportGraph", "LeanSearchClient", "Init",
   "MathRank", "Unfold"]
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

/-- What a used constant stands for: `("place", p)` to follow p, `("plumbing", n)` to list n, `("ground", n)` to drop. -/
def standsFor (env : Environment) (n : Name) : String × Name :=
  match env.find? n with
  | none => ("ground", n)
  | some ci =>
    match classify env n ci with
    | .ground => ("ground", n)
    | .plumbing => ("plumbing", n)
    | .place => ("place", n)
    | .member o =>
      match env.find? o with
      | some co => if classify env o co == Role.place then ("place", o) else ("plumbing", n)
      | none => ("plumbing", n)

/-! ### The unfolding -/

def kindOf : ConstantInfo → String
  | .thmInfo _ => "theorem"
  | .defnInfo _ => "definition"
  | .axiomInfo _ => "axiom"
  | .inductInfo _ => "inductive"
  | .ctorInfo _ => "constructor"
  | .recInfo _ => "recursor"
  | .opaqueInfo _ => "opaque"
  | .quotInfo _ => "quotient"

/-- The constants an entry is followed through: the root through its statement only, a place through its type and
its body (a definition's value, an inductive's constructor types). Never through a proof. -/
def usesOf (env : Environment) (ci : ConstantInfo) (statementOnly : Bool) : Array Name := Id.run do
  let mut out := ci.type.getUsedConstants
  -- A definition's statement is its body (for example `RiemannHypothesis : Prop := ∀ s, …`), so a definition is
  -- followed through its value even as the root; only a theorem's proof is never followed.
  let isDef := match ci with | .defnInfo _ => true | _ => false
  if !statementOnly || isDef then
    match ci with
    | .defnInfo dv => out := out ++ dv.value.getUsedConstants
    | .inductInfo iv =>
      for c in iv.ctors do
        if let some cc := env.find? c then out := out ++ cc.type.getUsedConstants
    | _ => pure ()
  return out

def sortedUnique (xs : Array Name) : Array Name :=
  (xs.foldl (fun (s : NameSet) n => s.insert n) {}).toList.toArray.qsort Name.lt

def cut (t : String) (limit : Nat := 4000) : String × Bool :=
  if t.length > limit then (String.ofList (t.toList.take limit) ++ " …", true) else (t, false)

/-- A place's own body, pretty-printed: a definition's value, an inductive's constructors, a structure's fields. -/
def bodyOf (env : Environment) (n : Name) (ci : ConstantInfo) : CommandElabM String := do
  match ci with
  | .defnInfo dv => liftTermElabM do return toString (← ppExpr dv.value)
  | .inductInfo iv =>
    let mut lines : Array String := #[]
    if isStructure env n then
      for f in getStructureFields env n do
        if let some pci := env.find? (n ++ f) then
          let ty ← liftTermElabM do return toString (← ppExpr pci.type)
          lines := lines.push s!"{f} : {ty}"
    else
      for c in iv.ctors do
        if let some cc := env.find? c then
          let ty ← liftTermElabM do return toString (← ppExpr cc.type)
          lines := lines.push s!"| {shortStr c} : {ty}"
    return String.intercalate "\n" lines.toList
  | _ => return ""

def typeConstOf (ci : ConstantInfo) : Json :=
  match ci.type with
  | .const c _ => toJson c.toString
  | _ => Json.null

def bodyHashOf (ci : ConstantInfo) : Json :=
  match ci with
  | .defnInfo dv => toJson (toString dv.value.hash)
  | _ => Json.null

def unfoldStatement (rootName : Name) (path : String) (depth : Nat) : CommandElabM Unit := do
  let env ← getEnv
  let some rootCi := env.find? rootName | throwError "unknown constant {rootName}"
  let mut seen : NameSet := ({} : NameSet).insert rootName
  let mut queue : Array (Name × Nat) := #[(rootName, 0)]
  let mut i := 0
  let mut out : Array Json := #[]
  while i < queue.size do
    let (n, d) := queue[i]!
    i := i + 1
    let some ci := env.find? n | continue
    let mut places : Array Name := #[]
    let mut plumbing : Array Name := #[]
    for c in usesOf env ci (n == rootName) do
      if c == n then continue
      let (role, p) := standsFor env c
      if role == "place" then
        if p != n then places := places.push p
      else if role == "plumbing" then
        plumbing := plumbing.push c
    let usedPlaces := sortedUnique places
    let usedPlumbing := sortedUnique plumbing
    if d < depth then
      for p in usedPlaces do
        if !seen.contains p then
          seen := seen.insert p
          queue := queue.push (p, d + 1)
    let statement ← liftTermElabM do return toString (← ppExpr ci.type)
    let (body, truncated) := cut (← bodyOf env n ci)
    out := out.push <| Json.mkObj [
      ("name", toJson n.toString),
      ("kind", toJson (kindOf ci)),
      ("role", toJson (if n == rootName then "root" else "place")),
      ("distance", toJson d),
      ("frontier", toJson (d == depth)),
      ("statement", toJson statement),
      ("body", toJson body),
      ("truncated", toJson truncated),
      ("typeHash", toJson (toString ci.type.hash)),
      ("typeConst", typeConstOf ci),
      ("bodyHash", bodyHashOf ci),
      ("uses", toJson (usedPlaces.map (·.toString))),
      ("plumbing", toJson (usedPlumbing.map (·.toString)))]
  let rootStatement ← liftTermElabM do return toString (← ppExpr rootCi.type)
  let doc := Json.mkObj [
    ("format", toJson "unfold/1"),
    ("root", toJson rootName.toString),
    ("depth", toJson depth),
    ("lean", toJson Lean.versionString),
    ("kind", toJson (kindOf rootCi)),
    ("statement", toJson rootStatement),
    ("typeHash", toJson (toString rootCi.type.hash)),
    ("typeConst", typeConstOf rootCi),
    ("bodyHash", bodyHashOf rootCi),
    ("declarations", Json.arr out)]
  IO.FS.writeFile path (doc.pretty ++ "\n")
  logInfo m!"unfolded {rootName}: {out.size} entries to distance {depth}, written to {path}"

/-- `#unfold_statement Name "out.json" [N]`: the statement of `Name` unfolded to Mathlib's definitions, to depth N
(default 3). -/
elab "#unfold_statement " root:ident path:str depth:(num)? : command =>
  unfoldStatement root.getId path.getString ((depth.map (·.getNat)).getD 3)

end Unfold
