"""Meme lab: well-known jokes about mathematics, measured on Mathlib's dependency data. Standard library only.

    py -3 world/meme_lab.py --out rank/meme-lab.json

A meme is a compressed aphorism (records/design/mathrpg/playing-mathematics/aphorism-lab-20261128.md). The lab uses
the aphorism lab's harness (world/aphorism_lab.py: summarise, the threshold band +-0.1, cones) and the axiom table
(world/aphorism_more.py). The rules (28.11): text only, in our own words (the idea, not a caption); never about a
real person or project; every card shows a verdict and a number; laugh with mathematics, not at people.

Every meme gets at least two measurable translations where the data allows (the clear/vague test: a clear meme gives
the same verdict in every translation), a frame family, a literal threshold ("everything" = at least 90%) and a
direction threshold ("most" = at least 50%), and one label:

* invariant: the literal claim holds in every frame tried;
* frame: the literal verdict changes with the frame (or with the translation);
* exaggerated but the direction is right: the literal claim fails in every frame, the direction holds in the
  reference frame;
* refuted: the literal claim fails in every frame and so does its direction (an equation has no direction);
* not measurable: the dependency data cannot see what the meme talks about.

Second batch (HARDER, 28.11): relational, comparative and conditional claims ("A needs more than B", "if X then
deep", "the deepest results pass through R"). Each has two or three translations; each translation gets its own label
as above, and the claim gets "depends on the translation" when the translations' labels differ (supervaluation: a
clear claim has the same verdict under every translation, a vague one does not). Comparisons use the chance that a
random place of one side beats one of the other (ties count half), so every value stays a share between 0 and 1. A
further question several claims answer ("which of two areas is deeper?") gets the aphorism lab's disagreement count.
Extra input: rank/mathlib-modules.tsv (area = the second component of a place's module, e.g. Mathlib.Topology).

Inputs: rank/mathlib.tsv, rank/mathlib-edges.tsv, rank/mathlib-axioms.tsv.gz, rank/mathlib-kinds.tsv,
topology/world-heights.json (the 213 layered worlds; each world's closure is one more context). The rank rule the
tables were made with (rank/RULES.md) is detected from rank/mathlib-data-places.txt and recorded in the output.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import random
import statistics
import sys
import time
from array import array
from bisect import bisect_left, bisect_right
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "mathrpg-meme-lab/1"
LITERAL = 0.9         # "everything", "every proof", "all"
DIRECTION = 0.5       # "most"
KINDS = {"all places": None, "theorems": "theorem"}
LABELS = ("invariant", "frame", "exaggerated but the direction is right", "refuted", "not measurable",
          "depends on the translation")      # the last one: the second batch (HARDER), when translations disagree

# Our own words for each idea. `targets`: frame name -> the places whose presence in a closure the meme talks about.
MEMES = [
    {"id": "M1", "text": "Everything depends on the axiom of choice.", "kind": "axiom share",
     "translations": ["the share of places whose axioms include Classical.choice",
                      "the same share with propext, or all three standard axioms, counted as non-constructive"],
     "axioms": {"choice": 1, "choice or propext": 1 | 2, "any of the three": 1 | 2 | 4},
     "reference": "choice, all places"},
    {"id": "M2", "text": "Every proof is secretly Zorn's lemma.", "kind": "closure share",
     "translations": ["the share of places whose closure holds exists_maximal_of_chains_bounded (the authors' primary "
                      "statement of Zorn's lemma)",
                      "the share whose closure holds any of Mathlib's zorn_* lemmas or that statement"],
     "targets": {"primary statement": ["exists_maximal_of_chains_bounded"], "any zorn lemma": "zorn_*"},
     "reference": "primary statement, all places"},
    {"id": "M3", "text": "Everything is secretly a ring.", "kind": "closure share",
     "translations": ["the share of places whose closure holds the class Ring",
                      "the same with Semiring or CommRing"],
     "targets": {"Ring": ["Ring"], "Semiring": ["Semiring"], "CommRing": ["CommRing"]},
     "reference": "Ring, all places"},
    {"id": "M4", "text": "It's all just sets underneath.", "kind": "closure share",
     "translations": ["the share of places whose closure holds Set (in Lean, Set α is a function α → Prop: a type, "
                      "not the foundation)",
                      "the same with Set or Finset"],
     "targets": {"Set": ["Set"], "Set or Finset": ["Set", "Finset"]},
     "reference": "Set, all places",
     "note": "Lean's foundation is types and functions, not sets: Set is a place of rank 0 built on that ground. "
             "The meme is a story told in the set-theory frame; the numbers say how much of Mathlib passes through "
             "the place called Set"},
    {"id": "M5", "text": "Proving 1 + 1 = 2 takes hundreds of pages.", "kind": "depth",
     "place": "one_add_one_eq_two", "compare": "two_add_two_eq_four",
     "translations": ["source length: the lines of its proof in Mathlib's source (\"hundreds of pages\" = at "
                      "least 200 pages of 40 lines; \"long\" = at least 200 lines)",
                      "dependency depth: the share of Mathlib's places with a lower rank than one_add_one_eq_two "
                      "(\"hundreds of pages\" = among the deepest 10%) and the number of places in its closure "
                      "(\"hundreds\" = at least 200)",
                      "the proof term Lean builds: its nodes as a tree and as distinct subterms (a node counted as a "
                      "line: \"hundreds of pages\" = 8,000, \"hundreds\" = 200)",
                      "everything it uses down to Lean's core, plumbing included: the constants (the same thresholds)"],
     "reference": "depth, all places",
     "sizes": "world/data/proof-sizes.json", "nat": "nat_one_add_one", "page_lines": 40, "pages": 200,
     "tactic_lines": 3,      # lines 165-167 of Mathlib/Data/Nat/Cast/Defs.lean at the pin: rw, apply congrArg, decide
     "note": "constants are not pages: a page is text a person reads, a constant is a name Lean's kernel checks. The "
             "famous long road to 1 + 1 = 2 is Whitehead and Russell's Principia Mathematica, a different system "
             "built from logic; we make no claim about that book. Mathlib's statement holds in any additive monoid "
             "with a one (AddMonoidWithOne R); for the natural numbers alone, rfl checks it by computation"},
    {"id": "M6", "text": "π = 3.", "kind": "equation",
     "translations": ["the equation π = 3: refuted by any proved strict lower bound above 3",
                      "the loose translation \"π is 3 to one digit\": a proved 3 < π < 3.15"],
     "refuters": ["Real.pi_gt_three", "Real.pi_gt_d2", "Real.pi_gt_d4", "Real.pi_gt_d6", "Real.pi_gt_d20"],
     "loose": ["Real.pi_gt_three", "Real.pi_lt_d2"],
     "reference": "Real.pi_gt_three"},
    {"id": "M7", "text": "The proof is trivial and left to the reader.", "kind": "not measurable",
     "why": "it is about effort and readers; the dependency data records which places a proof stands on, not how "
            "hard a step feels or who was asked to fill it in (Lean accepts no step left to the reader)"},
]


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------------------------------------ graph helpers
class Users:
    """Every edge reversed (not only those going down in rank), so that up_set is the exact set of places whose
    closure (graph.closure) holds a seed."""

    def __init__(self, graph):
        n = len(graph.names)
        start, targets = graph.start, graph.targets
        count = array("q", [0]) * (n + 1)
        for j in targets:
            count[j + 1] += 1
        for i in range(n):
            count[i + 1] += count[i]
        self.start = array("q", count)
        fill = array("q", count)
        self.users = array("i", [0]) * count[n]
        for v in range(n):
            for u in targets[start[v]:start[v + 1]]:
                self.users[fill[u]] = v
                fill[u] += 1

    def up(self, i: int):
        return self.users[self.start[i]:self.start[i + 1]]


def up_set(users, n: int, seeds) -> bytearray:
    """1 for each place whose closure holds one of `seeds` (the seeds included)."""
    mark = bytearray(n)
    queue = deque()
    for s in seeds:
        if not mark[s]:
            mark[s] = 1
            queue.append(s)
    while queue:
        for u in users.up(queue.popleft()):
            if not mark[u]:
                mark[u] = 1
                queue.append(u)
    return mark


def share(places, hit, kinds, kind) -> float | None:
    """The share of `places` (of the kind, when one is given) for which hit(i) is true; hit(i) None = not counted."""
    n = good = 0
    for i in places:
        if kind is not None and kinds[i] != kind:
            continue
        h = hit(i)
        if h is None:
            continue
        n += 1
        good += bool(h)
    return round(good / n, 4) if n else None


def rule_version(graph) -> dict:
    """Which rank rule (rank/RULES.md) the rank table reflects: rule v2 (28.11.2026) makes Mathlib's own List, Option,
    PUnit, Unit, Array and Char declarations places; they are listed in rank/mathlib-data-places.txt."""
    path = ROOT / "rank/mathlib-data-places.txt"
    if not path.exists():
        return {"rule": "unknown", "why": "rank/mathlib-data-places.txt is missing"}
    names = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    present = sum(1 for n in names if n in graph.id)
    rule = "rule v2 (28.11.2026)" if present == len(names) else "rule v1 (before 28.11.2026)" if present == 0 \
        else "mixed"
    return {"rule": rule, "data_places_listed": len(names), "data_places_in_table": present,
            "places": len(graph.names), "edges": graph.edges}


# ------------------------------------------------------------------------------------------------ labels
def label(literal: dict, direction: dict | None, reference_holds_direction: bool | None) -> str:
    """literal/direction: summarise()["at"] over the Mathlib context (one context, every frame and translation).
    invariance 1 = the same verdict in every frame; universality = the verdict in the reference frame."""
    if literal["invariance"] is None:
        return "not measurable"
    if literal["invariance"] < 1:
        return "frame"
    if literal["universality"] == 1:
        return "invariant"
    if direction is not None and reference_holds_direction:
        return "exaggerated but the direction is right"
    return "refuted"


# ------------------------------------------------------------------------------------------------ M5 proof sizes
def proof_size_translations(meme: dict, entry: dict, lab) -> dict:
    """M5 read four ways (proof sizes from ProofSizes.lean, world/data/proof-sizes.json): source lines, the rank and
    closure measured above, the proof term, and everything used down to Lean's core. Each translation is yes/no against
    "hundreds of pages" (pages x lines per page units) and "hundreds" (the direction: at least `pages` units)."""
    sizes = json.loads((ROOT / meme["sizes"]).read_text(encoding="utf-8"))["proofs"]
    main, nat = sizes[meme["place"]], sizes[meme["nat"]]
    literal, hundreds = meme["pages"] * meme["page_lines"], meme["pages"]

    def translation(tid, values: dict, reference: str) -> dict:
        frames = {f: 1.0 if v >= literal else 0.0 for f, v in values.items()}
        direction = {f: 1.0 if v >= hundreds else 0.0 for f, v in values.items()}
        return {"id": tid, "values": values, "frames": frames, "direction_frames": direction, "reference": reference,
                **judge(frames, reference, lab, direction)}

    translations = [
        translation("source length", {"source lines": main["source_lines"]}, "source lines"),
        {"id": "dependency depth", "values": {"rank": entry["rank"], "closure": entry["closure"]},
         "frames": entry["frames"], "reference": meme["reference"], "summary": entry["summary"],
         "label": entry["label"]},
        translation("proof term", {"tree nodes, any AddMonoidWithOne": main["term_tree_nodes"],
                               "distinct subterms, any AddMonoidWithOne": main["term_dag_nodes"],
                               "tree nodes, ℕ by rfl": nat["term_tree_nodes"],
                               "distinct subterms, ℕ by rfl": nat["term_dag_nodes"]},
                "tree nodes, any AddMonoidWithOne"),
        translation("down to Lean's core", {"constants, any AddMonoidWithOne": main["transitive_constants"],
                                        "constants, ℕ by rfl": nat["transitive_constants"]},
                "constants, any AddMonoidWithOne"),
    ]
    labels = [r["label"] for r in translations]
    # The JSON keys "readings" and "readings_agree" predate the word "translation" (28.11) and are kept.
    return {"readings": translations, "proof_sizes": {"source": meme["sizes"], meme["place"]: main,
                                                   meme["nat"]: nat},
            "readings_agree": len(set(labels)) == 1, "label": combine(labels)}


# ------------------------------------------------------------------------------------------------ run
def run(log=lambda *a: print(*a, flush=True)) -> dict:
    t0 = time.time()
    gw = _module(ROOT / "world/gateways.py", "gateways")
    lab = _module(ROOT / "world/aphorism_lab.py", "aphorism_lab")
    more = _module(ROOT / "world/aphorism_more.py", "aphorism_more")
    graph = gw.Graph(ROOT / "rank/mathlib.tsv", ROOT / "rank/mathlib-edges.tsv")
    n = len(graph.names)
    rule = rule_version(graph)
    log(f"graph {n:,} places, {graph.edges:,} edges, {rule['rule']} ({time.time() - t0:.0f} s)")
    axbits, listed = more.read_axioms(ROOT / more.AXIOMS_TSV, graph)
    kinds = more.read_column(ROOT / "rank/mathlib-kinds.tsv", graph, 1, header=True)
    users = Users(graph)
    log(f"users built ({time.time() - t0:.0f} s)")
    heights = json.loads((ROOT / "topology/world-heights.json").read_text(encoding="utf-8"))["worlds"]
    wids = sorted(w for w in heights if heights[w]["top"] in graph.id)
    closures = {w: lab.cone(graph, graph.id[heights[w]["top"]], None) for w in wids}
    log(f"{len(wids)} world closures ({time.time() - t0:.0f} s)")
    every = range(n)

    def frames_over(places, hits: dict) -> dict:
        return {f"{name}, {kname}": share(places, hit, kinds, kind)
                for name, hit in hits.items() for kname, kind in KINDS.items()}

    def share_meme(meme, hits):
        ref = meme["reference"]
        mathlib = frames_over(every, hits)
        worlds = {w: frames_over(closures[w], hits) for w in wids}
        s_lit = lab.summarise({"Mathlib": mathlib}, LITERAL, ref)
        s_dir = lab.summarise({"Mathlib": mathlib}, DIRECTION, ref)
        return {"frames": mathlib, "worlds_median": {f: statistics.median(v[f] for v in worlds.values()
                                                                          if v[f] is not None) for f in mathlib},
                "summary": {"Mathlib": s_lit, "worlds": lab.summarise(worlds, LITERAL, ref),
                            "direction": s_dir, "direction worlds": lab.summarise(worlds, DIRECTION, ref)},
                "label": label(s_lit["at"], s_dir["at"], (mathlib[ref] or 0) >= DIRECTION)}

    out = []
    for meme in MEMES:
        entry = {k: v for k, v in meme.items() if k not in ("axioms", "targets", "refuters", "loose")}
        entry["thresholds"] = {"literal": LITERAL, "direction": DIRECTION}
        kind = meme["kind"]
        if kind == "axiom share":
            hits = {name: (lambda i, bad=bad: None if axbits[i] == 255 else bool(axbits[i] & bad))
                    for name, bad in meme["axioms"].items()}
            entry.update(share_meme(meme, hits))
            entry["axioms_listed"] = listed
        elif kind == "closure share":
            seeds, hits = {}, {}
            for name, target in meme["targets"].items():
                names = sorted(x for x in graph.id if x.startswith("zorn")) + ["exists_maximal_of_chains_bounded"] \
                    if target == "zorn_*" else target
                seeds[name] = sorted(set(names))
                mark = up_set(users, n, [graph.id[x] for x in seeds[name]])
                hits[name] = (lambda i, mark=mark: mark[i])
            entry["seeds"] = seeds
            entry["seed_ranks"] = {x: graph.rank[graph.id[x]] for names in seeds.values() for x in names}
            entry.update(share_meme(meme, hits))
        elif kind == "depth":
            i = graph.id[meme["place"]]
            r = graph.rank[i]
            size = sum(graph.closure([i])) - 1
            comp = graph.id[meme["compare"]]
            frames = {f"depth, {kname}": share(every, lambda j: graph.rank[j] < r, kinds, k)
                      for kname, k in KINDS.items()}
            frames["foundations"] = 1.0 if size >= 200 else 0.0     # "hundreds" as a yes/no frame
            ranks = sorted(graph.rank)
            entry.update(rank=r, closure=size, median_rank=statistics.median(ranks), highest_rank=ranks[-1],
                         compare={"place": meme["compare"], "rank": graph.rank[comp],
                                  "closure": sum(graph.closure([comp])) - 1},
                         frames=frames)
            s_lit = lab.summarise({"Mathlib": frames}, LITERAL, meme["reference"])
            s_dir = lab.summarise({"Mathlib": {k: v for k, v in frames.items() if k.startswith("depth")}},
                                  DIRECTION, meme["reference"])
            entry["summary"] = {"Mathlib": s_lit, "direction": s_dir}
            entry["translations_agree"] = len({v >= LITERAL for v in frames.values()}) == 1
            entry["label"] = label(s_lit["at"], s_dir["at"], frames[meme["reference"]] >= DIRECTION)
            if meme.get("sizes"):
                entry.update(proof_size_translations(meme, entry, lab))
        elif kind == "equation":
            found = {x: {"rank": graph.rank[graph.id[x]], "closure": sum(graph.closure([graph.id[x]])) - 1}
                     for x in meme["refuters"] + meme["loose"] if x in graph.id}
            frames = {x: 0.0 if x in found else None for x in meme["refuters"]}   # 0: the equation does not survive
            s_lit = lab.summarise({"Mathlib": frames}, 0.5, meme["reference"])
            entry.update(places=found, frames=frames, summary={"Mathlib": s_lit},
                         loose_holds=all(x in found for x in meme["loose"]),
                         label=label(s_lit["at"], None, None))
        else:
            entry["label"] = "not measurable"
        assert entry["label"] in LABELS
        out.append(entry)
        log(f"{meme['id']} {entry['label']} ({time.time() - t0:.0f} s)")
    ctx = {"graph": graph, "lab": lab, "more": more, "users": users, "axbits": axbits, "kinds": kinds,
           "tops": [graph.id[heights[w]["top"]] for w in wids], "closures": closures, "log": log, "t0": t0}
    hard, clash = run_harder(ctx)
    return {"format": FORMAT, "data": rule,
            "inputs": ["rank/mathlib.tsv", "rank/mathlib-edges.tsv", "rank/mathlib-axioms.tsv.gz",
                       "rank/mathlib-kinds.tsv", "topology/world-heights.json"],
            "thresholds": {"literal": LITERAL, "direction": DIRECTION}, "worlds": len(wids), "memes": out,
            "harder_inputs": ["rank/mathlib-modules.tsv (the module of each place; area = its second component)"],
            "harder": hard, "harder_contradiction": clash,
            "seconds": round(time.time() - t0)}


# ================================================================================================ second batch
# Harder inputs: relational, comparative and conditional claims. `translations`: id -> our translation of the claim (the
# frames of each are built in run_harder); `reference`: the translation and frame the game uses.
CT_BUILT = ("AlgebraicGeometry", "AlgebraicTopology", "Condensed")   # areas whose language is category theory
BROAD = {"analysis": ("Analysis", "MeasureTheory"),
         "algebra": ("Algebra", "RingTheory", "LinearAlgebra", "GroupTheory", "FieldTheory")}
MIN_AREA = 500        # an area of mathematics with fewer places is not compared
SAMPLE = 400          # sampled places per side when closures are counted (closure sizes are not in any table)
SEEDS = (1, 2, 3)
TOPS = (0.01, 0.05, 0.10)
A_LOT = (30, 100, 300)

HARDER = [
    {"id": "H1", "text": "Number theory is secretly analysis.", "kind": "closure share",
     "claim": "almost every place of number theory stands on analysis",
     "translations": {"real numbers": "the share of Mathlib.NumberTheory places whose closure holds the real numbers "
                                      "(Real), or the complex numbers (Complex)",
                      "analysis proper": "the share whose closure holds a place of Mathlib.Analysis, or the complex "
                                         "exponential Complex.exp"},
     "reference": "real numbers: Real, all places",
     "references": {"real numbers": "Real, all places", "analysis proper": "an Analysis place, all places"}},
    {"id": "H2", "text": "Analysis needs far more foundation than algebra.", "kind": "comparison",
     "claim": "a place of analysis stands on far more than a place of algebra",
     "translations": {"chance": "the chance that a random analysis place stands on more than a random algebra place "
                                "(ties half); \"far more\" = at least 90%, \"more\" = above 50%",
                      "medians": "the median analysis place against the median algebra place; \"far more\" = at least "
                                 "twice as much, \"more\" = more"},
     "reference": "chance: rank, by module, all places",
     "references": {"chance": "rank, by module, all places", "medians": "rank, by module, all places"}},
    {"id": "H3", "text": "Every deep theorem passes through the real numbers.", "kind": "conditional share",
     "claim": "if a result is among the deepest, its closure holds the real numbers",
     "translations": {"deepest of Mathlib": "the share of Mathlib's deepest 1%, 5% or 10% (by rank) whose closure "
                                            "holds Real",
                      "deepest of its area": "the same share for the deepest 1%, 5% or 10% of each area of "
                                             "mathematics, pooled (deep for its own subject)"},
     "reference": "deepest of Mathlib: deepest 5%, theorems",
     "references": {"deepest of Mathlib": "deepest 5%, theorems", "deepest of its area": "deepest 5%, theorems"}},
    {"id": "H4", "text": "Famous theorems are deeper than ordinary ones.", "kind": "comparison",
     "claim": "a famous theorem (a top of the 1000+ theorems catalogue) is deeper than an ordinary place like it",
     "translations": {"rank": "the share of the catalogue world tops with a higher rank than a random place of the "
                              "same kind and area (or the same kind only; ties half)",
                      "foundations": "the same with the number of places in the closure instead of the rank"},
     "reference": "rank: same kind and area, whole pool",
     "references": {"rank": "same kind and area, whole pool", "foundations": "same kind and area, seed 1"}},
    {"id": "H5", "text": "Topology is everywhere.", "kind": "closure share",
     "claim": "almost everything in mathematics stands on topology",
     "translations": {"places": "the share of Mathlib's places whose closure holds TopologicalSpace, or any place of "
                                "Mathlib.Topology",
                      "famous results": "the same share among the tops of the catalogue worlds (the 1000+ theorems "
                                        "project)"},
     "reference": "places: TopologicalSpace, all places",
     "references": {"places": "TopologicalSpace, all places", "famous results": "TopologicalSpace, all tops"}},
    {"id": "H6", "text": "Category theory is abstract nonsense that the rest of mathematics never uses.",
     "kind": "closure share",
     "claim": "outside category theory, almost nothing stands on it",
     "translations": {"places": "the share of places outside category theory whose closure is free of "
                                "CategoryTheory.Category (or of every place of Mathlib.CategoryTheory)",
                      "famous results": "the same share among the catalogue world tops",
                      "if used, a lot": "the conditional translation: of the places outside category theory that do "
                                        "stand on CategoryTheory.Category, the share whose closure holds at least 30, "
                                        "100 or 300 category theory places"},
     "reference": "places: Category, outside CategoryTheory, all places",
     "references": {"places": "Category, outside CategoryTheory, all places",
                    "famous results": "Category, outside CategoryTheory", "if used, a lot": "at least 100 places, seed 1"},
     "note": "\"abstract nonsense\" is a nickname, not a measurement; only \"never uses\" is measured. \"The rest\" is "
             "either everything outside Mathlib.CategoryTheory or also outside the areas written in its language "
             "(" + ", ".join(CT_BUILT) + ")"},
    {"id": "H7", "text": "If a theorem uses choice, it is deep.", "kind": "conditional share",
     "claim": "resting on the axiom of choice makes a theorem deep",
     "translations": {"strict conditional": "the share of theorems resting on Classical.choice (or with propext, or "
                                            "any of the three standard axioms) that are deeper than the median theorem "
                                            "(or among the deepest quarter)",
                      "tendency": "the chance that a theorem resting on the axiom is deeper than one that does not "
                                  "(ties half)"},
     "reference": "strict conditional: choice, deeper than the median",
     "references": {"strict conditional": "choice, deeper than the median", "tendency": "choice, theorems"}},
]


def auc(xs, ys) -> float | None:
    """The chance that a random x beats a random y, ties counting half (the Mann-Whitney statistic over |xs||ys|)."""
    if not xs or not ys:
        return None
    ys = sorted(ys)
    total = 0.0
    for x in xs:
        lo, hi = bisect_left(ys, x), bisect_right(ys, x)
        total += lo + (hi - lo) / 2
    return round(total / (len(xs) * len(ys)), 4)


def deepest(places, rank, k: float) -> list[int]:
    """The deepest share k of `places` by rank; every place tied with the last one counts too."""
    ranks = sorted((rank[i] for i in places), reverse=True)
    if not ranks:
        return []
    cut = ranks[max(0, math.ceil(k * len(ranks)) - 1)]
    return [i for i in places if rank[i] >= cut]


def beats_pool(t: int, value, pool_sorted: list) -> float:
    """The share of a sorted pool (holding t's own value once) that t beats, ties half, t itself left out."""
    v = value(t)
    lo, hi = bisect_left(pool_sorted, v), bisect_right(pool_sorted, v)
    return (lo + (hi - lo - 1) / 2) / (len(pool_sorted) - 1)


def judge(frames: dict, reference: str, lab, direction: dict | None = None) -> dict:
    """One translation: the literal verdict over its frames, the direction (\"most\", or \"more\") and the label."""
    direction = frames if direction is None else direction
    s_lit = lab.summarise({"Mathlib": frames}, LITERAL, reference)
    s_dir = lab.summarise({"Mathlib": direction}, DIRECTION, reference)
    ref = direction.get(reference)
    return {"summary": {"literal": s_lit, "direction": s_dir},
            "label": label(s_lit["at"], s_dir["at"], ref is not None and ref >= DIRECTION)}


def combine(labels: list[str]) -> str:
    """Supervaluation: a claim with the same label under every translation keeps it; otherwise it is vague."""
    return labels[0] if len(set(labels)) == 1 else "depends on the translation"


def run_harder(ctx: dict) -> tuple[list[dict], dict]:
    graph, lab, more, users = ctx["graph"], ctx["lab"], ctx["more"], ctx["users"]
    axbits, kinds, tops, log, t0 = ctx["axbits"], ctx["kinds"], ctx["tops"], ctx["log"], ctx["t0"]
    n, rank = len(graph.names), graph.rank
    modules = more.read_column(ROOT / "rank/mathlib-modules.tsv", graph, 1)
    area = [m.split(".")[1] if m and m.startswith("Mathlib.") and m.count(".") >= 1 else None for m in modules]
    sizes_by_area: dict[str, list[int]] = {}
    for i, a in enumerate(area):
        if a is not None:
            sizes_by_area.setdefault(a, []).append(i)
    areas = sorted(a for a, ps in sizes_by_area.items() if len(ps) >= MIN_AREA and a not in more.OFF_AREAS)
    in_area = lambda names: [i for i in range(n) if area[i] in names]
    size_cache: dict[int, int] = {}

    def size(i: int) -> int:
        if i not in size_cache:
            size_cache[i] = graph.closure([i]).count(1) - 1
        return size_cache[i]

    def up(names=None, places=None) -> bytearray:
        return up_set(users, n, [graph.id[x] for x in names] if names else places)

    def kind_ok(i, kind):
        return kind is None or kinds[i] == kind

    marks = {"Real": up(["Real"]), "Complex": up(["Complex"]), "Complex.exp": up(["Complex.exp"]),
             "an Analysis place": up(places=in_area({"Analysis"})),
             "TopologicalSpace": up(["TopologicalSpace"]), "a Topology place": up(places=in_area({"Topology"})),
             "Category": up(["CategoryTheory.Category"]), "any CategoryTheory place": up(places=in_area({"CategoryTheory"}))}
    log(f"harder: marks built ({time.time() - t0:.0f} s)")
    out = []

    def finish(spec, translations: dict, extra: dict) -> dict:
        entry = {k: v for k, v in spec.items() if k not in ("translations", "references")}
        entry["thresholds"] = {"literal": LITERAL, "direction": DIRECTION}
        entry["translations"] = []
        merged = {}
        for tid, t in translations.items():
            tref = spec["references"][tid]
            row = {"id": tid, "text": spec["translations"][tid], "reference": tref, **t,
                   **judge(t["frames"], tref, lab, t.get("direction_frames"))}
            entry["translations"].append(row)
            merged.update({f"{tid}: {f}": v for f, v in t["frames"].items()})
        entry["frames"] = merged
        entry["summary"] = {"Mathlib": lab.summarise({"Mathlib": merged}, LITERAL, spec["reference"])}
        labels = [t["label"] for t in entry["translations"]]
        entry["translations_agree"] = len(set(labels)) == 1
        entry["label"] = combine(labels)
        entry.update(extra)
        assert entry["label"] in LABELS and spec["reference"] in merged, spec["id"]
        log(f"{spec['id']} {entry['label']} {labels} ({time.time() - t0:.0f} s)")
        return entry

    def shares(places, names, kinds_=KINDS, negate=False):
        return {f"{m}, {kname}": share(places, (lambda i, mk=marks[m]: not mk[i]) if negate else marks[m].__getitem__,
                                       kinds, k) for m in names for kname, k in kinds_.items()}

    spec = {s["id"]: s for s in HARDER}

    # H1: number theory on the real numbers / on analysis
    nt = in_area({"NumberTheory"})
    out.append(finish(spec["H1"], {"real numbers": {"frames": shares(nt, ["Real", "Complex"])},
                                   "analysis proper": {"frames": shares(nt, ["an Analysis place", "Complex.exp"])}},
                      {"places": len(nt)}))

    # H2: analysis against algebra, by rank and by closure size
    sides = {"by module": ({"Analysis"}, {"Algebra"}), "broad": (set(BROAD["analysis"]), set(BROAD["algebra"]))}
    chance, medians, ratios, direction, sizes_seen = {}, {}, {}, {}, {}
    for aname, (an_areas, al_areas) in sides.items():
        for kname, k in KINDS.items():
            an = [i for i in in_area(an_areas) if kind_ok(i, k)]
            al = [i for i in in_area(al_areas) if kind_ok(i, k)]
            draws = {"rank": (None, [rank[i] for i in an], [rank[i] for i in al])}
            for seed in SEEDS[:2]:
                rng = random.Random(seed)
                xa, xb = rng.sample(an, min(SAMPLE, len(an))), rng.sample(al, min(SAMPLE, len(al)))
                draws[f"closure seed {seed}"] = (seed, [size(i) for i in xa], [size(i) for i in xb])
            for mname, (_, xs, ys) in draws.items():
                f = f"{mname}, {aname}, {kname}"
                chance[f] = auc(xs, ys)
                ma, mb = statistics.median(xs), statistics.median(ys)
                r = ma / mb if mb else (math.inf if ma else 1.0)
                ratios[f] = round(r, 2) if r != math.inf else None
                sizes_seen[f] = [len(xs), len(ys)]
                direction[f] = 1.0 if r > 1 else 0.0           # "more"
                medians[f] = [ma, mb, 1.0 if r >= 2 else 0.0]   # "far more" = at least twice
    log(f"harder: H2 closures ({time.time() - t0:.0f} s)")
    out.append(finish(spec["H2"], {
        "chance": {"frames": chance, "sides": sizes_seen},
        "medians": {"frames": {f: m[2] for f, m in medians.items()}, "direction_frames": direction,
                    "medians": {f: m[:2] for f, m in medians.items()}, "ratios": ratios}},
        {"sides": {"by module": ["Mathlib.Analysis", "Mathlib.Algebra"],
                   "broad": [", ".join(BROAD["analysis"]), ", ".join(BROAD["algebra"])]}}))

    # H3: the deepest places and the real numbers
    real = marks["Real"]
    t_all, t_area, counted = {}, {}, {}
    for k in TOPS:
        for kname, kd in KINDS.items():
            pool = [i for i in range(n) if kind_ok(i, kd)]
            deep = deepest(pool, rank, k)
            t_all[f"deepest {round(k * 100)}%, {kname}"] = share(deep, real.__getitem__, kinds, None)
            pooled = []
            for a in areas:
                pooled += deepest([i for i in sizes_by_area[a] if kind_ok(i, kd)], rank, k)
            t_area[f"deepest {round(k * 100)}%, {kname}"] = share(pooled, real.__getitem__, kinds, None)
            counted[f"deepest {round(k * 100)}%, {kname}"] = [len(deep), len(pooled)]
    per_area = {}
    for a in areas:
        deep = deepest([i for i in sizes_by_area[a] if kinds[i] == "theorem"], rank, 0.05)
        per_area[a] = share(deep, real.__getitem__, kinds, None)
    out.append(finish(spec["H3"], {"deepest of Mathlib": {"frames": t_all},
                                   "deepest of its area": {"frames": t_area, "per_area_deepest_5pct_theorems": per_area}},
                      {"counted": counted, "areas": areas, "real_rank": rank[graph.id["Real"]],
                       "all_places_on_real": share(range(n), real.__getitem__, kinds, None)}))

    # H4: catalogue world tops against ordinary places like them
    match = {"same kind and area": lambda i: (kinds[i], area[i]), "same kind": lambda i: kinds[i]}
    w_rank, w_size = {}, {}
    for mname, key in match.items():
        pools: dict = {}
        for i in range(n):
            pools.setdefault(key(i), []).append(i)
        sorted_ranks = {kk: sorted(rank[i] for i in ps) for kk, ps in pools.items() if any(key(t) == kk for t in tops)}
        w_rank[f"{mname}, whole pool"] = round(statistics.fmean(
            beats_pool(t, rank.__getitem__, sorted_ranks[key(t)]) for t in tops), 4)
        for seed in SEEDS:
            rng = random.Random(seed)
            wr = ws = 0.0
            for t in tops:
                pool = pools[key(t)]
                j = t
                while j == t:
                    j = rng.choice(pool)
                wr += (rank[t] > rank[j]) + 0.5 * (rank[t] == rank[j])
                ws += (size(t) > size(j)) + 0.5 * (size(t) == size(j))
            w_rank[f"{mname}, seed {seed}"] = round(wr / len(tops), 4)
            w_size[f"{mname}, seed {seed}"] = round(ws / len(tops), 4)
    theorem_ranks = [rank[i] for i in range(n) if kinds[i] == "theorem"]
    out.append(finish(spec["H4"], {"rank": {"frames": w_rank}, "foundations": {"frames": w_size}},
                      {"tops": len(tops), "median_rank_tops": statistics.median(rank[t] for t in tops),
                       "median_rank_theorems": statistics.median(theorem_ranks),
                       "median_closure_tops": statistics.median(size(t) for t in tops)}))
    log(f"harder: H4 ({time.time() - t0:.0f} s)")

    # H5: topology everywhere
    tnames = ["TopologicalSpace", "a Topology place"]
    tops_kinds = {"all tops": None, "theorem tops": "theorem"}
    p_frames = shares(range(n), tnames)
    inside = {f"{m}, all places": statistics.median(share(c, marks[m].__getitem__, kinds, None)
                                                       for c in ctx["closures"].values()) for m in tnames}
    out.append(finish(spec["H5"], {"places": {"frames": p_frames, "inside_worlds_median": inside},
                                   "famous results": {"frames": shares(tops, tnames, tops_kinds)}}, {}))

    # H6: category theory and the rest
    cnames = ["Category", "any CategoryTheory place"]
    rests = {"outside CategoryTheory": lambda i: area[i] != "CategoryTheory",
             "outside its areas": lambda i: area[i] != "CategoryTheory" and area[i] not in CT_BUILT}
    c_places, c_tops = {}, {}
    for rname, ok in rests.items():
        rest = [i for i in range(n) if ok(i)]
        for f, v in shares(rest, cnames, negate=True).items():
            m, kname = f.split(", ")
            c_places[f"{m}, {rname}, {kname}"] = v
        for f, v in shares([t for t in tops if ok(t)], cnames, {"all tops": None}, negate=True).items():
            c_tops[f"{f.split(', ')[0]}, {rname}"] = v
    ct_bits = bytearray(n)
    for i in sizes_by_area.get("CategoryTheory", []):
        ct_bits[i] = 1
    ct_int = int.from_bytes(ct_bits, "little")
    cat = marks["Category"]
    users_out = [i for i in range(n) if cat[i] and area[i] != "CategoryTheory"]
    rng = random.Random(1)
    sample = rng.sample(users_out, min(SAMPLE, len(users_out)))
    ct_counts = [(int.from_bytes(graph.closure([i]), "little") & ct_int).bit_count() for i in sample]
    lot = {f"at least {k} places, seed 1": round(sum(c >= k for c in ct_counts) / len(ct_counts), 4) for k in A_LOT}
    by_area = {}
    for i in users_out:
        by_area[area[i] or "outside Mathlib"] = by_area.get(area[i] or "outside Mathlib", 0) + 1
    out.append(finish(spec["H6"], {"places": {"frames": c_places}, "famous results": {"frames": c_tops},
                                   "if used, a lot": {"frames": lot, "median_ct_places": statistics.median(ct_counts),
                                                      "sampled": len(sample), "users": len(users_out)}},
                      {"users_by_area": dict(sorted(by_area.items(), key=lambda kv: -kv[1])[:8])}))
    log(f"harder: H6 ({time.time() - t0:.0f} s)")

    # H7: choice and depth (theorems; an unlisted place is not counted)
    axioms = {"choice": 1, "choice or propext": 1 | 2, "any of the three": 1 | 2 | 4}
    listed = [i for i in range(n) if axbits[i] != 255]
    th = [i for i in listed if kinds[i] == "theorem"]
    th_ranks = sorted(rank[i] for i in th)
    cuts = {"deeper than the median": statistics.median(th_ranks),
            "among the deepest quarter": th_ranks[(3 * len(th_ranks)) // 4]}
    strict, tendency, converse = {}, {}, {}
    for aname, bad in axioms.items():
        users_ax = [i for i in th if axbits[i] & bad]
        for cname, cut in cuts.items():
            strict[f"{aname}, {cname}"] = round(sum(rank[i] > cut for i in users_ax) / len(users_ax), 4)
            deep = [i for i in th if rank[i] > cut]
            converse[f"{aname}, {cname}"] = round(sum(bool(axbits[i] & bad) for i in deep) / len(deep), 4)
        for kname, kd in {"theorems": "theorem", "all places": None}.items():
            pool = [i for i in listed if kind_ok(i, kd)]
            tendency[f"{aname}, {kname}"] = auc([rank[i] for i in pool if axbits[i] & bad],
                                                [rank[i] for i in pool if not axbits[i] & bad])
    out.append(finish(spec["H7"], {"strict conditional": {"frames": strict},
                                   "tendency": {"frames": tendency}},
                      {"cuts": cuts, "converse": converse,
                       "theorems": len(th), "on_choice": sum(1 for i in th if axbits[i] & 1)}))

    # Which of two areas is deeper? H2 answers with rank and with closure size, H3 with the real numbers, H7 with the
    # axiom of choice. Four translations, one order per translation; pairs of areas where two disagree, and 3-cycles.
    rng = random.Random(1)
    med_size = {a: statistics.median(size(i) for i in rng.sample(sizes_by_area[a], min(SAMPLE, len(sizes_by_area[a]))))
                for a in areas}
    translations = {"median rank (H2)": [statistics.median(rank[i] for i in sizes_by_area[a]) for a in areas],
                "median foundations (H2)": [med_size[a] for a in areas],
                "share on Real (H3)": [share(sizes_by_area[a], real.__getitem__, kinds, None) for a in areas],
                "share on choice (H7)": [share(sizes_by_area[a], lambda i: None if axbits[i] == 255 else bool(axbits[i] & 1),
                                               kinds, None) for a in areas]}
    clash = lab.contradiction(translations)
    clash["areas"] = areas
    clash["values"] = {name: dict(zip(areas, vs)) for name, vs in translations.items()}
    clash["question"] = "which of two areas of mathematics is deeper?"
    log(f"harder: disagreement over {len(areas)} areas ({time.time() - t0:.0f} s)")
    return out, clash


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    result = run()
    a.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    for m in result["memes"]:
        print(m["id"], m["label"], json.dumps(m.get("frames"), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
