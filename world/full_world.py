"""The rest of a summit world: every place the top stands on that the summit scene leaves out (MR-0072). Standard library only.

    py -3 world/full_world.py RANKS EDGES LAYOUT SCENE --out topology/rh-world-full.tsv.gz --parts 3

* RANKS, EDGES: the rank tool's whole files (`#math_rank`, `#place_edges`), .tsv or .tsv.gz;
* LAYOUT: `name<TAB>rank<TAB>x<TAB>z` (world/metric_layout_np.py), the Jaccard ground of the whole environment;
* SCENE: the summit scene (world/summit_world.py) whose `ground` transform places these points on the same floor.

Writes `name<TAB>rank<TAB>x<TAB>z` (scene coordinates, height = rank) for the places of the top's closure that are not
nodes of SCENE, highest first, gzip-compressed. No roads: a browser can draw the points, not hundreds of millions of
edges. The viewer adds them as a lighter layer under the summit when the player asks for the whole proof.
"""
from __future__ import annotations

import argparse
import gzip
import importlib.util
import json
import sys
import time
from pathlib import Path

_spec = importlib.util.spec_from_file_location("gateways", Path(__file__).with_name("gateways.py"))
gw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gw)

FORMAT_LINE = "# mathrpg-full/1\tname\trank\tx\tz"


def lower_places(graph, top: str, scene: dict, layout: dict[str, tuple[float, float]]) -> list[tuple[str, int, float, float]]:
    if top not in graph.id:
        raise ValueError(f"{top} is not a place of the rank table")
    g = scene["ground"]
    shown = {n["name"] for n in scene["nodes"]}
    mask = graph.closure([graph.id[top]])
    rows, missing = [], 0
    for i, inside in enumerate(mask):
        if not inside:
            continue
        name = graph.names[i]
        if name in shown:
            continue
        if name not in layout:
            missing += 1
            continue
        x, z = layout[name]
        rows.append((name, graph.rank[i], round((x - g["cx"]) * g["scale"], 2), round((z - g["cz"]) * g["scale"], 2)))
    if missing:
        raise ValueError(f"{missing} places of the closure have no layout position")
    rows.sort(key=lambda r: (-r[1], r[0]))
    return rows


def read_layout(path: Path) -> dict[str, tuple[float, float]]:
    out = {}
    with gw._open(path) as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 4:
                out[p[0]] = (float(p[2]), float(p[3]))
    return out


def write(rows, out: Path) -> None:
    with gzip.open(out, "wt", encoding="utf-8", compresslevel=9, newline="\n") as f:
        f.write(FORMAT_LINE + "\n")
        for name, rank, x, z in rows:
            f.write(f"{name}\t{rank}\t{x:g}\t{z:g}\n")


def part_paths(out: Path, parts: int) -> list[Path]:
    if parts <= 1:
        return [out]
    stem = out.name[:-len(".tsv.gz")] if out.name.endswith(".tsv.gz") else out.stem
    return [out.with_name(f"{stem}-{k}.tsv.gz") for k in range(1, parts + 1)]


def write_parts(rows, out: Path, parts: int = 1) -> list[Path]:
    """Split the rows into `parts` files, each with the format line, so each stays under the public tree's size limit;
    the viewer reads them in order."""
    paths = part_paths(out, parts)
    size = -(-len(rows) // len(paths))
    for k, path in enumerate(paths):
        write(rows[k * size:(k + 1) * size], path)
    return paths


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for a in ("ranks", "edges", "layout", "scene"):
        ap.add_argument(a, type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--parts", type=int, default=1, help="split into this many files: <name>-1.tsv.gz …")
    a = ap.parse_args(argv)
    t = time.time()
    scene = json.loads(a.scene.read_text(encoding="utf-8"))
    graph = gw.Graph(a.ranks, a.edges)
    print(f"graph {len(graph.names)} places, {graph.edges} edges, {time.time() - t:.0f} s", flush=True)
    rows = lower_places(graph, scene["root"], scene, read_layout(a.layout))
    paths = write_parts(rows, a.out, a.parts)
    print(json.dumps({"places": len(rows), "with_scene": len(rows) + len(scene["nodes"]),
                      "files": {p.name: p.stat().st_size for p in paths}, "seconds": round(time.time() - t)}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
