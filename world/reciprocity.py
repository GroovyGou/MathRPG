"""The Reciprocity world: where the districts on the way from quadratic reciprocity to the Langlands programme meet
in Mathlib (21.11.2026; playing-mathematics/README.md Q5). Standard library only.

    py -3 world/reciprocity.py rank/mathlib-edges.tsv rank/mathlib.tsv rank/mathlib-modules.tsv [out.json] [out.svg] [out.html] [--json scene.json] [--trust rank/mathlib-trust.json]

With `--trust` (MR-0015), the 3D scene's places carry the trust ledger (world/trust.py `annotate`: `ledger`, and
`assumed: true` where assumed), and the report gets a `trust` summary.

With `--kinds rank/mathlib-kinds.tsv` (MR-0030; written by MathKinds.lean), every place of the 3D scene gets its
declaration `kind` (theorem, def, opaque, inductive, structure, class, axiom); a place missing from the file gets
none, and the run prints how many were missing. Without the flag the output is unchanged.

With `--fog rank/raid-flt.json` (MR-0033), raid quests seed fog and their users carry the distinct quests they need.

The inputs come from MathRank.lean: `#place_edges` (stands on), `#math_rank` (ranks), `#place_modules` (modules).
A district is a set of Mathlib modules (a prefix such as Mathlib.NumberTheory.ModularForms). For each district:
its size and height; what it stands on (its down-closure) and what stands on it (its up-closure). For pairs:

* shared ground: places both districts stand on; the highest of them is where the two roads part;
* bridges: places standing on both districts; the lowest of them is the first place where they meet;
* direct roads: edges from a place of one district to a place of the other.

All of it describes how Mathlib is built today. "No bridge" means "not formalised in Mathlib yet", never "no
mathematical connection": fog, not emptiness.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import statistics
import sys
import time
from collections import Counter, deque
from pathlib import Path

_spec = importlib.util.spec_from_file_location("fractal", Path(__file__).with_name("fractal.py"))
fractal = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fractal)


def load_trust():
    """world/trust.py, loaded only when a trust ledger is given."""
    spec = importlib.util.spec_from_file_location("trust", Path(__file__).with_name("trust.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

# The ladder, from what a student meets first to the modern machinery. Order = order on the page.
LADDER = [
    ("Quadratic reciprocity", ["Mathlib.NumberTheory.LegendreSymbol"]),
    ("Gauss and Jacobi sums", ["Mathlib.NumberTheory.GaussSum", "Mathlib.NumberTheory.JacobiSum"]),
    ("Characters", ["Mathlib.NumberTheory.DirichletCharacter", "Mathlib.NumberTheory.MulChar", "Mathlib.NumberTheory.AddCharacter"]),
    ("Cyclotomic", ["Mathlib.NumberTheory.Cyclotomic", "Mathlib.RingTheory.Polynomial.Cyclotomic"]),
    ("Number fields", ["Mathlib.NumberTheory.NumberField", "Mathlib.NumberTheory.ClassNumber"]),
    ("Ramification", ["Mathlib.NumberTheory.RamificationInertia", "Mathlib.NumberTheory.KummerDedekind"]),
    ("Local fields, p-adics", ["Mathlib.NumberTheory.LocalField", "Mathlib.NumberTheory.Padics"]),
    ("Galois theory", ["Mathlib.FieldTheory.Galois", "Mathlib.CategoryTheory.Galois"]),
    ("Representations", ["Mathlib.RepresentationTheory"]),
    ("L-series", ["Mathlib.NumberTheory.LSeries", "Mathlib.NumberTheory.EulerProduct"]),
    ("Modular forms", ["Mathlib.NumberTheory.ModularForms"]),
    ("Hecke rings", ["Mathlib.NumberTheory.HeckeRing"]),
    ("Fermat (FLT)", ["Mathlib.NumberTheory.FLT"]),
]
FOCUS = ("Quadratic reciprocity", "Modular forms")
# The FLT project's districts (vendor/FLT, measured with FLTRank.lean; THIRD_PARTY.md). Added with --flt.
FLT_LADDER = [
    ("FLT Galois representations", ["FLT.GaloisRepresentation", "FLT.Deformations"]),
    ("FLT automorphic forms", ["FLT.AutomorphicForm", "FLT.QuaternionAlgebra", "FLT.DivisionAlgebra"]),
    ("FLT patching (R = T)", ["FLT.Patching"]),
    ("FLT elliptic curves", ["FLT.EllipticCurve", "FLT.FreyCurve", "FLT.TateCurve"]),
    ("FLT Langlands statements", ["FLT.GlobalLanglandsConjectures"]),
]
# the Langlands triangle (Galois side, automorphic side, L-functions): drawn as fog where Mathlib has no bridge yet
TRIANGLE = [("Galois theory", "Modular forms"), ("Representations", "Modular forms"), ("Representations", "L-series"),
            ("Galois theory", "L-series"), ("L-series", "Modular forms"), ("Hecke rings", "Modular forms")]


def in_prefix(module: str, prefixes: list[str]) -> bool:
    return any(module == p or module.startswith(p + ".") for p in prefixes)


def closure(start: set[int], adj: list[list[int]]) -> set[int]:
    seen = set(start)
    q = deque(start)
    while q:
        u = q.popleft()
        for v in adj[u]:
            if v not in seen:
                seen.add(v)
                q.append(v)
    return seen


def analyse(names: list[str], down: list[list[int]], ranks: list[int], modules: list[str], ladder=LADDER, focus=FOCUS,
            flagged: set[int] | None = None) -> dict:
    """``flagged``: places that rest directly on `sorry` or an extra axiom (#place_modules' third column). Everything
    standing on them is **assumed**, not proved: a bridge made of assumed places is counted apart."""
    up: list[list[int]] = [[] for _ in down]
    for p, qs in enumerate(down):
        for q in qs:
            up[q].append(p)
    assumed = closure(set(flagged), up) if flagged else set()
    district = {label: {i for i, m in enumerate(modules) if in_prefix(m, pre)} for label, pre in ladder}
    below = {label: closure(d, down) - d for label, d in district.items()}   # what the district stands on
    above = {label: closure(d, up) - d for label, d in district.items()}     # what stands on the district
    area = lambda i: ".".join(modules[i].split(".")[:3])
    top = lambda s, k, key: [[names[i], ranks[i]] for i in sorted(s, key=key)[:k]]
    rows = []
    for label, d in district.items():
        rs = [ranks[i] for i in d]
        rows.append({"district": label, "places": len(d), "median_rank": statistics.median(rs) if rs else None,
                     "highest": top(d, 1, lambda i: (-ranks[i], names[i])),
                     "stands_on": {other: len(district[other] & below[label]) for other in district if other != label},
                     "direct_roads_out": {other: sum(1 for i in d for j in down[i] if j in district[other]) for other in district if other != label}})
    pairs = {}
    labels = list(district)
    for x in range(len(labels)):
        for y in range(x + 1, len(labels)):
            a, b = labels[x], labels[y]
            da, db = district[a], district[b]
            ground = (below[a] & below[b]) - da - db
            # a bridge is in or above one district and in or above the other (the districts are disjoint)
            bridge = (above[a] | da) & (above[b] | db)
            pairs[f"{a} | {b}"] = {"shared_ground": len(ground), "bridges": len(bridge),
                                   "bridges_proved": len(bridge - assumed),
                                   "lowest_proved_bridges": top(bridge - assumed, 5, lambda i: (ranks[i], names[i])),
                                   "highest_shared": top(ground, 5, lambda i: (-ranks[i], names[i])),
                                   "lowest_bridges": top(bridge, 5, lambda i: (ranks[i], names[i]))}
    out = {"districts": rows, "pairs": pairs, "assumed_places": len(assumed),
           "assumed_in_district": {label: len(d & assumed) for label, d in district.items()}}
    fa, fb = focus
    if fa in district and fb in district:
        out["focus"] = {"pair": f"{fa} | {fb}", **pairs[f"{fa} | {fb}"],
                        "areas_under_" + fa: Counter(area(i) for i in below[fa]).most_common(12),
                        "areas_under_" + fb: Counter(area(i) for i in below[fb]).most_common(12)}
    return out


def write_svg(path: str, res: dict) -> None:
    """The district map: height = median rank, width = order on the ladder, roads = direct edges (log width);
    a district that stands on another is joined to it; a missing road is drawn as fog."""
    import math
    rows = [r for r in res["districts"] if r["places"]]
    esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    W, H, pad = 1200, 760, 110
    top = max(r["median_rank"] for r in rows) or 1
    pos = {r["district"]: (pad + k * (W - 2 * pad) / max(1, len(rows) - 1), H - pad - r["median_rank"] / top * (H - 2 * pad - 40))
           for k, r in enumerate(rows)}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="monospace" font-size="12">',
           f'<rect width="{W}" height="{H}" fill="#15140F"/>',
           f'<text x="{pad}" y="28" fill="#E8B85C">The Reciprocity world in Mathlib: districts at their median rank; '
           f'roads = direct "stands on" edges (width ~ log count); dashed = no bridge yet (fog)</text>']
    for r in rows:
        for other, n in r["direct_roads_out"].items():
            if n and other in pos:
                (x1, y1), (x2, y2) = pos[r["district"]], pos[other]
                out.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="#8FB3FF" '
                           f'stroke-opacity="0.55" stroke-width="{0.6 + math.log10(1 + n) * 1.6:.1f}"><title>{esc(r["district"])} → {esc(other)}: {n}</title></line>')
    for a, b in TRIANGLE:
        key = f"{a} | {b}" if f"{a} | {b}" in res["pairs"] else f"{b} | {a}"
        if a in pos and b in pos and key in res["pairs"] and not res["pairs"][key]["bridges"]:
            (x1, y1), (x2, y2) = pos[a], pos[b]
            out.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="#8D8676" stroke-dasharray="4 6" '
                       f'stroke-width="1.5"><title>{esc(key)}: no bridge in Mathlib yet (fog)</title></line>')
            out.append(f'<text x="{(x1 + x2) / 2:.0f}" y="{(y1 + y2) / 2 - 4:.0f}" fill="#8D8676" text-anchor="middle">fog</text>')
    for r in rows:
        x, y = pos[r["district"]]
        rad = 6 + math.sqrt(r["places"]) * 0.6
        focus = r["district"] in FOCUS
        out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{rad:.0f}" fill="{"#FF7333" if focus else "#E8B85C"}" fill-opacity="0.85">'
                   f'<title>{esc(r["district"])}: {r["places"]} places, median rank {r["median_rank"]}</title></circle>')
        out.append(f'<text x="{x:.0f}" y="{y - rad - 6:.0f}" fill="#EBE6D8" text-anchor="middle">{esc(r["district"])}</text>')
        out.append(f'<text x="{x:.0f}" y="{y + rad + 14:.0f}" fill="#8D8676" text-anchor="middle">{r["places"]} . r~{r["median_rank"]:.0f}</text>')
    f = res.get("focus")
    if f:
        msg = (f'{f["pair"]}: shared ground {f["shared_ground"]} places, bridges {f["bridges"]}'
               + (" — no bridge in Mathlib yet: fog" if not f["bridges"] else ""))
        out.append(f'<text x="{pad}" y="{H - 20}" fill="#FF7333">{esc(msg)}</text>')
    out.append("</svg>")
    Path(path).write_text("\n".join(out) + "\n", encoding="utf-8")


PALETTE = ["#FF7333", "#F2A65A", "#E8B85C", "#C9D46C", "#7FC97F", "#4FB39A", "#45A5C4", "#6F8FE8", "#9B7BE0",
           "#D26FC4", "#FF5C7A", "#B9A27A", "#C8C2B0", "#74A9E5", "#D684AD", "#93B26B", "#CF9973", "#7CB8B5",
           "#B5A4CE"]
BRIDGE = "#A89F8A"


def _unit(name: str, salt: str) -> float:
    import hashlib
    return int(hashlib.sha256((salt + name).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def scene3d(names, down, ranks, modules, res, ladder=LADDER, max_bridges=3000, max_roads=3000, max_inner=60000,
            fog=None, flt: bool = False) -> dict:
    """The Reciprocity world in 3D: each district a disc of its places on a ring (ladder order), height = rank;
    places outside the districts that stand on two or more of them (bridges) float between those districts;
    direct roads between districts are drawn; missing edges of the Langlands triangle are fog."""
    import math
    up = [[] for _ in down]
    for p, qs in enumerate(down):
        for q in qs:
            up[q].append(p)
    labels = [label for label, _ in ladder]
    district = {label: {i for i, m in enumerate(modules) if in_prefix(m, pre)} for label, pre in ladder}
    if fog:
        outside = fog.keys() - set().union(*district.values())
        if outside:
            label = "Other FLT proof places"
            labels.append(label)
            district[label] = outside
    member = {i: label for label, d in district.items() for i in d}
    above = {label: closure(d, up) - d for label, d in district.items()}
    R, Y = 70.0, 0.45
    centre = {}
    for k, label in enumerate(labels):
        a = 2 * math.pi * k / len(labels)
        centre[label] = (R * math.cos(a), R * math.sin(a))
    nodes, index = [], {}

    def add(i, x, z, role, info, group, over=None):
        index[i] = len(nodes)
        node = {"name": names[i], "rank": ranks[i], "x": round(x, 2), "y": round(ranks[i] * Y, 2), "z": round(z, 2),
                "role": role, "info": info, "group": group}
        if over:
            node["over"] = over
        if fog and i in fog:
            node.update(fog[i])
        nodes.append(node)
    for k, label in enumerate(labels):
        d = district[label]
        cx, cz = centre[label]
        disc = 2 + 0.3 * math.sqrt(len(d))
        highest = max(d, key=lambda i: (ranks[i], names[i]), default=None)
        for i in sorted(d, key=lambda i: names[i]):
            a, r = 2 * math.pi * _unit(names[i], "a"), disc * math.sqrt(_unit(names[i], "r"))
            add(i, cx + r * math.cos(a), cz + r * math.sin(a), f"d{k}" if i != highest else f"top{k}", label, label)
    # bridges: outside every district, standing on at least two
    on = {}
    for label in labels:
        for i in above[label]:
            if i not in member:
                on.setdefault(i, []).append(label)
    bridges = sorted((i for i, ls in on.items() if len(ls) >= 2), key=lambda i: (ranks[i], names[i]))[:max_bridges]
    for i in bridges:
        ls = on[i]
        cx = sum(centre[l][0] for l in ls) / len(ls) + (_unit(names[i], "x") - 0.5) * 6
        cz = sum(centre[l][1] for l in ls) / len(ls) + (_unit(names[i], "z") - 0.5) * 6
        add(i, cx, cz, "bridge", "bridge over " + ", ".join(ls), "bridge", ls)
    edges = []
    roads = sorted((index[i], index[j]) for i in index for j in down[i]
                   if j in index and (member.get(i) != member.get(j) or i not in member))
    step = max(1, len(roads) // max_roads)
    edges += [[a, b, 3] for a, b in roads[::step]]
    # roads inside each district (seen when you enter it; complete up to max_inner, so cones inside a district are exact)
    for label in labels:
        inner = sorted((index[i], index[j]) for i in district[label] for j in down[i] if j in district[label])
        edges += [[a, b, 0] for a, b in inner[::max(1, len(inner) // max_inner)]]
    # fog: hidden anchors at the district centres, at the district's median height
    style_labels = []
    for k, label in enumerate(labels):
        cx, cz = centre[label]
        row = next((r for r in res["districts"] if r["district"] == label), None)
        median = (row["median_rank"] or 0) if row is not None else statistics.median(ranks[i] for i in district[label])
        top = max((ranks[i] for i in district[label]), default=0)
        index[("c", label)] = len(nodes)
        nodes.append({"name": label, "rank": median, "x": cx, "y": median * Y, "z": cz,
                      "role": "anchor", "hidden": True})
        style_labels.append({"text": f"{label} ({len(district[label])})", "x": cx, "y": top * Y + 6, "z": cz, "colour": PALETTE[k]})
    for a, b in TRIANGLE:
        key = f"{a} | {b}" if f"{a} | {b}" in res["pairs"] else f"{b} | {a}"
        if key in res["pairs"] and not res["pairs"][key]["bridges"]:
            edges.append([index[("c", a)], index[("c", b)], 2])
    legend = [[f"d{k}", PALETTE[k], label] for k, label in enumerate(labels)]
    legend += [[f"top{k}", PALETTE[k], ""] for k in range(len(labels))]
    legend = [l for l in legend if l[2]] + [["bridge", BRIDGE, "bridge (outside, on 2+ districts)"]]
    colours = {f"top{k}": PALETTE[k] for k in range(len(labels))}
    f = res.get("focus", {})
    return {"nodes": nodes, "edges": edges, "places": len(nodes), "root": "Reciprocity", "b1": "", "mu": "",
            "style": {"title": "Fermat's Last Theorem in Lean" if flt else "The Reciprocity world in Mathlib",
                      "subtitle": f": {sum(len(d) for d in district.values())} district places, {len(bridges)} bridges shown; "
                                  f"{f.get('pair', '')}: {f.get('bridges', 0)} bridges; dashed = fog (no bridge yet)",
                      "legend": legend, "colours": colours,
                      "sizes": {**{f"top{k}": 6 for k in range(len(labels))}, "bridge": 2.2},
                      "edges": {"2": ["#B0A890", 1.8, [5, 7]], "3": ["rgba(111,143,232,0.28)", 0.5, None]},
                      "view": {"yaw": 0.3, "pitch": 0.55},
                      "navigate": "group",
                      "info": [("Vertex: a place, one Lean declaration of Mathlib or of the FLT project that the kernel accepted."
                                if flt else "Vertex: a place, one Lean declaration of Mathlib that the kernel accepted."),
                               ("Disc: a district, the places declared in one group of Lean modules (Mathlib's, or the FLT project's own). The ring follows"
                                if flt else "Disc: a district, the places declared in one group of Mathlib modules (for example NumberTheory.ModularForms). The ring follows") + " the ladder from quadratic reciprocity to FLT.",
                               "Edge: \"stands on\": one place's statement or proof uses the other directly. Blue: roads between districts; grey inside a district (shown when you enter it).",
                               "Grey points: bridges, places outside every district that stand on two or more of them.",
                               "Dashed: fog. An edge of the Langlands triangle with no bridge in Mathlib yet; not formalised, not \"no mathematics\".",
                               "Height: the mathematical rank. Positions on a disc are layout only."],
                      "labels": style_labels,
                      "hint": "drag: turn . wheel or pinch: zoom . hover / tap: name . height = rank . discs = districts on a ring"}}


def write_viewer(path: str, scene: dict) -> None:
    template = Path(__file__).with_name("topology_viewer.html").read_text(encoding="utf-8")
    data = json.dumps(scene, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    Path(path).write_text(template.replace("/*SCENE*/null", data).replace("<title>World Relief 3D</title>",
                                                                          "<title>Reciprocity World 3D</title>"), encoding="utf-8")


def read_table(path: str, column: int = 1) -> dict[str, str]:
    table = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) > column:
                table[parts[0]] = parts[column]
    return table


KINDS = ("theorem", "def", "opaque", "inductive", "structure", "class", "axiom")


def read_kinds(path) -> dict[str, str]:
    """MathKinds.lean's `rank/mathlib-kinds.tsv`: `name\\tkind` per place, after a header line `name\\tkind`."""
    kinds = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2 and parts[:2] != ["name", "kind"]:
                kinds[parts[0]] = parts[1]
    return kinds


def annotate_kinds(scene: dict, kinds: dict[str, str]) -> tuple[int, int]:
    """Give every place of the scene its declaration `kind` (MR-0030; the viewer draws one shape per kind). The
    district anchors are not places and are left alone. A place missing from ``kinds`` gets no `kind`: nothing is
    guessed. Returns (annotated, missing)."""
    done = missing = 0
    for node in scene["nodes"]:
        if node.get("role") == "anchor":
            continue
        kind = kinds.get(node["name"])
        if kind is None:
            missing += 1
        else:
            node["kind"] = kind
            done += 1
    return done, missing


def fog_marks(names, down, raid):
    """Propagate each direct raid assumption along the full used-by graph before roads are sampled."""
    index = {name: i for i, name in enumerate(names)}
    seeds = sorted({quest["name"] for quest in raid["quests"]})
    up = [[] for _ in down]
    for p, dependencies in enumerate(down):
        for q in dependencies:
            up[q].append(p)
    marks = {}
    for name in seeds:
        seed = index[name]
        marks.setdefault(seed, {})["fog"] = "assumed"
        seen, queue = {seed}, deque([(seed, 0)])
        while queue:
            place, distance = queue.popleft()
            for user in up[place]:
                if user in seen:
                    continue
                seen.add(user)
                step = distance + 1
                queue.append((user, step))
                mark = marks.setdefault(user, {})
                mark.setdefault("unproved", []).append(name)
                if step <= 2:
                    mark["fogDistance"] = min(step, mark.get("fogDistance", step))
    for mark in marks.values():
        if "unproved" in mark:
            mark["conditional"] = len(mark["unproved"])
    return marks


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.time()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("edges")
    parser.add_argument("ranks")
    parser.add_argument("modules")
    parser.add_argument("outputs", nargs="*")
    parser.add_argument("--flt", action="store_true")
    parser.add_argument("--json", type=Path, help="write the 3D viewer scene as JSON")
    parser.add_argument("--trust", type=Path, help="trust ledger (rank/<world>-trust.json): annotate the scene")
    parser.add_argument("--fog", type=Path, help="raid board (rank/raid-flt.json): mark unproved and conditional places")
    parser.add_argument("--kinds", type=Path, help="declaration kinds (rank/mathlib-kinds.tsv, MathKinds.lean): "
                                                   "give every place of the 3D scene its kind")
    parser.add_argument("--metric", type=Path, help="alternate ground positions (mathrpg-layout/1) and district medoids")
    parser.add_argument("--composition", type=Path, help="foundation composition and corners (mathrpg-composition/1)")
    # Load the common scene export options without depending on the working directory.
    spec = importlib.util.spec_from_file_location("topology", Path(__file__).with_name("topology.py"))
    topology = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(topology)
    parser.add_argument("--layout", action="append", type=topology.layout_argument, default=[], metavar="NAME=FILE",
                        help="add a named ground layout (mathrpg-layout/1); repeat for more layouts")
    args = parser.parse_intermixed_args(argv)
    layouts = topology.layout_files(args, parser)
    trust = json.loads(args.trust.read_text(encoding="utf-8")) if args.trust else None
    names, down = fractal.read_edges(args.edges)
    rank_t, mod_t, flag_t = read_table(args.ranks), read_table(args.modules), read_table(args.modules, 2)
    ranks = [int(rank_t.get(n, 0)) for n in names]
    modules = [mod_t.get(n, "") for n in names]
    flagged = {i for i, n in enumerate(names) if flag_t.get(n)}
    ladder = LADDER + (FLT_LADDER if args.flt else [])
    res = analyse(names, down, ranks, modules, ladder=ladder, flagged=flagged)
    print(f"{len(flagged)} places rest directly on sorry or an extra axiom; {res['assumed_places']} stand on them (assumed)")
    res["seconds"] = round(time.time() - t0)
    for r in res["districts"]:
        print(f"{r['district']:24} {r['places']:6} places, median rank {r['median_rank']}, highest {r['highest']}")
    f = res.get("focus", {})
    print(f"\n{f.get('pair')}: shared ground {f.get('shared_ground')}, bridges {f.get('bridges')}")
    print(f"  highest shared: {f.get('highest_shared')}")
    print(f"  lowest bridges: {f.get('lowest_bridges')}")
    print("\npairs with bridges:")
    for k, v in res["pairs"].items():
        if v["bridges"]:
            print(f"  {k}: {v['bridges']} bridges ({v['bridges_proved']} proved), first {v['lowest_bridges'][:2]}")
    scene = None
    if args.json or any(out.endswith(".html") for out in args.outputs):
        fog = None
        if args.fog:
            raid = json.loads(args.fog.read_text(encoding="utf-8"))
            try:
                fog = fog_marks(names, down, raid)
            except KeyError as error:
                parser.error(f"cannot mark fog from {args.fog}: missing graph place or raid field {error}")
        scene = scene3d(names, down, ranks, modules, res, ladder=ladder, fog=fog, flt=args.flt)
    if trust is not None:
        res["trust"] = {"file": str(args.trust), "assumed": trust.get("assumed"), "sources": trust.get("sources"),
                        "land": trust.get("land"), "kernel": trust.get("kernel")}
        if scene is not None:
            k = load_trust().annotate(scene, trust)
            res["trust"]["annotated"] = k
            res["trust"]["assumed_shown"] = sum(1 for n in scene["nodes"] if n.get("assumed"))
            print(f"trust ledger {args.trust}: {k} places annotated, {res['trust']['assumed_shown']} assumed shown")
    if args.kinds is not None:
        res["kinds"] = {"file": str(args.kinds)}
        if scene is not None:
            k, missing = annotate_kinds(scene, read_kinds(args.kinds))
            res["kinds"].update({"annotated": k, "missing": missing})
            print(f"kinds {args.kinds}: {k} places annotated, {missing} missing from the kinds file (no kind given)")
    if layouts and scene is not None:
        topology.annotate_layouts(scene, layouts)
    if args.composition is not None and scene is not None:
        topology.annotate_composition(scene, args.composition)
    for a in args.outputs:
        if a.endswith(".json"):
            Path(a).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        elif a.endswith(".svg"):
            write_svg(a, res)
        elif a.endswith(".html"):
            write_viewer(a, scene)
        print(f"wrote {a}")
    if args.json:
        args.json.write_text(json.dumps(scene, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"wrote {args.json}")
    print(f"{res['seconds']} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
