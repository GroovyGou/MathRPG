"""Mathematical rank (21.11.2026; records/design/mathrpg/atlas.md §1). Standard library only.

    py -3 world/rank.py ivt-cone.json        # print places, mathematical ranks and the longest chain
    py -3 world/rank.py data-places rank/mathlib.tsv rank/mathlib-data-places.txt   # rule v2's committed name list

The raw rank of a declaration counts every constant below it, so plumbing (instances, parent projections, notation,
constructors) makes it high. The mathematical rank folds that plumbing away first. Every declaration gets one role:

  ground   the logic everybody stands on (Eq, And, Iff, Exists, propext, congrArg, ...) and the core library's data
           types: not ranked, edges to it dropped (Mathlib's own List, Option, PUnit, Unit, Array and Char
           declarations are places: rule v2, rank/RULES.md)
  member   part of a structure's place: its constructor, recursors, casesOn and field projections (Lattice.inf)
  plumbing contracted away: instances, parent projections (X.toY), notation classes and their operations (LE.le, ∈)
  place    everything else: a definition, structure, theorem or axiom that a mathematician would name

Edges are contracted through plumbing (a → plumbing → b becomes a → b), members are merged into their structure,
cycles are condensed, and the rank of a place is the longest chain of places below it (0 = stands on no other place
in view). Inside a cone the frontier stands on nothing in view, so ranks there are lower bounds; deeper exports give
truer ranks.
"""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from pathlib import Path

# Copied from MathRank.lean (the whole-Mathlib pass), in the same order, so both give the same roles.
LOGIC_HEADS = {"Eq", "HEq", "Iff", "And", "Or", "Not", "Exists", "True", "False", "Classical", "PUnit", "Unit", "Decidable", "Lean",
               "Array", "List", "String", "Char", "Option", "Std", "IO", "EStateM", "ByteArray", "Substring", "UInt8", "UInt16",
               "UInt32", "UInt64", "USize", "Float", "Except", "ExceptT", "StateT", "ReaderT", "Id", "Task", "Thunk", "Mathlib", "Aesop",
               "Batteries", "Qq", "ProofWidgets", "Plausible", "ImportGraph", "LeanSearchClient", "Init",
               "MathRank"}
LOGIC_NAMES = {"propext", "Quot.sound", "Quot", "Quot.mk", "Quot.lift", "Quot.ind", "congrArg", "congrFun", "congrFun'", "congr", "id",
               "outParam", "optParam", "autoParam", "semiOutParam", "eq_true", "of_eq_true", "iff_self", "true_and", "and_true", "absurd",
               "rfl", "trivial", "eq_self", "of_eq_false", "eq_false", "ne_eq", "not_false_eq_true", "Nat", "String", "Char", "List",
               "Array", "Option", "Prop", "Function.comp", "cast", "Subsingleton.elim", "proof_irrel", "Bool", "Ne", "PProd", "Prod",
               "Sigma", "PSigma", "Subtype", "Sum", "PSum", "Inhabited", "Nonempty", "Empty", "PEmpty", "ULift", "PLift", "Fin", "UInt64"}
NOTATION = {"LE", "LT", "GE", "GT", "Membership", "Max", "Min", "SupSet", "InfSet", "HasSubset", "HasSSubset", "Compl", "HAdd",
            "HMul", "HSub", "HDiv", "HPow", "HMod", "Add", "Mul", "Sub", "Div", "Mod", "Neg", "Inv", "Zero", "One", "OfNat",
            "Singleton", "Insert", "EmptyCollection", "Union", "Inter", "SDiff", "Dist", "Norm", "NNNorm", "SMul", "HSMul", "VAdd",
            "HVAdd", "Top", "Bot", "Pow", "NatCast", "IntCast", "RatCast", "HAnd", "HOr", "HXor", "AndOp", "OrOp", "Xor",
            "Append", "HAppend", "Dvd", "Membership.mem", "LE.le", "LT.lt", "GE.ge", "GT.gt", "BEq", "DecidableEq", "Hashable", "Repr", "ToString"}
# Rule v2 (28.11.2026, rank/RULES.md), as MathRank.lean's `mathlibDataHeads` and `declaredInMathlib`: a name under one of
# these heads of the core library's data types is ground only when it is not declared in a Mathlib module (Mathlib's
# own List.Perm, List.Vector, Option, PUnit and Unit lemmas and Char.card_pow_card are places).
MATHLIB_DATA_HEADS = {"List", "Option", "PUnit", "Unit", "Array", "Char"}
# A cone export carries no module, so "declared in Mathlib" is read from the whole-Mathlib table that MathRank.lean
# writes with the same rule (rank/mathlib.tsv or rank/mathlib-modules.tsv, git-ignored, regenerated locally): a name
# under those heads is a Mathlib name iff it is a place there. A machine without those tables (an agent sandbox) reads
# rank/mathlib-data-places.txt instead: the same names, committed (`py -3 world/rank.py data-places rank/mathlib.tsv
# rank/mathlib-data-places.txt`). Without any of the three the old behaviour (rule v1: every such name is ground) is
# kept. Mathlib's own plumbing under those heads (an instance List.instFoo, say) is not in the table and stays ground
# here, while Lean calls it plumbing; edges through it are dropped instead of contracted.
_RANK_DIR = Path(__file__).resolve().parent.parent / "rank"
MATHLIB_PLACE_TABLES = [_RANK_DIR / "mathlib.tsv", _RANK_DIR / "mathlib-modules.tsv", _RANK_DIR / "mathlib-data-places.txt"]
_mathlib_data_places: set[str] | None = None
_mathlib_data_loaded = False


def mathlib_data_places() -> set[str] | None:
    """The Mathlib places under MATHLIB_DATA_HEADS, from the first table in MATHLIB_PLACE_TABLES that exists, read
    once; None when no table exists (then rule v1 applies). MATHRPG_RANK_RULE=v1 in the environment forces rule v1:
    the IVT and Reciprocity scenes and their layout frames are still rule v1 (rank/RULES.md), and their tests
    regenerate them with it."""
    global _mathlib_data_places, _mathlib_data_loaded
    if os.environ.get("MATHRPG_RANK_RULE") == "v1":
        return None
    if not _mathlib_data_loaded:
        _mathlib_data_loaded = True
        _mathlib_data_places = None
        for table in MATHLIB_PLACE_TABLES:
            if Path(table).is_file():
                out = set()
                with open(table, encoding="utf-8") as f:
                    for line in f:
                        name = line.split("\t", 1)[0].strip()
                        if name.split(".", 1)[0] in MATHLIB_DATA_HEADS:
                            out.add(name)
                _mathlib_data_places = out
                break
    return _mathlib_data_places


def reset_mathlib_data_places() -> None:
    """Forget the table read by mathlib_data_places (tests point MATHLIB_PLACE_TABLES elsewhere, then call this)."""
    global _mathlib_data_places, _mathlib_data_loaded
    _mathlib_data_places, _mathlib_data_loaded = None, False


def is_ground_head(name: str) -> bool:
    """MathRank.lean's `logicHeads.contains (firstStr n) && !(mathlibDataHeads.contains … && declaredInMathlib env n)`."""
    head = name.split(".", 1)[0]
    if head not in LOGIC_HEADS:
        return False
    if head in MATHLIB_DATA_HEADS:
        places = mathlib_data_places()
        if places is not None and name in places:
            return False
    return True


MEMBER_SHORT = {"mk", "rec", "recOn", "casesOn", "brecOn", "binductionOn", "below", "ibelow", "noConfusion", "noConfusionType", "ofPred",
                "injEq", "inj", "sizeOf_spec", "ctorIdx", "toCtorIdx"}
AUTO_PREFIXES = ("match_", "proof_", "eq_", "_", "sizeOf", "instDecidableEq", "unfold", "fun_")
AUTO_SHORT = {"go", "loop", "aux", "impl", "spec"}


def short(name: str) -> str:
    return name.rsplit(".", 1)[-1]


def owner(name: str) -> str:
    return name.rsplit(".", 1)[0] if "." in name else ""


def name_key(name: str) -> tuple:
    """Order names by their components, as Lean's Name.lt does, so ties break the same way in both passes."""
    return tuple(name.split("."))


def base_role(decl: dict, names: set[str]) -> tuple[str, str | None]:
    n, k, own, s = decl["name"], decl["kind"], owner(decl["name"]), short(decl["name"])
    if any(part.startswith("_") for part in n.split(".")) or s.isdigit():
        return "plumbing", None
    if n in LOGIC_NAMES or is_ground_head(n):
        return "ground", None
    if n in NOTATION or own in NOTATION:
        return "plumbing", None
    if s.startswith(AUTO_PREFIXES) or s in AUTO_SHORT:
        return "plumbing", None
    if s.startswith("inst") or ".inst" in n:
        return "plumbing", None
    if s.startswith("to") and len(s) > 2 and s[2].isupper():   # parent projection X.toY
        return "plumbing", None
    if "projection" in decl:            # newer exports: Lean's own projection table
        projection = decl["projection"]
    else:                               # older exports: a guess (lowercase definition with at most one dependency)
        projection = k == "definition" and own in names and s[:1].islower() and len(decl["depsInCone"]) <= 1
    if k in ("constructor", "recursor") or s in MEMBER_SHORT or projection:
        return ("member", own) if own in names else ("plumbing", None)
    return "place", None


def roles_of(decls: dict[str, dict]) -> dict[str, tuple[str, str | None]]:
    names = set(decls)
    roles = {n: base_role(d, names) for n, d in decls.items()}
    for n, (r, own) in list(roles.items()):   # a member whose owner is not a place is plumbing (as in Lean)
        if r == "member" and roles.get(own, ("",))[0] != "place":
            roles[n] = ("plumbing", None)
    return roles


def role(decl: dict, names: set[str]) -> tuple[str, str | None]:
    """Kept for callers of one declaration; whole worlds use roles_of."""
    return base_role(decl, names)


def math_rank(env: dict) -> dict:
    decls = {d["name"]: d for d in env["declarations"]}
    roles = roles_of(decls)
    place_of = {n: (n if r == "place" else own) for n, (r, own) in roles.items() if r in ("place", "member")}
    # contracted edges: from a place-bearing node, follow plumbing until places are reached (memoised per node;
    # a plumbing cycle is cut where it is met, as in MathRank.lean)
    reach_cache: dict[str, set[str]] = {}
    visiting: set[str] = set()

    def places_below(n: str) -> set[str]:
        if n in reach_cache:
            return reach_cache[n]
        visiting.add(n)
        out = set()
        for m in decls[n]["depsInCone"]:
            if m in visiting or m not in decls:
                continue
            r = roles[m][0]
            if r == "ground":
                continue
            if m in place_of:
                out.add(place_of[m])
            elif r == "plumbing":
                out |= places_below(m)
        visiting.discard(n)
        reach_cache[n] = out
        return out
    edges = defaultdict(set)
    for n in decls:
        p = place_of.get(n)
        if p:
            edges[p] |= {q for q in places_below(n) if q != p}
    places = sorted({p for p in place_of.values() if p})
    # condense cycles (Tarjan), then longest chains
    sys.setrecursionlimit(20000)
    index, low, stack, on, comp, counter = {}, {}, [], set(), {}, [0]
    comps = []

    def visit(v):
        index[v] = low[v] = counter[0]; counter[0] += 1; stack.append(v); on.add(v)
        for w in sorted(edges[v]):
            if w not in index:
                visit(w); low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            c = []
            while True:
                w = stack.pop(); on.discard(w); c.append(w); comp[w] = len(comps)
                if w == v:
                    break
            comps.append(c)
    for v in places:
        if v not in index:
            visit(v)
    cedges = defaultdict(set)
    for v in places:
        for w in edges[v]:
            if comp[v] != comp[w]:
                cedges[comp[v]].add(comp[w])
    rank, nxt = {}, {}

    def r(c):
        if c not in rank:
            best, arg = -1, None
            for d in sorted(cedges[c], key=lambda d: min(name_key(x) for x in comps[d])):  # ties: the smallest name
                if r(d) > best:
                    best, arg = r(d), d
            rank[c], nxt[c] = best + 1, arg
        return rank[c]
    for c in range(len(comps)):
        r(c)
    if env["root"] not in place_of:
        raise ValueError(f"the root {env['root']} is {roles.get(env['root'], ('missing',))[0]}, not a place: nothing to rank")
    root_place = place_of[env["root"]]
    chain, c = [], comp[root_place]
    while c is not None:
        chain.append(sorted(comps[c])[0] if len(comps[c]) == 1 else " = ".join(sorted(comps[c])))
        c = nxt[c]
    counts = defaultdict(int)
    for rr, _ in roles.values():
        counts[rr] += 1
    return {"rank": {p: rank[comp[p]] for p in places}, "roles": {n: r for n, (r, _) in roles.items()},
            "members": {n: own for n, (r, own) in roles.items() if r == "member"}, "edges": {p: sorted(edges[p]) for p in places},
            "chain": chain, "counts": dict(counts), "cycles": [sorted(c) for c in comps if len(c) > 1]}


def raw_rank(env: dict) -> int:
    decls = {d["name"]: d for d in env["declarations"]}
    memo: dict[str, int] = {}

    def h(n, stack=()):
        if n in memo:
            return memo[n]
        deps = [m for m in decls[n]["depsInCone"] if m not in stack]
        val = 0 if not deps else 1 + max(h(m, stack + (n,)) for m in deps)
        memo[n] = val
        return val
    sys.setrecursionlimit(20000)
    return h(env["root"])


def write_data_places(table: Path, out: Path) -> int:
    """rank/mathlib-data-places.txt: the places of a whole-Mathlib table under MATHLIB_DATA_HEADS, sorted, one per line."""
    names = set()
    with open(table, encoding="utf-8") as f:
        for line in f:
            name = line.split("\t", 1)[0].strip()
            if name.split(".", 1)[0] in MATHLIB_DATA_HEADS:
                names.add(name)
    out.write_text("".join(n + "\n" for n in sorted(names)), encoding="utf-8", newline="\n")
    return len(names)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if argv and argv[0] == "data-places":       # py -3 world/rank.py data-places rank/mathlib.tsv rank/mathlib-data-places.txt
        print(f"{write_data_places(Path(argv[1]), Path(argv[2]))} names under {', '.join(sorted(MATHLIB_DATA_HEADS))}")
        return 0
    env = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    m = math_rank(env)
    print(f"{len(env['declarations'])} declarations: " + ", ".join(f"{k} {v}" for k, v in sorted(m["counts"].items())))
    print(f"raw rank of the root {raw_rank(env)}, mathematical rank {m['rank'][env['root']]}")
    print("longest chain: " + "  →  ".join(m["chain"]))
    by_rank = defaultdict(list)
    for p, rk in m["rank"].items():
        by_rank[rk].append(p)
    for rk in sorted(by_rank, reverse=True):
        names = sorted(by_rank[rk])
        print(f"  {rk:2}  ({len(names)})  " + ", ".join(names[:12]) + (" …" if len(names) > 12 else ""))
    if m["cycles"]:
        print("places merged by cycles: " + "; ".join(" = ".join(c) for c in m["cycles"]))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except ValueError as error:          # a world with nothing to rank: say so, no traceback
        print(f"cannot rank: {error}")
        raise SystemExit(1)
