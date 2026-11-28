"""Contextual lab: can translations of aphorisms be contextual in the strict (sheaf-theoretic) sense? Standard library only.

    py -3 world/contextual_lab.py --out rank/aphorism-contextual.json

Design note: records/design/mathrpg/playing-mathematics/aphorism-lab-20261128.md, section 7 (the desktop session's
notebook). Inputs (committed): rank/mathlib.tsv, rank/mathlib-edges.tsv, topology/world-heights.json.

Definitions used (Known):
* Measurement scenario and empirical model: Abramsky and Brandenburger, "The sheaf-theoretic structure of non-locality
  and contextuality", New J. Phys. 13 (2011) 113036. Measurements X, outcomes O, a cover of contexts (maximal sets of
  measurements made together); an empirical model gives each context C a distribution e_C on O^C.
* Contextual fraction: Abramsky, Barbosa and Mansfield, PRL 119 (2017) 050504. NCF = max { lambda : lambda * d <= e
  contextwise for some noncontextual (global) d }, i.e. the linear program
      maximise sum_g w_g  over w >= 0 on global assignments g in O^X,
      subject to  sum_{g : g|C = s} w_g <= e_C(s)   for every context C and joint outcome s;
  CF = 1 - NCF. CF = 0 exactly when e has a global section (a joint distribution); CF = 1 is strong contextuality.
* Contextuality-by-Default for cyclic systems of binary variables (Kujala, Dzhafarov and Larsson, PRL 115 (2015)
  150401): with +-1 values, a cyclic system of rank n is noncontextual iff
      s_odd(<R_1 R_2>_1, ..., <R_n R_1>_n) <= n - 2 + sum_i |<R_i>_i - <R_i>_{i-1}|,
  s_odd = the largest sum of the n terms with an odd number of them negated. It separates signalling (inconsistent
  marginals, the Delta term) from contextuality proper; the contextual fraction does not.

Two elementary facts the lab checks (proved in section 7 of the note; not claimed as new):
* Sample lemma. If every measurement has, on every sample, one value whatever the context, and every context is
  evaluated on the same samples, the model is noncontextual: the mixture of the samples' own assignments is a global
  section. Deterministic measurements of one data set can become contextual only if a shared measurement changes with the
  context, or if contexts are evaluated on different samples.
* Signalling bound. CF >= the largest total-variation distance between two marginals of one measurement, because a
  noncontextual part has equal marginals and the remainder has mass 1 - lambda.

The scenario is CHSH-shaped (a 4-cycle). A page of a world shows one map, cut at depth d, and highlights one longest
chain, chosen by a tie-break t. Contexts are the frames (d, t), d in {3, 6} place steps, t in {small, large name}:
  A@d  "Height on the map is the rank" (A4 of the aphorism lab) read on the map cut at d;
  B@t  "The longest chain is the spine" (A3) read with the chain chosen by t.
Two versions of B: "mathlib" (the chain and the share in Mathlib's whole closure: B depends on t only) and "on the map"
(the chain is found on the map one is looking at, and the share is of that map: B depends on d as well). A third run
gives each world to one context only (a seeded random design, as in a Bell test), to calibrate what finite samples
alone produce. Verdicts use three threshold frames: the aphorism lab's thresholds (A 0.8, B 0.5), each measurement's
median pooled over its contexts, and the median inside each context (a frame-relative threshold, which removes most
of the signalling by construction and so lets contextuality proper show if there is any).
"""
from __future__ import annotations

import argparse
import importlib.util
import itertools
import json
import random
import statistics
import sys
import time
from collections import Counter, deque
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "mathrpg-aphorism-contextual/1"
CUTS = [3, 6]
TIES = ["small", "large"]
RADIUS = 1
THRESHOLDS = {"A": 0.8, "B": 0.5}
DISJOINT_SEEDS = 200


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------------------------------------ linear programming
def simplex_max(c, A, b):
    """Maximise c.x subject to A x <= b, x >= 0, for b >= 0 (so the slack basis is feasible and no phase 1 is needed).
    Dense tableau in exact Fractions, Bland's rule (no cycling). Returns (value, x)."""
    m, n = len(A), len(c)
    b = [Fraction(v) for v in b]
    if any(v < 0 for v in b):
        raise ValueError("simplex_max needs b >= 0")
    T = [[Fraction(v) for v in row] + [Fraction(int(i == j)) for j in range(m)] + [b[i]] for i, row in enumerate(A)]
    cost = [Fraction(v) for v in c] + [Fraction(0)] * m
    basis = [n + i for i in range(m)]
    while True:
        enter = None
        for j in range(n + m):                                   # Bland: the smallest improving index enters
            if cost[j] - sum(cost[basis[i]] * T[i][j] for i in range(m)) > 0:
                enter = j
                break
        if enter is None:
            break
        leave = None
        for i in range(m):                                       # min ratio; ties by the smallest basic index
            if T[i][enter] > 0:
                ratio = T[i][-1] / T[i][enter]
                if leave is None or ratio < leave[0] or (ratio == leave[0] and basis[i] < basis[leave[1]]):
                    leave = (ratio, i)
        if leave is None:
            raise ValueError("unbounded")
        r = leave[1]
        p = T[r][enter]
        T[r] = [v / p for v in T[r]]
        for i in range(m):
            if i != r and T[i][enter] != 0:
                f = T[i][enter]
                T[i] = [a - f * bb for a, bb in zip(T[i], T[r])]
        basis[r] = enter
    x = [Fraction(0)] * (n + m)
    for i, j in enumerate(basis):
        x[j] = T[i][-1]
    x = x[:n]
    return sum(ci * xi for ci, xi in zip(cost, x)), x


# ------------------------------------------------------------------------------------------------ empirical models
def empirical(rows: dict[tuple, list[tuple]]) -> dict[tuple, dict[tuple, Fraction]]:
    """context -> list of joint outcomes (one per sample) => context -> joint outcome -> exact frequency."""
    out = {}
    for ctx, samples in rows.items():
        if not samples:
            raise ValueError(f"context {ctx} has no samples")
        counts = Counter(samples)
        out[ctx] = {s: Fraction(k, len(samples)) for s, k in counts.items()}
    return out


def measurements_of(model) -> list[str]:
    return sorted({m for ctx in model for m in ctx})


def marginal(model, ctx: tuple, m: str) -> dict:
    i = ctx.index(m)
    out: dict = {}
    for s, p in model[ctx].items():
        out[s[i]] = out.get(s[i], Fraction(0)) + p
    return out


def signalling(model) -> dict:
    """For each measurement in two or more contexts: the largest total-variation distance between its marginals."""
    per = {}
    for m in measurements_of(model):
        ctxs = [c for c in model if m in c]
        worst = Fraction(0)
        for c1, c2 in itertools.combinations(ctxs, 2):
            p, q = marginal(model, c1, m), marginal(model, c2, m)
            tv = sum(abs(p.get(o, 0) - q.get(o, 0)) for o in set(p) | set(q)) / 2
            worst = max(worst, tv)
        if len(ctxs) > 1:
            per[m] = worst
    return {"per_measurement": per, "max": max(per.values(), default=Fraction(0))}


def contextual_fraction(model, outcomes: dict[str, list] | None = None) -> dict:
    """CF by the Abramsky-Barbosa-Mansfield linear program. `outcomes`: measurement -> outcome list (default: the
    outcomes seen). Returns CF, NCF and the noncontextual part (nonzero weights on global assignments)."""
    ms = measurements_of(model)
    if outcomes is None:
        outcomes = {m: sorted({s[c.index(m)] for c in model if m in c for s in model[c]}, key=repr) for m in ms}
    globals_ = list(itertools.product(*(outcomes[m] for m in ms)))
    pos = {m: i for i, m in enumerate(ms)}
    rows, rhs = [], []
    for ctx in sorted(model, key=repr):
        for s in itertools.product(*(outcomes[m] for m in ctx)):
            rows.append([int(all(g[pos[m]] == v for m, v in zip(ctx, s))) for g in globals_])
            rhs.append(model[ctx].get(s, Fraction(0)))
    value, w = simplex_max([1] * len(globals_), rows, rhs)
    for row, r in zip(rows, rhs):                                # the witness must satisfy every constraint
        assert sum(a * x for a, x in zip(row, w)) <= r
    return {"CF": 1 - value, "NCF": value, "measurements": ms,
            "noncontextual_part": {"|".join(map(str, g)): x for g, x in zip(globals_, w) if x}}


def cbd_cyclic(model, order: list[str], plus=True) -> dict:
    """Kujala-Dzhafarov-Larsson criterion for a cyclic system: order R_1..R_n, context i holds R_i and R_{i+1}.
    Outcome `plus` counts +1, anything else -1."""
    n = len(order)
    ctx_of = []
    for i in range(n):
        pair = {order[i], order[(i + 1) % n]}
        found = [c for c in model if set(c) == pair]
        if len(found) != 1:
            raise ValueError(f"no single context for {sorted(pair)}")
        ctx_of.append(found[0])
    sign = lambda o: 1 if o == plus else -1

    def mean(ctx, m):
        return sum(p * sign(o) for o, p in marginal(model, ctx, m).items())

    corr = []
    for i, ctx in enumerate(ctx_of):
        a, b = ctx.index(order[i]), ctx.index(order[(i + 1) % n])
        corr.append(sum(p * sign(s[a]) * sign(s[b]) for s, p in model[ctx].items()))
    s_odd = max(sum(x if k not in flips else -x for k, x in enumerate(corr))
                for r in range(1, n + 1, 2) for flips in itertools.combinations(range(n), r))
    delta = sum(abs(mean(ctx_of[i], order[i]) - mean(ctx_of[i - 1], order[i])) for i in range(n))
    bound = n - 2 + delta
    return {"correlations": corr, "s_odd": s_odd, "delta": delta, "bound": bound, "contextual": s_odd > bound,
            "excess": s_odd - bound}


# ------------------------------------------------------------------------------------------------ measurements from data
def chain_on(graph, lab, top: int, places: list[int], tie: str) -> list[int]:
    """One longest chain down from the top among `places` (rank counted inside them, as aphorism_lab.rank_within)."""
    inner = lab.rank_within(graph, places)
    inside = set(places)
    chain, v = [top], top
    while inner[v] > 0:
        options = sorted((u for u in set(graph.down(v)) if u in inside and graph.rank[u] < graph.rank[v]
                          and inner[u] == inner[v] - 1), key=lambda u: graph.names[u])
        v = options[0] if tie == "small" else options[-1]
        chain.append(v)
    return chain


def world_values(graph, lab, top: int) -> dict:
    """The raw numbers of one world: A at each cut; B in Mathlib per tie; B on the map per (cut, tie)."""
    out = {"A": {}, "B mathlib": {}, "B on map": {}}
    closure = set(lab.cone(graph, top, None))
    for t in TIES:
        out["B mathlib"][t] = lab.spine_share(graph, lab.longest_chain(graph, top, t), closure, RADIUS)
    for d in CUTS:
        places = lab.cone(graph, top, d)
        inner = lab.rank_within(graph, places)
        out["A"][d] = lab.spearman([inner[i] for i in places], [graph.rank[i] for i in places])
        for t in TIES:
            out["B on map"][f"{d},{t}"] = lab.spine_share(graph, chain_on(graph, lab, top, places, t), set(places),
                                                          RADIUS)
    return out


def contexts() -> list[tuple[str, str]]:
    return [(f"A@{d}", f"B@{t}") for d in CUTS for t in TIES]


def joint_rows(worlds: dict[str, dict], version: str, thresholds: dict[str, float],
               assign: dict[str, tuple] | None = None) -> dict:
    """context -> joint verdicts over the worlds evaluated there (all worlds, or the ones `assign` gives it)."""
    rows = {c: [] for c in contexts()}
    for w, r in worlds.items():
        for d in CUTS:
            for t in TIES:
                ctx = (f"A@{d}", f"B@{t}")
                if assign is not None and assign[w] != ctx:
                    continue
                a = r["A"][d]
                b = r["B mathlib"][t] if version == "mathlib" else r["B on map"][f"{d},{t}"]
                if a is None or b is None:
                    continue
                key = "/".join(ctx)
                ta = thresholds.get(f"A@{d} in {key}", thresholds.get(f"A@{d}"))
                tb = thresholds.get(f"B@{t} in {key}", thresholds.get(f"B@{t}"))
                rows[ctx].append((a >= ta, b >= tb))
    return rows


def threshold_frames(worlds: dict[str, dict], version: str) -> dict[str, dict[str, float]]:
    """"lab": the aphorism lab's thresholds; "median": each measurement's median pooled over its contexts;
    "context median": the median inside each context (a frame-relative word: "a spine for this map")."""
    pooled: dict[str, list[float]] = {f"A@{d}": [] for d in CUTS} | {f"B@{t}": [] for t in TIES}
    for r in worlds.values():
        for d in CUTS:
            if r["A"][d] is not None:
                pooled[f"A@{d}"].append(r["A"][d])
            for t in TIES:
                pooled[f"B@{t}"].append(r["B mathlib"][t] if version == "mathlib" else r["B on map"][f"{d},{t}"])
    per_context: dict[str, list[float]] = {}
    for r in worlds.values():
        for d in CUTS:
            for t in TIES:
                key = f"A@{d}/B@{t}"
                if r["A"][d] is not None:
                    per_context.setdefault(f"A@{d} in {key}", []).append(r["A"][d])
                per_context.setdefault(f"B@{t} in {key}", []).append(
                    r["B mathlib"][t] if version == "mathlib" else r["B on map"][f"{d},{t}"])
    lab = {m: THRESHOLDS[m[0]] for m in pooled}
    return {"lab": lab, "median": {m: statistics.median(v) for m, v in pooled.items()},
            "context median": {m: statistics.median(v) for m, v in per_context.items()}}


def analyse(model) -> dict:
    cf = contextual_fraction(model, {m: [False, True] for m in measurements_of(model)})
    sig = signalling(model)
    order = [f"A@{CUTS[0]}", f"B@{TIES[0]}", f"A@{CUTS[1]}", f"B@{TIES[1]}"]
    cbd = cbd_cyclic(model, order)
    return {
        "empirical": {"/".join(c): {f"{'T' if s[0] else 'F'}{'T' if s[1] else 'F'}": float(p)
                                    for s, p in sorted(model[c].items())} for c in model},
        "CF": float(cf["CF"]), "CF_exact": str(cf["CF"]),
        "noncontextual_part": {k: float(v) for k, v in cf["noncontextual_part"].items()},
        "signalling": {m: float(v) for m, v in sig["per_measurement"].items()}, "signalling_max": float(sig["max"]),
        "CF_minus_signalling_bound": float(cf["CF"] - sig["max"]),
        "cbd": {"order": order, "correlations": [float(x) for x in cbd["correlations"]], "s_odd": float(cbd["s_odd"]),
                "delta": float(cbd["delta"]), "bound": float(cbd["bound"]), "contextual": cbd["contextual"],
                "excess": float(cbd["excess"])},
    }


# ------------------------------------------------------------------------------------------------ run
def run(log=lambda *a: print(*a, flush=True)) -> dict:
    t0 = time.time()
    lab = _module(ROOT / "world/aphorism_lab.py", "aphorism_lab")
    gw = _module(ROOT / "world/gateways.py", "gateways")
    graph = gw.Graph(ROOT / "rank/mathlib.tsv", ROOT / "rank/mathlib-edges.tsv")
    log(f"graph {len(graph.names)} places ({time.time() - t0:.0f} s)")
    heights = json.loads((ROOT / "topology/world-heights.json").read_text(encoding="utf-8"))["worlds"]
    worlds = {}
    for n, w in enumerate(sorted(heights)):
        worlds[w] = world_values(graph, lab, graph.id[heights[w]["top"]])
        if n % 40 == 0:
            log(f"  {n + 1}/{len(heights)} worlds ({time.time() - t0:.0f} s)")
    result = {"format": FORMAT,
              "inputs": ["rank/mathlib.tsv", "rank/mathlib-edges.tsv", "topology/world-heights.json"],
              "scenario": {"contexts": ["/".join(c) for c in contexts()], "cuts": CUTS, "ties": TIES, "radius": RADIUS,
                           "A": "A4 'Height on the map is the rank': Spearman rho (rank inside the cut-d cone vs "
                                "Mathlib rank) over the cone's places",
                           "B": "A3 'The longest chain is the spine': share of the closure (mathlib) or of the cut-d "
                                "cone (on map) on the chain chosen by t or within one direct use of it"},
              "worlds": len(worlds), "versions": {}}
    for version in ("mathlib", "on map"):
        frames = threshold_frames(worlds, version)
        out = {}
        for name, th in frames.items():
            model = empirical(joint_rows(worlds, version, th))
            out[name] = {"thresholds": th, **analyse(model)}
            log(f"{version} / {name}: CF {out[name]['CF']:.4f}, signalling {out[name]['signalling_max']:.4f}, "
                f"CbD contextual {out[name]['cbd']['contextual']}")
        result["versions"][version] = out
    # Disjoint design: every world in one context only (seeded), the mathlib version (noncontextual on all samples).
    cal = {}
    for name, th in threshold_frames(worlds, "mathlib").items():
        cfs, sigs, cbds = [], [], 0
        for seed in range(DISJOINT_SEEDS):
            rng = random.Random(seed)
            assign = {w: rng.choice(contexts()) for w in sorted(worlds)}
            rows = joint_rows(worlds, "mathlib", th, assign)
            if any(not v for v in rows.values()):
                continue
            a = analyse(empirical(rows))
            cfs.append(a["CF"])
            sigs.append(a["signalling_max"])
            cbds += a["cbd"]["contextual"]
        q = lambda v, p: sorted(v)[min(len(v) - 1, int(p * len(v)))]
        cal[name] = {"designs": len(cfs), "CF_mean": statistics.mean(cfs), "CF_median": statistics.median(cfs),
                     "CF_95": q(cfs, 0.95), "CF_max": max(cfs), "signalling_mean": statistics.mean(sigs),
                     "CF_equals_signalling_bound_share": sum(abs(c - s) < 1e-12 for c, s in zip(cfs, sigs)) / len(cfs),
                     "cbd_contextual_share": cbds / len(cfs)}
        log(f"disjoint / {name}: CF mean {cal[name]['CF_mean']:.4f}, 95% {cal[name]['CF_95']:.4f}")
    result["disjoint_design"] = cal
    result["raw"] = {w: {"A": {str(d): r["A"][d] for d in CUTS}, "B mathlib": r["B mathlib"], "B on map": r["B on map"]}
                     for w, r in worlds.items()}
    result["seconds"] = round(time.time() - t0)
    return result


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    result = run()
    a.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"versions": {v: {k: {x: y for x, y in r.items() if x not in ("empirical", "noncontextual_part")}
                                       for k, r in out.items()} for v, out in result["versions"].items()},
                      "disjoint_design": result["disjoint_design"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
