"""Build the data file of the ASCII web page (21.11.2026). Standard library only.

    py -3 web/build.py [--trust rank/ivt-trust.json | --no-trust]
                              # writes web/data.js from ivt-cone.json, world/ivt.binding.toml, world/encounters.toml

The page itself (web/index.html) holds no mathematics of its own: everything it shows comes from this file,
and the build refuses to write it unless laws L2-L5, the binding check and the encounter check all pass.
It also writes the Python engine vectors and the fixed visual grammar vectors for the page's self-test.

The trust ledger (MR-0015; world/trust.py `ledger`, default file rank/ivt-trust.json when it exists) is applied with
trust.py's `annotate`: every entity found in it gets `ledger` (kernel, axioms, reason, ...) and `assumed: true` when
it is assumed; `data.trust` names the file and its counts (null without a ledger).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import tomllib
from fractions import Fraction as Q
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TRUST = ROOT / "rank" / "ivt-trust.json"


def load_module(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "world" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def frac(q: Q | None) -> str | None:
    return None if q is None else f"{q.numerator}/{q.denominator}"


def vectors(engine, spec: dict) -> list[dict]:
    """What the page's engine must agree with, play by play."""
    out = []
    values = [Q(1), Q(1, 2), Q(1, 10), Q(3, 100), Q(1, 1000), Q(7, 10 ** 6), Q(5), Q(2, 3)]
    for enc in spec["encounter"]:
        x0 = Q(enc["x0"])
        for eps in values:
            for delta in values:
                out.append({"enc": enc["id"], "test": "search", "eps": frac(eps), "delta": frac(delta),
                            "breach": frac(engine.search_breach(enc, eps, delta))})
            for x in (x0 + eps / 3, x0 - eps / 7, x0 + eps):
                out.append({"enc": enc["id"], "test": "holds", "eps": frac(eps), "x": frac(x),
                            "holds": engine.prover_holds(enc, eps, x)})
    for value in values + [Q(1, 3), Q(-1, 20), Q(123456789, 10 ** 12), Q(1, 7919), Q(1, 30011), Q(-22, 7), Q(10 ** 9, 3)]:
        out.append({"test": "show", "value": frac(value), "text": engine.show(value)})
    out.append({"test": "delta", "eps": "1/10", "delta": frac(engine.square_delta(Q(1, 10)))})
    out.append({"test": "delta", "eps": "10/1", "delta": frac(engine.square_delta(Q(10)))})
    for name, strategy in engine.STRATEGIES.items():      # every certified Prover strategy, page = engine (MR-0020)
        if strategy["side"] == "Prover":
            for eps in values:
                out.append({"test": "strategy", "strategy": name, "eps": frac(eps), "delta": frac(strategy["delta"](eps))})
    return out


def environment_kind(decl: dict, root: str, roads: dict) -> str:
    name = decl["name"]
    if decl["kind"] == "axiom":
        return "Axiom"
    if decl["kind"] != "theorem":
        return "Definition"
    if name == root:
        return "Theorem"
    road = roads.get(name)
    return (road.get("kind", "lemma") if road else "proposition").capitalize()


def hasse_edges(edges: dict, ranks: dict) -> dict:
    """Reduce the visible, strictly descending relation after folding non-places."""
    reachable = {}
    reduced = {}
    for name in sorted(edges, key=ranks.__getitem__):
        below = set()
        covers = []
        for dep in sorted(edges[name], key=lambda n: (-ranks[n], n)):
            if ranks[dep] < ranks[name] and dep not in below:
                covers.append(dep)
                below.add(dep)
                below.update(reachable[dep])
        reachable[name] = below
        reduced[name] = covers
    return reduced


def apply_trust(data: dict, trust: dict | None, source: Path | None, trust_module=None) -> int:
    """Annotate the entities with the ledger (world/trust.py `annotate`) and record its file and counts in
    `data["trust"]`. Returns the number of entities annotated."""
    if trust is None:
        data["trust"] = None
        return 0
    k = (trust_module or load_module("trust")).annotate(data, trust)
    data["trust"] = {"file": source.relative_to(ROOT).as_posix() if source and source.is_relative_to(ROOT) else
                     (str(source) if source else None),
                     "world": trust.get("world"), "assumed": trust.get("assumed"), "land": trust.get("land"),
                     "kernel": trust.get("kernel"), "annotated": k,
                     "assumed_entities": sum(1 for e in data["entities"] if e.get("assumed"))}
    return k


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trust", type=Path, help=f"trust ledger (default {DEFAULT_TRUST.relative_to(ROOT)} if present)")
    parser.add_argument("--no-trust", action="store_true", help="write data.js without the trust ledger")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    trust_path = None if args.no_trust else args.trust or (DEFAULT_TRUST if DEFAULT_TRUST.is_file() else None)
    if trust_path is not None and not trust_path.is_file():
        print(f"refused, nothing written: trust ledger {trust_path} is missing")
        return 1
    rank_path = ROOT / "rank" / "ivt-world.tsv"
    if not rank_path.is_file():
        print("refused, nothing written: rank/ivt-world.tsv is missing (run lake env lean MathRank.lean)")
        return 1
    world = load_module("world")
    engine = load_module("encounter")
    numbering = load_module("numbering")
    rank = load_module("rank")
    ranks = numbering.read_ranks(rank_path)
    env = json.loads((ROOT / "ivt-cone.json").read_text(encoding="utf-8"))
    binding, pins = world.load_binding(str(ROOT / "world" / "ivt.binding.toml"))
    spec = engine.load()
    laws = {"world": world.check(env), "binding": world.check_binding(env, binding, pins),
            "encounters": engine.check_bindings(spec) or engine.self_test(spec)}
    if any(laws.values()):
        print("refused, nothing written:", json.dumps(laws, indent=2, ensure_ascii=False))
        return 1
    layout = rank.math_rank(env)
    missing = sorted(layout["rank"].keys() - ranks.keys())
    if missing:
        print("refused, nothing written: places missing true ranks:", ", ".join(missing))
        return 1
    numbers = numbering.numbers(layout["rank"].keys(), ranks)
    roads = {road["lean"]: road for road in binding.get("road", [])}
    edges = hasse_edges(layout["edges"], ranks)
    entities = []
    for decl in env["declarations"]:
        name = decl["name"]
        role = layout["roles"][name]
        entities.append({"name": name, "kind": environment_kind(decl, env["root"], roads),
                         "rank": ranks[name] if role == "place" else None, "number": numbers.get(name),
                         "role": role, "owner": layout["members"].get(name), "standsOn": edges.get(name, []),
                         "sort": world.sort_of(decl["kind"]),
                         "region": world.namespace(decl["name"]), "statement": decl["statement"],
                         "axioms": decl["axioms"], "deps": decl["depsInCone"],
                         "external": len(set(decl["deps"]) - set(decl["depsInCone"])),
                         "distance": decl["distance"], "frontier": decl["frontier"],
                         "hash": world.content_hash(decl), "review": "kernel" if decl["kind"] != "axiom" else "ground"})
    data = {"built": "world.py L2-L5, binding check V1-V6 against the lock, encounter check and L6 samples passed at build time",
            "lean": env["lean"], "depth": env["depth"], "root": env["root"], "entities": entities,
            "binding": binding, "encounters": spec["encounter"], "vectors": vectors(engine, spec),
            "grammarVectors": json.loads((ROOT / "web" / "test_vectors_grammar.json").read_text(encoding="utf-8"))}
    trust = json.loads(trust_path.read_text(encoding="utf-8")) if trust_path else None
    annotated = apply_trust(data, trust, trust_path)
    print(f"trust ledger: {trust_path.relative_to(ROOT) if trust_path.is_relative_to(ROOT) else trust_path}: "
          f"{annotated} entities annotated, {data['trust']['assumed_entities']} assumed" if trust_path else
          "trust ledger: none (no rank/ivt-trust.json; make it with world/trust.py ledger ivt ...)")
    text ="// Generated by web/build.py. Do not edit.\nwindow.MATHRPG = " + json.dumps(data, ensure_ascii=False) + ";\n"
    (ROOT / "web" / "data.js").write_text(text, encoding="utf-8")
    print(f"web/data.js: {len(entities)} entities, {len(numbers)} places, {len(spec['encounter'])} encounters, "
          f"{len(data['vectors'])} engine vectors, {len(data['grammarVectors'])} grammar vectors")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
