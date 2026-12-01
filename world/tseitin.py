from __future__ import annotations

import json
import math
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

DESCRIPTION = "Test 4 (MR-0100): Tseitin formulas in three translations (CNF, GF(2) equations, graph) and five frames."
LIMIT = 60
FRAMES = ("base", "shuffle1", "shuffle2", "shuffle3", "shuffle4", "charge_last", "split", "minisat")


def grid(k: int, torus: bool = False) -> list[tuple[int, int]]:
    e = []
    for i in range(k):
        for j in range(k):
            v = i * k + j
            if j + 1 < k or torus:
                e.append((v, i * k + (j + 1) % k))
            if i + 1 < k or torus:
                e.append((v, ((i + 1) % k) * k + j))
    return sorted({tuple(sorted(x)) for x in e if x[0] != x[1]})


def complete(n: int) -> list[tuple[int, int]]:
    return [(a, b) for a in range(n) for b in range(a + 1, n)]


def k3n(n: int) -> list[tuple[int, int]]:
    return [(a, 3 + b) for a in range(3) for b in range(n)]


def petersen() -> list[tuple[int, int]]:
    outer = [(i, (i + 1) % 5) for i in range(5)]
    spokes = [(i, i + 5) for i in range(5)]
    inner = [(5 + i, 5 + (i + 2) % 5) for i in range(5)]
    return sorted(tuple(sorted(e)) for e in outer + spokes + inner)


def random_regular3(n: int, seed: int) -> list[tuple[int, int]]:
    rng = random.Random(seed)
    while True:
        stubs = [v for v in range(n) for _ in range(3)]
        rng.shuffle(stubs)
        edges = {tuple(sorted(stubs[i:i + 2])) for i in range(0, len(stubs), 2)}
        if len(edges) == len(stubs) // 2 and all(a != b for a, b in edges) and connected(n, edges):
            return sorted(edges)


def random_regular(n: int, d: int, seed: int) -> list[tuple[int, int]]:
    rng = random.Random(seed)
    while True:
        stubs = [v for v in range(n) for _ in range(d)]
        rng.shuffle(stubs)
        edges = {tuple(sorted(stubs[i:i + 2])) for i in range(0, len(stubs), 2)}
        if len(edges) == len(stubs) // 2 and all(a != b for a, b in edges) and connected(n, edges):
            return sorted(edges)


def kab(a: int, b: int) -> list[tuple[int, int]]:
    return [(i, a + j) for i in range(a) for j in range(b)]


def expanded_graph(edges) -> tuple[list[tuple[int, int]], dict[int, int]]:
    inc = incidence(edges)
    m = len(edges)
    home: dict[tuple[int, int], int] = {}
    last: dict[int, int] = {}
    aux: list[tuple[int, int]] = []
    nxt = 0
    for v in sorted(inc):
        xs = inc[v]
        if len(xs) <= 3:
            for x in xs:
                home[(v, x)] = nxt
            last[v] = nxt
            nxt += 1
            continue
        chain = list(range(nxt, nxt + len(xs) - 1))
        nxt += len(xs) - 1
        home[(v, xs[0])] = chain[0]
        for j, x in enumerate(xs[1:], start=1):
            home[(v, x)] = chain[j - 1]
        for i in range(len(chain) - 1):
            aux.append((chain[i], chain[i + 1]))
        last[v] = chain[-1]
    out = [(home[(a, i + 1)], home[(b, i + 1)]) for i, (a, b) in enumerate(edges)]
    return out + aux, last


def connected(n: int, edges) -> bool:
    adj = {v: [] for v in range(n)}
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    seen, stack = {0}, [0]
    while stack:
        v = stack.pop()
        for w in adj[v]:
            if w not in seen:
                seen.add(w)
                stack.append(w)
    return len(seen) == n


def n_vertices(edges) -> int:
    return 1 + max(max(e) for e in edges)


def incidence(edges) -> dict[int, list[int]]:
    inc: dict[int, list[int]] = {}
    for i, (a, b) in enumerate(edges):
        inc.setdefault(a, []).append(i + 1)
        inc.setdefault(b, []).append(i + 1)
    return inc


def parity_clauses(xs: list[int], charge: int) -> list[list[int]]:
    out = []
    d = len(xs)
    for mask in range(1 << d):
        if bin(mask).count("1") % 2 != charge:
            out.append([(-x if mask >> i & 1 else x) for i, x in enumerate(xs)])
    return out


def cnf(edges, charge_vertex: int, split: bool = False) -> tuple[int, list[list[int]]]:
    inc = incidence(edges)
    nvar = len(edges)
    clauses = []
    for v in sorted(inc):
        xs = inc[v]
        c = 1 if v == charge_vertex else 0
        if not split or len(xs) <= 3:
            clauses += parity_clauses(xs, c)
            continue
        acc = xs[0]
        for x in xs[1:-1]:
            nvar += 1
            y = nvar
            clauses += parity_clauses([acc, x, y], 0)
            acc = y
        clauses += parity_clauses([acc, xs[-1]], c)
    return nvar, clauses


def reframe(nvar: int, clauses, seed: int) -> list[list[int]]:
    rng = random.Random(seed)
    perm = list(range(1, nvar + 1))
    rng.shuffle(perm)
    ren = {i + 1: perm[i] for i in range(nvar)}
    out = [[(ren[abs(l)] if l > 0 else -ren[abs(l)]) for l in c] for c in clauses]
    for c in out:
        rng.shuffle(c)
    rng.shuffle(out)
    return out


def dimacs(nvar: int, clauses) -> str:
    return f"p cnf {nvar} {len(clauses)}\n" + "".join(" ".join(map(str, c)) + " 0\n" for c in clauses)


def gf2(edges, charge_vertex: int) -> dict:
    inc = incidence(edges)
    verts = sorted(inc)
    rows = []
    for k, v in enumerate(verts):
        bits = 0
        for x in inc[v]:
            bits |= 1 << (x - 1)
        rows.append([bits, 1 if v == charge_vertex else 0, 1 << k])
    ops = 0
    pivots = []
    r = 0
    for col in range(len(edges)):
        piv = next((i for i in range(r, len(rows)) if rows[i][0] >> col & 1), None)
        if piv is None:
            continue
        rows[r], rows[piv] = rows[piv], rows[r]
        for i in range(len(rows)):
            if i != r and rows[i][0] >> col & 1:
                rows[i] = [rows[i][0] ^ rows[r][0], rows[i][1] ^ rows[r][1], rows[i][2] ^ rows[r][2]]
                ops += 1
        pivots.append(col)
        r += 1
    bad = next((row for row in rows if row[0] == 0 and row[1] == 1), None)
    cert = None if bad is None else [verts[k] for k in range(len(verts)) if bad[2] >> k & 1]
    return {"unsat": bad is not None, "row_ops": ops, "certificate": cert, "rank": r}


def check_certificate(edges, charge_vertex: int, cert: list[int]) -> bool:
    inc = incidence(edges)
    s = 0
    charge = 0
    for v in cert:
        for x in inc[v]:
            s ^= 1 << (x - 1)
        charge ^= 1 if v == charge_vertex else 0
    return s == 0 and charge == 1


def treewidth_bound(edges) -> int:
    adj: dict[int, set] = {}
    for a, b in edges:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    width = 0
    while adj:
        v = min(adj, key=lambda u: (len(adj[u]), u))
        nb = adj.pop(v)
        width = max(width, len(nb))
        for a in nb:
            adj[a].discard(v)
            adj[a] |= nb - {a}
    return width


def lambda2(edges, iters: int = 3000, seed: int = 1) -> float:
    n = n_vertices(edges)
    deg = [0] * n
    adj = [[] for _ in range(n)]
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
        deg[a] += 1
        deg[b] += 1
    c = 2 * max(deg) + 1
    rng = random.Random(seed)
    x = [rng.random() - 0.5 for _ in range(n)]
    lam = 0.0
    for _ in range(iters):
        m = sum(x) / n
        x = [xi - m for xi in x]
        y = [c * x[v] - (deg[v] * x[v] - sum(x[w] for w in adj[v])) for v in range(n)]
        norm = math.sqrt(sum(t * t for t in y)) or 1.0
        lam = sum(a * b for a, b in zip(x, y)) / (sum(t * t for t in x) or 1.0)
        x = [t / norm for t in y]
    return c - lam


FAMILIES = {
    "grid": lambda k: grid(k),
    "torus": lambda k: grid(k, torus=True),
    "regular3_s1": lambda n: random_regular3(n, 1),
    "regular3_s2": lambda n: random_regular3(n, 2),
    "regular3_s3": lambda n: random_regular3(n, 3),
    "k3n": lambda n: k3n(n),
    "complete": lambda n: complete(n),
    "petersen": lambda n: petersen(),
}
SIZES = {
    "grid": range(3, 41),
    "torus": range(3, 41),
    "regular3_s1": range(8, 201, 4),
    "regular3_s2": range(8, 201, 4),
    "regular3_s3": range(8, 201, 4),
    "k3n": range(2, 41),
    "complete": range(3, 15),
    "petersen": range(10, 11),
}
EXPANDERS = ("regular3_s1", "regular3_s2", "regular3_s3")
FRAMES_4B = ("base", "split", "split_shuffle1")
FAMILIES_4B = {f"reg{d}_s{s}": (lambda n, d=d, s=s: random_regular(n, d, s)) for d in (3, 4, 5, 6) for s in (11, 12, 13)}
FAMILIES_4B["kaa"] = lambda a: kab(a, a)
FAMILIES_4B["kaa2"] = lambda a: kab(a, a + 2)
SIZES_4B = {f: (range(4, 15) if f.startswith("kaa") else range(8, 61, 2)) for f in FAMILIES_4B}
TESTS = {"4": (FAMILIES, SIZES, FRAMES), "4b": (FAMILIES_4B, SIZES_4B, FRAMES_4B)}


def frame_cnf(edges, frame: str) -> tuple[int, list[list[int]]]:
    nv = n_vertices(edges)
    if frame == "charge_last":
        return cnf(edges, nv - 1)
    if frame == "split":
        return cnf(edges, 0, split=True)
    if frame == "split_shuffle1":
        nvar, cl = cnf(edges, 0, split=True)
        return nvar, reframe(nvar, cl, 1)
    nvar, cl = cnf(edges, 0)
    if frame.startswith("shuffle"):
        cl = reframe(nvar, cl, int(frame[-1]))
    return nvar, cl


STAT = {"cadical": re.compile(r"^c conflicts:\s+(\d+)", re.M), "minisat": re.compile(r"^conflicts\s*:\s*(\d+)", re.M)}


def solve(path: Path, solver: str, proof: Path | None) -> dict:
    cmd = (["timeout", str(LIMIT), "cadical", "--lrat=true", "--binary=false", str(path), str(proof)]
           if solver == "cadical" else ["timeout", str(LIMIT), "minisat", "-verb=1", str(path)])
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True)
    sec = time.time() - t0
    m = STAT[solver].search(p.stdout)
    status = "unsat" if p.returncode == 20 else ("timeout" if p.returncode == 124 else f"exit {p.returncode}")
    return {"status": status, "seconds": sec, "conflicts": int(m.group(1)) if m else None}


def run_instance(family: str, size: int, work: Path, check_limit: int, test: str = "4") -> dict:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import lrat_check as lc
    families, _, frames = TESTS[test]
    edges = families[family](size)
    nv = n_vertices(edges)
    g = gf2(edges, 0)
    row = {"family": family, "size": size, "vertices": nv, "edges": len(edges),
           "treewidth_bound": treewidth_bound(edges), "lambda2": lambda2(edges),
           "gf2": {"unsat": g["unsat"], "row_ops": g["row_ops"],
                   "certificate_checked": bool(g["certificate"]) and check_certificate(edges, 0, g["certificate"])},
           "frames": {}}
    if test == "4b":
        h, _ = expanded_graph(edges)
        degs = incidence(edges)
        row["degree_max"] = max(len(x) for x in degs.values())
        row["degree_min"] = min(len(x) for x in degs.values())
        row["expanded"] = {"vertices": n_vertices(h), "edges": len(h), "treewidth_bound": treewidth_bound(h),
                           "lambda2": lambda2(h)}
        row["split_same_cnf_as_base"] = dimacs(*cnf(edges, 0)) == dimacs(*cnf(edges, 0, split=True))
    for frame in frames:
        solver = "minisat" if frame == "minisat" else "cadical"
        nvar, cl = frame_cnf(edges, "base" if frame == "minisat" else frame)
        if max(len(c) for c in cl) > 20 or len(cl) > 3_000_000:
            row["frames"][frame] = {"status": "too large to write"}
            continue
        stem = work / f"{family}-{size}-{frame}"
        cnf_path = stem.with_suffix(".cnf")
        cnf_path.write_text(dimacs(nvar, cl), encoding="ascii")
        proof = stem.with_suffix(".lrat") if solver == "cadical" else None
        r = solve(cnf_path, solver, proof)
        r["clauses"] = len(cl)
        if proof is not None and r["status"] == "unsat":
            r["proof_bytes"] = proof.stat().st_size
            if r["proof_bytes"] <= check_limit:
                with open(proof, encoding="ascii") as fh:
                    try:
                        c = lc.check(cl, fh)
                        r["own_check"] = "verified" if c["empty_clause"] else "no empty clause"
                        r["proof_steps"] = c["steps"]
                    except lc.LratError as e:
                        r["own_check"] = f"refused: {e}"
            else:
                r["own_check"] = "skipped: larger than the check limit"
        for p in (cnf_path, proof):
            if p is not None and p.exists():
                p.unlink()
        row["frames"][frame] = r
    return row


def family_run(args) -> list[dict]:
    family, have, work, check_limit, test = args
    rows = []
    for size in TESTS[test][1][family]:
        if (family, size) in have:
            continue
        r = run_instance(family, size, Path(work), check_limit, test)
        rows.append(r)
        print(family, size, r["frames"]["base"].get("status"), r["frames"]["base"].get("conflicts"), flush=True)
        if r["frames"]["base"].get("status") != "unsat":
            break
    return rows


def main(argv: list[str]) -> int:
    from concurrent.futures import ProcessPoolExecutor
    out = Path(argv[argv.index("--out") + 1])
    work = Path(argv[argv.index("--work") + 1])
    workers = int(argv[argv.index("--workers") + 1]) if "--workers" in argv else 8
    check_limit = int(argv[argv.index("--check-bytes") + 1]) if "--check-bytes" in argv else 200_000_000
    test = argv[argv.index("--test") + 1] if "--test" in argv else "4"
    families, _, frames = TESTS[test]
    work.mkdir(parents=True, exist_ok=True)
    done = json.loads(out.read_text(encoding="utf-8"))["instances"] if out.exists() else []
    have = {(r["family"], r["size"]) for r in done}
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for rows in ex.map(family_run, [(f, have, str(work), check_limit, test) for f in families]):
            done += rows
            out.write_text(json.dumps({"format": "mathrpg-tseitin/1", "test": test, "limit_seconds": LIMIT, "frames": frames,
                                       "instances": done}, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
