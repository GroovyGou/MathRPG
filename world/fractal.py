"""Is the map of mathematics fractal? Measurements on the contracted "stands on" graph (21.11.2026). Standard library only.

    py -3 world/fractal.py rank/mathlib-edges.tsv [rank/mathlib.tsv] [out.json] [--samples N] [--cones N] [--box-radius R]

The edge file comes from `#place_edges` in MathRank.lean (one line per place: the place, then what it stands on).
Three measurements, each with a known answer on test graphs (world/test_fractal.py):

1. Box counting (random sequential box covering, Kim et al. 2007): cover the undirected graph with boxes of
   diameter < l_B; N_B(l_B) ~ l_B^(-d_B) on a fractal network. On a small-world network N_B falls exponentially
   instead, so both fits are reported and compared.
2. Mass-radius (cluster growing): the average number of places within graph distance r of a random place,
   M(r) ~ r^(d_f). Same caveat: small worlds grow exponentially.
3. Cone growth (native to the order): for sampled places, the size of everything they stand on against their
   mathematical rank. |cone| ~ rank^k tells how fast "what a result needs" grows with its height.

A power law is claimed only if it fits clearly better than an exponential over the measured range; otherwise the
report says the graph is not fractal at these scales. Nothing here is a statement about the mathematics itself:
it describes how Mathlib is built.
"""
from __future__ import annotations

import json
import math
import random
import sys
import time
from collections import deque
from pathlib import Path


def read_edges(path: str) -> tuple[list[str], list[list[int]]]:
    """Names and directed adjacency (place -> places it stands on). Names only named on the right are added too."""
    index: dict[str, int] = {}
    names: list[str] = []
    down: list[list[int]] = []

    def idx(n: str) -> int:
        if n not in index:
            index[n] = len(names)
            names.append(n)
            down.append([])
        return index[n]
    with open(path, encoding="utf-8") as fh:          # read lazily: the Mathlib file is half a gigabyte
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if not parts[0]:
                continue
            p = idx(parts[0])
            down[p] = [idx(q) for q in parts[1:] if q]
    return names, down


def undirected(down: list[list[int]]) -> list[list[int]]:
    adj = [set() for _ in down]
    for p, qs in enumerate(down):
        for q in qs:
            if q != p:
                adj[p].add(q)
                adj[q].add(p)
    return [sorted(a) for a in adj]


def ball(adj: list[list[int]], seed: int, r: int) -> dict[int, int]:
    """Graph distances from seed, up to r."""
    dist = {seed: 0}
    frontier = [seed]
    for d in range(1, r + 1):
        nxt = []
        for u in frontier:
            for v in adj[u]:
                if v not in dist:
                    dist[v] = d
                    nxt.append(v)
        frontier = nxt
        if not frontier:
            break
    return dist


def largest_component(adj: list[list[int]]) -> list[int]:
    seen = [False] * len(adj)
    best: list[int] = []
    for s in range(len(adj)):
        if seen[s]:
            continue
        comp, q = [s], deque([s])
        seen[s] = True
        while q:
            u = q.popleft()
            for v in adj[u]:
                if not seen[v]:
                    seen[v] = True
                    comp.append(v)
                    q.append(v)
        if len(comp) > len(best):
            best = comp
    return best


def box_count(adj: list[list[int]], nodes: list[int], r_b: int, rng: random.Random) -> int:
    """Random sequential box covering with box radius r_b (box diameter l_B = 2 r_b + 1): a random uncovered seed
    takes every uncovered node within distance r_b, the search running through covered nodes too."""
    order = nodes[:]
    rng.shuffle(order)
    covered: set[int] = set()
    boxes = 0
    for s in order:
        if s in covered:
            continue
        boxes += 1
        covered.update(ball(adj, s, r_b))
    return boxes


def mass_radius(adj: list[list[int]], nodes: list[int], r_max: int, samples: int, rng: random.Random) -> list[float]:
    """Average ball size M(r) for r = 1..r_max, over random seeds."""
    total = [0] * (r_max + 1)
    seeds = rng.sample(nodes, min(samples, len(nodes)))
    for s in seeds:
        dist = ball(adj, s, r_max)
        counts = [0] * (r_max + 1)
        for d in dist.values():
            counts[d] += 1
        acc = 0
        for r in range(r_max + 1):
            acc += counts[r]
            total[r] += acc
    return [t / len(seeds) for t in total][1:]


def cone_sizes(down: list[list[int]], seeds: list[int]) -> list[int]:
    out = []
    for s in seeds:
        seen = {s}
        q = deque([s])
        while q:
            u = q.popleft()
            for v in down[u]:
                if v not in seen:
                    seen.add(v)
                    q.append(v)
        out.append(len(seen))
    return out


def fit(xs: list[float], ys: list[float]) -> tuple[float, float, float]:
    """Least squares y = a + b x; returns (b, a, R^2)."""
    n = len(xs)
    if n < 2:
        return float("nan"), float("nan"), float("nan")
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx if sxx else float("nan")
    a = my - b * mx
    ss = sum((y - my) ** 2 for y in ys)
    res = sum((y - a - b * x) ** 2 for x, y in zip(xs, ys))
    return b, a, (1 - res / ss) if ss else 1.0


def verdict(power_r2: float, exp_r2: float, points: int = 3) -> str:
    if points < 3:
        return f"too few scales ({points} points): the graph is too small or too tight to tell"
    if power_r2 > exp_r2 + 0.02:
        return "power law fits better: fractal-like at these scales"
    if exp_r2 > power_r2 + 0.02:
        return "exponential fits better: small-world, not fractal at these scales"
    return "undecided: both fits are about as good over this short range"


def measure(down: list[list[int]], ranks: list[int | None] | None = None, seed: int = 1,
            samples: int = 200, cone_samples: int = 300, max_box_radius: int | None = None) -> dict:
    rng = random.Random(seed)
    adj = undirected(down)
    comp = largest_component(adj)
    # diameter estimate: double sweep from a random node
    far = max(ball(adj, rng.choice(comp), 10 ** 9).items(), key=lambda kv: kv[1])[0]
    diam = max(ball(adj, far, 10 ** 9).values())
    # 1. box counting
    boxes = []
    top_r = max(1, diam // 2) if max_box_radius is None else min(max(1, diam // 2), max_box_radius)
    for r_b in range(0, top_r + 1):
        n_b = box_count(adj, comp, r_b, rng)
        boxes.append((2 * r_b + 1, n_b))
        if n_b == 1:
            break
    # fit range: past the trivial l = 1 and before finite-size saturation (l up to a quarter of the diameter)
    pts = [(l, n) for l, n in boxes if 3 <= l <= max(3, diam // 4 + 1) and n > 1]
    bp = fit([math.log(l) for l, _ in pts], [math.log(n) for _, n in pts])
    be = fit([float(l) for l, _ in pts], [math.log(n) for _, n in pts])
    # 2. mass-radius, up to where balls stop growing much (half the diameter)
    r_max = max(1, diam // 2)
    mr = mass_radius(adj, comp, r_max, samples, rng)
    keep = [(r, m) for r, m in enumerate(mr, start=1) if r <= max(2, diam // 4) and m < 0.1 * len(comp)]
    mp = fit([math.log(r) for r, _ in keep], [math.log(m) for _, m in keep])
    me = fit([float(r) for r, _ in keep], [math.log(m) for _, m in keep])
    out = {
        "places": len(down), "edges": sum(len(q) for q in down), "largest_component": len(comp), "diameter_estimate": diam,
        "box_counting": {"l_B_and_N_B": boxes, "d_B": -bp[0], "power_R2": bp[2], "exp_R2": be[2], "verdict": verdict(bp[2], be[2], len(pts)), "fit_points": len(pts)},
        "mass_radius": {"r_and_M": [[r, round(m, 2)] for r, m in enumerate(mr, start=1)], "d_f": mp[0], "power_R2": mp[2],
                        "exp_R2": me[2], "verdict": verdict(mp[2], me[2], len(keep)), "fit_points": len(keep)},
    }
    # 3. cone growth against rank
    if ranks is not None:
        ranked = [i for i, r in enumerate(ranks) if r is not None and r >= 1]
        seeds = rng.sample(ranked, min(cone_samples, len(ranked)))
        sizes = cone_sizes(down, seeds)
        xs = [math.log(ranks[s]) for s in seeds]
        ys = [math.log(c) for c in sizes]
        cp = fit(xs, ys)
        ce = fit([float(ranks[s]) for s in seeds], ys)
        # 95% bootstrap interval for k, and k inside rank bands (is the growth one power law all the way up?)
        boot = []
        for _ in range(400):
            pick = [rng.randrange(len(seeds)) for _ in seeds]
            boot.append(fit([xs[i] for i in pick], [ys[i] for i in pick])[0])
        boot.sort()
        bands = {}
        for lo, hi in ((1, 20), (20, 60), (60, 10 ** 9)):
            sel = [i for i, sd in enumerate(seeds) if lo <= ranks[sd] < hi]
            if len(sel) >= 10:
                bands[f"{lo}-{hi if hi < 10 ** 9 else 'max'}"] = round(fit([xs[i] for i in sel], [ys[i] for i in sel])[0], 2)
        out["cone_growth"] = {"samples": len(seeds), "k": cp[0], "k_ci95": [boot[9], boot[389]], "k_by_rank_band": bands,
                              "power_R2": cp[2], "exp_R2": ce[2], "verdict": verdict(cp[2], ce[2]),
                              "median_cone": sorted(sizes)[len(sizes) // 2], "largest_cone": max(sizes)}
    return out


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    opts = {"--samples": 200, "--cones": 300, "--box-radius": None}
    rest = []
    it = iter(argv)
    for a in it:
        if a in opts:
            opts[a] = int(next(it))
        else:
            rest.append(a)
    argv = rest
    t0 = time.time()
    names, down = read_edges(argv[0])
    print(f"read {len(names)} places in {time.time() - t0:.0f} s", flush=True)
    ranks = None
    if len(argv) > 1 and argv[1].endswith(".tsv"):
        table = {}
        for line in Path(argv[1]).read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if len(parts) >= 2:
                table[parts[0]] = int(parts[1])
        ranks = [table.get(n) for n in names]
    res = measure(down, ranks, samples=opts["--samples"], cone_samples=opts["--cones"], max_box_radius=opts["--box-radius"])
    res["seconds"] = round(time.time() - t0)
    print(f"{res['places']} places, {res['edges']} edges; largest piece {res['largest_component']}; diameter ≈ {res['diameter_estimate']}")
    b = res["box_counting"]
    print(f"box counting: {b['l_B_and_N_B']}")
    print(f"  d_B = {b['d_B']:.2f}  (power R² {b['power_R2']:.3f}, exponential R² {b['exp_R2']:.3f}): {b['verdict']}")
    m = res["mass_radius"]
    print(f"mass-radius: {m['r_and_M']}")
    print(f"  d_f = {m['d_f']:.2f}  (power R² {m['power_R2']:.3f}, exponential R² {m['exp_R2']:.3f}): {m['verdict']}")
    if "cone_growth" in res:
        c = res["cone_growth"]
        print(f"cone growth: |cone| ~ rank^{c['k']:.2f}  [95%: {c['k_ci95'][0]:.2f}..{c['k_ci95'][1]:.2f}; by rank band {c['k_by_rank_band']}]  (power R² {c['power_R2']:.3f}, exponential R² {c['exp_R2']:.3f}): {c['verdict']}; "
              f"median cone {c['median_cone']}, largest {c['largest_cone']}")
    out = next((a for a in argv[1:] if a.endswith(".json")), None)
    if out:
        Path(out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
