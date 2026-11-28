"""Aphorism lab: does a short claim about mathematics survive a change of frame? Standard library only.

    py -3 world/aphorism_lab.py --out rank/aphorism-lab.json

Design note: records/design/mathrpg/playing-mathematics/aphorism-lab-20261128.md (the desktop session's notebook).
An aphorism becomes a measurement (a number per context) and a verdict (a threshold). It is evaluated under every frame
of a declared family: a frame is a choice we made and could have made otherwise (a rotation of the map, a cone's cut,
a tie-break rule, a threshold). Reported per aphorism:

* frame invariance: the share of contexts whose verdict is the same under every frame of the family;
* universality: the share of contexts where the verdict holds in the reference frame (the one the game uses);
* the numbers themselves, and the verdicts at the threshold +-0.1.

And for the question "which of two results is deeper?" the disagreement between three translations (Mathlib rank,
closure size, height on its own map): pairs on which they disagree, and 3-cycles of their majority order (each
translation is a global order; what fails is the majority merge, a Condorcet cycle). The function and the JSON
keys keep the older name "contradiction".

Inputs (committed): rank/mathlib.tsv, rank/mathlib-edges.tsv, topology/world-heights.json, topology/catalogue.json;
for A5-A7 and the authors' slogans (world/aphorism_more.py) also rank/mathlib-axioms.tsv.gz, rank/mathlib-kinds.tsv and
rank/mathlib-modules.tsv.
The cones of the frame families are taken in Mathlib's place graph (depth = steps between places). The game's own maps
are Lean cone exports whose depth counts Lean's raw dependencies, plumbing included, so they reach fewer place steps;
A4 reads them from the world pages (worlds/*.html, generated, not committed) as the frame "game map" when they are
present, and the disagreement family takes the map's top rank from topology/world-heights.json.
"""
from __future__ import annotations

import argparse
import importlib.util
import itertools
import json
import math
import random
import sys
import time
import types
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "mathrpg-aphorism-lab/1"
DEPTHS = [2, 3, 4, 6, 8]          # cone cuts; None = no cut (Mathlib)
GAME = "game map"                 # A4's reference frame: the world's own page (a 6-step Lean cone export)
SEEDS = [1, 2, 3]                 # random tie-breaks for A3
ANGLES = 12                       # A1: 12 rotations x 2 (with reflection) = 24 frames

APHORISMS = {
    "A1": {"text": "Near on the map means similar foundations.", "threshold": 0.5},
    "A2": {"text": "Deeper results stand on more.", "threshold": 0.5},
    "A3": {"text": "The longest chain is the spine of the proof.", "threshold": 0.5},
    "A4": {"text": "Height on the map is the rank.", "threshold": 0.8},
}


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------------------------------------ small statistics
def average_ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    out = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        mean = (i + j) / 2 + 1
        for k in range(i, j + 1):
            out[order[k]] = mean
        i = j + 1
    return out


def spearman(xs: list[float], ys: list[float]) -> float | None:
    """Spearman's rho with average ranks for ties; None when either side is constant or there are < 3 values."""
    if len(xs) < 3:
        return None
    rx, ry = average_ranks(xs), average_ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((b - my) ** 2 for b in ry)
    if sxx == 0 or syy == 0:
        return None
    return sxy / math.sqrt(sxx * syy)


def verdicts(value: float | None, threshold: float) -> dict:
    """The verdict at the threshold and at +-0.1 (a threshold is a frame too)."""
    if value is None:
        return {"at": None, "minus": None, "plus": None}
    return {"at": value >= threshold, "minus": value >= threshold - 0.1, "plus": value >= threshold + 0.1}


# ------------------------------------------------------------------------------------------------ graph helpers
def cone(graph, top: int, depth: int | None) -> list[int]:
    """The top and every place it reaches in at most `depth` direct uses (all of its closure when depth is None)."""
    if depth is None:
        mask = graph.closure([top])
        return [i for i, v in enumerate(mask) if v]
    seen = {top: 0}
    queue = deque([top])
    while queue:
        v = queue.popleft()
        if seen[v] == depth:
            continue
        for u in graph.down(v):
            if u not in seen:
                seen[u] = seen[v] + 1
                queue.append(u)
    return list(seen)


def rank_within(graph, places: list[int]) -> dict[int, int]:
    """The longest chain below each place, counted among `places` only (roads that do not go down in Mathlib's rank,
    i.e. cut cycles, are ignored, as the rank tool does)."""
    inside = set(places)
    out: dict[int, int] = {}
    for v in sorted(places, key=lambda i: graph.rank[i]):
        r = 0
        rv = graph.rank[v]
        for u in graph.down(v):
            if u in inside and graph.rank[u] < rv:
                r = max(r, out[u] + 1)
        out[v] = r
    return out


def longest_chain(graph, top: int, tie: str) -> list[int]:
    """One longest chain down from the top in Mathlib's ranks. `tie` picks among the places one rank lower: "small"
    or "large" name, or "seed:<n>" (random)."""
    rng = random.Random(int(tie.split(":")[1])) if tie.startswith("seed:") else None
    chain = [top]
    v = top
    while graph.rank[v] > 0:
        options = sorted((u for u in set(graph.down(v)) if graph.rank[u] == graph.rank[v] - 1),
                         key=lambda u: graph.names[u])
        if not options:
            break
        v = options[0] if tie == "small" else options[-1] if tie == "large" else rng.choice(options)
        chain.append(v)
    return chain


def spine_share(graph, chain: list[int], closure: set[int], radius: int) -> float:
    """The share of the closure on the chain or within `radius` direct uses of it."""
    seen = set(chain)
    frontier = list(chain)
    for _ in range(radius):
        nxt = []
        for v in frontier:
            for u in graph.down(v):
                if u not in seen:
                    seen.add(u)
                    nxt.append(u)
        frontier = nxt
    return len(seen & closure) / len(closure)


# ------------------------------------------------------------------------------------------------ the aphorisms
def a1_near(positions: dict[str, tuple[float, float]], bits: dict[str, int], sizes: dict[str, int]) -> dict:
    """A1 over the pairs of atlas worlds: rho(map distance, Jaccard distance) under rotations/reflections, read in the
    plane and on the left-right axis only."""
    ids = sorted(positions)
    pairs = list(itertools.combinations(ids, 2))
    jac = []
    for a, b in pairs:
        inter = (bits[a] & bits[b]).bit_count()
        union = sizes[a] + sizes[b] - inter
        jac.append(1.0 - inter / union if union else 0.0)
    frames = {}
    for flip in (1, -1):
        for k in range(ANGLES):
            t = 2 * math.pi * k / ANGLES
            c, s = math.cos(t), math.sin(t)
            p = {w: (c * x - s * flip * y, s * x + c * flip * y) for w, (x, y) in positions.items()}
            plane = [math.dist(p[a], p[b]) for a, b in pairs]
            axis = [abs(p[a][0] - p[b][0]) for a, b in pairs]
            name = f"{'reflect+' if flip < 0 else ''}rotate {360 * k // ANGLES}"
            frames[name] = {"plane": spearman(plane, jac), "left-right": spearman(axis, jac)}
    return {"worlds": len(ids), "pairs": len(pairs), "frames": frames}


def a2_deep(ranks_by_depth: dict[str, list[int]], sizes: list[int]) -> dict:
    return {d: spearman(r, sizes) for d, r in ranks_by_depth.items()}


def summarise(per_context: dict[str, dict[str, float | None]], threshold: float, reference: str) -> dict:
    """per_context: context -> frame -> value. Invariance and universality, at the threshold and at +-0.1."""
    out = {}
    for key in ("at", "minus", "plus"):
        same = holds = counted = 0
        for values in per_context.values():
            vs = [verdicts(v, threshold)[key] for v in values.values() if v is not None]
            ref = verdicts(values.get(reference), threshold)[key]
            if not vs or ref is None:
                continue
            counted += 1
            same += all(v == vs[0] for v in vs)
            holds += bool(ref)
        out[key] = {"contexts": counted, "invariance": round(same / counted, 4) if counted else None,
                    "universality": round(holds / counted, 4) if counted else None}
    return out


def contradiction(translations: dict[str, list[float]]) -> dict:
    """"Which of two worlds is deeper?" Each translation orders the worlds. Pairs where two translations give strictly opposite
    answers, and 3-cycles of the majority order (no order agrees with the majority on all three pairs)."""
    names = list(translations)
    n = len(next(iter(translations.values())))
    disagree = 0
    pair_major: dict[tuple[int, int], int] = {}
    for i in range(n):
        for j in range(i + 1, n):
            signs = [(r[i] > r[j]) - (r[i] < r[j]) for r in translations.values()]
            strict = [s for s in signs if s]
            if 1 in strict and -1 in strict:
                disagree += 1
            pair_major[(i, j)] = (sum(signs) > 0) - (sum(signs) < 0)
    beats = [set() for _ in range(n)]
    for (i, j), m in pair_major.items():
        if m > 0:
            beats[i].add(j)
        elif m < 0:
            beats[j].add(i)
    cycles = 0
    for i, j, k in itertools.combinations(range(n), 3):
        if (j in beats[i] and k in beats[j] and i in beats[k]) or (k in beats[i] and j in beats[k] and i in beats[j]):
            cycles += 1
    pairwise = {}
    for a, b in itertools.combinations(names, 2):
        pairwise[f"{a}~{b}"] = spearman(translations[a], translations[b])
    total = n * (n - 1) // 2
    return {"readings": names, "worlds": n, "pairs": total, "disagreeing_pairs": disagree,
            "disagreeing_share": round(disagree / total, 4) if total else None,
            "majority_3_cycles": cycles, "triples": n * (n - 1) * (n - 2) // 6, "spearman": pairwise}


def game_page(audit, wid: str) -> dict | None:
    """The scene of the world's own page (tools/world_audit.py worlds), or None when the generated page is not here."""
    path = next((p for w, kind, p in audit.worlds() if w == wid and kind == "layered"), None)
    return audit.read_scene(path) if path is not None and path.exists() else None


# ------------------------------------------------------------------------------------------------ run
def run(log=lambda *a: print(*a, flush=True)) -> dict:
    t0 = time.time()
    gw = _module(ROOT / "world/gateways.py", "gateways")
    cat_mod = _module(ROOT / "world/catalogue.py", "catalogue")
    graph = gw.Graph(ROOT / "rank/mathlib.tsv", ROOT / "rank/mathlib-edges.tsv")
    log(f"graph {len(graph.names)} places ({time.time() - t0:.0f} s)")
    heights = json.loads((ROOT / "topology/world-heights.json").read_text(encoding="utf-8"))["worlds"]
    audit = _module(ROOT / "tools/world_audit.py", "world_audit")
    catalogue = json.loads((ROOT / "topology/catalogue.json").read_text(encoding="utf-8"))

    # A1: the atlas
    positions, bits, sizes = {}, {}, {}
    for w in catalogue["worlds"]:
        ids = [graph.id[n] for n in w.get("places", []) if n in graph.id]
        if not w.get("position") or not ids:
            continue
        mask = graph.closure(ids)
        positions[w["id"]] = (w["position"]["x"], w["position"]["y"])
        bits[w["id"]] = cat_mod.bits_of(mask)
        sizes[w["id"]] = sum(mask)
    a1 = a1_near(positions, bits, sizes)
    log(f"A1: {a1['worlds']} worlds ({time.time() - t0:.0f} s)")

    # A2, A3, A4: the layered worlds
    wids = sorted(heights)
    tops = {w: graph.id[heights[w]["top"]] for w in wids}
    closure_size, ranks_by_depth = [], {str(d): [] for d in DEPTHS}
    ranks_by_depth["mathlib"] = []
    a3: dict[str, dict] = {}
    a4: dict[str, dict] = {}
    for n, w in enumerate(wids):
        top = tops[w]
        closure = set(cone(graph, top, None))
        closure_size.append(len(closure) - 1)
        ranks_by_depth["mathlib"].append(graph.rank[top])
        a4[w] = {}
        for d in DEPTHS:
            places = cone(graph, top, d)
            inner = rank_within(graph, places)
            ranks_by_depth[str(d)].append(inner[top])
            a4[w][str(d)] = spearman([inner[i] for i in places], [graph.rank[i] for i in places])
        page = game_page(audit, w)
        if page is not None:
            nodes = [n for n in page["nodes"] if n["role"] not in ("anchor", "bedrock", "axiom") and n["name"] in graph.id]
            a4[w][GAME] = spearman([n["rank"] for n in nodes], [graph.rank[graph.id[n["name"]]] for n in nodes])
        a3[w] = {}
        for tie in ["small", "large"] + [f"seed:{s}" for s in SEEDS]:
            chain = longest_chain(graph, top, tie)
            for r in (1, 2):
                a3[w][f"{tie} r={r}"] = round(spine_share(graph, chain, closure, r), 4)
        if n % 20 == 0:
            log(f"  {n + 1}/{len(wids)} worlds ({time.time() - t0:.0f} s)")
    a2 = a2_deep(ranks_by_depth, closure_size)
    log(f"A2-A4 done ({time.time() - t0:.0f} s)")

    th = {k: v["threshold"] for k, v in APHORISMS.items()}
    result = {
        "format": FORMAT,
        "inputs": ["rank/mathlib.tsv", "rank/mathlib-edges.tsv", "topology/world-heights.json", "topology/catalogue.json"],
        "aphorisms": {k: dict(v) for k, v in APHORISMS.items()},
        "A1": {**a1, "summary": {
            "plane": summarise({"atlas": {f: v["plane"] for f, v in a1["frames"].items()}}, th["A1"], "rotate 0"),
            "left-right": summarise({"atlas": {f: v["left-right"] for f, v in a1["frames"].items()}}, th["A1"], "rotate 0"),
            "both readings": summarise({"atlas": {**{f"{f} plane": v["plane"] for f, v in a1["frames"].items()},
                                                  **{f"{f} left-right": v["left-right"] for f, v in a1["frames"].items()}}},
                                       th["A1"], "rotate 0 plane")}},
        "A2": {"worlds": len(wids), "rho": a2,
               "summary": summarise({"all worlds": a2}, th["A2"], "mathlib")},
        "A3": {"worlds": a3, "summary": summarise(a3, th["A3"], "small r=1")},
        "A4": {"worlds": a4, "summary": summarise(a4, th["A4"], GAME if any(GAME in v for v in a4.values()) else "6")},
        "contradiction": contradiction({"R: Mathlib rank": [float(x) for x in ranks_by_depth["mathlib"]],
                                        "C: closure size": [float(x) for x in closure_size],
                                        "H: height on its own map": [float(heights[w]["top_rank"]) for w in wids]}),
    }
    # A5-A7, the authors' slogans and two more disagreement families (world/aphorism_more.py; A1-A4 untouched)
    more = _module(ROOT / "world/aphorism_more.py", "aphorism_more")
    helpers = types.SimpleNamespace(summarise=summarise, contradiction=contradiction, cone=cone, spearman=spearman)
    extra = more.run(graph, helpers, heights, log=lambda m: log(f"{m} [{time.time() - t0:.0f} s total]"))
    result["aphorisms"].update({k: dict(v) for k, v in more.APHORISMS_MORE.items()})
    result["inputs"] += [p for p in extra.pop("inputs_more") if p not in result["inputs"]]
    result.update(extra)
    result["seconds"] = round(time.time() - t0)
    return result


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    result = run()
    a.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: result[k]["summary"] for k in ("A1", "A2", "A3", "A4", "A5", "A6", "A7")}, indent=1))
    for key in ("contradiction", "contradiction_near", "contradiction_deeper_with_found"):
        print(key, json.dumps(result[key], indent=1))
    print(json.dumps([{k: a.get(k) for k in ("id", "measurable", "measured", "agrees")} for a in result["authors"]],
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
