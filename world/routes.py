"""Routes: statements proved more than once in a library, and the rank of each route (MR-0005, 22.11.2026).
Standard library only.

    py -3 -I world/routes.py rank/mathlib-keys.tsv rank/mathlib.tsv [out.json]
                             [--summary rank/mathlib.json] [--edges rank/mathlib-edges.tsv] [--top N]

A route is one proof of one statement; its route rank is the rank of the place that carries it (1 + the highest rank
among the places its proof stands on; design/atlas.md §1). Mathlib keeps one proof per name, but the same statement
is sometimes proved under several names. Those names are the routes of one statement.

Inputs
  keys     `#statement_keys` (MathRank.lean): name, statement hash (`Expr.hash`, blind to binder names), statement
           printed on one line with binders renamed x_<depth> (cut at 300 characters), module, module index in
           Lean's import order. The last two columns may be missing (module "?", index -1).
  ranks    `#math_rank`: name, rank, next place.
  summary  `#math_rank` summary JSON: its `asked` names are the landmarks whose routes are listed.
  edges    `#place_edges`: place, then every place it stands on directly; gives each route's own direct places.

Grouping: by hash first, then each hash bucket is split by the printed statement, so a hash collision (same hash,
different statements) never makes a group. Only syntactic identity up to bound-variable names counts; two
statements equal up to definitional unfolding are different statements here (a later task).

A group is a **shortcut** when its lowest route lies in a later module (higher import-order index) than a route of
strictly higher rank: a newer proof standing lower.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def norm(s: str) -> str:
    return " ".join(s.split())


def read_keys(path):
    """name → (hash, statement, module, module index)."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) < 3 or not p[0]:
                continue
            mod = p[3] if len(p) > 3 and p[3] else "?"
            try:
                mi = int(p[4]) if len(p) > 4 else -1
            except ValueError:
                mi = -1
            out[p[0]] = (p[1], norm(p[2]), mod, mi)
    return out


def read_ranks(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2 and p[0]:
                try:
                    out[p[0]] = int(p[1])
                except ValueError:
                    pass
    return out


def read_edges(path, wanted=None):
    """place → set of places it stands on directly; only for `wanted` names when given (the full file is large)."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if p and p[0] and (wanted is None or p[0] in wanted):
                out[p[0]] = set(x for x in p[1:] if x)
    return out


def find_groups(keys, ranks):
    """Groups of two or more ranked routes with the same hash and the same printed statement.
    Returns (groups, stats); each group: statement, hash, gap, shortcut, routes sorted by (rank, name)."""
    by_hash = defaultdict(list)
    for name, (h, st, mod, mi) in keys.items():
        by_hash[h].append(name)
    groups = []
    collisions = 0
    unranked = 0
    for h, names in by_hash.items():
        if len(names) < 2:
            continue
        by_text = defaultdict(list)
        for n in names:
            by_text[keys[n][1]].append(n)
        if len(by_text) > 1:
            collisions += 1          # one hash, several statements: only same-text subsets may still group
        for st, members in by_text.items():
            if len(members) < 2:
                continue
            ranked = [n for n in members if n in ranks]
            unranked += len(members) - len(ranked)
            if len(ranked) < 2:
                continue
            routes = sorted(({"name": n, "rank": ranks[n], "module": keys[n][2], "module_index": keys[n][3]}
                             for n in ranked), key=lambda r: (r["rank"], r["name"]))
            lo = routes[0]["rank"]
            gap = routes[-1]["rank"] - lo
            shortcut = any(a["rank"] == lo and a["module_index"] >= 0 and b["rank"] > lo and b["module_index"] >= 0
                           and a["module_index"] > b["module_index"] for a in routes for b in routes)
            groups.append({"statement": st, "hash": h, "gap": gap, "shortcut": shortcut, "routes": routes})
    groups.sort(key=lambda g: (-g["gap"], g["routes"][0]["name"]))
    stats = {"hash_collisions": collisions, "unranked_routes_dropped": unranked}
    return groups, stats


def add_differences(groups, edges, cap=15):
    """For each route: the places it stands on directly that no other route of its group uses."""
    for g in groups:
        sets = {r["name"]: edges.get(r["name"]) for r in g["routes"]}
        for r in g["routes"]:
            own = sets[r["name"]]
            if own is None:
                continue
            others = set().union(*(s for n, s in sets.items() if n != r["name"] and s is not None))
            only = sorted(own - others - set(sets))
            r["direct_places"] = len(own)
            r["only_here"] = only[:cap]
            if len(only) > cap:
                r["only_here_more"] = len(only) - cap


def summarise(groups, stats, landmarks=(), top=50):
    gaps = Counter(g["gap"] for g in groups)
    in_group = {r["name"]: g for g in groups for r in g["routes"]}
    asked = []
    for n in landmarks:
        if n in in_group:
            asked.append({"landmark": n, **in_group[n]})
    return {
        "counts": {
            "groups": len(groups),
            "routes": sum(len(g["routes"]) for g in groups),
            "shortcuts": sum(1 for g in groups if g["shortcut"]),
            **stats,
            "gap_distribution": [[k, gaps[k]] for k in sorted(gaps)],
        },
        "top_by_gap": groups[:top],
        "landmarks": asked,
        "landmarks_without_second_route": [n for n in landmarks if n not in in_group],
        "scope": "same statement up to renaming of bound variables (Expr.hash, confirmed by the printed statement); "
                 "equivalence up to definitional unfolding is not looked for",
    }


def main(argv):
    args, opts = [], {}
    i = 0
    while i < len(argv):
        if argv[i].startswith("--"):
            opts[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            args.append(argv[i])
            i += 1
    if len(args) < 2:
        print(__doc__)
        return 2
    keys = read_keys(args[0])
    ranks = read_ranks(args[1])
    out = Path(args[2]) if len(args) > 2 else None
    top = int(opts.get("top", 50))
    groups, stats = find_groups(keys, ranks)
    landmarks = []
    if "summary" in opts:
        landmarks = [a["name"] for a in json.loads(Path(opts["summary"]).read_text(encoding="utf-8")).get("asked", [])]
    doc_groups = groups
    if "edges" in opts:
        shown = groups[:top] + [g for g in groups if any(r["name"] in landmarks for r in g["routes"])]
        wanted = {r["name"] for g in shown for r in g["routes"]}
        add_differences(shown, read_edges(opts["edges"], wanted))
    doc = summarise(doc_groups, stats, landmarks, top)
    doc["inputs"] = {"keys": args[0], "ranks": args[1], "theorems": len(keys), "ranked": len(ranks)}
    text = json.dumps(doc, ensure_ascii=False, indent=1) + "\n"
    if out:
        out.write_text(text, encoding="utf-8", newline="\n")
    c = doc["counts"]
    print(f"{len(keys)} theorems: {c['groups']} groups, {c['routes']} routes, {c['shortcuts']} shortcuts, "
          f"{c['hash_collisions']} hash collisions; max gap {groups[0]['gap'] if groups else 0}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
