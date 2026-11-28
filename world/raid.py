"""The raid board: one target theorem's realm cut into quests (MR-0011; raid-and-entry.md §2.4). Standard library only.

    py -3 world/raid.py rank/flt.tsv rank/flt-edges.tsv rank/flt-modules.tsv --target PNat.pow_add_pow_ne_pow --json rank/raid-flt.json
        [--quests topology/flt-quests.json]   (MR-0054: each quest row gains `card`; without it the output is unchanged)

The inputs come from FLTRank.lean (or MathRank.lean): `#math_rank` (name, rank), `#place_edges` (stands on) and
`#place_modules` (name, module, direct flags: `sorry` and `axiom:<name>`, comma-separated).

* realm: the target and everything it stands on;
* quest: a place in the realm that rests directly on `sorry` or an extra axiom (an assumed place);
* impact: the places in the realm standing on the quest (directly or not), the quest itself not counted;
* needs: the other quests the quest stands on; a quest with no needs is **ready**;
* critical path: the longest chain of quests, each standing on the next, from top to bottom;
* land: the places of the realm that stand on no quest (proved from the standard axioms only).

A local map only: nothing here is posted, and a public raid needs a separate decision.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from collections import deque
from pathlib import Path

_spec = importlib.util.spec_from_file_location("fractal", Path(__file__).with_name("fractal.py"))
fractal = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fractal)


def _reach(start: set[int], adj: list[list[int]], inside: set[int] | None = None) -> set[int]:
    """Everything reachable from ``start`` along ``adj`` (``start`` included), staying in ``inside`` if given."""
    seen = set(start)
    q = deque(start)
    while q:
        u = q.popleft()
        for v in adj[u]:
            if v not in seen and (inside is None or v in inside):
                seen.add(v)
                q.append(v)
    return seen


def board(names: list[str], down: list[list[int]], ranks: list[int], modules: list[str], flags: list[str],
          target: int) -> dict:
    """The raid board of ``target``. ``flags[i]`` is place i's third #place_modules column ("" = no flag)."""
    up: list[list[int]] = [[] for _ in down]
    for p, qs in enumerate(down):
        for q in qs:
            up[q].append(p)
    realm = _reach({target}, down)
    quests = {i for i in realm if flags[i]}
    # what each quest stands on is inside the realm already (the realm is down-closed)
    below = {q: _reach({q}, down) for q in quests}
    above = {q: _reach({q}, up, realm) for q in quests}
    needs = {q: (below[q] & quests) - {q} for q in quests}
    assumed = set().union(*above.values()) if quests else set()

    # longest chain: a quest's needs are a strict subset of its own down-closure, so fewer needs = lower in the order
    chain: dict[int, list[int]] = {}
    for q in sorted(quests, key=lambda i: (len(needs[i]), names[i])):
        best: list[int] = []
        for n in sorted(needs[q], key=lambda i: names[i]):
            c = chain.get(n, [])          # always present on an acyclic graph; a cycle must not crash the map
            if len(c) > len(best):
                best = c
        chain[q] = [q] + best
    critical: list[int] = []
    for q in sorted(quests, key=lambda i: (-len(chain[i]), -ranks[i], names[i])):
        critical = chain[q]
        break

    rows = []
    for q in quests:
        kinds = [k for k in flags[q].split(",") if k]
        rows.append({"name": names[q], "module": modules[q], "rank": ranks[q], "kind": ",".join(kinds),
                     "kinds": kinds, "impact": len(above[q]) - 1,
                     "needs": sorted(names[n] for n in needs[q]), "ready": not needs[q]})
    rows.sort(key=lambda r: (-r["impact"], -r["rank"], r["name"]))
    land = len(realm) - len(assumed)
    return {
        "target": names[target], "target_rank": ranks[target],
        "summary": {"realm": len(realm), "quests": len(rows), "ready_quests": sum(1 for r in rows if r["ready"]),
                    "assumed_places": len(assumed), "land": land,
                    "land_share": round(land / len(realm), 6) if realm else 1.0},
        "quests": rows,
        "ready": [r["name"] for r in rows if r["ready"]],
        "critical_path": [{"name": names[i], "module": modules[i], "rank": ranks[i]} for i in critical],
    }


LAND_AXIOMS = {"propext", "Quot.sound", "Classical.choice"}


def finished(target: str, rank: int, realm: int, axioms: list[str]) -> dict:
    """The board of a finished development, without its edges: Lean's `#print axioms` of the target collects axioms
    transitively, so when it lists only the three land axioms no place under the target rests on `sorry` or an extra
    axiom. No quests; the whole realm is land. ``realm`` is the measured closure size (places the target stands on)."""
    extra = sorted(set(axioms) - LAND_AXIOMS)
    if extra:
        raise ValueError(f"{target} rests on {', '.join(extra)}: not finished; build the board from its edges")
    if realm < 1 or rank < 0:
        raise ValueError("realm must be at least 1 and rank at least 0")
    return {
        "target": target, "target_rank": rank,
        "summary": {"realm": realm, "quests": 0, "ready_quests": 0, "assumed_places": 0, "land": realm,
                    "land_share": 1.0},
        "quests": [], "ready": [], "critical_path": [],
        "finished": {"axioms": sorted(axioms)},
    }


CARD_FIELDS = ("file", "line_start", "line_end", "statement_lean", "statement_sha256")


def embed_cards(res: dict, cards: dict) -> dict:
    """MR-0054: each quest row gains `card`, the quest card fields the board shows (`mathrpg-quests/1`, world/quests.py:
    the statement as Lean writes it, its hash, file and lines, and the blueprint label), or null for a quest the cards
    file does not have. Name and impact are the row's own."""
    by = {c["name"]: c for c in cards.get("quests", [])}
    for row in res["quests"]:
        c = by.get(row["name"])
        row["card"] = None if c is None else {**{k: c.get(k) for k in CARD_FIELDS},
                                              "blueprint_label": (c.get("blueprint") or {}).get("label")}
    return res


def read_table(path: str) -> dict[str, list[str]]:
    table = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if parts[0]:
                table[parts[0]] = parts[1:]
    return table


def load(target_tsv: str, edges_tsv: str, modules_tsv: str):
    names, down = fractal.read_edges(edges_tsv)
    rank_t, mod_t = read_table(target_tsv), read_table(modules_tsv)
    index = {n: i for i, n in enumerate(names)}
    # a ranked or listed place with no edges line is still a place (it stands on nothing)
    for n in list(rank_t) + list(mod_t):
        if n not in index:
            index[n] = len(names)
            names.append(n)
            down.append([])
    col = lambda t, n, k: (t.get(n) or [])[k] if len(t.get(n) or []) > k else ""
    ranks = [int(col(rank_t, n, 0) or 0) for n in names]
    modules = [col(mod_t, n, 0) for n in names]
    flags = [col(mod_t, n, 1) for n in names]
    return names, down, ranks, modules, flags, index


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.time()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ranks", nargs="?", help="target.tsv: name, rank (#math_rank)")
    parser.add_argument("edges", nargs="?", help="edges.tsv (#place_edges)")
    parser.add_argument("modules", nargs="?", help="modules.tsv: name, module, flags (#place_modules)")
    parser.add_argument("--target", required=True)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--quests", type=Path, help="quest cards (world/quests.py) to embed in each quest row")
    parser.add_argument("--finished", nargs=3, metavar=("RANK", "REALM", "AXIOMS"),
                        help="a finished development without its edges: the target's rank, its closure size and "
                             "#print axioms, comma-separated (only the three land axioms are accepted)")
    args = parser.parse_args(argv)
    if args.finished:
        rank, realm, axioms = args.finished
        try:
            res = finished(args.target, int(rank), int(realm), [a for a in axioms.split(",") if a])
        except ValueError as e:
            print(e, file=sys.stderr)
            return 1
        print(f"{res['target']} (rank {rank}): realm {realm} places, finished, all land")
        if args.json:
            args.json.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"wrote {args.json}")
        return 0
    if not (args.ranks and args.edges and args.modules):
        parser.error("ranks, edges and modules are required (or --finished)")
    names, down, ranks, modules, flags, index = load(args.ranks, args.edges, args.modules)
    if args.target not in index:
        print(f"target {args.target} is not in the graph", file=sys.stderr)
        return 1
    res = board(names, down, ranks, modules, flags, index[args.target])
    if args.quests:
        embed_cards(res, json.loads(args.quests.read_text(encoding="utf-8")))
    res["seconds"] = round(time.time() - t0)
    s = res["summary"]
    print(f"{res['target']} (rank {res['target_rank']}): realm {s['realm']} places, {s['quests']} quests, "
          f"{s['ready_quests']} ready, {s['assumed_places']} assumed, land {100 * s['land_share']:.2f} %")
    print("top quests by impact:")
    for r in res["quests"][:10]:
        print(f"  {r['impact']:7}  {r['name']}  [{r['kind']}]  rank {r['rank']}  {r['module']}"
              + ("  READY" if r["ready"] else f"  needs {len(r['needs'])}"))
    print(f"critical path ({len(res['critical_path'])}): " + " > ".join(c["name"] for c in res["critical_path"]))
    if args.json:
        args.json.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {args.json}")
    print(f"{res['seconds']} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
