"""The Myrheim–Meyer dimension of the map of mathematics (21.11.2026). Standard library only.

    py -3 world/interval_dim.py rank/mathlib-edges.tsv rank/mathlib.tsv [out.json] [--intervals N] [--seed S]

Idea (causal set theory: Myrheim 1978, Meyer 1988). Sprinkle n points at random into an interval (a causal diamond)
of d-dimensional Minkowski spacetime. The fraction of pairs that are related (one in the past of the other) is

    f(d) = Γ(d + 1) Γ(d / 2) / (2 Γ(3d / 2))        f(1) = 1, f(2) = 1/2, f(4) = 1/10.

Measuring f in an interval [a, b] = {x : a ≤ x ≤ b} of an order and solving f(d) = f gives an "effective dimension".
Unlike the cone growth in world/fractal.py it uses only what lies between two places, not the bottom of the library.

For Mathlib it is an analogy, not physics: the order is not a sprinkling of any spacetime. What the measurement can
say is whether intervals look alike (one d everywhere, "manifold-like") or not (d drifts with size or height).
"""
from __future__ import annotations

import importlib.util
import json
import math
import random
import statistics
import sys
import time
from collections import deque
from pathlib import Path

_spec = importlib.util.spec_from_file_location("fractal", Path(__file__).with_name("fractal.py"))
fractal = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fractal)


def ordering_fraction_of_dimension(d: float) -> float:
    return math.exp(math.lgamma(d + 1) + math.lgamma(d / 2) - math.lgamma(3 * d / 2)) / 2


def dimension_of_fraction(f: float) -> float:
    """Solve f(d) = f by bisection; f(d) falls from 1 (d = 1) towards 0."""
    if f >= 1:
        return 1.0
    if f <= 0:
        return float("inf")
    lo, hi = 1.0, 40.0
    if f < ordering_fraction_of_dimension(hi):
        return hi
    for _ in range(80):
        mid = (lo + hi) / 2
        if ordering_fraction_of_dimension(mid) > f:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def ordering_fraction(members: list[int], down: list[list[int]], height: dict[int, int]) -> tuple[int, int]:
    """(related pairs, n) inside the set `members`, which must be an interval (convex). Bitsets in height order:
    below[x] = everything in the set that x stands on, directly or not."""
    inside = set(members)
    bit = {x: 1 << i for i, x in enumerate(members)}
    below: dict[int, int] = {}
    for x in sorted(members, key=lambda m: height[m]):
        acc = 0
        for c in down[x]:
            if c in inside and c != x:
                acc |= bit[c] | below.get(c, 0)
        below[x] = acc
    related = sum(bin(v).count("1") for v in below.values())
    return related, len(members)


def heights(down: list[list[int]]) -> list[int]:
    """Longest chain below each node (iterative; a cycle is cut where it is met)."""
    h = [-1] * len(down)
    state = [0] * len(down)          # 0 new, 1 on the stack, 2 done
    for s in range(len(down)):
        if state[s]:
            continue
        stack = [(s, False)]
        while stack:
            u, expanded = stack.pop()
            if state[u] == 2:
                continue
            if not expanded:
                state[u] = 1
                stack.append((u, True))
                for v in down[u]:
                    if state[v] == 0:
                        stack.append((v, False))
            else:
                h[u] = 1 + max((h[v] for v in down[u] if state[v] == 2), default=-1)
                state[u] = 2
    return h


def sample_intervals(down: list[list[int]], up: list[list[int]], height: list[int], count: int, rng: random.Random,
                     size: tuple[int, int] = (20, 4000), tries: int = 40) -> list[dict]:
    """Random intervals [a, b]: b a random place, a a random place b stands on, the interval what lies between."""
    tall = [x for x in range(len(down)) if height[x] >= 3]
    out = []
    attempts = 0
    while len(out) < count and attempts < count * tries:
        attempts += 1
        b = rng.choice(tall)
        cone = {b}
        q = deque([b])
        while q:
            u = q.popleft()
            for v in down[u]:
                if v not in cone:
                    cone.add(v)
                    q.append(v)
        if len(cone) < size[0]:
            continue
        a = rng.choice([x for x in cone if height[x] <= height[b] - 2] or [b])
        if a == b:
            continue
        interval = {a}
        q = deque([a])
        while q:
            u = q.popleft()
            for v in up[u]:
                if v in cone and v not in interval:
                    interval.add(v)
                    q.append(v)
        if not size[0] <= len(interval) <= size[1]:
            continue
        members = sorted(interval)
        related, n = ordering_fraction(members, down, {x: height[x] for x in members})
        f = related / (n * (n - 1) / 2)
        out.append({"n": n, "height": height[b] - height[a], "f": round(f, 5), "d": round(dimension_of_fraction(f), 3)})
    return out


def summary(samples: list[dict]) -> dict:
    ds = sorted(s["d"] for s in samples)
    if not ds:
        return {"intervals": 0}
    q = statistics.quantiles(ds, n=4) if len(ds) >= 4 else [ds[0], ds[len(ds) // 2], ds[-1]]
    bands = {}
    for key, cuts in (("by_size", ((20, 100), (100, 500), (500, 10 ** 9))), ("by_height", ((2, 5), (5, 15), (15, 10 ** 9)))):
        field = "n" if key == "by_size" else "height"
        bands[key] = {}
        for lo, hi in cuts:
            sel = [s["d"] for s in samples if lo <= s[field] < hi]
            if len(sel) >= 5:
                bands[key][f"{lo}-{hi if hi < 10 ** 9 else 'max'}"] = {"intervals": len(sel), "median_d": round(statistics.median(sel), 2)}
    return {"intervals": len(ds), "median_d": round(statistics.median(ds), 2), "quartiles": [round(x, 2) for x in q], **bands}


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    opts = {"--intervals": 300, "--seed": 1}
    rest, it = [], iter(argv)
    for a in it:
        if a in opts:
            opts[a] = int(next(it))
        else:
            rest.append(a)
    t0 = time.time()
    names, down = fractal.read_edges(rest[0])
    up: list[list[int]] = [[] for _ in down]
    for p, qs in enumerate(down):
        for q in qs:
            up[q].append(p)
    if len(rest) > 1 and rest[1].endswith(".tsv"):
        table = {}
        for line in Path(rest[1]).read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if len(parts) >= 2:
                table[parts[0]] = int(parts[1])
        height = [table.get(n, 0) for n in names]
    else:
        height = heights(down)
    samples = sample_intervals(down, up, height, opts["--intervals"], random.Random(opts["--seed"]))
    res = {"places": len(names), "seconds": None, **summary(samples), "samples": samples}
    res["seconds"] = round(time.time() - t0)
    print(json.dumps({k: v for k, v in res.items() if k != "samples"}, ensure_ascii=False, indent=1))
    out = next((a for a in rest[1:] if a.endswith(".json")), None)
    if out:
        Path(out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
