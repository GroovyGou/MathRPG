"""More aphorisms for the aphorism lab (A5-A7, the authors' own slogans, two more disagreement families). Standard
library only. world/aphorism_lab.py imports this file and adds its results to rank/aphorism-lab.json; A1-A4 are not
touched.

    py -3 world/aphorism_more.py axioms <four-column #place_modules TSV> --out rank/mathlib-axioms.tsv.gz

writes the transitive axioms of every place (MathRank.lean's `#place_modules`, fourth column, which the committed
three-column rank/mathlib-modules.tsv predates) as `name<TAB>code`, the code a sorted string of letters:
c = Classical.choice, p = propext, q = Quot.sound, x = any other axiom (sorryAx, Lean.ofReduceBool, ...).

Design note: records/design/mathrpg/playing-mathematics/aphorism-lab-20261128.md, section 8.

* A5 "Platonist in theory, intuitionist in practice": the constructive share of a world's foundations.
* A6 "Same name, same idea": places whose names share a stem, across areas, against random pairs at similar ranks.
* A7 "The route you find is the depth" (from the P vs NP gauge table: "certificate area found is frame, minimal area
  is invariant"): a route found down from a result, against its rank.
* authors: slogans that Mathlib's own docstrings state, turned into claims on the dependency data where possible.
"""
from __future__ import annotations

import argparse
import gzip
import heapq
import itertools
import math
import random
import re
import statistics
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AXIOMS_TSV = "rank/mathlib-axioms.tsv.gz"
CODE = {"Classical.choice": "c", "propext": "p", "Quot.sound": "q"}
BIT = {"c": 1, "p": 2, "q": 4, "x": 8}

APHORISMS_MORE = {
    "A5": {"text": "Platonist in theory, intuitionist in practice: most of a world's foundations are constructive.",
           "threshold": 0.5},
    "A6": {"text": "Same name, same idea: places whose names share a stem are nearer than random places.",
           "threshold": 0.5},
    "A7": {"text": "The route you find is the depth.", "threshold": 0.8},
}

# A5's frames: which axioms make a place non-constructive, and which places count.
NONCONSTRUCTIVE = {"choice": 1, "choice+propext": 1 | 2, "all three": 1 | 2 | 4}
KINDS = {"all places": None, "theorems": "theorem"}
A5_REFERENCE = "choice, all places"

# A6's frames.
TOKENIZERS = ("token", "prefix6", "suffix")
TOLERANCES = (0, 2, 5)
SEEDS = (1, 2, 3)
A6_REFERENCE = "suffix tol=2 seed=1"
BASELINE = 10                       # random pairs per stem pair
POOL = 40                           # concepts sampled per rank for the baseline
CONCEPT_KINDS = {"def", "structure", "class", "inductive"}
STOP = {"is", "has"}                # IsCompact and HasIntegral are named by their second word
WORDS = ["continuous", "continuum", "normal", "regular", "compact", "prime", "ideal", "field", "ring", "group",
         "measure", "order", "closed", "open", "dual", "integral", "degree", "basis", "complete", "separable",
         "simple", "perfect", "free", "projective", "flat", "finite", "bounded", "exact", "limit", "connected"]
OFF_AREAS = {"Tactic", "Util", "Lean", "Deprecated", "Testing"}   # tools, not areas of mathematics
MECHANICAL = 20                     # plus the head stems found in the most areas
MAX_PAIRS = 15                      # per stem (the first in id order)
MEET_SLACK = 300                    # the meet search stops this many ranks above the higher of the two places
MEET_CAP = 2_000_000                # and after this many places visited (with these bounds it never stopped early)
SUFFIXES = ("izations", "ization", "ations", "ation", "nesses", "ness", "ities", "ity", "ously", "ous", "ives", "ive",
            "als", "al", "ed", "ing", "um", "ic", "es", "s")

# A7's frames: how the next step down is chosen among a place's direct foundations (all of lower rank).
A7_RULES = ("first name", "last name", "fewest foundations", "seed:1", "seed:2", "seed:3")
A7_REFERENCE = "first name"


# ------------------------------------------------------------------------------------------------ data
def read_axioms(path: Path, graph) -> tuple[bytearray, int]:
    """One byte per place: the bit set of its transitive axioms (BIT). 255 = not listed. Returns (bits, listed)."""
    bits = bytearray([255]) * len(graph.names)
    listed = 0
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            name, _, code = line.rstrip("\n").partition("\t")
            i = graph.id.get(name)
            if i is None:
                continue
            b = 0
            for ch in code:
                b |= BIT[ch]
            bits[i] = b
            listed += 1
    return bits, listed


def read_column(path: Path, graph, column: int, header: bool = False) -> list[str | None]:
    out: list[str | None] = [None] * len(graph.names)
    with open(path, encoding="utf-8") as fh:
        if header:
            next(fh)
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            i = graph.id.get(parts[0])
            if i is not None and len(parts) > column:
                out[i] = parts[column]
    return out


def area_of(module: str | None) -> str:
    if not module:
        return "?"
    parts = module.split(".")
    return parts[1] if parts[0] == "Mathlib" and len(parts) > 1 else parts[0]


def convert_axioms(src: Path, out: Path) -> int:
    """The four-column #place_modules TSV to `name<TAB>code` (gzip, deterministic: no time stamp)."""
    rows = []
    with open(src, encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4:
                continue
            code = "".join(sorted({CODE.get(a, "x") for a in parts[3].split(",") if a}))
            rows.append(f"{parts[0]}\t{code}\n")
    rows.sort()
    with open(out, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        gz.write("".join(rows).encode("utf-8"))
    return len(rows)


# ------------------------------------------------------------------------------------------------ A5
def constructive_share(places, axbits: bytearray, kinds: list[str | None], bad: int, kind: str | None) -> float | None:
    """The share of `places` (listed, and of the kind when one is given) whose axioms avoid every bit of `bad`."""
    n = good = 0
    for i in places:
        b = axbits[i]
        if b == 255 or (kind is not None and kinds[i] != kind):
            continue
        n += 1
        good += not (b & bad)
    return good / n if n else None


def a5_frames(places, axbits, kinds) -> dict[str, float | None]:
    out = {}
    for ax, bad in NONCONSTRUCTIVE.items():
        for kname, kind in KINDS.items():
            v = constructive_share(places, axbits, kinds, bad, kind)
            out[f"{ax}, {kname}"] = None if v is None else round(v, 4)
    return out


# ------------------------------------------------------------------------------------------------ A6
def tokens(name: str) -> list[str]:
    last = name.split(".")[-1].replace("'", "")
    return [t.lower() for t in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", last)]


def stem(word: str, tokenizer: str) -> str:
    word = word.lower()
    if tokenizer == "prefix6":
        return word[:6]
    if tokenizer == "suffix":
        for s in SUFFIXES:
            if word.endswith(s) and len(word) - len(s) >= 5:
                return word[: -len(s)]
    return word


def head(name: str) -> str | None:
    """The first word of the name's last component that is not a connective (IsCompact -> compact)."""
    return next((t for t in tokens(name) if t not in STOP and len(t) >= 3), None)


def representatives(concepts: list[int], graph, areas: list[str], tokenizer: str) -> dict[str, dict[str, int]]:
    """stem -> area -> the lowest-rank concept named by one word with that stem (IsCompact, Ideal, Cardinal.continuum:
    the last part of the name is the word, after connectives; ties: shorter name, then name)."""
    out: dict[str, dict[str, int]] = {}
    for i in concepts:
        h = head(graph.names[i])
        if h is None or "_" in graph.names[i].split(".")[-1] or [t for t in tokens(graph.names[i]) if t not in STOP] != [h]:
            continue
        s = stem(h, tokenizer)
        best = out.setdefault(s, {})
        a = areas[i]
        j = best.get(a)
        key = (graph.rank[i], len(graph.names[i]), graph.names[i])
        if j is None or key < (graph.rank[j], len(graph.names[j]), graph.names[j]):
            best[a] = i
    return out


def jaccard_distance(x: set[int], y: set[int]) -> float:
    union = len(x | y)
    return 1.0 - len(x & y) / union if union else 0.0


def stem_pairs(reps: dict[str, dict[str, int]], stems: list[str]) -> dict[str, list[tuple[int, int]]]:
    out = {}
    for s in stems:
        ids = sorted(reps.get(s, {}).values())
        out[s] = list(itertools.combinations(ids, 2))[:MAX_PAIRS]
    return out


class Reverse:
    """Who stands on whom, upwards (users of each place), only along edges that go up in rank."""

    def __init__(self, graph):
        n = len(graph.names)
        count = array("q", [0]) * (n + 1)
        rank = graph.rank
        for v in range(n):
            rv = rank[v]
            for u in graph.down(v):
                if rank[u] < rv:
                    count[u + 1] += 1
        for i in range(n):
            count[i + 1] += count[i]
        self.start = array("q", count)
        fill = array("q", count)
        self.users = array("i", [0]) * count[n]
        for v in range(n):
            rv = rank[v]
            for u in graph.down(v):
                if rank[u] < rv:
                    self.users[fill[u]] = v
                    fill[u] += 1

    def up(self, i: int):
        return self.users[self.start[i]:self.start[i + 1]]


def meet(graph, rev, a: int, b: int, slack: int = MEET_SLACK, cap: int = MEET_CAP) -> dict:
    """The lowest-rank place whose closure holds both a and b (ties: smaller name): both up-sets are walked in rank
    order, level by level, and the first rank level where they share a place gives the answer. Bounded: at most
    `slack` ranks above max(rank a, rank b) and `cap` visited places per side."""
    if a == b:
        return {"place": graph.names[a], "rank": graph.rank[a], "found": True}
    rank = graph.rank
    limit = max(rank[a], rank[b]) + slack
    marks = [{a}, {b}]
    heaps = [[(rank[a], a)], [(rank[b], b)]]
    visited = 0
    while heaps[0] or heaps[1]:
        level = min(h[0][0] for h in heaps if h)
        if level > limit or visited > cap:
            return {"place": None, "rank": None, "found": False, "bounded": True, "visited": visited}
        popped = [[], []]
        for side in (0, 1):
            h = heaps[side]
            while h and h[0][0] == level:
                _, v = heapq.heappop(h)
                popped[side].append(v)
                visited += 1
                for w in rev.up(v):
                    if w not in marks[side]:
                        marks[side].add(w)
                        heapq.heappush(h, (rank[w], w))
        both = sorted({v for side in (0, 1) for v in popped[side] if v in marks[1 - side] and rank[v] == level},
                      key=lambda v: graph.names[v])
        if both:
            return {"place": graph.names[both[0]], "rank": level, "found": True, "visited": visited}
    return {"place": None, "rank": None, "found": False, "bounded": False, "visited": visited}


def rank_pools(concepts: list[int], rank, seed: int, size: int = POOL) -> dict[int, list[int]]:
    """For each rank, a random sample of at most `size` concepts of that rank (the baseline draws from these, so the
    closures it needs stay few)."""
    by_rank: dict[int, list[int]] = {}
    for i in concepts:
        by_rank.setdefault(rank[i], []).append(i)
    rng = random.Random(seed)
    return {r: sorted(rng.sample(v, min(size, len(v)))) for r, v in sorted(by_rank.items())}


def baseline_pairs(a: int, b: int, pools: dict[int, list[int]], rank, areas, names_stem, rng, tol: int, k: int):
    """k random concept pairs (x, y), rank(x) within tol of rank(a), rank(y) within tol of rank(b), from two
    different areas, whose head stems differ."""
    def pool(r):
        return [i for d in range(-tol, tol + 1) for i in pools.get(r + d, ())]
    pa, pb = pool(rank[a]), pool(rank[b])
    out = []
    tries = 0
    while len(out) < k and tries < 50 * k and pa and pb:
        tries += 1
        x, y = rng.choice(pa), rng.choice(pb)
        if x != y and areas[x] != areas[y] and names_stem(x) != names_stem(y):
            out.append((x, y))
    return out


def module_distance(m1: str | None, m2: str | None) -> int:
    """Steps between two modules in the module tree (Mathlib.A.B and Mathlib.A.C: 2)."""
    p, q = (m1 or "").split("."), (m2 or "").split(".")
    common = 0
    for x, y in zip(p, q):
        if x != y:
            break
        common += 1
    return len(p) + len(q) - 2 * common


def below_share(value: float, baseline: list[float]) -> float | None:
    """1 when value is below the baseline's median, 0.5 on a tie, 0 above."""
    if not baseline:
        return None
    med = statistics.median(baseline)
    return 1.0 if value < med else 0.5 if value == med else 0.0


# ------------------------------------------------------------------------------------------------ A7
def found_route(graph, top: int, rule: str) -> list[int]:
    """A route down from the top that steps to any direct foundation of lower rank, chosen by `rule`, until a place
    of rank 0 or with no such foundation."""
    rng = random.Random(int(rule.split(":")[1])) if rule.startswith("seed:") else None
    route = [top]
    v = top
    while graph.rank[v] > 0:
        options = sorted((u for u in set(graph.down(v)) if graph.rank[u] < graph.rank[v]), key=lambda u: graph.names[u])
        if not options:
            break
        if rule == "first name":
            v = options[0]
        elif rule == "last name":
            v = options[-1]
        elif rule == "fewest foundations":
            v = min(options, key=lambda u: (len(graph.down(u)), graph.names[u]))
        else:
            v = rng.choice(options)
        route.append(v)
    return route


# ------------------------------------------------------------------------------------------------ authors
# Slogans that the authors of Mathlib modules state themselves (Apache-2.0; quoted at most 15 words, with the file).
# `test` names the measurement on the dependency data, or None when the data cannot test it (and `why`).
AUTHORS = [
    {"id": "U1", "quote": "we use the law of excluded middle (LEM) and the axiom of choice (AC) freely",
     "source": "Mathlib/Basic/Logic/Basic.lean, library note «decidable namespace»",
     "claim": "most places of Mathlib rest on Classical.choice", "test": "mathlib_choice"},
    {"id": "U2", "quote": "explicitly attempt to avoid the axiom of choice",
     "source": "Mathlib/Basic/Logic/Basic.lean, library note «decidable namespace»",
     "claim": "Decidable.* lemmas avoid Classical.choice more often than their root versions", "test": None,
     "why": "the Decidable namespace is ground (logic) in MathRank.lean, not ranked: no place carries its axioms"},
    {"id": "U3", "quote": "everything about limits is non-constructive in mathlib",
     "source": "Mathlib/CategoryTheory/Limits/Shapes/Biproducts.lean, implementation notes",
     "claim": "every place of the Mathlib.CategoryTheory.Limits modules rests on Classical.choice",
     "test": "limits_choice",
     "note": "the places free of choice are notations and index shapes, not limits"},
    {"id": "U4", "quote": "If `H ≤ K`, then `G/H ≃ G/K × K/H` constructively",
     "source": "Mathlib/GroupTheory/Coset/Basic.lean, Subgroup.quotientEquivProdOfLE'",
     "claim": "Subgroup.quotientEquivProdOfLE' avoids Classical.choice; Subgroup.quotientEquivProdOfLE "
              "(\"nonconstructively\") does not", "test": "coset_pair",
     "note": "the authors' constructive means computable data (a def Lean can run, not noncomputable); "
             "#print axioms also counts Classical.choice used inside proofs, so the axiom test is another "
             "frame of the same word"},
    {"id": "U5", "quote": "A `Nonempty` `Fintype` constructively contains an element.",
     "source": "Mathlib/Data/Fintype/Basic.lean, truncOfNonemptyFintype",
     "claim": "truncOfNonemptyFintype avoids Classical.choice", "test": "choice_free:truncOfNonemptyFintype",
     "note": "the authors' constructive means computable data (a def Lean can run, not noncomputable); "
             "#print axioms also counts Classical.choice used inside proofs, so the axiom test is another "
             "frame of the same word"},
    {"id": "U6", "quote": "A constructive embedding of a fintype `α` in another fintype `β`",
     "source": "Mathlib/Data/Fintype/EquivFin.lean, Function.Embedding.truncOfCardLE",
     "claim": "Function.Embedding.truncOfCardLE avoids Classical.choice",
     "test": "choice_free:Function.Embedding.truncOfCardLE",
     "note": "the authors' constructive means computable data (a def Lean can run, not noncomputable); "
             "#print axioms also counts Classical.choice used inside proofs, so the axiom test is another "
             "frame of the same word"},
    {"id": "U7", "quote": "A denumerable type is (constructively) bijective with `ℕ`.",
     "source": "Mathlib/Basic/Denumerable.lean, Denumerable",
     "claim": "the class Denumerable avoids Classical.choice", "test": "choice_free:Denumerable"},
    {"id": "U8", "quote": "Finsets in Lean are constructive in that they have an underlying `List`",
     "source": "Mathlib/Data/Finset/Defs.lean, module docstring",
     "claim": "the structure Finset avoids Classical.choice (only the axiom half of the claim: the data half, "
              "an enumerating list, is computability, which the dependency data does not record)",
     "test": "choice_free:Finset", "partly": True},
    {"id": "U9", "quote": "Then we specialize IVT to functions continuous on intervals.",
     "source": "Mathlib/Topology/Order/IntermediateValue.lean, module docstring",
     "claim": "intermediate_value_Icc stands on IsPreconnected.intermediate_value and isPreconnected_Icc",
     "test": "stands_on:intermediate_value_Icc:IsPreconnected.intermediate_value,isPreconnected_Icc"},
    {"id": "U10", "quote": "The proofs use results for quadratic characters on arbitrary finite fields",
     "source": "Mathlib/NumberTheory/LegendreSymbol/QuadraticReciprocity.lean, implementation notes",
     "claim": "legendreSym.quadratic_reciprocity stands on places of the module named there, "
              "NumberTheory.LegendreSymbol.QuadraticChar.GaussSum",
     "test": "module_in_closure:legendreSym.quadratic_reciprocity:Mathlib.NumberTheory.LegendreSymbol.QuadraticChar."
             "GaussSum"},
    {"id": "U10b", "quote": "which in turn are based on properties of quadratic Gauss sums",
     "source": "Mathlib/NumberTheory/LegendreSymbol/QuadraticReciprocity.lean, implementation notes",
     "claim": "legendreSym.quadratic_reciprocity also stands on places of the Gauss sum module (the docstring names "
              "NumberTheory.LegendreSymbol.GaussSum; at this pin it is Mathlib.NumberTheory.GaussSum)",
     "test": "module_in_closure:legendreSym.quadratic_reciprocity:Mathlib.NumberTheory.GaussSum",
     "note": "the step is quadraticChar_card_card using Char.card_pow_card (GaussSum.lean); rank rule v1 (before "
             "28.11.2026) counted every name under Char as ground, the core Char type, so the data lost it and "
             "disagreed with the authors; rule v2 (rank/RULES.md) makes Mathlib's own Char theorems places"},
    {"id": "U11", "quote": "The primary statement of Zorn's lemma is `exists_maximal_of_chains_bounded`.",
     "source": "Mathlib/Order/Zorn.lean, module docstring",
     "claim": "zorn_le, zorn_subset and zorn_superset stand on exists_maximal_of_chains_bounded",
     "test": "all_stand_on:exists_maximal_of_chains_bounded:zorn_le,zorn_subset,zorn_superset"},
    {"id": "U12", "quote": "This corresponds to the antisymmetry of the order.",
     "source": "Mathlib/SetTheory/Cardinal/SchroederBernstein.lean, notes on schroeder_bernstein",
     "claim": "the cardinal order (Cardinal.partialOrder) stands on Function.Embedding.schroeder_bernstein",
     "test": "stands_on:Cardinal.partialOrder:Function.Embedding.schroeder_bernstein"},
    {"id": "U13", "quote": "This file comes across as confusing to those who haven't yet used it",
     "source": "Mathlib/Order/Zorn.lean, module docstring (How-to)", "claim": "about readers, not about the proofs",
     "test": None, "why": "a claim about people; the dependency data has no readers in it"},
]


def module_places(modules: list[str | None], prefix: str) -> list[int]:
    return [i for i, m in enumerate(modules) if m and (m == prefix or m.startswith(prefix + "."))]


def author_measure(entry: dict, graph, axbits, modules, mathlib_share) -> dict:
    test = entry.get("test")
    out = {k: v for k, v in entry.items() if k != "test"}
    if test is None:
        out.update(measurable="no", measured=None, agrees=None)
        return out
    out["measurable"] = "partly" if entry.get("partly") else "yes"

    def choice(name):
        i = graph.id.get(name)
        if i is None or axbits[i] == 255:
            return None
        return bool(axbits[i] & 1)

    def closure_of(name):
        mask = graph.closure([graph.id[name]])
        return mask
    if test == "mathlib_choice":
        share = 1 - mathlib_share
        out.update(measured=f"{share:.1%} of listed places rest on Classical.choice", value=round(share, 4),
                   agrees=share >= 0.5)
    elif test == "limits_choice":
        ids = [i for i in module_places(modules, "Mathlib.CategoryTheory.Limits") if axbits[i] != 255]
        with_choice = sum(1 for i in ids if axbits[i] & 1)
        share = with_choice / len(ids) if ids else None
        free = sorted((graph.names[i] for i in ids if not axbits[i] & 1), key=lambda n: (graph.rank[graph.id[n]], n))
        out.update(measured=f"{with_choice:,} of {len(ids):,} places ({share:.1%}) rest on Classical.choice",
                   value=round(share, 4), places=len(ids), choice_free_examples=free[:8], agrees=share == 1.0)
    elif test == "coset_pair":
        a, b = choice("Subgroup.quotientEquivProdOfLE'"), choice("Subgroup.quotientEquivProdOfLE")
        out.update(measured=f"quotientEquivProdOfLE' uses Classical.choice: {a}; quotientEquivProdOfLE: {b}",
                   agrees=None if a is None or b is None else (a is False and b is True))
    elif test.startswith("choice_free:"):
        name = test.split(":", 1)[1]
        c = choice(name)
        out.update(measured=f"{name} uses Classical.choice: {c}", agrees=None if c is None else not c)
    elif test.startswith("stands_on:") or test.startswith("all_stand_on:"):
        _, x, ys = test.split(":")
        if test.startswith("stands_on:"):
            tops, needs = [x], ys.split(",")
        else:
            tops, needs = ys.split(","), [x]
        found = {}
        for t in tops:
            mask = closure_of(t)
            for y in needs:
                found[f"{t} ⊇ {y}"] = bool(mask[graph.id[y]])
        out.update(measured="; ".join(f"{k}: {v}" for k, v in found.items()), agrees=all(found.values()))
    elif test.startswith("module_in_closure:"):
        _, x, mods = test.split(":")
        mask = closure_of(x)
        found, names = {}, {}
        for m in mods.split(","):
            ids = [i for i in module_places(modules, m) if modules[i] == m]
            found[m] = (sum(1 for i in ids if mask[i]), len(ids))
            names[m] = sorted(graph.names[i] for i in ids if mask[i])[:6]
        out.update(measured="; ".join(f"{k}: {v[0]} of its {v[1]} places in the closure" for k, v in found.items()),
                   places_in_closure=names, agrees=all(v[0] > 0 for v in found.values()))
    return out


# ------------------------------------------------------------------------------------------------ run
def run(graph, lab, heights, log=print) -> dict:
    """The new sections of rank/aphorism-lab.json. `lab` is world/aphorism_lab.py (its summarise, contradiction,
    spearman and cone)."""
    import time
    t0 = time.time()
    path = ROOT / AXIOMS_TSV
    axbits, listed = read_axioms(path, graph)
    kinds = read_column(ROOT / "rank/mathlib-kinds.tsv", graph, 1, header=True)
    modules = read_column(ROOT / "rank/mathlib-modules.tsv", graph, 1)
    areas = [area_of(m) for m in modules]
    log(f"axioms listed for {listed:,} of {len(graph.names):,} places ({time.time() - t0:.0f} s)")

    wids = sorted(heights)
    tops = {w: graph.id[heights[w]["top"]] for w in wids}
    closures = {w: lab.cone(graph, tops[w], None) for w in wids}

    # ---- A5
    every = range(len(graph.names))
    mathlib = a5_frames(every, axbits, kinds)
    per_world = {w: a5_frames(closures[w], axbits, kinds) for w in wids}
    th5 = APHORISMS_MORE["A5"]["threshold"]
    both = {w: {**{f"closure: {f}": v for f, v in per_world[w].items()},
                **{f"Mathlib: {f}": v for f, v in mathlib.items()}} for w in wids}
    ref_values = sorted(v[A5_REFERENCE] for v in per_world.values() if v[A5_REFERENCE] is not None)
    counts = {"listed": listed, "places": len(graph.names),
              "codes": {}}
    for b in axbits:
        key = "unlisted" if b == 255 else "".join(ch for ch, bit in BIT.items() if b & bit) or "none"
        counts["codes"][key] = counts["codes"].get(key, 0) + 1
    a5 = {"mathlib": mathlib, "worlds": per_world, "axiom_sets": counts,
          "median_world_share": {f: statistics.median(v[f] for v in per_world.values() if v[f] is not None)
                                 for f in mathlib},
          "summary": {"worlds": lab.summarise(per_world, th5, A5_REFERENCE),
                      "mathlib": lab.summarise({"Mathlib": mathlib}, th5, A5_REFERENCE),
                      "both scopes": lab.summarise(both, th5, f"closure: {A5_REFERENCE}")}}
    log(f"A5 done ({time.time() - t0:.0f} s); reference median {statistics.median(ref_values):.3f}")

    # ---- A6
    concepts = [i for i in every if kinds[i] in CONCEPT_KINDS and (modules[i] or "").startswith("Mathlib.")
                and areas[i] not in OFF_AREAS and not graph.names[i].startswith("LibraryNote.")]
    pools = {seed: rank_pools(concepts, graph.rank, seed) for seed in SEEDS}
    reps_by_tok = {t: representatives(concepts, graph, areas, t) for t in TOKENIZERS}
    ref_reps = reps_by_tok["suffix"]
    declared = sorted({stem(w, "suffix") for w in WORDS})
    mech = sorted((s for s in ref_reps if s not in declared and len(ref_reps[s]) >= 2),
                  key=lambda s: (-len(ref_reps[s]), s))[:MECHANICAL]
    word_list = WORDS + mech        # contexts: a declared word or a mechanical stem (as a word)
    closure_cache: dict[int, set[int]] = {}

    def clos(i):
        c = closure_cache.get(i)
        if c is None:
            c = closure_cache[i] = _walk(graph, i)
        return c

    frames6: dict[str, dict] = {}
    for tok in TOKENIZERS:
        reps = reps_by_tok[tok]
        stem_of = {}
        for s, per_area in reps.items():
            for i in per_area.values():
                stem_of[i] = s
        pairs_by_word = {w: stem_pairs(reps, [stem(w, tok)])[stem(w, tok)] for w in word_list}
        for tol in TOLERANCES:
            for seed in SEEDS:
                rng = random.Random(seed)
                name = f"{tok} tol={tol} seed={seed}"
                per_word, rows = {}, []
                done: dict[tuple[int, int], dict] = {}
                for w in word_list:
                    shares = []
                    for a, b in pairs_by_word[w]:
                        if (a, b) not in done:
                            d = jaccard_distance(clos(a), clos(b))
                            base = [jaccard_distance(clos(x), clos(y)) for x, y in
                                    baseline_pairs(a, b, pools[seed], graph.rank, areas,
                                                   lambda i: stem(head(graph.names[i]) or "", tok), rng, tol, BASELINE)]
                            done[(a, b)] = {"a": a, "b": b, "d": d, "base": base, "below": below_share(d, base)}
                        r = done[(a, b)]
                        if r["below"] is not None:
                            shares.append(r["below"])
                    per_word[w] = sum(shares) / len(shares) if shares else None
                rows = list(done.values())
                valid = [r["below"] for r in rows if r["below"] is not None]
                frames6[name] = {"pairs": len(rows), "per_word": per_word,
                                 "all": sum(valid) / len(valid) if valid else None,
                                 "mean_d": statistics.mean(r["d"] for r in rows) if rows else None,
                                 "mean_baseline": statistics.mean(x for r in rows for x in r["base"]) if rows else None,
                                 "rows": rows if name == A6_REFERENCE else None}
        log(f"A6 tokenizer {tok} ({time.time() - t0:.0f} s)")
    th6 = APHORISMS_MORE["A6"]["threshold"]
    ref_rows = frames6[A6_REFERENCE]["rows"]
    # the meet (lowest common upper place) for the reference pairs and one baseline pair each
    rev = Reverse(graph)
    log(f"reverse graph ({time.time() - t0:.0f} s)")
    rng = random.Random(1)
    pair_table, meets, base_meets = [], [], []
    for r in ref_rows:
        a, b = r["a"], r["b"]
        m = meet(graph, rev, a, b)
        meets.append(m)
        base = baseline_pairs(a, b, pools[1], graph.rank, areas, lambda i: stem(head(graph.names[i]) or "", "suffix"),
                              rng, 2, 1)
        bm = meet(graph, rev, *base[0]) if base else None
        base_meets.append(bm)
        top = max(graph.rank[a], graph.rank[b])
        pair_table.append({
            "a": graph.names[a], "b": graph.names[b], "stem": stem(head(graph.names[a]) or "", "suffix"),
            "areas": [areas[a], areas[b]], "ranks": [graph.rank[a], graph.rank[b]],
            "closures": [len(clos(a)), len(clos(b))], "jaccard_distance": round(r["d"], 4),
            "baseline_median": round(statistics.median(r["base"]), 4) if r["base"] else None,
            "meet": m["place"], "meet_rank": m["rank"], "meet_gap": None if m["rank"] is None else m["rank"] - top,
            "meet_closure": len(clos(graph.id[m["place"]])) if m["place"] else None,
            "baseline_meet_gap": None if not bm or bm["rank"] is None else bm["rank"] - max(graph.rank[base[0][0]],
                                                                                          graph.rank[base[0][1]]),
            "module_distance": module_distance(modules[a], modules[b])})
    log(f"A6 meets ({time.time() - t0:.0f} s)")
    for p, m_found in zip(pair_table, meets):
        p["meet_bounded"] = m_found.get("bounded", False)
    gaps = [p["meet_gap"] for p in pair_table if p["meet_gap"] is not None]
    bgaps = [p["baseline_meet_gap"] for p in pair_table if p["baseline_meet_gap"] is not None]
    a6 = {"declared_words": WORDS, "mechanical_stems": mech, "baseline_pairs": BASELINE,
          "frames": {f: {k: v for k, v in d.items() if k not in ("rows", "per_word")} for f, d in frames6.items()},
          "per_word": {w: {f: d["per_word"][w] for f, d in frames6.items()} for w in word_list},
          "pairs": pair_table,
          "meet": {"pairs": len(pair_table), "found": len(gaps),
                   "stopped_early": sum(1 for m in meets if m.get("bounded")),
                   "median_gap": statistics.median(gaps) if gaps else None,
                   "baseline_pairs": sum(1 for m in base_meets if m is not None), "baseline_found": len(bgaps),
                   "baseline_stopped_early": sum(1 for m in base_meets if m and m.get("bounded")),
                   "baseline_median_gap": statistics.median(bgaps) if bgaps else None},
          "summary": {"all pairs": lab.summarise({"all": {f: d["all"] for f, d in frames6.items()}}, th6, A6_REFERENCE),
                      "per word": lab.summarise({w: {f: d["per_word"][w] for f, d in frames6.items()}
                                                 for w in word_list}, th6, A6_REFERENCE)}}

    # disagreement: "which of two pairs is nearer?" J (shared foundations), U (meet gap), M (module tree)
    usable = [p for p in pair_table if p["meet_gap"] is not None]
    near = lab.contradiction({"J: closure distance": [p["jaccard_distance"] for p in usable],
                              "U: rank from the pair up to its meet": [float(p["meet_gap"]) for p in usable],
                              "M: module distance": [float(p["module_distance"]) for p in usable]})
    near["contexts"] = "pairs of stem pairs (reference frame), meet found"

    # ---- A7
    a7: dict[str, dict] = {}
    found_len = []
    for w in wids:
        top = tops[w]
        r = graph.rank[top]
        a7[w] = {}
        for rule in A7_RULES:
            route = found_route(graph, top, rule)
            a7[w][rule] = round((len(route) - 1) / r, 4) if r else None
        found_len.append(float(len(found_route(graph, top, A7_REFERENCE)) - 1))
    th7 = APHORISMS_MORE["A7"]["threshold"]
    ratios = sorted(v[A7_REFERENCE] for v in a7.values() if v[A7_REFERENCE] is not None)
    a7_out = {"worlds": a7, "median_ratio": {rule: statistics.median(v[rule] for v in a7.values() if v[rule] is not None)
                                             for rule in A7_RULES},
              "summary": lab.summarise(a7, th7, A7_REFERENCE)}
    closure_size = [float(len(closures[w]) - 1) for w in wids]
    deeper = lab.contradiction({"R: Mathlib rank": [float(graph.rank[tops[w]]) for w in wids],
                                "C: closure size": closure_size,
                                "H: height on its own map": [float(heights[w]["top_rank"]) for w in wids],
                                "F: length of a found route": found_len})
    log(f"A7 done ({time.time() - t0:.0f} s); median ratio {statistics.median(ratios):.3f}")

    # ---- authors
    authors = [author_measure(e, graph, axbits, modules, mathlib[A5_REFERENCE]) for e in AUTHORS]
    return {"A5": a5, "A6": a6, "A7": a7_out, "authors": authors,
            "contradiction_near": near, "contradiction_deeper_with_found": deeper,
            "inputs_more": [AXIOMS_TSV, "rank/mathlib-kinds.tsv", "rank/mathlib-modules.tsv"]}


def _walk(graph, i):
    seen = {i}
    stack = [i]
    while stack:
        for u in graph.down(stack.pop()):
            if u not in seen:
                seen.add(u)
                stack.append(u)
    return seen


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("axioms")
    s.add_argument("src", type=Path)
    s.add_argument("--out", type=Path, default=ROOT / AXIOMS_TSV)
    a = ap.parse_args(argv)
    n = convert_axioms(a.src, a.out)
    print(f"{n:,} places; wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
