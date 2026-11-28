"""The summit of a measured world as a 3D scene (MR-0072): the places above a rank, under one top. Standard library only.

    py -3 world/summit_world.py RANKS EDGES TOP --out topology/rh-world-3d.json [--layout LAYOUT] [--title T]

Inputs are measurement files of the rank tool (MathRank.lean / RHRank.lean), cut down to the summit beforehand:
* RANKS: `name<TAB>rank[<TAB>witness]` (.tsv or .tsv.gz), the places of the summit; the witness is the place below
  that gives the rank (the next link of a longest chain);
* EDGES: `name<TAB>support...` (.tsv or .tsv.gz), "stands on" between summit places;
* LAYOUT (optional): `name<TAB>rank<TAB>x<TAB>z` from world/metric_layout_np.py, the Jaccard ground positions.

The scene keeps the places that TOP stands on, directly or not, inside the summit. That set is exact: along "stands
on" the rank falls, so every road from TOP down to a summit place stays inside the summit. Height is the rank;
left-right and depth come from LAYOUT (or a rank-layer spread without it). Districts are the first part of a name
(its top namespace); the largest ones get their own colour, the rest share one. Roads: every "stands on" edge
between kept places (kind 0) and the longest chain (kind 1, gold), followed from TOP through the witnesses.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
from collections import Counter, deque
from pathlib import Path

FORMAT = "mathrpg-summit/1"
HEIGHT = 1.0          # y = rank * HEIGHT (linear from 0, as the atlas gateways expect)
SPAN = 140.0          # the ground's width, about that of the FLT and Reciprocity worlds
DISTRICTS = 9         # namespaces with their own colour
CHAIN_NOTE = ("Following the longest chain may not be enough to understand the proof. The chain shows how deep the "
              "proof goes, not where its ideas are, and it is one of possibly many chains of the same length: where "
              "several are equally long, the tool takes the one whose next name comes first. The key idea can sit off "
              "the chain, in a short step that many places stand on.")
PALETTE = ["#74A9E5", "#D684AD", "#93B26B", "#CF9973", "#7CB8B5", "#B5A4CE", "#C9D46C", "#45A5C4", "#F2A65A"]
OTHER = "#9C9384"


def _open(path: Path):
    return gzip.open(path, "rt", encoding="utf-8") if path.suffix == ".gz" else open(path, encoding="utf-8")


def read_ranks(path: Path) -> tuple[dict[str, int], dict[str, str]]:
    ranks, witness = {}, {}
    with _open(path) as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) < 2 or not p[0]:
                continue
            ranks[p[0]] = int(p[1])
            if len(p) > 2 and p[2]:
                witness[p[0]] = p[2]
    return ranks, witness


def read_edges(path: Path, keep: set[str]) -> dict[str, list[str]]:
    down: dict[str, list[str]] = {}
    with _open(path) as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if p[0] in keep:
                down[p[0]] = [q for q in p[1:] if q in keep and q != p[0]]
    return down


def read_layout(path: Path, keep: set[str]) -> dict[str, tuple[float, float]]:
    out = {}
    with _open(path) as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 4 and p[0] in keep:
                out[p[0]] = (float(p[2]), float(p[3]))
    return out


def below(top: str, down: dict[str, list[str]]) -> set[str]:
    seen, todo = {top}, deque([top])
    while todo:
        for q in down.get(todo.popleft(), []):
            if q not in seen:
                seen.add(q)
                todo.append(q)
    return seen


def chain_from(top: str, witness: dict[str, str], keep: set[str]) -> list[str]:
    chain, seen, n = [top], {top}, top
    while (n := witness.get(n)) and n in keep and n not in seen:
        chain.append(n)
        seen.add(n)
    return chain


def district(name: str) -> str:
    return name.split(".")[0] if "." in name else "(no namespace)"


def spread(names: list[str], ranks: dict[str, int]) -> dict[str, tuple[float, float]]:
    """Without a layout: each rank layer on a circle, so nothing overlaps; the positions mean nothing."""
    layers: dict[int, list[str]] = {}
    for n in sorted(names):
        layers.setdefault(ranks[n], []).append(n)
    out = {}
    for r, ns in layers.items():
        for k, n in enumerate(ns):
            a = 2 * math.pi * k / len(ns)
            rad = 0.0 if len(ns) == 1 else 0.5
            out[n] = (rad * math.cos(a), rad * math.sin(a))
    return out


def read_chain(path: Path) -> list[tuple[str, int]]:
    """The whole longest chain, top first: `rank<TAB>name` per line (the rank tool's chain.tsv)."""
    out = []
    with _open(path) as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2 and p[1]:
                out.append((p[1], int(p[0])))
    return out


def build(ranks: dict[str, int], witness: dict[str, str], down: dict[str, list[str]], top: str,
          layout: dict[str, tuple[float, float]] | None = None, title: str | None = None,
          floor: int | None = None, full_chain: list[tuple[str, int]] | None = None,
          notes: list[str] | None = None) -> dict:
    """``full_chain`` (optional): the whole longest chain, top first, as (name, rank). Its part inside the summit must
    be the chain the witnesses give; the links below the summit are added as chain places, so the gold chain reaches
    rank 0 while the rest of the world stays cut at the floor."""
    if top not in ranks:
        raise ValueError(f"{top} is not among the summit places")
    keep = below(top, down)
    chain = chain_from(top, witness, keep)
    summit_names = sorted(keep, key=lambda n: (-ranks[n], n))
    lowest = min(ranks[n] for n in summit_names)
    tail: list[str] = []
    if full_chain:
        names_only = [n for n, _ in full_chain]
        if names_only[:len(chain)] != chain:
            raise ValueError("the full chain does not start with the summit's own chain")
        for n, r in full_chain[len(chain):]:
            if n in keep:
                raise ValueError(f"{n} is below the summit's chain but inside the summit")
            ranks = {**ranks, n: r} if n not in ranks else ranks
            tail.append(n)
        chain = chain + tail
    on_chain = set(chain)
    names = summit_names + tail
    if layout and all(n in layout for n in summit_names):
        pos = dict(layout)
        for prev, n in zip(chain, chain[1:]):         # a chain place without coordinates sits under the one above
            if n not in pos:
                pos[n] = pos[prev]
    else:
        pos = spread(names, ranks)
    xs = [pos[n][0] for n in names]
    zs = [pos[n][1] for n in names]
    cx, cz = (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2
    width = max(max(xs) - min(xs), max(zs) - min(zs), 1e-9)
    scale = SPAN / width
    sizes = Counter(district(n) for n in summit_names)
    named = [d for d, _ in sizes.most_common(DISTRICTS)]
    role_of = {d: f"d{i}" for i, d in enumerate(named)}
    nodes, index = [], {}
    for n in names:
        d = district(n)
        role = "top" if n == top else "chain" if n in on_chain else role_of.get(d, "other")
        group = d if d in role_of else "Other namespaces"
        if n in tail:
            group = "Longest chain below the summit"
        index[n] = len(nodes)
        nodes.append({"name": n, "rank": ranks[n], "x": round((pos[n][0] - cx) * scale, 2),
                      "y": round(ranks[n] * HEIGHT, 2), "z": round((pos[n][1] - cz) * scale, 2),
                      "role": role, "info": group, "group": group})
    chain_edges = set(zip(chain, chain[1:]))
    pairs = {(p, q) for p in names for q in down.get(p, []) if q in index} | chain_edges  # a witness link is a
    edges = [[index[p], index[q], 1 if (p, q) in chain_edges else 0]                     # "stands on" edge too
             for p, q in sorted(pairs, key=lambda e: (index[e[0]], index[e[1]]))]
    floor = lowest if floor is None else floor
    colours = {"top": "#FF7333", "chain": "#E8B85C", "other": OTHER, **{f"d{i}": PALETTE[i] for i in range(len(named))}}
    legend = [["top", "#FF7333", top], ["chain", "#E8B85C", f"longest chain ({len(chain) - 1} links shown, down to rank {ranks[chain[-1]]})"]]
    legend += [[f"d{i}", PALETTE[i], f"{d} ({sizes[d]})"] for i, d in enumerate(named)]
    if any(d not in role_of for d in sizes):
        legend.append(["other", OTHER, f"other namespaces ({sum(c for d, c in sizes.items() if d not in role_of)})"])
    return {
        "format": FORMAT, "root": top, "places": len(nodes), "b1": "", "mu": "", "nodes": nodes, "edges": edges,
        "ground": {"cx": cx, "cz": cz, "scale": scale, "height": HEIGHT},   # layout -> scene: ((x-cx)*scale, rank*height, (z-cz)*scale)
        "style": {
            "title": title or f"The summit under {top}",
            "subtitle": f": {len(summit_names)} places from rank {floor} to {ranks[top]}, {len(edges)} roads"
                        + (f", and the longest chain down to rank {ranks[chain[-1]]}" if tail else ""),
            "colours": colours, "sizes": {"top": 7, "chain": 4},
            "edges": {"0": ["rgba(141,134,118,0.22)", 0.5, None], "1": ["#E8B85C", 2.4, None]},
            "view": {"yaw": 0.3, "pitch": 0.45}, "navigate": "group", "legend": legend,
            "info": [
                "Vertex: a place, one Lean declaration that the kernel accepted.",
                (f"Shown: the summit, the places of rank {floor} or more that the top stands on, and the whole "
                 f"longest chain down to rank {ranks[chain[-1]]}. Below rank 0 lies Lean's ground: logic and the "
                 "axioms. Everything else lower is left out; the whole map is on the site's results page."
                 if tail else
                 f"Shown: the summit only, the places of rank {floor} or more that the top stands on. Everything "
                 "lower, down to the axioms, is left out; the whole map is on the site's results page."),
                "Edge: \"stands on\": one place's statement or proof uses the other directly. Gold: the longest chain.",
                "Height: the mathematical rank. Left-right and depth: the Jaccard layout of the whole library "
                "(places that stand on much the same things lie close).",
                "Colour: the first part of the name (its top namespace).",
                CHAIN_NOTE, *(notes or [])]},
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ranks", type=Path)
    ap.add_argument("edges", type=Path)
    ap.add_argument("top")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--layout", type=Path)
    ap.add_argument("--title")
    ap.add_argument("--floor", type=int, help="the rank the summit was cut at (for the subtitle)")
    ap.add_argument("--chain", type=Path, help="the whole longest chain (rank<TAB>name, top first): drawn to rank 0")
    ap.add_argument("--note", action="append", default=[], help="an extra line for the world's info panel (repeatable)")
    a = ap.parse_args(argv)
    ranks, witness = read_ranks(a.ranks)
    down = read_edges(a.edges, set(ranks))
    full_chain = read_chain(a.chain) if a.chain else None
    wanted = set(ranks) | {n for n, _ in full_chain or []}
    layout = read_layout(a.layout, wanted) if a.layout else None
    scene = build(ranks, witness, down, a.top, layout, a.title, a.floor, full_chain, a.note)
    a.out.write_text(json.dumps(scene, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({"places": scene["places"], "edges": len(scene["edges"]),
                      "chain": sum(1 for n in scene["nodes"] if n["role"] in ("top", "chain")),
                      "districts": [l[2] for l in scene["style"]["legend"][2:]],
                      "bytes": a.out.stat().st_size}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
