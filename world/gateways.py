"""MathRPG: gateways between worlds (23.11.2026; records/design/mathrpg/atlas.md, the atlas proposal).

A world is a set of places W (the `nodes` of its 3D scene, or the closure of one declaration). In the full graph of one
Lean environment (`#place_edges`: a place, then the places it stands on; `#math_rank`: a place, its rank, its chain):

  C(W)      W plus everything its places stand on, transitively; places only (names of the rank table)
  G(A, B)   C(A) ∩ C(B), the foundations two worlds share
  gateways  the maximal elements of G: places of G on which no other place of G stands

For each gateway and world the atlas gives: whether the gateway is itself a place of W (`in_world`), the places of W
standing on it directly, and all places of W standing on it at any distance with the nearest (lowest rank) listed
(`stood_on_through`), so a viewer can place a gateway that W reaches only through other places.

G is down-closed (an intersection of down-closed sets), so a place of G is maximal exactly when none of its *direct*
users lies in G; the program marks the direct foundations of every place of G and keeps the unmarked ones.

Two environments are never mixed: every world is read inside one environment, and names are matched by exact string
within it. A scene name that is not a place of the environment (a district anchor, bedrock, a name the other Mathlib
pin lacks) is counted and listed in the output, never dropped silently.

Run (one process; the full Mathlib graph needs about 0.5 GB):

  python3 world/gateways.py --out topology/atlas.json \\
    --env mathlib rank/mathlib-edges.tsv rank/mathlib.tsv lake-manifest.json lean-toolchain \\
    --world ivt mathlib topology/ivt-world-3d.html \\
    --world reciprocity mathlib topology/reciprocity-world-3d.html

A world source is a scene (`.html` with a `const S = {...};` line, or `.json` with `nodes`), a text file of names (one
per line), or `closure:NAME` (NAME and everything it stands on). Standard library only.
"""

from __future__ import annotations

import argparse
import gzip
import json
import lzma
import statistics
import sys
import time
from array import array
from itertools import combinations
from pathlib import Path

FORMAT = "mathrpg-atlas/1"
MAX_GATEWAYS = 50
MAX_STANDERS = 20
MAX_LISTED = 20


class Graph:
    """One environment's place graph with integer ids. `down(i)` lists the places place i stands on directly."""

    def __init__(self, ranks_path, edges_path):
        self.names: list[str] = []
        self.rank = array("i")
        self.id: dict[str, int] = {}
        with _open(ranks_path) as fh:
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 2 or not parts[1].lstrip("-").isdigit():
                    continue
                if parts[0] in self.id:
                    raise ValueError(f"{ranks_path}: {parts[0]} appears twice")
                self.id[parts[0]] = len(self.names)
                self.names.append(parts[0])
                self.rank.append(int(parts[1]))
        n = len(self.names)
        self.start = array("q", [0]) * (n + 1)
        self.targets = array("i")
        rows: list[tuple[int, int, int]] = []  # (place, first target, end) in file order
        self.unknown = 0  # foundation names that are not places of the rank table
        self.unranked_heads = 0
        with _open(edges_path) as fh:
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                head = self.id.get(parts[0])
                if head is None:
                    if parts[0]:
                        self.unranked_heads += 1
                    continue
                first = len(self.targets)
                for name in parts[1:]:
                    j = self.id.get(name)
                    if j is None:
                        self.unknown += 1
                    elif j != head:
                        self.targets.append(j)
                rows.append((head, first, len(self.targets)))
        # Re-pack into CSR order by place id (the edge file's order is not the rank table's).
        spans: list[tuple[int, int] | None] = [None] * n
        for head, a, b in rows:
            if spans[head] is not None:
                raise ValueError(f"{edges_path}: {self.names[head]} has two lines")
            spans[head] = (a, b)
        packed = array("i")
        for i, span in enumerate(spans):
            self.start[i] = len(packed)
            if span is not None:
                packed.extend(self.targets[span[0]:span[1]])
        self.start[n] = len(packed)
        self.targets = packed
        self.edges = len(packed)

    def down(self, i: int):
        return self.targets[self.start[i]:self.start[i + 1]]

    def closure(self, seeds) -> bytearray:
        seen = bytearray(len(self.names))
        stack = []
        for s in seeds:
            if not seen[s]:
                seen[s] = 1
                stack.append(s)
        targets, start = self.targets, self.start
        while stack:
            i = stack.pop()
            for j in targets[start[i]:start[i + 1]]:
                if not seen[j]:
                    seen[j] = 1
                    stack.append(j)
        return seen

    def users_within(self, g: int, mask: bytearray) -> list[int]:
        """Every place of `mask` that stands on g, directly or through other places of `mask` (g excluded). A world's
        places that stand on g lie in its closure, and so does every path from them down to g."""
        if not hasattr(self, "up_start"):
            n = len(self.names)
            count = array("q", [0]) * (n + 1)
            for j in self.targets:
                count[j + 1] += 1
            for i in range(n):
                count[i + 1] += count[i]
            fill = array("q", count)
            up = array("i", [0]) * len(self.targets)
            for i in range(n):
                for j in self.targets[self.start[i]:self.start[i + 1]]:
                    up[fill[j]] = i
                    fill[j] += 1
            self.up_start, self.up = count, up
        seen, stack, out = {g}, [g], []
        while stack:
            i = stack.pop()
            for u in self.up[self.up_start[i]:self.up_start[i + 1]]:
                if mask[u] and u not in seen:
                    seen.add(u)
                    stack.append(u)
                    out.append(u)
        return out


def read_world_names(source: str) -> list[str]:
    """The names of a world source (see the module text). `closure:NAME` gives [NAME]; the caller closes it."""
    if source.startswith("closure:"):
        return [source[len("closure:"):]]
    path = Path(source)
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".html":
        for line in text.splitlines():
            if line.startswith("const S = ") and line.endswith(";"):
                return [node["name"] for node in json.loads(line[len("const S = "):-1])["nodes"]]
        raise ValueError(f"{source}: no `const S = {{...}};` line")
    if path.suffix == ".json":
        return [node["name"] for node in json.loads(text)["nodes"]]
    return [line.strip() for line in text.splitlines() if line.strip()]


def by_rank(graph: Graph, ids):
    """Highest rank first, then by name: the order of every list in the atlas."""
    return sorted(ids, key=lambda i: (-graph.rank[i], graph.names[i]))


def world_entry(graph: Graph, source: str):
    names = read_world_names(source)
    unique = sorted(set(names))
    places = sorted(graph.id[n] for n in unique if n in graph.id)
    absent = [n for n in unique if n not in graph.id]
    closure = graph.closure(places)
    if source.startswith("closure:"):
        places = [i for i in range(len(graph.names)) if closure[i]]
    ranks = sorted(graph.rank[i] for i in places)
    entry = {
        "source": source,
        "names": len(unique),
        "places": len(places),
        "not_places": len(absent),
        "not_places_listed": absent[:MAX_LISTED],
        "closure": sum(closure),
        "median_rank": statistics.median_low(ranks) if ranks else None,
        "highest_rank": ranks[-1] if ranks else None,
    }
    return entry, places, closure


def pair_entry(graph: Graph, a, b):
    """a, b: (name, places, closure). Returns the atlas entry of the pair."""
    (name_a, places_a, closure_a), (name_b, places_b, closure_b) = a, b
    shared = [i for i in range(len(graph.names)) if closure_a[i] and closure_b[i]]
    below = bytearray(len(graph.names))
    for i in shared:
        for j in graph.down(i):
            below[j] = 1
    gateways = by_rank(graph, [i for i in shared if not below[i]])
    listed = gateways[:MAX_GATEWAYS]
    wanted = set(listed)
    standers = {g: {name_a: [], name_b: []} for g in listed}
    for world, places in ((name_a, places_a), (name_b, places_b)):
        for w in places:
            for j in set(graph.down(w)):
                if j in wanted:
                    standers[j][world].append(w)
    in_world = {name_a: set(places_a), name_b: set(places_b)}
    closures = {name_a: closure_a, name_b: closure_b}
    entries = []
    for g in listed:
        item = {"name": graph.names[g], "rank": graph.rank[g], "in_world": {}, "stood_on_directly_by": {},
                "stood_on_through": {}}
        for world in (name_a, name_b):
            item["in_world"][world] = g in in_world[world]
            direct = by_rank(graph, standers[g][world])
            item["stood_on_directly_by"][world] = {
                "count": len(direct), "places": [graph.names[i] for i in direct[:MAX_STANDERS]]}
            # All of the world's places standing on g at any distance; the nearest (lowest rank) are listed, so a
            # gateway that no place of the world uses directly can still be placed next to the ones closest to it.
            above = [u for u in graph.users_within(g, closures[world]) if u in in_world[world]]
            nearest = sorted(above, key=lambda i: (graph.rank[i], graph.names[i]))
            item["stood_on_through"][world] = {
                "count": len(above), "nearest": [graph.names[i] for i in nearest[:MAX_STANDERS]]}
        entries.append(item)
    return {"worlds": [name_a, name_b], "shared": len(shared), "gateway_count": len(gateways),
            "gateways": entries}


def _open(path):
    """A text file, or a gzip- or xz-compressed one (.gz, .xz), as UTF-8 lines."""
    if str(path).endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    if str(path).endswith(".xz"):
        return lzma.open(path, "rt", encoding="utf-8")
    return open(path, encoding="utf-8")


def read_pin(manifest: str | None, toolchain: str | None):
    pin = {}
    if toolchain:
        pin["toolchain"] = Path(toolchain).read_text(encoding="utf-8").strip()
    if manifest:
        data = json.loads(Path(manifest).read_text(encoding="utf-8"))
        for package in data.get("packages", []):
            if package.get("name") == "mathlib":
                pin["mathlib"] = package.get("rev")
    return pin


def build(envs, worlds, log=print):
    """envs: [(name, edges, ranks, manifest, toolchain)]; worlds: [(name, env, source)]. Returns the atlas object."""
    atlas = {"format": FORMAT,
             "definition": "gateways of A and B: maximal elements of C(A) ∩ C(B), C = closure under 'stands on'; "
                           "places only; each environment computed alone",
             "environments": []}
    for env_name, edges, ranks, manifest, toolchain in envs:
        t0 = time.time()
        graph = Graph(ranks, edges)
        log(f"{env_name}: {len(graph.names)} places, {graph.edges} edges, {graph.unknown} foundation names not places, "
            f"{time.time() - t0:.0f} s")
        env = {"name": env_name, "pin": read_pin(manifest, toolchain), "places": len(graph.names),
               "edges": graph.edges, "worlds": {}, "pairs": []}
        loaded = []
        for world_name, world_env, source in worlds:
            if world_env != env_name:
                continue
            entry, places, closure = world_entry(graph, source)
            env["worlds"][world_name] = entry
            loaded.append((world_name, places, closure))
            log(f"  {world_name}: {entry['places']} places ({entry['not_places']} names not places), "
                f"closure {entry['closure']}")
        for a, b in combinations(loaded, 2):
            pair = pair_entry(graph, a, b)
            env["pairs"].append(pair)
            top = ", ".join(f"{g['name']} ({g['rank']})" for g in pair["gateways"][:5])
            log(f"  {a[0]} ↔ {b[0]}: shared {pair['shared']}, {pair['gateway_count']} gateways; top: {top}")
        atlas["environments"].append(env)
        del graph
    pins = {e["name"]: e["pin"] for e in atlas["environments"]}
    if len({json.dumps(p, sort_keys=True) for p in pins.values()}) > 1:
        atlas["pin_difference"] = {"note": "environments use different pins; names are matched only inside one "
                                           "environment, never across", "pins": pins}
    return atlas


def dump(atlas) -> str:
    return json.dumps(atlas, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--env", nargs=5, action="append", required=True,
                        metavar=("NAME", "EDGES", "RANKS", "MANIFEST", "TOOLCHAIN"))
    parser.add_argument("--world", nargs=3, action="append", required=True, metavar=("NAME", "ENV", "SOURCE"))
    args = parser.parse_args(argv)
    names = [e[0] for e in args.env]
    for w in args.world:
        if w[1] not in names:
            parser.error(f"world {w[0]}: unknown environment {w[1]}")
    t0 = time.time()
    atlas = build([tuple(e) for e in args.env], [tuple(w) for w in args.world])
    args.out.write_text(dump(atlas), encoding="utf-8", newline="\n")
    print(f"wrote {args.out}; {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
