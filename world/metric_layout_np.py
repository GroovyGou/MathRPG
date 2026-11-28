"""MathRPG: the Jaccard layout for very large worlds, with numpy (27.11.2026: the whole RH map).

Same method and the same numbers as world/metric_layout.py (design/metric-layout.md): height = rank; x and z from
pivot MDS on the MinHash estimate of the Jaccard distance between closures C(x). Only the arithmetic is vectorised,
so a world of a million places fits in a few GB and minutes instead of days.

- MinHash: the same k hash functions (`metric_layout.minhash_params`) and the same keys (`metric_layout._key`), so a
  place's signature is identical to the pure-Python one. Signatures are propagated rank layer by rank layer: a place
  takes the element-wise minimum of its own hashes and its direct supports' signatures.
- A support whose rank is not lower than the place's (a cut cycle) is skipped and counted.
- Pivots: farthest-first from the last place in the canonical order (rank, then name), ties to the lower index.
- Pivot MDS (Brandes and Pich) with numpy's symmetric eigensolver; canonical signs as in metric_layout.py.

Input: the rank table of `#math_rank` (name, rank, next; .tsv or .tsv.gz) and the edges of `#place_edges` (a place,
then the places it stands on). Output: a .tsv.gz of name, rank, x, z in canonical order, and a summary .json.

  py -3 world/metric_layout_np.py RANKS.tsv.gz EDGES.tsv.gz --out PREFIX [--pivots 50] [--workers 8] [--save-sig]
    [--pivot-min-rank R]   (whole libraries: see choose_pivots)
  py -3 world/metric_layout_np.py RANKS.tsv.gz - --out PREFIX --from-sig --pivot-min-rank R
"""
from __future__ import annotations

import argparse
import gzip
import importlib.util
import json
import math
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

_spec = importlib.util.spec_from_file_location("metric_layout", Path(__file__).with_name("metric_layout.py"))
ml = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ml)

BATCH_EDGES = 2_000_000          # rows of k uint64 gathered at once (2M x 256 x 8 B = 4 GB at most)


def _open(path: str):
    return gzip.open(path, "rt", encoding="utf-8") if str(path).endswith(".gz") else open(path, encoding="utf-8")


def load_ranks(path: str) -> tuple[list[str], np.ndarray]:
    names, ranks = [], []
    with _open(path) as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2:
                names.append(parts[0])
                ranks.append(int(parts[1]))
    return names, np.asarray(ranks, dtype=np.int32)


def canonical(names: list[str], ranks: np.ndarray) -> tuple[list[str], np.ndarray]:
    """Places sorted by rank, then name."""
    idx = sorted(range(len(names)), key=lambda i: (int(ranks[i]), names[i]))
    return [names[i] for i in idx], ranks[idx]


def load_edges(path: str, pos: dict[str, int], ranks: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict]:
    """CSR of direct supports in canonical indices; only supports of strictly lower rank are kept."""
    n = len(ranks)
    deg = np.zeros(n, dtype=np.int64)
    rows: list[np.ndarray | None] = [None] * n
    stats = {"lines": 0, "edges": 0, "skipped_not_lower": 0, "unknown_names": 0, "unknown_places": 0}
    with _open(path) as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            stats["lines"] += 1
            p = pos.get(parts[0])
            if p is None:
                stats["unknown_places"] += 1
                continue
            rp = ranks[p]
            keep = []
            for q in parts[1:]:
                j = pos.get(q)
                if j is None:
                    stats["unknown_names"] += 1
                elif j == p:
                    continue
                elif ranks[j] < rp:
                    keep.append(j)
                else:
                    stats["skipped_not_lower"] += 1
            if keep:
                arr = np.unique(np.asarray(keep, dtype=np.int32))
                rows[p] = arr
                deg[p] = len(arr)
    indptr = np.zeros(n + 1, dtype=np.int64)
    np.cumsum(deg, out=indptr[1:])
    indices = np.empty(int(indptr[-1]), dtype=np.int32)
    for p, arr in enumerate(rows):
        if arr is not None:
            indices[indptr[p]:indptr[p + 1]] = arr
    stats["edges"] = int(indptr[-1])
    return indptr, indices, stats


def _own_hashes(chunk: list[str]) -> bytes:
    params = ml.minhash_params()
    out = np.empty((len(chunk), len(params)), dtype=np.uint64)
    for r, name in enumerate(chunk):
        x = ml._key(name)
        out[r] = [(a * x + b) % ml.MERSENNE for a, b in params]
    return out.tobytes()


def own_hashes(order: list[str], workers: int) -> np.ndarray:
    k = len(ml.minhash_params())
    step = 20_000
    chunks = [order[i:i + step] for i in range(0, len(order), step)]
    if workers > 1 and len(chunks) > 1:
        with Pool(workers) as pool:
            parts = pool.map(_own_hashes, chunks)
    else:
        parts = [_own_hashes(c) for c in chunks]
    return np.frombuffer(b"".join(parts), dtype=np.uint64).reshape(len(order), k).copy()


def propagate(sig: np.ndarray, ranks: np.ndarray, indptr: np.ndarray, indices: np.ndarray) -> None:
    """sig[p] = min(own, sig[supports]) in rank order; supports always have a lower rank, so one pass suffices."""
    bounds = np.flatnonzero(np.diff(ranks)) + 1
    starts = np.concatenate(([0], bounds))
    ends = np.concatenate((bounds, [len(ranks)]))
    for s, e in zip(starts, ends):
        p = s
        while p < e:
            q = p
            while q < e and indptr[q + 1] - indptr[p] <= BATCH_EDGES:
                q += 1
            q = max(q, p + 1)
            ps = np.arange(p, q)
            d = indptr[ps + 1] - indptr[ps]
            has = ps[d > 0]
            if len(has):
                seg = indices[indptr[has[0]]:indptr[has[-1] + 1]]
                off = indptr[has] - indptr[has[0]]
                red = np.minimum.reduceat(sig[seg], off, axis=0)
                np.minimum(sig[has], red, out=red)
                sig[has] = red
            p = q


def distances_to(sig: np.ndarray, i: int) -> np.ndarray:
    return 1.0 - (sig == sig[i]).mean(axis=1)


def choose_pivots(sig: np.ndarray, k: int, start: int,
                  eligible: np.ndarray | None = None) -> tuple[list[int], list[np.ndarray]]:
    """Farthest-first pivots. `eligible` (a boolean mask) limits which places may be pivots; every place still gets
    its distances to them. In a whole library, unrestricted farthest-first picks small foundation places that are at
    distance 1 from everything, and their columns carry no information (RH main, 27.11.2026: Spearman 0)."""
    pivots, cols = [start], [distances_to(sig, start)]
    near = cols[0].copy()
    while len(pivots) < min(k, len(sig)):
        score = near if eligible is None else np.where(eligible, near, -1.0)
        best = int(np.argmax(score))                      # first maximum = lowest index
        if near[best] <= 0.0:
            break
        pivots.append(best)
        cols.append(distances_to(sig, best))
        np.minimum(near, cols[-1], out=near)
    return pivots, cols


def canonical_signs(axes: list[np.ndarray], tol: float = 1e-9) -> list[np.ndarray]:
    out = []
    for ax in axes:
        a = np.abs(ax)
        first = ax[int(np.argmax(a >= a.max() - tol))] if len(ax) else 0.0
        out.append(-ax if first < 0 else ax)
    return out


def pivot_mds(cols: list[np.ndarray], dim: int = 2) -> tuple[list[np.ndarray], list[float]]:
    D2 = np.stack(cols, axis=1) ** 2                       # n x k
    rowm = D2.mean(axis=1, keepdims=True)
    colm = D2.mean(axis=0, keepdims=True)
    C = -0.5 * (D2 - rowm - colm + D2.mean())
    vals, vecs = np.linalg.eigh(C.T @ C)
    order = np.argsort(vals)[::-1]
    vals, vecs = vals[order], vecs[:, order]
    axes = []
    for m in range(dim):
        if m >= len(vals) or vals[m] <= 0:
            axes.append(np.zeros(len(C)))
        else:
            axes.append((C @ vecs[:, m]) * vals[m] ** -0.25)
    return canonical_signs(axes), [float(v) for v in vals[:4]]


def sample_quality(sig: np.ndarray, axes: list[np.ndarray], pairs: int = 200_000, seed: int = 38) -> dict:
    """MinHash d against the embedded distance on a fixed random sample of pairs: Spearman and scaled stress-1."""
    rng = np.random.default_rng(seed)
    n = len(sig)
    a, b = rng.integers(0, n, pairs), rng.integers(0, n, pairs)
    keep = a != b
    a, b = a[keep], b[keep]
    d = 1.0 - (sig[a] == sig[b]).mean(axis=1)
    e = np.hypot(axes[0][a] - axes[0][b], axes[1][a] - axes[1][b])
    s = float((d * e).sum() / (e * e).sum()) if (e * e).sum() else 0.0
    stress = float(math.sqrt(((d - s * e) ** 2).sum() / ((s * e) ** 2).sum())) if s else float("nan")
    rd, re = d.argsort().argsort(), e.argsort().argsort()
    return {"pairs": int(len(a)), "spearman_approx": float(np.corrcoef(rd, re)[0, 1]),
            "stress1_scaled": stress, "scale": s}


def write_layout(out: str, order: list[str], ranks: np.ndarray, sig: np.ndarray, pivots: int,
                 pivot_min_rank: int, extra: dict, pivot_mode: str = "farthest") -> dict:
    t0 = time.time()
    eligible = ranks >= pivot_min_rank if pivot_min_rank > 0 else None
    if pivot_mode == "random":
        # Brandes and Pich report random pivots almost as good as farthest-first; in a whole library farthest-first
        # keeps choosing places at estimated distance exactly 1 from every pivot, a simplex that leaves one axis.
        pool = np.flatnonzero(eligible) if eligible is not None else np.arange(len(order))
        rng = np.random.default_rng(ml.MINHASH_SEED)
        piv = [len(order) - 1] + sorted(int(i) for i in rng.choice(pool, size=min(pivots, len(pool)) - 1, replace=False))
        cols = [distances_to(sig, j) for j in piv]
    else:
        piv, cols = choose_pivots(sig, pivots, start=len(order) - 1, eligible=eligible)
    axes, vals = pivot_mds(cols)
    q = sample_quality(sig, axes)
    with gzip.open(out + "-layout.tsv.gz", "wt", encoding="utf-8", compresslevel=6) as f:
        for i, p in enumerate(order):
            f.write(f"{p}\t{int(ranks[i])}\t{axes[0][i]:.6g}\t{axes[1][i]:.6g}\n")
    summary = {"places": len(order), "max_rank": int(ranks.max()), "k": int(sig.shape[1]), **extra,
               "pivot_min_rank": pivot_min_rank, "pivot_mode": pivot_mode, "pivots": [order[j] for j in piv], "eigenvalues": vals,
               "quality_sample": q, "mds_seconds": round(time.time() - t0, 1),
               "method": "world/metric_layout_np.py: MinHash k=256 (same parameters as metric_layout.py), pivot MDS"}
    Path(out + "-layout.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def run(ranks_path: str, edges_path: str, out: str, pivots: int = ml.DEFAULT_PIVOTS, workers: int = 8,
        save_sig: bool = False, pivot_min_rank: int = 0, pivot_mode: str = "farthest") -> dict:
    t0 = time.time()
    names, ranks = load_ranks(ranks_path)
    order, ranks = canonical(names, ranks)
    del names
    pos = {p: i for i, p in enumerate(order)}
    t1 = time.time()
    indptr, indices, stats = load_edges(edges_path, pos, ranks)
    del pos
    t2 = time.time()
    sig = own_hashes(order, workers)
    t3 = time.time()
    propagate(sig, ranks, indptr, indices)
    del indptr, indices
    if save_sig:                                   # for diagnostics and re-layouts without a second long pass
        np.save(out + "-sig.npy", sig)
    t4 = time.time()
    stats["seconds"] = {"ranks": round(t1 - t0, 1), "edges": round(t2 - t1, 1), "hashes": round(t3 - t2, 1),
                        "propagate": round(t4 - t3, 1)}
    return write_layout(out, order, ranks, sig, pivots, pivot_min_rank, stats, pivot_mode)


def relayout(ranks_path: str, out: str, pivots: int, pivot_min_rank: int, pivot_mode: str = "farthest") -> dict:
    """A new MDS from PREFIX-sig.npy (saved by --save-sig); the order is rebuilt from the same rank table."""
    names, ranks = load_ranks(ranks_path)
    order, ranks = canonical(names, ranks)
    sig = np.load(out + "-sig.npy")
    assert sig.shape[0] == len(order), "signatures and rank table differ"
    return write_layout(out, order, ranks, sig, pivots, pivot_min_rank, {"from_saved_signatures": True}, pivot_mode)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ranks")
    ap.add_argument("edges", help="edges .tsv(.gz); ignored with --from-sig")
    ap.add_argument("--out", required=True)
    ap.add_argument("--pivots", type=int, default=ml.DEFAULT_PIVOTS)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--save-sig", action="store_true", help="also write PREFIX-sig.npy (n x 256 uint64)")
    ap.add_argument("--pivot-min-rank", type=int, default=0,
                    help="only places of at least this rank may be pivots (0: any, as metric_layout.py)")
    ap.add_argument("--pivot-mode", choices=["farthest", "random"], default="farthest")
    ap.add_argument("--from-sig", action="store_true", help="re-run only the MDS from PREFIX-sig.npy")
    a = ap.parse_args(argv)
    if a.from_sig:
        s = relayout(a.ranks, a.out, a.pivots, a.pivot_min_rank, a.pivot_mode)
    else:
        s = run(a.ranks, a.edges, a.out, a.pivots, a.workers, a.save_sig, a.pivot_min_rank, a.pivot_mode)
    print(json.dumps({k: s.get(k) for k in ("places", "edges", "pivot_min_rank", "quality_sample", "seconds")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
