"""MathRPG: four ways to give the ground axes a meaning (23.11.2026). Standard library only.

    python3 world/layout_methods.py compass --edges rank/mathlib-edges.tsv --ranks rank/mathlib.tsv \\
        --modules rank/mathlib-modules.tsv --out world/data/compass.json
    python3 world/layout_methods.py layouts --edges … --ranks … --scene topology/<w>-world-3d.html \\
        --metric topology/<w>-metric.json --composition topology/<w>-composition.json \\
        --compass world/data/compass.json --out-prefix topology/<w>-layout-

Height stays the rank in every method. Each method writes `<prefix><method>.json` in the `mathrpg-layout/1` form the
viewer already reads (`places: {name: [x, z]}`, `method`, `measures` with `stress1_scaled` and `spearman`).

The compass (one file for every world). The areas (a module's first two components, non-Mathlib = Core)
that hold at least 0.5 % of all places get a direction on the circle; the rest share one direction, "other". Their
order comes from co-occurrence in closures over all of Mathlib: areas(x) = x's area together with the areas of
everything x stands on (one bitmask per place, propagated once through the graph); two areas co-occur in x when both
are in areas(x). Similarity = co-occurrence / (count_a + count_b - co-occurrence). Order = the Fiedler vector of the
similarity's Laplacian (spectral seriation), sign fixed so the first area by name has the smaller value, ties by name.
Directions are evenly spaced, starting at 0 rad (east) and running counter-clockwise.

The methods:
  aligned   the Jaccard layout turned (and mirrored if better) so that the share-weighted centre of each
            area points to its compass direction as closely as possible (2D orthogonal Procrustes). Distances kept.
  compass   a place sits at the share-weighted mean of its areas' directions (radial coordinates, "RadViz"); shares
            below 0.5 % of a place (composition lists none) add nothing. Same compass in every world.
  residual  MDS of what rank and foundation size do not explain: d(a,b) is regressed (least squares, the shared-foundations
            sample of pairs) on |rank(a) - rank(b)| and |log|C(a)| - log|C(b)||; MDS runs on the residuals plus the
            smallest constant that makes the computed ones non-negative.
  polar     angle = the dominant area's direction, moved inside its sector towards the second area by
            sector/2 * share2 / (share1 + share2); radius = 1 - mixedness (centre = many areas, edge = one area).
All layouts are scaled to the classic layout's centre and p95 spread, as in the shared-foundations layout.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import random
import sys
import time
from pathlib import Path

_here = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("composition", _here / "composition.py")
composition = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(composition)
ml = composition.ml

FORMAT = "mathrpg-layout/1"
COMPASS_FORMAT = "mathrpg-compass/1"
MIN_AREA_SHARE = 0.005
METHODS = ("aligned", "compass", "residual", "polar")


# ---------------------------------------------------------------- the compass

def area_masks(graph, areas_by_name: dict[str, str]) -> tuple[list[str], list[int]]:
    """areas(x) as a bitmask over the sorted area list, for every place of the graph (one post-order pass)."""
    names = sorted({areas_by_name.get(n, "Core") for n in graph.names})
    index = {a: k for k, a in enumerate(names)}
    own = [1 << index[areas_by_name.get(n, "Core")] for n in graph.names]
    post, _ = ml.world_closure_order(graph, list(range(len(graph.names))))
    mask = [0] * len(graph.names)
    targets, start = graph.targets, graph.start
    for i in post:
        m = own[i]
        for j in targets[start[i]:start[i + 1]]:
            m |= mask[j]
        mask[i] = m
    return names, mask


def fiedler_order(labels: list[str], sim: list[list[float]]) -> list[str]:
    n = len(labels)
    deg = [sum(row) for row in sim]
    lap = [[(deg[i] if i == j else 0.0) - sim[i][j] for j in range(n)] for i in range(n)]
    vals, vecs = ml.jacobi_eigen(lap)                 # largest first; the Fiedler vector is the second smallest
    f = vecs[-2]
    first = min(range(n), key=lambda i: labels[i])
    if f[first] > 0:
        f = [-v for v in f]
    return [labels[i] for i in sorted(range(n), key=lambda i: (f[i], labels[i]))]


def build_compass(graph, areas_by_name: dict[str, str], log=print) -> dict:
    names, mask = area_masks(graph, areas_by_name)
    total = len(graph.names)
    counts = {a: 0 for a in names}
    for n in graph.names:
        counts[areas_by_name.get(n, "Core")] += 1
    major = [a for a in names if counts[a] / total >= MIN_AREA_SHARE]
    minor = [a for a in names if a not in major]
    labels = major + (["other"] if minor else [])
    group = {a: (a if a in major else "other") for a in names}
    lidx = {a: k for k, a in enumerate(labels)}
    by_mask: dict[int, int] = {}
    for m in mask:
        by_mask[m] = by_mask.get(m, 0) + 1
    k = len(labels)
    co = [[0] * k for _ in range(k)]
    present = [0] * k
    for m, mult in by_mask.items():
        ls = sorted({lidx[group[names[b]]] for b in range(len(names)) if m >> b & 1})
        for a in ls:
            present[a] += mult
        for x in range(len(ls)):
            for y in range(x + 1, len(ls)):
                co[ls[x]][ls[y]] += mult
                co[ls[y]][ls[x]] += mult
    sim = [[0.0 if i == j else co[i][j] / max(1, present[i] + present[j] - co[i][j]) for j in range(k)]
           for i in range(k)]
    order = fiedler_order(labels, sim)
    log(f"  compass: {len(order)} directions; {len(by_mask)} distinct closure area sets")
    return {
        "format": COMPASS_FORMAT,
        "rule": "areas with >= 0.5 % of all places, the rest as 'other'; similarity = co-occurrence in closures / "
                "union; order = Fiedler vector of the similarity Laplacian, sign: first area by name smaller; "
                "directions evenly spaced from 0 rad counter-clockwise",
        "order": order,
        "angle": {a: round(2 * math.pi * i / len(order), 9) for i, a in enumerate(order)},
        "group": {a: group[a] for a in names},
        "places": {a: counts[a] for a in names},
        "present_in_closures": {labels[i]: present[i] for i in range(k)},
        "total_places": total,
    }


# ---------------------------------------------------------------- the four layouts

def direction(compass: dict, area: str) -> tuple[float, float]:
    g = compass["group"].get(area, "other")
    th = compass["angle"].get(g, compass["angle"].get("other", 0.0))
    return math.cos(th), math.sin(th)


def shares_of(comp: dict) -> dict[str, dict[str, float]]:
    areas = comp["areas"]
    return {r["name"]: {areas[a]: v / r["size"] for a, v in r["areas"]} for r in comp["places"]}


def area_centres(points: dict[str, tuple[float, float]], shares: dict[str, dict[str, float]]):
    """Share-weighted centre of each area (relative to the centroid) and its total weight."""
    names = sorted(points)
    cx = sum(points[n][0] for n in names) / len(names)
    cz = sum(points[n][1] for n in names) / len(names)
    acc: dict[str, list[float]] = {}
    for n in names:
        for a, s in shares[n].items():
            t = acc.setdefault(a, [0.0, 0.0, 0.0])
            t[0] += s * (points[n][0] - cx)
            t[1] += s * (points[n][1] - cz)
            t[2] += s
    return {a: (t[0] / t[2], t[1] / t[2], t[2]) for a, t in acc.items() if t[2] > 0}, (cx, cz)


def procrustes(points, shares, compass):
    """Rotation (and mirror, when better) about the centroid that best points area centres to their directions."""
    centres, (cx, cz) = area_centres(points, shares)
    best = None
    for mirror in (False, True):
        s_dot = s_cross = 0.0
        for a, (x, z, w) in centres.items():
            if mirror:
                z = -z
            ux, uz = direction(compass, a)
            s_dot += w * (x * ux + z * uz)
            s_cross += w * (x * uz - z * ux)
        theta = math.atan2(s_cross, s_dot)
        score = math.hypot(s_dot, s_cross)
        if best is None or score > best[0] + 1e-12:
            best = (score, theta, mirror)
    _, theta, mirror = best
    c, s = math.cos(theta), math.sin(theta)
    out = {}
    for n, (x, z) in points.items():
        x, z = x - cx, z - cz
        if mirror:
            z = -z
        out[n] = (cx + c * x - s * z, cz + s * x + c * z)
    return out, {"rotation_rad": round(theta, 9), "mirrored": mirror}


def compass_positions(shares, compass):
    out = {}
    for n, sh in shares.items():
        x = z = 0.0
        for a, s in sh.items():
            ux, uz = direction(compass, a)
            x += s * ux
            z += s * uz
        out[n] = (x, z)
    return out


def polar_positions(comp, compass):
    k = len(compass["order"])
    sector = 2 * math.pi / k
    areas = comp["areas"]
    out = {}
    for r in comp["places"]:
        listed = r["areas"]
        g1 = compass["group"].get(areas[listed[0][0]], "other") if listed else "other"
        th = compass["angle"].get(g1, 0.0)
        if len(listed) > 1:
            s1, s2 = listed[0][1], listed[1][1]
            g2 = compass["group"].get(areas[listed[1][0]], "other")
            delta = (compass["angle"].get(g2, th) - th + math.pi) % (2 * math.pi) - math.pi
            if delta:
                th += math.copysign(sector / 2 * s2 / (s1 + s2), delta)
        rad = 1.0 - r["mixedness"]
        out[r["name"]] = (rad * math.cos(th), rad * math.sin(th))
    return out


def rescale(points, old):
    (ocx, ocz), osp = ml.spread([old[n] for n in points])
    (ncx, ncz), nsp = ml.spread(list(points.values()))
    f = osp / nsp if nsp else 1.0
    return {n: (ocx + f * (x - ncx), ocz + f * (z - ncz)) for n, (x, z) in points.items()}, round(f, 9)


def residual_positions(graph, places, c, sample_pairs, size_of, n_classical=1000):
    """MDS on d minus what |Δrank| and |Δlog|C|| explain."""
    rank = {p: graph.rank[p] for p in places}
    lg = {p: math.log(size_of[p]) for p in places}
    rows = [(1.0, abs(rank[a] - rank[b]), abs(lg[a] - lg[b]), ml.jaccard(c[a], c[b])) for a, b in sample_pairs]
    # normal equations, 3 x 3
    xtx = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    xty = [sum(r[i] * r[3] for r in rows) for i in range(3)]
    beta = _solve3(xtx, xty)
    fit = lambda a, b: beta[0] + beta[1] * abs(rank[a] - rank[b]) + beta[2] * abs(lg[a] - lg[b])
    resid = [r[3] - (beta[0] + beta[1] * r[1] + beta[2] * r[2]) for r in rows]
    shift = max(0.0, -min(resid))
    dist = lambda a, b: 0.0 if a == b else ml.jaccard(c[a], c[b]) - fit(a, b) + shift
    n = len(places)
    if n <= n_classical:
        d = [[dist(places[i], places[j]) for j in range(n)] for i in range(n)]
        axes, _, _ = ml.classical_mds_iter(d)
        how = "classical"
    else:
        row = lambda i: [max(0.0, dist(places[i], places[j])) for j in range(n)]
        piv = ml.choose_pivots(row, n, ml.DEFAULT_PIVOTS, start=n - 1)
        axes = ml.pivot_mds([row(j) for j in piv])
        how = "pivot"
    pts = {graph.names[p]: (axes[0][k], axes[1][k]) for k, p in enumerate(places)}
    mean_d = sum(r[3] for r in rows) / len(rows)
    total = sum((r[3] - mean_d) ** 2 for r in rows)
    r2 = 1 - sum(x * x for x in resid) / total if total else 0.0
    return pts, {"beta": [round(b, 9) for b in beta], "r2": round(r2, 6), "shift": round(shift, 9), "mds": how}


def _solve3(a, b):
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        for r in range(3):
            if r != col and m[col][col]:
                f = m[r][col] / m[col][col]
                m[r] = [x - f * y for x, y in zip(m[r], m[col])]
    return [m[i][3] / m[i][i] if m[i][i] else 0.0 for i in range(3)]


def measures(graph, scene, places, c, pts, sample_pairs, shares, compass):
    """Stress and Spearman against the exact Jaccard d; crossings, near pairs, cohesion, area angles."""
    name = {p: graph.names[p] for p in places}
    dv = [ml.jaccard(c[a], c[b]) for a, b in sample_pairs]
    ev = [math.dist(pts[name[a]], pts[name[b]]) for a, b in sample_pairs]
    de = sum(x * y for x, y in zip(dv, ev))
    dd = sum(x * x for x in dv)
    ee = sum(y * y for y in ev)
    out = {"stress1_scaled": round(math.sqrt(max(0.0, 1 - de * de / (dd * ee))), 6) if de and ee else 1.0,
           "spearman": round(ml.spearman(dv, ev), 6)}
    nodes = scene["nodes"]
    by_node = {k: graph.id[nd["name"]] for k, nd in enumerate(nodes) if nd["name"] in graph.id}
    roads = [(by_node[e[0]], by_node[e[1]]) for e in scene.get("edges", []) if e[0] in by_node and e[1] in by_node]
    rank = {p: graph.rank[p] for p in places}
    xs = {p: pts[name[p]][0] for p in places}
    out["crossings_adjacent"] = ml.road_crossings(roads, rank, xs, True)
    (_, _), sp = ml.spread(list(pts.values()))
    out["near_pairs"] = ml.near_pairs({p: pts[name[p]] for p in places}, ml.NEAR_FRACTION * sp)
    groups: dict[str, list[str]] = {}
    for nd in nodes:
        if nd["name"] in graph.id and nd.get("group"):
            groups.setdefault(nd["group"], []).append(nd["name"])
    if len(groups) > 1:
        rnd = random.Random(ml.SAMPLE_SEED + 1)
        coh = {}
        for g in sorted(groups):
            mine = groups[g]
            others = [p for h, ps in sorted(groups.items()) if h != g for p in ps]
            if len(mine) < 2:
                continue
            ins = [(rnd.choice(mine), rnd.choice(mine)) for _ in range(5000)]
            ins = [(a, b) for a, b in ins if a != b]
            outs = [(rnd.choice(mine), rnd.choice(others)) for _ in range(5000)]
            mi = sum(math.dist(pts[a], pts[b]) for a, b in ins) / len(ins)
            mo = sum(math.dist(pts[a], pts[b]) for a, b in outs) / len(outs)
            coh[g] = round(mi / mo, 4) if mo else None
        out["district_ground_ratio"] = coh
    centres, _ = area_centres(pts, shares)
    angles = {}
    for a, (x, z, w) in sorted(centres.items()):
        ux, uz = direction(compass, a)
        err = (math.atan2(z, x) - math.atan2(uz, ux) + math.pi) % (2 * math.pi) - math.pi if (x or z) else None
        angles[a] = {"centre_angle": round(math.atan2(z, x), 6) if (x or z) else None,
                     "error_rad": round(err, 6) if err is not None else None, "weight": round(w, 3)}
    out["area_centres"] = angles
    return out


def build_layouts(graph, scene, metric, comp, compass, log=print) -> dict[str, dict]:
    nodes = scene["nodes"]
    places = sorted({graph.id[n["name"]] for n in nodes if n["name"] in graph.id},
                    key=lambda i: (graph.rank[i], graph.names[i]))
    c, _ = ml.world_bitsets(graph, places)
    size_of = {p: c[p].bit_count() for p in places}
    n = len(places)
    rnd = random.Random(ml.SAMPLE_SEED)
    if n * (n - 1) // 2 <= ml.SAMPLE_PAIRS:
        sample = [(places[i], places[j]) for i in range(n) for j in range(i + 1, n)]
    else:
        sample = []
        while len(sample) < ml.SAMPLE_PAIRS:
            i, j = rnd.randrange(n), rnd.randrange(n)
            if i != j:
                sample.append((places[min(i, j)], places[max(i, j)]))
    shares = shares_of(comp)
    old = {nd["name"]: (nd["x"], nd["z"]) for nd in nodes if nd["name"] in graph.id}
    metric_pts = {k: tuple(v) for k, v in metric["places"].items()}
    out = {}
    pts, info = procrustes(metric_pts, shares, compass)
    out["aligned"] = (pts, {"from": "MR-0040 shared-foundations layout", **info})
    pts, f = rescale(compass_positions(shares, compass), old)
    out["compass"] = (pts, {"scale": f})
    raw, info = residual_positions(graph, places, c, sample, size_of)
    pts, f = rescale(raw, old)
    out["residual"] = (pts, {**info, "scale": f})
    pts, f = rescale(polar_positions(comp, compass), old)
    out["polar"] = (pts, {"scale": f})
    docs = {}
    for method in METHODS:
        pts, info = out[method]
        meas = measures(graph, scene, places, c, pts, sample, shares, compass)
        log(f"  {method}: stress {meas['stress1_scaled']}, spearman {meas['spearman']}, crossings "
            f"{meas['crossings_adjacent']}, near pairs {meas['near_pairs']}")
        docs[method] = {"format": FORMAT, "layout": method, "method": {"name": method, **info,
                        "pairs": len(sample)}, "measures": meas,
                        "places": {k: [round(x, 3), round(z, 3)] for k, (x, z) in sorted(pts.items())}}
    return docs


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("compass", "layouts"))
    for k in ("edges", "ranks", "modules", "scene", "metric", "composition", "compass", "out", "out-prefix"):
        ap.add_argument(f"--{k}")
    args = ap.parse_args(argv)
    t0 = time.time()
    graph = ml.gateways.Graph(args.ranks, args.edges)
    if args.command == "compass":
        doc = build_compass(graph, composition.read_areas(args.modules))
        doc["inputs"] = {k: composition.lf_sha(getattr(args, k)) for k in ("edges", "ranks", "modules")}
        data = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=1) + "\n"
        Path(args.out).write_text(data, encoding="utf-8", newline="\n")
        print("compass order:", ", ".join(a.replace("Mathlib.", "") for a in doc["order"]))
        print(f"wrote {args.out}; {time.time() - t0:.0f} s")
        return 0
    scene = ml.scene_nodes(Path(args.scene))
    metric = json.loads(Path(args.metric).read_text(encoding="utf-8"))
    comp = json.loads(Path(args.composition).read_text(encoding="utf-8"))
    compass = json.loads(Path(args.compass).read_text(encoding="utf-8"))
    docs = build_layouts(graph, scene, metric, comp, compass)
    inputs = {k: {"file": Path(getattr(args, k)).name, "sha256": composition.lf_sha(getattr(args, k))}
              for k in ("edges", "ranks", "scene", "metric", "composition", "compass")}
    for method, doc in docs.items():
        doc["inputs"] = inputs
        data = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
        path = Path(f"{args.out_prefix}{method}.json")
        path.write_text(data, encoding="utf-8", newline="\n")
        print(f"wrote {path} ({len(data.encode())} bytes, sha256 {hashlib.sha256(data.encode()).hexdigest()[:16]})")
    print(f"{time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
