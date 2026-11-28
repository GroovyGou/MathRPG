"""MathRPG: what a place stands on, by Mathlib area, and the corners of a world (MR-0042, 23.11.2026).

    python3 world/composition.py --edges rank/mathlib-edges.tsv --ranks rank/mathlib.tsv \\
        --modules rank/mathlib-modules.tsv --scene topology/reciprocity-world-3d.html \\
        --layout topology/reciprocity-metric.json --out topology/reciprocity-composition.json

For a place x, C(x) is everything x stands on, x included, in the full graph (as in MR-0040). The area of a place is
its module's first two components (`Mathlib.Topology.Order.Basic` -> `Mathlib.Topology`); every module outside
`Mathlib.*` is `Core`. Exact, from Lean's own data:

  composition   share_a(x) = |{y in C(x) : area(y) = a}| / |C(x)|          (the shares add up to 1)
  mixedness     normalised entropy of the shares (0 = one area, 1 = all areas of the world closure equal)
  corner        the corners of the MR-0040 layout: extremes in 36 directions, then the largest-area triangle
  overlap       overlap_k(x) = |C(x) & C(k)| / |C(x)|, the share of x's foundations that corner k also stands on

Counts are stored, not only ratios, so every number can be checked. Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
import time
from pathlib import Path

_here = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("metric_layout", _here / "metric_layout.py")
ml = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ml)

FORMAT = "mathrpg-composition/1"
LISTED_SHARE = 0.005
NEAREST = 40


def area_of(module: str) -> str:
    parts = module.split(".")
    return ".".join(parts[:2]) if parts[0] == "Mathlib" and len(parts) >= 2 else "Core"


def read_areas(path) -> dict[str, str]:
    """name -> area, from #place_modules (name, module, …)."""
    out = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2 and parts[1]:
                out[parts[0]] = area_of(parts[1])
    return out


def lf_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def world_closures(graph, places: list[int]):
    """Bitsets of C(x) for every place of C(W), over C(W) in canonical order (rank, name). Returns (canon, bitset by
    place id, cut cycle edges)."""
    post, cut = ml.world_closure_order(graph, places)
    canon = sorted(post, key=lambda i: (graph.rank[i], graph.names[i]))
    bit = {p: k for k, p in enumerate(canon)}
    c: dict[int, int] = {}
    targets, start = graph.targets, graph.start
    for i in post:
        s = 1 << bit[i]
        for j in targets[start[i]:start[i + 1]]:
            s |= c.get(j, 0)
        c[i] = s
    return canon, c, cut


def corners(points: dict[str, tuple[float, float]]) -> list[str]:
    """The 23.11 rule: extremes in 36 directions, then the largest-area triangle among them (ties by name order)."""
    names = sorted(points)
    cand = set()
    for k in range(36):
        a = k * math.pi / 18
        cand.add(max(names, key=lambda n: (points[n][0] * math.cos(a) + points[n][1] * math.sin(a), n)))
    cand = sorted(cand)
    if len(cand) < 3:
        return cand

    def area(p, q, r):
        (x1, y1), (x2, y2), (x3, y3) = points[p], points[q], points[r]
        return abs((x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1)) / 2
    best = max(((p, q, r) for i, p in enumerate(cand) for j, q in enumerate(cand[i + 1:], i + 1) for r in cand[j + 1:]),
               key=lambda t: (area(*t), t))
    return list(best)


def inside_share(points: dict[str, tuple[float, float]], tri: list[str], slack: float = 0.02) -> float:
    (x1, y1), (x2, y2), (x3, y3) = (points[t] for t in tri)
    d = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
    if d == 0:
        return 0.0
    hits = 0
    for x, y in points.values():
        l1 = ((y2 - y3) * (x - x3) + (x3 - x2) * (y - y3)) / d
        l2 = ((y3 - y1) * (x - x3) + (x1 - x3) * (y - y3)) / d
        hits += min(l1, l2, 1 - l1 - l2) >= -slack
    return hits / len(points)


def third_axis_share(graph, places: list[int], c: dict[int, int]) -> dict:
    """Variance share of a third MDS axis, by MR-0040's method (classical up to 1000 places, else pivot MDS with the
    same pivot rule): how much a 2D picture leaves out."""
    order = sorted(places, key=lambda i: (graph.rank[i], graph.names[i]))
    n = len(order)
    if n <= 1000:
        d = [[0.0] * n for _ in range(n)]
        for i in range(n):
            for j in range(i + 1, n):
                d[i][j] = d[j][i] = ml.jaccard(c[order[i]], c[order[j]])
        axes, vals, _ = ml.classical_mds_iter(d, dim=3)
        method = "classical"
    else:
        row = lambda i: [ml.jaccard(c[order[i]], c[order[j]]) for j in range(n)]
        piv = ml.choose_pivots(row, n, ml.DEFAULT_PIVOTS, start=n - 1)
        axes = ml.pivot_mds([row(j) for j in piv], dim=3)
        method = "pivot"
    var = [sum((v - sum(ax) / n) ** 2 for v in ax) / n for ax in axes]
    total = sum(var) or 1.0
    return {"method": method, "variance_share": [round(v / total, 6) for v in var]}


def build(graph, areas_by_name: dict[str, str], scene: dict, layout: dict, log=print) -> dict:
    places = sorted({graph.id[n["name"]] for n in scene["nodes"] if n["name"] in graph.id},
                    key=lambda i: (graph.rank[i], graph.names[i]))
    canon, c, cut = world_closures(graph, places)
    area_list = sorted({areas_by_name.get(graph.names[p], "Core") for p in canon})
    index = {a: k for k, a in enumerate(area_list)}
    masks = [0] * len(area_list)
    for k, p in enumerate(canon):
        masks[index[areas_by_name.get(graph.names[p], "Core")]] |= 1 << k
    world_counts = [m.bit_count() for m in masks]
    log(f"  C(W) {len(canon)} places in {len(area_list)} areas; {cut} cycle edges cut")
    points = {n: tuple(v) for n, v in layout["places"].items()}
    tri = corners(points)
    corner_ids = [graph.id[t] for t in tri]
    records = []
    for p in places:
        cx = c[p]
        size = cx.bit_count()
        counts = [(cx & m).bit_count() for m in masks]
        present = sum(1 for v in counts if v)
        h = -sum(v / size * math.log(v / size) for v in counts if v)
        mix = h / math.log(len(area_list)) if len(area_list) > 1 else 0.0
        listed = sorted(((a, v) for a, v in enumerate(counts) if v / size >= LISTED_SHARE), key=lambda t: (-t[1], t[0]))
        other = size - sum(v for _, v in listed)
        records.append({
            "name": graph.names[p], "rank": graph.rank[p], "size": size,
            "dominant": area_list[max(range(len(counts)), key=lambda a: (counts[a], -a))],
            "mixedness": round(mix, 6) + 0.0, "areas_present": present,   # + 0.0 turns -0.0 into 0.0
            "areas": [[a, v] for a, v in listed], "other": other,
            "corner_overlap": [(cx & c[k]).bit_count() for k in corner_ids],
        })
    # corner reports
    size_of = {r["name"]: r["size"] for r in records}
    rank_of = {r["name"]: r["rank"] for r in records}
    group = {n["name"]: n.get("group") or n.get("role") for n in scene["nodes"]}
    names = sorted(points)
    corner_rep = []
    for t in tri:
        near = sorted(names, key=lambda n: (math.dist(points[n], points[t]), n))[:NEAREST]
        groups: dict[str, int] = {}
        for n in near:
            groups[group.get(n) or "?"] = groups.get(group.get(n) or "?", 0) + 1
        dist = [math.dist(points[n], points[t]) for n in names]
        rec = next(r for r in records if r["name"] == t)
        corner_rep.append({
            "name": t, "rank": rank_of[t], "size": size_of[t], "dominant": rec["dominant"],
            "nearest": {"count": len(near), "mean_rank": round(sum(rank_of[n] for n in near) / len(near), 3),
                        "median_size": sorted(size_of[n] for n in near)[len(near) // 2],
                        "groups": sorted(groups.items(), key=lambda g: (-g[1], g[0]))[:3],
                        "examples": near[1:6]},
            "spearman_distance_vs_log_size": round(ml.spearman(dist, [math.log(size_of[n]) for n in names]), 6),
            "spearman_distance_vs_rank": round(ml.spearman(dist, [rank_of[n] for n in names]), 6),
        })
    log(f"  corners: {tri}")
    third = third_axis_share(graph, places, c)
    log(f"  third axis ({third['method']}): variance shares {third['variance_share']}")
    # the world closure's own composition: what the world rests on
    total = len(canon)
    rests = sorted(((area_list[a], v) for a, v in enumerate(world_counts)), key=lambda t: (-t[1], t[0]))
    return {
        "format": FORMAT,
        "definition": "share_a(x) = |{y in C(x): area(y) = a}| / |C(x)|; area = module's first two components, "
                      "non-Mathlib = Core; overlap_k(x) = |C(x) & C(k)| / |C(x)|",
        "areas": area_list,
        "world_closure": {"size": total, "areas": [[a, v] for a, v in rests]},
        "corners": corner_rep,
        "triangle": {"inside_share_2pct_slack": round(inside_share(points, tri), 6), "third_axis": third},
        "cycle_edges_cut": cut,
        "places": records,
    }


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for k in ("edges", "ranks", "modules", "scene", "layout"):
        ap.add_argument(f"--{k}", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    t0 = time.time()
    graph = ml.gateways.Graph(args.ranks, args.edges)
    areas = read_areas(args.modules)
    scene = ml.scene_nodes(Path(args.scene))
    layout = json.loads(Path(args.layout).read_text(encoding="utf-8"))
    doc = build(graph, areas, scene, layout)
    doc["inputs"] = {k: {"file": Path(getattr(args, k)).name, "sha256": lf_sha(getattr(args, k))}
                     for k in ("edges", "ranks", "modules", "scene", "layout")}
    data = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    args.out.write_text(data, encoding="utf-8", newline="\n")
    w = doc["world_closure"]
    top = ", ".join(f"{a} {v / w['size']:.0%}" for a, v in w["areas"][:6])
    print(f"world closure {w['size']} places rests on: {top}")
    print(f"wrote {args.out} ({len(data.encode())} bytes, sha256 {hashlib.sha256(data.encode()).hexdigest()}); "
          f"{time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
