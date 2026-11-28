"""The world as a finite topological space: first experiments (21.11.2026). Standard library only.

    py -3 world/topology.py ivt-cone-d6.json [out.obj] [out.svg] [out.html] [--json out.json] [--trust rank/<world>-trust.json]

With `--trust` (MR-0015), the scene's places carry the trust ledger (world/trust.py `annotate`): a `ledger` field and
`assumed: true` where the place is assumed, in both the .html and the --json scene.

A world's places with "stands on" form a finite partial order P (world/rank.py condenses cycles and folds plumbing).
A finite partial order is a finite T0 space (Alexandrov): the smallest open set around a place is everything it stands
on. Facts used here, and what they mean for the game:

* The cone of one theorem has a top, so its order complex is a cone: contractible, every reduced Betti number is 0.
  Interesting topology lives elsewhere:
  - the Hasse diagram as a graph: b0 = pieces, b1 = E - V + b0 = independent loops = alternative ways down;
  - the proper part P minus the top: its reduced Euler characteristic is the Möbius number mu(0^, top) (Hall's
    theorem, with an added bottom 0^), computed here exactly.
* A layered layout keeps height = rank (L3) and only orders places within a rank (barycentre sweeps), so a 2D map
  or a 3D mesh (OBJ: places as vertices at height = rank, Hasse edges as lines) adds nothing and drops nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

_spec = importlib.util.spec_from_file_location("rank", Path(__file__).with_name("rank.py"))
rank = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rank)


COMPASS_LAYOUTS = {"aligned", "compass", "polar"}


def layout_argument(value: str) -> tuple[str, Path]:
    name, sep, file = value.partition("=")
    if not sep or not name or not file or name == "classic":
        raise argparse.ArgumentTypeError("expected NAME=FILE for an alternate layout")
    return name, Path(file)


def layout_files(args, parser):
    files = ([("metric", args.metric)] if args.metric else []) + args.layout
    if len({name for name, _ in files}) != len(files):
        parser.error("layout names must be unique (--metric is the metric layout)")
    return files


def district_medoid(members, nodes, positions):
    """Return the best of up to 400 fixed candidates, scored against every member."""
    ordered = sorted(members, key=lambda i: (nodes[i]["rank"], nodes[i]["name"]))
    size = len(ordered)
    targets = [positions[i] for i in ordered]
    candidates = range(size) if size <= 400 else (k * size // 400 for k in range(400))

    def distance(k):
        x, z = targets[k]
        return math.fsum(math.hypot(x - tx, z - tz) for tx, tz in targets)

    # min keeps the first candidate on ties, in rank and name order.
    return ordered[min(candidates, key=distance)]


def annotate_layouts(scene: dict, files, *, namespace_districts=False) -> None:
    """Add indexed x/z pairs and medoid place IDs. Null pairs retain classic positions."""
    nodes = scene["nodes"]
    places = [(i, n) for i, n in enumerate(nodes) if n["role"] not in ("anchor", "bedrock", "axiom")]
    classic = {i: (node["x"], node["z"]) for i, node in places}
    districts = defaultdict(list)
    for i, node in places:
        group = node["name"].split(".")[0] if namespace_districts else node.get("group")
        if group:
            districts[group].append(i)
    style = scene["style"]
    if namespace_districts:
        definitions = [(group, None, {"text": f"{group} ({len(districts[group])})"})
                       for group in sorted(districts)]
    else:
        anchors = [(n["name"], i) for i, n in enumerate(nodes) if n["role"] == "anchor"]
        # Reciprocity exports its fog anchors and district labels in the same order.
        definitions = [(group, anchor, label) for (group, anchor), label in zip(anchors, style.get("labels", []))
                       if districts[group]]
    labels = []
    for group, anchor, label in definitions:
        medoid = district_medoid(districts[group], nodes, classic)
        point = {axis: nodes[medoid][axis] for axis in "xyz"}
        labels.append(dict(label, **point, district=group, districtSize=len(districts[group]), medoid=medoid))
        if anchor is not None:
            nodes[anchor].update(point, rank=nodes[medoid]["rank"])
            labels[-1]["anchor"] = anchor
    if namespace_districts or "labels" in style:
        style["labels"] = labels

    # The viewer's fixed order, whatever order the flags came in, so the same inputs always give the same bytes.
    order = ("metric", "aligned", "compass", "residual", "polar")
    files = sorted(files, key=lambda f: (order.index(f[0]) if f[0] in order else len(order), f[0]))
    for name, path in files:
        raw = path.read_bytes()
        layout = json.loads(raw)
        if layout.get("format") != "mathrpg-layout/1":
            raise ValueError(f"{path}: expected mathrpg-layout/1")
        positions = layout["places"]
        points = [None] * (2 * len(nodes))
        ground = classic.copy()
        placed = 0
        for i, node in places:
            point = positions.get(node["name"])
            if point is not None:
                ground[i] = point
                points[2 * i:2 * i + 2] = [round(value, 3) for value in point]
                placed += 1
        medoids = [district_medoid(districts[label["district"]], nodes, ground) for label in labels]
        for label, medoid in zip(labels, medoids):
            if (anchor := label.get("anchor")) is not None:
                points[2 * anchor:2 * anchor + 2] = [round(value, 3) for value in ground[medoid]]
        # Normalize CRLF so the digest matches git's LF bytes on both platforms.
        scene.setdefault("layouts", {})[name] = {
            "file": path.as_posix(), "sha256": hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest(),
            "method": layout["method"], "measures": layout["measures"], "positions": points,
            **({"medoids": medoids} if labels else {}),
        }
        print(f"{name} {path}: {placed} places annotated, {len(places) - placed} missing from the layout file")
    if any(name in COMPASS_LAYOUTS for name, _ in files):
        compass = json.loads(Path(__file__).with_name("data").joinpath("compass.json").read_bytes())
        scene["compass"] = [[area, compass["angle"][area]] for area in compass["order"]]


def annotate_composition(scene: dict, path: Path) -> None:
    """Embed MR-0042 counts by place name, keeping the source area and corner indices."""
    raw = path.read_bytes()
    data = json.loads(raw)
    if data.get("format") != "mathrpg-composition/1":
        raise ValueError(f"{path}: expected mathrpg-composition/1")
    compass = json.loads(Path(__file__).with_name("data").joinpath("compass.json").read_bytes())
    areas = data["areas"]
    angles = [[area, compass["angle"][compass["group"].get(area, "other")]] for area in areas]
    index = {area: i for i, area in enumerate(areas)}
    by_name = {place["name"]: place for place in data["places"]}
    for node in scene["nodes"]:
        if node["role"] in ("anchor", "bedrock", "axiom"):
            continue
        place = by_name.get(node["name"])
        if place is None:
            raise ValueError(f"{path}: missing composition for {node['name']}")
        node["composition"] = [place["size"], index[place["dominant"]], place["areas"],
                               place["other"], place["corner_overlap"]]
    scene["composition"] = {
        "file": path.as_posix(), "sha256": hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest(),
        "areas": angles, "corners": [corner["name"] for corner in data["corners"]],
        "worldClosure": data["world_closure"],
    }


def load_trust():
    """world/trust.py, loaded only when a trust ledger is given."""
    spec = importlib.util.spec_from_file_location("trust", Path(__file__).with_name("trust.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def place_order(env: dict, m: dict | None = None) -> tuple[dict[str, set[str]], dict[str, int]]:
    """down[p] = places p stands on directly (contracted through plumbing), and the rank of each place."""
    m = m or rank.math_rank(env)
    down = {p: set(qs) - {p} for p, qs in m["edges"].items()}
    # merge cycle mates into one representative so the order is acyclic
    rep = {}
    for c in m["cycles"]:
        for name in c:
            rep[name] = min(c)
    fix = lambda n: rep.get(n, n)
    merged = defaultdict(set)
    for p, qs in down.items():
        merged[fix(p)] |= {fix(q) for q in qs} - {fix(p)}
    ranks = {fix(p): r for p, r in m["rank"].items()}
    for p in ranks:
        merged.setdefault(p, set())
    return dict(merged), ranks


def below_sets(down: dict[str, set[str]], ranks: dict[str, int]) -> dict[str, set[str]]:
    """Strictly-below sets (the down-set minus the place), computed rank by rank."""
    below = {}
    for p in sorted(down, key=lambda x: ranks[x]):
        s = set()
        for q in down[p]:
            s.add(q)
            s |= below[q]
        below[p] = s
    return below


def hasse(down: dict[str, set[str]], below: dict[str, set[str]]) -> dict[str, set[str]]:
    """Transitive reduction: keep q under p only if no other r under p already has q below it."""
    return {p: {q for q in qs if not any(q in below[r] for r in qs if r != q)} for p, qs in down.items()}


def graph_betti(nodes: set[str], edges: list[tuple[str, str]]) -> tuple[int, int]:
    parent = {n: n for n in nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in edges:
        parent[find(a)] = find(b)
    b0 = len({find(n) for n in nodes})
    return b0, len(edges) - len(nodes) + b0


def mobius_to_top(top: str, below: dict[str, set[str]]) -> int:
    """mu(0^, top) with an added bottom 0^ under the down-set of top: the reduced Euler characteristic of the
    open interval (0^, top), i.e. of everything strictly below top (Hall's theorem)."""
    elems = sorted(below[top] | {top}, key=lambda x: len(below[x]))
    mu = {}
    for y in elems:  # mu(0^, y) = -(1 + sum of mu(0^, z) for z strictly below y)
        mu[y] = -(1 + sum(mu[z] for z in below[y]))
    return mu[top]


def layout(h: dict[str, set[str]], ranks: dict[str, int], sweeps: int = 8) -> tuple[dict[str, tuple[int, float]], int, int]:
    """Layered layout: layer = rank; positions inside a layer by barycentre sweeps (down, then up)."""
    layers = defaultdict(list)
    for p, r in ranks.items():
        layers[r].append(p)
    for r in layers:
        layers[r].sort()
    up = defaultdict(set)
    for p, qs in h.items():
        for q in qs:
            up[q].add(p)
    pos = {p: i for r in layers for i, p in enumerate(layers[r])}

    def crossings():
        total = 0
        edges = [(pos[p], pos[q], ranks[p], ranks[q]) for p, qs in h.items() for q in qs]
        by_pair = defaultdict(list)
        for a, b, ra, rb in edges:
            by_pair[(ra, rb)].append((a, b))
        for es in by_pair.values():
            for i in range(len(es)):
                for j in range(i + 1, len(es)):
                    (a1, b1), (a2, b2) = es[i], es[j]
                    if (a1 - a2) * (b1 - b2) < 0:
                        total += 1
        return total
    before = crossings()
    top = max(layers)
    for k in range(sweeps):
        order = range(1, top + 1) if k % 2 == 0 else range(top - 1, -1, -1)
        for r in order:
            nb = (lambda p: h[p]) if k % 2 == 0 else (lambda p: up[p])
            def bary(p):
                ns = [pos[q] for q in nb(p) if q in pos]
                return sum(ns) / len(ns) if ns else pos[p]
            layers[r].sort(key=lambda p: (bary(p), p))
            for i, p in enumerate(layers[r]):
                pos[p] = i
    after = crossings()
    width = max(len(v) for v in layers.values())
    coords = {p: (ranks[p], (pos[p] + 0.5) * width / len(layers[ranks[p]])) for p in ranks}
    return coords, before, after


MATERIALS = {   # name: (r, g, b) in 0..1; the colour families of the visual grammar
    "top": (1.00, 0.45, 0.20), "chain": (0.91, 0.72, 0.36), "definition": (0.56, 0.70, 1.00),
    "result": (0.75, 0.68, 0.52), "road": (0.30, 0.29, 0.25), "chainroad": (0.91, 0.72, 0.36),
    "bedrock": (0.55, 0.53, 0.46), "axiom": (0.85, 0.82, 0.76)}


def scene(a: dict, env: dict) -> dict:
    """One 3D scene for every 3D output: x = place in its layer, y = rank * 1.5 (height), z = namespace district."""
    kinds = {d["name"]: d["kind"] for d in env["declarations"]}
    coords, ranks, chain, top = a["coords"], a["ranks"], set(a["chain"]), a["root"]
    heads = sorted({n.split(".")[0] for n in coords})
    nodes = []
    for n in sorted(coords):
        r, x = coords[n]
        role = "top" if n == top else "chain" if n in chain else \
            "definition" if kinds.get(n) in ("definition", "inductive", "structure") else "result"
        nodes.append({"name": n, "rank": r, "x": round(x, 3), "y": r * 1.5,
                      "z": round(heads.index(n.split(".")[0]) * 0.6, 3), "role": role})
    index = {d["name"]: k for k, d in enumerate(nodes)}
    edges = [[index[p], index[q], int(p in chain and q in chain)] for p, qs in sorted(a["hasse"].items()) for q in sorted(qs)]
    bedrock(env, nodes, index, edges, coords)
    out = {"root": top, "places": a["places"], "b1": a["b1"], "mu": a["mobius_root"], "nodes": nodes, "edges": edges,
           "style": {"legend": LEGEND_WITH_BEDROCK, "sizes": {"axiom": 7, "bedrock": 2.4},
                     "edges": {"4": ["rgba(141,134,118,0.35)", 0.5, None], "5": ["rgba(141,134,118,0.6)", 0.8, None]},
                     "info": INFO_WITH_BEDROCK}}
    return with_height(out)


def with_height(scene: dict) -> dict:
    """The scene with its measured height record (world/world_heights.py), when topology/world-heights.json has one
    for its top: the Height line then says that ranks are counted inside the cone, with the world's own numbers."""
    spec = importlib.util.spec_from_file_location("world_heights", Path(__file__).with_name("world_heights.py"))
    heights = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(heights)
    rec = heights.record_for(scene["root"])
    return heights.apply(scene, rec) if rec else scene


LEGEND_WITH_BEDROCK = [["top", "#FF7333", "top of the cone"], ["chain", "#E8B85C", "longest chain"],
                       ["definition", "#8FB3FF", "definition"], ["result", "#BFAD85", "lemma / theorem"],
                       ["bedrock", "#8D8676", "bedrock: Lean's logic and core types"], ["axiom", "#D8D2C2", "axiom"]]
INFO_WITH_BEDROCK = [
    "Vertex: a place, one Lean declaration of Mathlib (a definition, lemma or theorem the kernel accepted).",
    "Edge: \"stands on\": the upper place's statement or proof uses the lower one directly (instances and other plumbing folded away).",
    "Height: the mathematical rank, the longest chain of places below. Left-right: the place's slot in its rank, "
    "ordered so that roads cross less (barycentre sweeps). Depth: the first part of the name, one row per namespace in "
    "alphabetical order.",
    "Below height 0, in stone: the bedrock. Lean's logic and core types (Eq, And, Exists, Nat …) and, larger and pale, the axioms "
    "Mathlib uses: propext, Quot.sound, Classical.choice. Their order is real too; an axiom's own statement needs Eq, so it stands on it.",
    "Colour: the kind of place. Bold gold: the longest chain to the top."]


def bedrock(env: dict, nodes: list, index: dict, edges: list, coords: dict) -> None:
    """Add the bedrock under the places: the ground declarations of the cone (logic and core types; Lean's meta
    data such as Lean.Syntax is left out) and the axioms, in their own order below height 0. Roads: from a place
    (or one of its parts) to the bedrock it uses directly (kind 4), and between bedrock declarations (kind 5)."""
    decls = {d["name"]: d for d in env["declarations"]}
    roles = rank.roles_of(decls)
    ground = {n for n, (r, _) in roles.items() if r == "ground" and not n.startswith("Lean.")}
    if not ground:
        return
    down = {n: [d for d in decls[n]["depsInCone"] if d in ground and d != n] for n in ground}
    level: dict[str, int] = {}
    state: dict[str, int] = {}
    for start in sorted(ground):                       # longest chain inside the bedrock (iterative; cycles cut)
        stack = [(start, False)]
        while stack:
            n, done = stack.pop()
            if state.get(n) == 2:
                continue
            if not done:
                state[n] = 1
                stack.append((n, True))
                stack.extend((d, False) for d in down[n] if state.get(d) is None)
            else:
                level[n] = 1 + max((level[d] for d in down[n] if state.get(d) == 2), default=-1)
                state[n] = 2
    top_level = max(level.values())
    width = max((x for _, x in coords.values()), default=10) + 1
    layers: dict[int, list[str]] = {}
    for n in sorted(ground):
        layers.setdefault(level[n], []).append(n)
    for lv, names in layers.items():
        for k, n in enumerate(names):
            index[n] = len(nodes)
            nodes.append({"name": n, "rank": lv - top_level - 1, "x": round((k + 0.5) * width / len(names), 3),
                          "y": (lv - top_level - 1) * 1.5, "z": 0.0,
                          "role": "axiom" if decls[n]["kind"] == "axiom" else "bedrock",
                          "info": "axiom: accepted without proof" if decls[n]["kind"] == "axiom" else "bedrock"})
    owner = {n: (n if r == "place" else o) for n, (r, o) in roles.items() if r in ("place", "member")}
    seen = set()
    for n, d in decls.items():
        p = owner.get(n)
        if p not in coords:
            continue
        for q in d["depsInCone"]:
            if q in ground and (p, q) not in seen:
                seen.add((p, q))
                edges.append([index[p], index[q], 4])
    for n in sorted(ground):
        for q in down[n]:
            edges.append([index[n], index[q], 5])


def write_obj(path: str, a: dict, env: dict) -> None:
    """A 3D model that ordinary viewers show: every place a small solid (octahedron) named after it, the cone's top a
    large one called TOP_<name>, Hasse edges as thin bars ("roads"), colours in a .mtl file next to it."""
    sc = scene(a, env)
    mtl = Path(path).with_suffix(".mtl")
    mtl.write_text("".join(f"newmtl {k}\nKd {r:.2f} {g:.2f} {b:.2f}\n\n" for k, (r, g, b) in MATERIALS.items()),
                   encoding="utf-8")
    lines = ["# MathRPG world: places at height = rank, Hasse edges as roads (world/topology.py)",
             f"# top of the cone: TOP_{sc['root']} (largest solid, highest point)", f"mtllib {mtl.name}"]
    nv = 0

    def solid(cx, cy, cz, rad):
        nonlocal nv
        pts = [(rad, 0, 0), (-rad, 0, 0), (0, rad, 0), (0, -rad, 0), (0, 0, rad), (0, 0, -rad)]
        for dx, dy, dz in pts:
            lines.append(f"v {cx + dx:.3f} {cy + dy:.3f} {cz + dz:.3f}")
        b = nv + 1
        for f in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)):
            lines.append("f " + " ".join(str(b + k) for k in f))
        nv += 6

    def bar(p, q, w):
        nonlocal nv
        (x1, y1, z1), (x2, y2, z2) = p, q
        for (x, y, z) in (p, q):
            for dx, dz in ((-w, -w), (w, -w), (w, w), (-w, w)):
                lines.append(f"v {x + dx:.3f} {y:.3f} {z + dz:.3f}")
        b = nv + 1
        for k in range(4):
            a1, a2 = b + k, b + (k + 1) % 4
            lines.append(f"f {a1} {a2} {a2 + 4} {a1 + 4}")
        nv += 8

    for d in sc["nodes"]:
        name = d["name"].replace(" ", "_")
        lines.append(f"o {'TOP_' + name if d['role'] == 'top' else name}")
        lines.append(f"usemtl {d['role']}")
        solid(d["x"], d["y"], d["z"], 0.9 if d["role"] == "top" else 0.35 if d["role"] == "chain" else 0.22)
    lines.append("o roads")
    for k, (p, q, on) in enumerate(sc["edges"]):
        if k == 0 or on != sc["edges"][k - 1][2]:
            lines.append(f"usemtl {'chainroad' if on else 'road'}")
        P, Q = sc["nodes"][p], sc["nodes"][q]
        bar((P["x"], P["y"], P["z"]), (Q["x"], Q["y"], Q["z"]), 0.06 if on else 0.025)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_viewer(path: str, a: dict, env: dict, *, data: dict | None = None) -> None:
    """A self-contained HTML page (no libraries, no network): the same scene, drag to turn, wheel to zoom, hover for names."""
    template = Path(__file__).with_name("topology_viewer.html").read_text(encoding="utf-8")
    literal = json.dumps(scene(a, env) if data is None else data, ensure_ascii=False, separators=(",", ":"))
    Path(path).write_text(template.replace("/*SCENE*/null", literal.replace("</", "<\\/")), encoding="utf-8")


def analyse(env: dict) -> dict:
    m = rank.math_rank(env)                   # once; raises a clear error if the root is not a place
    down, ranks = place_order(env, m)
    below = below_sets(down, ranks)
    h = hasse(down, below)
    nodes = set(ranks)
    edges = [(p, q) for p, qs in h.items() for q in qs]
    b0, b1 = graph_betti(nodes, edges)
    root = min(m["chain"][0].split(" = "))   # the root's place (a merged cycle is named by its smallest member)
    root = root if root in ranks else next(r for r in ranks if r in m["chain"][0])
    loops = {}
    for p in sorted(ranks, key=lambda x: -ranks[x])[:12]:
        sub = below[p] | {p}
        e = [(a, b) for a in sub for b in h[a] if b in sub]
        loops[p] = graph_betti(sub, e)[1]
    coords, before, after = layout(h, ranks)
    return {"places": len(nodes), "order_edges": sum(len(v) for v in down.values()), "hasse_edges": len(edges),
            "b0": b0, "b1": b1, "mobius_root": mobius_to_top(root, below), "root": root, "loops_under": loops,
            "crossings_before": before, "crossings_after": after, "coords": coords, "hasse": h, "ranks": ranks,
            "chain": [min(c.split(" = ")) for c in m["chain"]]}


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", type=Path)
    parser.add_argument("outputs", nargs="*")
    parser.add_argument("--json", type=Path, help="write the 3D viewer scene as JSON")
    parser.add_argument("--trust", type=Path, help="trust ledger (rank/<world>-trust.json): annotate the scene")
    parser.add_argument("--metric", type=Path, help="alternate ground positions (mathrpg-layout/1) and namespace medoids")
    parser.add_argument("--composition", type=Path, help="foundation composition and corners (mathrpg-composition/1)")
    parser.add_argument("--layout", action="append", type=layout_argument, default=[], metavar="NAME=FILE",
                        help="add a named ground layout (mathrpg-layout/1); repeat for more layouts")
    args = parser.parse_intermixed_args(argv)
    layouts = layout_files(args, parser)
    trust = json.loads(args.trust.read_text(encoding="utf-8")) if args.trust else None
    env = json.loads(args.input.read_text(encoding="utf-8"))
    a = analyse(env)
    print(f"{a['places']} places; order edges {a['order_edges']}, Hasse edges {a['hasse_edges']}")
    print(f"Hasse diagram as a graph: b0 = {a['b0']} piece(s), b1 = {a['b1']} independent loops")
    print(f"Möbius number mu(0^, {a['root']}) = {a['mobius_root']}  (reduced Euler characteristic of everything below it)")
    print("independent loops under the highest places (alternative ways down):")
    for p, n in a["loops_under"].items():
        print(f"  rank {a['ranks'][p]:3}  {n:5}  {p}")
    print(f"layout: crossings between adjacent ranks {a['crossings_before']} before, {a['crossings_after']} after barycentre sweeps")
    data = scene(a, env) if args.json or any(out.endswith(".html") for out in args.outputs) else None
    if trust is not None and data is not None:
        k = load_trust().annotate(data, trust)
        print(f"trust ledger {args.trust}: {k} places annotated, "
              f"{sum(1 for n in data['nodes'] if n.get('assumed'))} assumed")
    if layouts and data is not None:
        annotate_layouts(data, layouts, namespace_districts=True)
    if args.composition is not None and data is not None:
        annotate_composition(data, args.composition)
    for out in args.outputs:
        if out.endswith(".obj"):
            write_obj(out, a, env)
        elif out.endswith(".html"):
            write_viewer(out, a, env, data=data)
        else:
            write_svg(out, env, a)
        print(f"wrote {out}")
    if args.json:
        args.json.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"wrote {args.json}")
    return 0



def write_svg(path: str, env: dict, a: dict) -> None:
    """A 2D picture of the layered Hasse diagram: height = rank, colour = kind family, the longest chain in bold."""
    kinds = {d["name"]: d["kind"] for d in env["declarations"]}
    coords, h, ranks = a["coords"], a["hasse"], a["ranks"]
    chain = set(a["chain"])
    esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    top = max(ranks.values())
    width = max(x for _, x in coords.values()) + 1
    W, H, pad = 1400, 900, 40
    X = lambda x: pad + x / width * (W - 2 * pad)
    Y = lambda r: H - pad - r / max(top, 1) * (H - 2 * pad)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="monospace" font-size="11">',
           f'<rect width="{W}" height="{H}" fill="#15140F"/>',
           f'<text x="{pad}" y="24" fill="#E8B85C">{esc(env["root"])}: {a["places"]} places, Hasse b1 = {a["b1"]}, '
           f'mu = {a["mobius_root"]} (height = mathematical rank)</text>']
    for p, qs in h.items():
        for q in qs:
            on = p in chain and q in chain
            out.append(f'<line x1="{X(coords[p][1]):.1f}" y1="{Y(ranks[p]):.1f}" x2="{X(coords[q][1]):.1f}" '
                       f'y2="{Y(ranks[q]):.1f}" stroke="{"#E8B85C" if on else "#3A362C"}" stroke-width="{2 if on else 0.6}"/>')
    for p, (r, x) in coords.items():
        colour = "#8FB3FF" if kinds.get(p) in ("definition", "inductive") else "#E8B85C"
        out.append(f'<circle cx="{X(x):.1f}" cy="{Y(r):.1f}" r="{4 if p in chain else 2.2}" fill="{colour}"><title>{esc(p)} (rank {r})</title></circle>')
    for p in chain:
        r, x = coords[p]
        out.append(f'<text x="{X(x) + 6:.1f}" y="{Y(r) - 4:.1f}" fill="#EBE6D8">{esc(p)}</text>')
    r, x = coords[a["root"]]          # the top of the cone: a ring and a word, so it is found at once
    out.append(f'<circle cx="{X(x):.1f}" cy="{Y(r):.1f}" r="11" fill="none" stroke="#FF7333" stroke-width="2.5"/>')
    out.append(f'<text x="{X(x) - 14:.1f}" y="{Y(r) - 16:.1f}" fill="#FF7333" font-weight="bold">TOP ▲</text>')
    out.append("</svg>")
    Path(path).write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except ValueError as error:          # a world with nothing to rank: say so, no traceback
        print(f"cannot rank: {error}")
        raise SystemExit(1)
