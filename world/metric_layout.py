"""A meaning for horizontal distance (MR-0038, 23.11.2026): the Jaccard metric on closures, embedded by deterministic
MDS. Standard library only.

    python3 world/metric_layout.py ivt-cone.json [--json out.json] [--method auto|classical|pivot] [--pivots K]

For places a and b, C(x) is everything x stands on, x included (its closed down-set in the world's order):

    d(a, b) = 1 - |C(a) & C(b)| / |C(a) | C(b)|          (the Jaccard distance, a true metric)

* Closures are bitsets (Python integers), built rank by rank from world/topology.py's order.
* Exact d for small worlds; for large ones a deterministic MinHash (k = 256, fixed seeds) estimates it. A place's
  signature is the element-wise minimum of its own hashes and its direct supports' signatures, so no closure is ever
  listed.
* Embedding: classical MDS into 2D (small worlds) or pivot MDS (Brandes and Pich 2006; large worlds) with pivots
  chosen farthest-first from the top place. Eigenvectors by the cyclic Jacobi method, which has no random start.
  Canonical sign: on each axis, the coordinate of largest magnitude is positive (ties: the first place in the
  canonical order, rank then name). Axis 1 is x, axis 2 is z. Height stays the rank.
* Quality: Kruskal stress-1 and the Spearman correlation between d and the embedded distance; road crossings
  between ranks in the front view (x against height), compared with today's barycentre layout.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location("topology", Path(__file__).with_name("topology.py"))
topology = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(topology)

MINHASH_K = 256
MINHASH_SEED = 38
MERSENNE = (1 << 61) - 1
CLASSICAL_LIMIT = 200          # above this many places: pivot MDS
DEFAULT_PIVOTS = 50


# ---------------------------------------------------------------- closures and the exact metric

def canonical_order(ranks: dict[str, int]) -> list[str]:
    """Places by rank, then name: the fixed order for bit positions, matrices and tie-breaks."""
    return sorted(ranks, key=lambda p: (ranks[p], p))


def closures(down: dict[str, set[str]], ranks: dict[str, int]) -> tuple[list[str], dict[str, int]]:
    """C(x) for every place as a bitset over the canonical order: bit i set when place i is in C(x)."""
    order = canonical_order(ranks)
    bit = {p: 1 << i for i, p in enumerate(order)}
    c: dict[str, int] = {}
    for p in order:                      # supports have a lower rank, so they are done first
        s = bit[p]
        for q in down.get(p, ()):
            s |= c[q]
        c[p] = s
    return order, c


def jaccard(a: int, b: int) -> float:
    """Jaccard distance of two bitsets; two empty sets are at distance 0."""
    union = (a | b).bit_count()
    return 0.0 if union == 0 else 1.0 - (a & b).bit_count() / union


def distance_matrix(order: list[str], c: dict[str, int]) -> list[list[float]]:
    n = len(order)
    d = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d[i][j] = d[j][i] = jaccard(c[order[i]], c[order[j]])
    return d


# ---------------------------------------------------------------- MinHash

def _key(name: str) -> int:
    return int.from_bytes(hashlib.blake2b(name.encode("utf-8"), digest_size=8).digest(), "big")


def minhash_params(k: int = MINHASH_K, seed: int = MINHASH_SEED) -> list[tuple[int, int]]:
    """k hash functions h(x) = (a*x + b) mod (2^61 - 1); a and b from blake2b of the seed, stable everywhere."""
    out = []
    for i in range(k):
        h = hashlib.blake2b(f"mathrpg-minhash:{seed}:{i}".encode(), digest_size=16).digest()
        a = int.from_bytes(h[:8], "big") % (MERSENNE - 1) + 1
        b = int.from_bytes(h[8:], "big") % MERSENNE
        out.append((a, b))
    return out


def minhash_signatures(down: dict[str, set[str]], ranks: dict[str, int], k: int = MINHASH_K,
                       seed: int = MINHASH_SEED) -> dict[str, list[int]]:
    """Signature of C(x): element-wise min of x's own hashes and its direct supports' signatures."""
    params = minhash_params(k, seed)
    sig: dict[str, list[int]] = {}
    for p in canonical_order(ranks):
        x = _key(p)
        s = [(a * x + b) % MERSENNE for a, b in params]
        for q in down.get(p, ()):
            s = list(map(min, s, sig[q]))
        sig[p] = s
    return sig


def minhash_distance(s: list[int], t: list[int]) -> float:
    return 1.0 - sum(1 for u, v in zip(s, t) if u == v) / len(s)


def minhash_error(order: list[str], exact: list[list[float]], sig: dict[str, list[int]]) -> dict:
    """Absolute error of the MinHash estimate against the exact d over all pairs."""
    errs = [abs(minhash_distance(sig[order[i]], sig[order[j]]) - exact[i][j])
            for i in range(len(order)) for j in range(i + 1, len(order))]
    errs.sort()
    return {"pairs": len(errs), "k": len(next(iter(sig.values()))), "mean_abs": sum(errs) / len(errs),
            "rms": math.sqrt(sum(e * e for e in errs) / len(errs)),
            "p95_abs": errs[min(len(errs) - 1, int(0.95 * len(errs)))], "max_abs": errs[-1]}


# ---------------------------------------------------------------- linear algebra (deterministic)

def jacobi_eigen(a: list[list[float]], tol: float = 1e-22, max_sweeps: int = 100) -> tuple[list[float], list[list[float]]]:
    """Eigenvalues and eigenvectors (as columns) of a symmetric matrix by cyclic Jacobi rotations, sorted by
    eigenvalue, largest first."""
    n = len(a)
    A = [row[:] for row in a]
    V = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for _ in range(max_sweeps):
        off = sum(A[i][j] ** 2 for i in range(n) for j in range(i + 1, n))
        if off <= tol * max(1.0, sum(A[i][i] ** 2 for i in range(n))):
            break
        for p in range(n):
            for q in range(p + 1, n):
                apq = A[p][q]
                if apq == 0.0:
                    continue
                theta = (A[q][q] - A[p][p]) / (2.0 * apq)
                t = (1.0 if theta >= 0 else -1.0) / (abs(theta) + math.sqrt(theta * theta + 1.0))
                c = 1.0 / math.sqrt(t * t + 1.0)
                s = t * c
                for k in range(n):                       # columns p, q
                    akp, akq = A[k][p], A[k][q]
                    A[k][p], A[k][q] = c * akp - s * akq, s * akp + c * akq
                for k in range(n):                       # rows p, q
                    apk, aqk = A[p][k], A[q][k]
                    A[p][k], A[q][k] = c * apk - s * aqk, s * apk + c * aqk
                A[p][q] = A[q][p] = 0.0
                for k in range(n):
                    vkp, vkq = V[k][p], V[k][q]
                    V[k][p], V[k][q] = c * vkp - s * vkq, s * vkp + c * vkq
    idx = sorted(range(n), key=lambda i: (-A[i][i], i))
    return [A[i][i] for i in idx], [[V[r][i] for r in range(n)] for i in idx]


def canonical_signs(axes: list[list[float]], tol: float = 1e-9) -> list[list[float]]:
    """On each axis the coordinate of largest magnitude is positive; among near-ties the first index decides."""
    out = []
    for ax in axes:
        big = max((abs(v) for v in ax), default=0.0)
        first = next((v for v in ax if abs(v) >= big - tol), 0.0)
        out.append([-v for v in ax] if first < 0 else list(ax))
    return out


def classical_mds(d: list[list[float]], dim: int = 2) -> tuple[list[list[float]], list[float]]:
    """Torgerson MDS: B = -1/2 J D^2 J; axis k = sqrt(lambda_k) * v_k. Returns the axes and all eigenvalues."""
    n = len(d)
    sq = [[x * x for x in row] for row in d]
    rm = [sum(r) / n for r in sq]
    gm = sum(rm) / n
    B = [[-0.5 * (sq[i][j] - rm[i] - rm[j] + gm) for j in range(n)] for i in range(n)]
    vals, vecs = jacobi_eigen(B)
    axes = [[math.sqrt(max(vals[k], 0.0)) * x for x in vecs[k]] if k < n else [0.0] * n for k in range(dim)]
    return canonical_signs(axes), vals


def choose_pivots(dist_to, n: int, k: int, start: int) -> list[int]:
    """Farthest-first: start at `start`; each next pivot maximises the distance to the nearest chosen pivot
    (ties: the lowest index). dist_to(i) gives the n distances from place i."""
    pivots = [start]
    near = list(dist_to(start))
    while len(pivots) < min(k, n):
        best = max(range(n), key=lambda i: (near[i], -i))
        if near[best] <= 0.0:
            break
        pivots.append(best)
        row = dist_to(best)
        near = [min(a, b) for a, b in zip(near, row)]
    return pivots


def pivot_mds(cols: list[list[float]], dim: int = 2) -> list[list[float]]:
    """Pivot MDS (Brandes and Pich): cols[j] = distances of all n places to pivot j. C = double-centred -1/2 D^2
    (n x k); axis = C v / mu^(1/4) for the top eigenvectors v of C^T C, which equals classical MDS when every place
    is a pivot."""
    k, n = len(cols), len(cols[0])
    sq = [[x * x for x in col] for col in cols]                       # k columns of n
    colm = [sum(c) / n for c in sq]
    rowm = [sum(sq[j][i] for j in range(k)) / k for i in range(n)]
    gm = sum(colm) / k
    C = [[-0.5 * (sq[j][i] - rowm[i] - colm[j] + gm) for j in range(k)] for i in range(n)]
    CtC = [[sum(C[i][a] * C[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    vals, vecs = jacobi_eigen(CtC)
    axes = []
    for m in range(dim):
        if m >= k or vals[m] <= 0.0:
            axes.append([0.0] * n)
            continue
        scale = vals[m] ** -0.25
        axes.append([scale * sum(C[i][j] * vecs[m][j] for j in range(k)) for i in range(n)])
    return canonical_signs(axes)


# ---------------------------------------------------------------- quality

def embedded(axes: list[list[float]]) -> list[list[float]]:
    n = len(axes[0])
    return [[math.sqrt(sum((ax[i] - ax[j]) ** 2 for ax in axes)) for j in range(n)] for i in range(n)]


def stress1(d: list[list[float]], e: list[list[float]]) -> float:
    """Kruskal stress-1 with the target distances as disparities: sqrt(sum (d - e)^2 / sum e^2) over pairs i < j."""
    n = len(d)
    num = sum((d[i][j] - e[i][j]) ** 2 for i in range(n) for j in range(i + 1, n))
    den = sum(e[i][j] ** 2 for i in range(n) for j in range(i + 1, n))
    return math.sqrt(num / den) if den else 0.0


def stress1_scaled(d: list[list[float]], e: list[list[float]]) -> tuple[float, float]:
    """Stress-1 after the best uniform scale s of the layout (the picture's scale is free):
    min over s of sqrt(sum (d - s e)^2 / sum (s e)^2) = sqrt(1 - (sum d e)^2 / (sum d^2 sum e^2)), at
    s = sum d^2 / sum d e. Returns (stress, s)."""
    dp, ep = pairs(d), pairs(e)
    de = sum(a * b for a, b in zip(dp, ep))
    dd = sum(a * a for a in dp)
    ee = sum(b * b for b in ep)
    if not de or not ee:
        return 0.0, 1.0
    return math.sqrt(max(0.0, 1.0 - de * de / (dd * ee))), dd / de


def _ranks_avg(xs: list[float]) -> list[float]:
    idx = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and xs[idx[j + 1]] == xs[idx[i]]:
            j += 1
        for t in range(i, j + 1):
            r[idx[t]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(xs: list[float], ys: list[float]) -> float:
    """Spearman's rho: Pearson correlation of average ranks (ties share their mean rank)."""
    rx, ry = _ranks_avg(xs), _ranks_avg(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((b - my) ** 2 for b in ry)
    return sxy / math.sqrt(sxx * syy) if sxx and syy else 0.0


def pairs(m: list[list[float]]) -> list[float]:
    return [m[i][j] for i in range(len(m)) for j in range(i + 1, len(m))]


def crossings(h: dict[str, set[str]], ranks: dict[str, int], xs: dict[str, float], adjacent_only: bool = False) -> int:
    """Road crossings in the front view, counted as world/topology.py counts them: two Hasse edges between the same
    pair of ranks cross when their ends swap order. adjacent_only: only edges spanning exactly one rank."""
    groups: dict[tuple[int, int], list[tuple[float, float]]] = {}
    for p, qs in h.items():
        for q in qs:
            if adjacent_only and ranks[p] - ranks[q] != 1:
                continue
            groups.setdefault((ranks[p], ranks[q]), []).append((xs[p], xs[q]))
    total = 0
    for es in groups.values():
        for i in range(len(es)):
            for j in range(i + 1, len(es)):
                if (es[i][0] - es[j][0]) * (es[i][1] - es[j][1]) < 0:
                    total += 1
    return total


# ---------------------------------------------------------------- the whole layout

def world_order(env: dict) -> tuple[dict[str, set[str]], dict[str, int], dict]:
    """The world's order (cycles merged, plumbing folded) as world/topology.py sees it, and its analysis."""
    a = topology.analyse(env)
    down, ranks = topology.place_order(env)
    return down, ranks, a


def metric_layout(down: dict[str, set[str]], ranks: dict[str, int], method: str = "auto",
                  pivots: int = DEFAULT_PIVOTS) -> dict:
    """x, z per place from the Jaccard metric; height = rank. method: classical (exact d), pivot (MinHash d to
    pivots), auto (classical up to CLASSICAL_LIMIT places)."""
    order, c = closures(down, ranks)
    n = len(order)
    if method == "auto":
        method = "classical" if n <= CLASSICAL_LIMIT else "pivot"
    out: dict = {"method": method, "places": n}
    if method == "classical":
        d = distance_matrix(order, c)
        axes, vals = classical_mds(d)
        out["eigenvalues"] = vals[:4]
        out["negative_eigen_mass"] = -sum(v for v in vals if v < 0) / sum(abs(v) for v in vals) if any(vals) else 0.0
    else:
        sig = minhash_signatures(down, ranks)
        row = lambda i: [minhash_distance(sig[order[i]], sig[order[j]]) for j in range(n)]
        piv = choose_pivots(row, n, pivots, start=n - 1)          # the last place in canonical order: a top
        axes = pivot_mds([row(j) for j in piv])
        out["pivots"] = [order[j] for j in piv]
        d = None
    out["order"] = order
    out["coords"] = {p: {"rank": ranks[p], "x": axes[0][i], "z": axes[1][i]} for i, p in enumerate(order)}
    out["_axes"], out["_d"], out["_closures"] = axes, d, c
    return out


def report(env: dict, method: str = "auto", pivots: int = DEFAULT_PIVOTS) -> dict:
    down, ranks, a = world_order(env)
    lay = metric_layout(down, ranks, method, pivots)
    order, axes = lay["order"], lay["_axes"]
    d = lay["_d"] if lay["_d"] is not None else distance_matrix(order, lay["_closures"])
    e = embedded(axes)
    xs = {p: lay["coords"][p]["x"] for p in order}
    zs = {p: lay["coords"][p]["z"] for p in order}
    bary = {p: a["coords"][p][1] for p in order}
    h = a["hasse"]
    sig = minhash_signatures(down, ranks)
    rep = {
        "world": env.get("root"), "method": lay["method"], "places": len(order), "hasse_edges": a["hasse_edges"],
        "stress1": stress1(d, e), "stress1_scaled": stress1_scaled(d, e)[0], "best_scale": stress1_scaled(d, e)[1],
        "spearman": spearman(pairs(d), pairs(e)),
        "crossings": {
            "metric_front_x": crossings(h, ranks, xs), "metric_side_z": crossings(h, ranks, zs),
            "barycentre": crossings(h, ranks, bary), "barycentre_topology_py": a["crossings_after"],
            "metric_front_x_adjacent_only": crossings(h, ranks, xs, True),
            "barycentre_adjacent_only": crossings(h, ranks, bary, True)},
        "minhash": minhash_error(order, d, sig),
        "d_range": [min(pairs(d)), max(pairs(d))],
    }
    for key in ("eigenvalues", "negative_eigen_mass", "pivots"):
        if key in lay:
            rep[key] = lay[key]
    rep["coords"] = {p: {"rank": v["rank"], "x": round(v["x"], 6), "z": round(v["z"], 6)} for p, v in lay["coords"].items()}
    return rep


# ---------------------------------------------------------------- scene worlds (MR-0040)
#
# A world here is the set of places of a 3D scene; C(x) is taken in the FULL graph of the environment (world/gateways.py
# reads it as integer arrays), so places that share foundations outside the scene are still near. Every C(x) lies in
# the world closure C(W). Closures are exact bitsets over C(W) (bit i = the i-th place of C(W) in the canonical order,
# rank then name), built in one post-order pass; MinHash over the same pass is the fallback for worlds too large for
# bitsets. Classical MDS for small worlds uses orthogonal (subspace) iteration from a fixed start instead of a full
# Jacobi decomposition, which is too slow in pure Python above a few hundred places; same B, same top eigenvectors.

_gspec = importlib.util.spec_from_file_location("gateways", Path(__file__).with_name("gateways.py"))
gateways = importlib.util.module_from_spec(_gspec)
_gspec.loader.exec_module(gateways)

LAYOUT_FORMAT = "mathrpg-layout/1"
SAMPLE_PAIRS = 200_000
SAMPLE_SEED = 40
COHESION_PAIRS = 50_000
NEAR_FRACTION = 0.005


def scene_nodes(path: Path) -> dict:
    """The scene object of a world page (`const S = {...};`) or of a scene JSON."""
    text = Path(path).read_text(encoding="utf-8")
    if Path(path).suffix == ".html":
        for line in text.splitlines():
            if line.startswith("const S = ") and line.endswith(";"):
                return json.loads(line[len("const S = "):-1])
        raise ValueError(f"{path}: no `const S = {{...}};` line")
    return json.loads(text)


def world_closure_order(graph, places: list[int]) -> tuple[list[int], int]:
    """C(W) in post-order (every place after everything it stands on), and the number of edges skipped because they
    close a cycle (none expected: #place_edges contracts cycles; counted so nothing is hidden)."""
    state = bytearray(len(graph.names))         # 0 new, 1 on the stack, 2 done
    order: list[int] = []
    cut = 0
    targets, start = graph.targets, graph.start
    for s in sorted(places, key=lambda i: (graph.rank[i], graph.names[i])):
        if state[s]:
            continue
        state[s] = 1
        stack = [(s, start[s])]
        while stack:
            i, k = stack[-1]
            if k < start[i + 1]:
                stack[-1] = (i, k + 1)
                j = targets[k]
                if state[j] == 0:
                    state[j] = 1
                    stack.append((j, start[j]))
                elif state[j] == 1:
                    cut += 1
            else:
                stack.pop()
                state[i] = 2
                order.append(i)
    return order, cut


def world_bitsets(graph, places: list[int]) -> tuple[dict[int, int], dict]:
    """Exact closures of the world's places as bitsets over C(W). Returns ({place id: bitset}, info)."""
    post, cut = world_closure_order(graph, places)
    canon = sorted(post, key=lambda i: (graph.rank[i], graph.names[i]))
    bit = {p: k for k, p in enumerate(canon)}
    c: dict[int, int] = {}
    targets, start = graph.targets, graph.start
    for i in post:
        s = 1 << bit[i]
        for j in targets[start[i]:start[i + 1]]:
            s |= c.get(j, 0)          # a missing child is a cut cycle edge
        c[i] = s
    out = {p: c[p] for p in places}
    info = {"closure_size": len(post), "cycle_edges_cut": cut,
            "bits_held": sum(v.bit_length() for v in c.values())}
    return out, info


def world_minhash(graph, places: list[int], k: int = MINHASH_K, seed: int = MINHASH_SEED) -> dict[int, list[int]]:
    """MinHash signatures of the world's places over the same post-order (the fallback for very large worlds)."""
    post, _ = world_closure_order(graph, places)
    params = minhash_params(k, seed)
    sig: dict[int, list[int]] = {}
    targets, start = graph.targets, graph.start
    for i in post:
        x = _key(graph.names[i])
        s = [(a * x + b) % MERSENNE for a, b in params]
        for j in targets[start[i]:start[i + 1]]:
            if j in sig:
                s = list(map(min, s, sig[j]))
        sig[i] = s
    return {p: sig[p] for p in places}


def top_eigen_sym(mul, n: int, dim: int = 2, block: int = 6, iters: int = 3000, tol: float = 1e-12):
    """Top `dim` eigenpairs of a symmetric n x n operator `mul(v) -> M v` by orthogonal iteration from a fixed start,
    with a Rayleigh-Ritz step (Jacobi on the block x block matrix). Deterministic. Returns (values, vectors, sweeps)."""
    b = min(block, n)
    V = [[math.cos((i + 1) * (k + 1) * 0.7) + (1.0 if i % b == k else 0.0) for i in range(n)] for k in range(b)]

    def orth(vs):
        out = []
        for v in vs:
            w = v[:]
            for u in out:
                d = sum(a * c for a, c in zip(w, u))
                w = [a - d * c for a, c in zip(w, u)]
            norm = math.sqrt(sum(a * a for a in w)) or 1.0
            out.append([a / norm for a in w])
        return out

    V = orth(V)
    prev = None
    for it in range(1, iters + 1):
        W = [mul(v) for v in V]
        H = [[sum(a * c for a, c in zip(V[p], W[q])) for q in range(b)] for p in range(b)]
        vals, vecs = jacobi_eigen(H)
        V = orth([[sum(vecs[r][s] * W[s][i] for s in range(b)) for i in range(n)] for r in range(b)])
        if prev is not None and all(abs(vals[r] - prev[r]) <= tol * max(1.0, abs(vals[r])) for r in range(dim)):
            break
        prev = vals
    # final Ritz vectors in the current basis
    W = [mul(v) for v in V]
    H = [[sum(a * c for a, c in zip(V[p], W[q])) for q in range(b)] for p in range(b)]
    vals, vecs = jacobi_eigen(H)
    X = [[sum(vecs[r][s] * V[s][i] for s in range(b)) for i in range(n)] for r in range(dim)]
    return vals[:dim], X, it


def classical_mds_iter(d: list[list[float]], dim: int = 2) -> tuple[list[list[float]], list[float], int]:
    """Classical MDS (B = -1/2 J D^2 J) with the top eigenvectors from top_eigen_sym. Returns axes, values, sweeps."""
    n = len(d)
    sq = [[x * x for x in row] for row in d]
    rm = [sum(r) / n for r in sq]
    gm = sum(rm) / n
    B = [[-0.5 * (sq[i][j] - rm[i] - rm[j] + gm) for j in range(n)] for i in range(n)]
    vals, vecs, sweeps = top_eigen_sym(lambda v: [sum(a * c for a, c in zip(row, v)) for row in B], n, dim)
    axes = [[math.sqrt(max(vals[k], 0.0)) * x for x in vecs[k]] for k in range(dim)]
    return canonical_signs(axes), vals, sweeps


def _inversions(seq: list[float]) -> int:
    """Pairs i < j with seq[j] < seq[i] (strict), by merge sort."""
    if len(seq) < 2:
        return 0
    mid = len(seq) // 2
    left, right = seq[:mid], seq[mid:]
    count = _inversions(left) + _inversions(right)
    left.sort()
    right.sort()
    j = 0
    for v in left:                         # for each left value, the right values strictly below it
        while j < len(right) and right[j] < v:
            j += 1
        count += j
    return count


def road_crossings(roads: list[tuple[int, int]], rank: dict[int, int], xs: dict[int, float],
                   adjacent_only: bool = False) -> int:
    """Crossings in the front view: two roads between the same pair of ranks cross when their ends swap order in x
    (strictly). Counted per rank pair by inversions, O(m log m)."""
    groups: dict[tuple[int, int], list[tuple[float, float]]] = {}
    for p, q in roads:
        hi, lo = (p, q) if rank[p] > rank[q] else (q, p)
        if rank[hi] == rank[lo] or (adjacent_only and rank[hi] - rank[lo] != 1):
            continue
        groups.setdefault((rank[hi], rank[lo]), []).append((xs[lo], xs[hi]))
    total = 0
    for es in groups.values():
        es.sort()
        total += _inversions([h for _, h in es])
    return total


def near_pairs(points: dict[int, tuple[float, float]], radius: float) -> int:
    """Pairs of places closer than `radius` (grid hashing)."""
    if radius <= 0:
        return 0
    grid: dict[tuple[int, int], list[tuple[float, float]]] = {}
    for x, z in points.values():
        grid.setdefault((math.floor(x / radius), math.floor(z / radius)), []).append((x, z))
    r2, count = radius * radius, 0
    for (gx, gz), cell in grid.items():
        for i, (x, z) in enumerate(cell):
            for (ox, oz) in cell[i + 1:]:
                count += (x - ox) ** 2 + (z - oz) ** 2 < r2
        for dx, dz in ((1, -1), (1, 0), (1, 1), (0, 1)):
            other = grid.get((gx + dx, gz + dz))
            if other:
                for x, z in cell:
                    for ox, oz in other:
                        count += (x - ox) ** 2 + (z - oz) ** 2 < r2
    return count


def spread(points: list[tuple[float, float]]) -> tuple[tuple[float, float], float]:
    """Centre (mean) and spread (95th percentile of the distance from the centre)."""
    cx = sum(p[0] for p in points) / len(points)
    cz = sum(p[1] for p in points) / len(points)
    r = sorted(math.hypot(x - cx, z - cz) for x, z in points)
    return (cx, cz), r[min(len(r) - 1, int(0.95 * len(r)))]


def _sha(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def scene_layout(graph, scene: dict, method: str = "auto", closures_mode: str = "exact",
                 pivots: int = DEFAULT_PIVOTS, sample: int = SAMPLE_PAIRS, log=print) -> dict:
    """The Jaccard layout of a scene world in one environment, with its measures. Returns the layout object (without
    the input hashes, which the caller adds)."""
    import random
    nodes = scene["nodes"]
    index = {n["name"]: k for k, n in enumerate(nodes)}
    places = sorted({graph.id[n["name"]] for n in nodes if n["name"] in graph.id},
                    key=lambda i: (graph.rank[i], graph.names[i]))
    n = len(places)
    if method == "auto":
        method = "classical" if n <= 1000 else "pivot"
    if closures_mode == "exact":
        c, info = world_bitsets(graph, places)
        dist = lambda a, b: jaccard(c[a], c[b])
    else:
        sig = world_minhash(graph, places)
        info = {"k": MINHASH_K}
        dist = lambda a, b: minhash_distance(sig[a], sig[b])
    log(f"  closures ({closures_mode}): {info}")
    out = {"format": LAYOUT_FORMAT, "world": scene.get("style", {}).get("title") or scene.get("root"),
           "method": {"closures": closures_mode, "embedding": method, **info}}
    if method == "classical":
        d = [[0.0] * n for _ in range(n)]
        for i in range(n):
            for j in range(i + 1, n):
                d[i][j] = d[j][i] = dist(places[i], places[j])
        axes, vals, sweeps = classical_mds_iter(d)
        out["method"].update(eigenvalues=[round(v, 6) for v in vals], sweeps=sweeps)
    else:
        row = lambda i: [dist(places[i], places[j]) for j in range(n)]
        piv = choose_pivots(row, n, pivots, start=n - 1)
        axes = pivot_mds([row(j) for j in piv])
        out["method"]["pivots"] = [graph.names[places[j]] for j in piv]
    # measures on the unscaled MDS axes (d is in [0, 1])
    emb = lambda i, j: math.hypot(axes[0][i] - axes[0][j], axes[1][i] - axes[1][j])
    total_pairs = n * (n - 1) // 2
    if total_pairs <= sample:
        pair_list = [(i, j) for i in range(n) for j in range(i + 1, n)]
        out["method"]["pairs"] = f"all {total_pairs}"
    else:
        rnd = random.Random(SAMPLE_SEED)
        pair_list = []
        while len(pair_list) < sample:
            i, j = rnd.randrange(n), rnd.randrange(n)
            if i != j:
                pair_list.append((min(i, j), max(i, j)))
        out["method"]["pairs"] = f"sample of {sample} (random.Random({SAMPLE_SEED}))"
    dv = [dist(places[i], places[j]) for i, j in pair_list]
    ev = [emb(i, j) for i, j in pair_list]
    num = sum((a - b) ** 2 for a, b in zip(dv, ev))
    den = sum(b * b for b in ev)
    de = sum(a * b for a, b in zip(dv, ev))
    dd = sum(a * a for a in dv)
    measures = {
        "places": n,
        "stress1": round(math.sqrt(num / den), 6) if den else 0.0,
        "stress1_scaled": round(math.sqrt(max(0.0, 1.0 - de * de / (dd * den))), 6) if de and den else 0.0,
        "best_scale": round(dd / de, 6) if de else 1.0,
        "spearman": round(spearman(dv, ev), 6),
        "d_mean": round(sum(dv) / len(dv), 6),
    }
    # scale to the old layout's spread and centre
    old = {p: (nodes[index[graph.names[p]]]["x"], nodes[index[graph.names[p]]]["z"]) for p in places}
    (ocx, ocz), ospread = spread(list(old.values()))
    raw = {p: (axes[0][k], axes[1][k]) for k, p in enumerate(places)}
    (ncx, ncz), nspread = spread(list(raw.values()))
    factor = ospread / nspread if nspread else 1.0
    new = {p: (ocx + factor * (x - ncx), ocz + factor * (z - ncz)) for p, (x, z) in raw.items()}
    out["scale"] = {"old_centre": [round(ocx, 3), round(ocz, 3)], "old_spread_p95": round(ospread, 3),
                    "factor": round(factor, 6)}
    # crossings of the scene's roads between places, old layout against the metric one
    rank = {p: graph.rank[p] for p in places}
    by_node = {k: graph.id[nd["name"]] for k, nd in enumerate(nodes) if nd["name"] in graph.id}
    roads = [(by_node[e[0]], by_node[e[1]]) for e in scene.get("edges", []) if e[0] in by_node and e[1] in by_node]
    for label, pos in (("old", old), ("metric", new)):
        xs = {p: v[0] for p, v in pos.items()}
        zs = {p: v[1] for p, v in pos.items()}
        measures[f"crossings_{label}"] = {"front_x": road_crossings(roads, rank, xs),
                                          "front_x_adjacent": road_crossings(roads, rank, xs, True),
                                          "side_z": road_crossings(roads, rank, zs)}
    measures["roads"] = len(roads)
    # places closer than 0.5 % of the spread, both layouts
    measures["near_pairs"] = {"radius": round(NEAR_FRACTION * ospread, 4),
                              "old": near_pairs(old, NEAR_FRACTION * ospread),
                              "metric": near_pairs(new, NEAR_FRACTION * ospread)}
    # district cohesion: d and embedded distance inside a district against to the other districts
    groups: dict[str, list[int]] = {}
    for nd in nodes:
        if nd["name"] in graph.id and nd.get("group"):
            groups.setdefault(nd["group"], []).append(graph.id[nd["name"]])
    if len(groups) > 1:
        rnd = random.Random(SAMPLE_SEED + 1)
        pos_of = {p: k for k, p in enumerate(places)}
        coh = {}
        for g in sorted(groups):
            mine, others = groups[g], [p for h, ps in groups.items() if h != g for p in ps]
            if len(mine) < 2:
                continue
            inside = [(rnd.choice(mine), rnd.choice(mine)) for _ in range(COHESION_PAIRS // 10)]
            inside = [(a, b) for a, b in inside if a != b]
            outside = [(rnd.choice(mine), rnd.choice(others)) for _ in range(COHESION_PAIRS // 10)]
            mean = lambda f, ps: sum(f(a, b) for a, b in ps) / len(ps)
            de_ = lambda a, b: emb(pos_of[a], pos_of[b])
            di, do = mean(dist, inside), mean(dist, outside)
            ei, eo = mean(de_, inside), mean(de_, outside)
            coh[g] = {"places": len(mine), "d_inside": round(di, 4), "d_to_others": round(do, 4),
                      "embedded_inside": round(ei, 4), "embedded_to_others": round(eo, 4),
                      "d_ratio": round(di / do, 4) if do else None, "embedded_ratio": round(ei / eo, 4) if eo else None}
        measures["district_cohesion"] = {"pairs_per_district": COHESION_PAIRS // 10, "seed": SAMPLE_SEED + 1,
                                         "districts": coh}
    out["measures"] = measures
    out["places"] = {graph.names[p]: [round(x, 3), round(z, 3)] for p, (x, z) in sorted(new.items(),
                                                                                       key=lambda t: graph.names[t[0]])}
    out["not_places"] = sorted(nd["name"] for nd in nodes if nd["name"] not in graph.id)
    return out


def scene_main(argv: list[str]) -> int:
    import time
    ap = argparse.ArgumentParser(prog="metric_layout.py scene", description="Jaccard layout of a scene world (MR-0040)")
    ap.add_argument("--edges", required=True)
    ap.add_argument("--ranks", required=True)
    ap.add_argument("--scene", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--method", choices=("auto", "classical", "pivot"), default="auto")
    ap.add_argument("--closures", choices=("exact", "minhash"), default="exact")
    ap.add_argument("--pivots", type=int, default=DEFAULT_PIVOTS)
    args = ap.parse_args(argv)
    t0 = time.time()
    graph = gateways.Graph(args.ranks, args.edges)
    print(f"graph: {len(graph.names)} places, {graph.edges} edges, {time.time() - t0:.0f} s", flush=True)
    scene = scene_nodes(Path(args.scene))
    lay = scene_layout(graph, scene, args.method, args.closures, args.pivots,
                       log=lambda s: print(s, flush=True))
    lay["inputs"] = {"edges_sha256": _sha(args.edges), "ranks_sha256": _sha(args.ranks),
                     "scene_sha256": _sha(args.scene), "scene": Path(args.scene).name}
    data = json.dumps(lay, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    args.out.write_text(data, encoding="utf-8", newline="\n")
    m = lay["measures"]
    print(f"{m['places']} places; stress-1 {m['stress1']} raw, {m['stress1_scaled']} scaled; Spearman {m['spearman']}")
    print(f"crossings old {m['crossings_old']} metric {m['crossings_metric']}; near pairs {m['near_pairs']}")
    print(f"wrote {args.out} ({len(data.encode())} bytes, sha256 {hashlib.sha256(data.encode()).hexdigest()}); "
          f"{time.time() - t0:.0f} s")
    return 0


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if argv and argv[0] == "scene":
        return scene_main(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input", type=Path)
    ap.add_argument("--json", type=Path, help="write the report and the x, z layout as JSON")
    ap.add_argument("--method", choices=("auto", "classical", "pivot"), default="auto")
    ap.add_argument("--pivots", type=int, default=DEFAULT_PIVOTS)
    args = ap.parse_args(argv)
    env = json.loads(args.input.read_text(encoding="utf-8"))
    r = report(env, args.method, args.pivots)
    c, mh = r["crossings"], r["minhash"]
    print(f"{r['world']}: {r['places']} places, {r['hasse_edges']} Hasse edges; method {r['method']}")
    print(f"Jaccard d over {mh['pairs']} pairs: min {r['d_range'][0]:.4f}, max {r['d_range'][1]:.4f}")
    if "eigenvalues" in r:
        print("top eigenvalues: " + ", ".join(f"{v:.4f}" for v in r["eigenvalues"])
              + f"; negative eigenvalue mass {r['negative_eigen_mass']:.4f}")
    print(f"Kruskal stress-1 {r['stress1']:.4f} raw, {r['stress1_scaled']:.4f} after the best uniform scale "
          f"(x{r['best_scale']:.3f}); Spearman(d, embedded) {r['spearman']:.4f}")
    print(f"crossings (same rank pair): metric x {c['metric_front_x']}, metric z {c['metric_side_z']}, "
          f"barycentre {c['barycentre']} (topology.py says {c['barycentre_topology_py']})")
    print(f"crossings (adjacent ranks only): metric x {c['metric_front_x_adjacent_only']}, "
          f"barycentre {c['barycentre_adjacent_only']}")
    print(f"MinHash k={mh['k']}: mean |err| {mh['mean_abs']:.4f}, rms {mh['rms']:.4f}, "
          f"p95 {mh['p95_abs']:.4f}, max {mh['max_abs']:.4f}")
    if args.json:
        args.json.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
