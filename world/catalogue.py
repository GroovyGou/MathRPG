"""MR-0048: the world catalogue from Mathlib's "1000+ theorems" list, and the large atlas data.

    python -I world/catalogue.py --yaml 1000.yaml --ranks rank/mathlib.tsv --edges rank/mathlib-edges.tsv \
        --modules rank/mathlib-modules.tsv --kinds rank/mathlib-kinds.tsv --compass world/data/compass.json \
        --scene ivt=topology/ivt-world-3d.html --scene reciprocity=topology/reciprocity-world-3d.html \
        --statement RiemannHypothesis --out-catalogue topology/catalogue.json --out-atlas topology/atlas-large.json

The yaml is Mathlib's `docs/1000.yaml` at the pin of rank/mathlib.tsv (fc4f59e5). Only what the file says is copied:
the entry id (a Wikidata id), the title, the declaration names and `statement`. Authors, dates and comments are not
copied, and no credit is inferred (the deferred P2 rule).

A world is a set of places W and its closure C(W). Entry worlds: W = the entry's declarations. Scene worlds: the places
of a committed 3D scene. Statement worlds: W = one `Prop`-valued definition (the entry's `statement`, or a name given
with --statement); its closure is land, and the catalogue says only what the tables give about it.

Standard library only. One process; the full graph is about 0.5 GB.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import re
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _module(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gateways = _module("gateways")
composition = _module("composition")
ml = _module("metric_layout")

CATALOGUE = "mathrpg-catalogue/1"
ATLAS = "mathrpg-atlas/2"
NEAREST = 4
HUBS = ("ivt", "reciprocity")
TOP_AREAS = 6
NEST_SAMPLES = 16
TO_BITS = bytes.maketrans(b"\x00\x01", b"01")


# ----------------------------------------------------------------------------------------------- the yaml subset
def parse_yaml(text: str) -> dict[str, dict]:
    """The subset 1000.yaml uses: top-level `KEY:` blocks; `  field: value`; `  field:` followed by `  - item` lines
    (indented by two or more spaces).
    Comments and blank lines are skipped; a value in double or single quotes is unquoted."""
    out: dict[str, dict] = {}
    cur = None
    field = None
    for n, raw in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" "):
            m = re.fullmatch(r"([^:\s]+):", line)
            if not m:
                raise ValueError(f"line {n}: expected an entry key: {raw!r}")
            cur = out.setdefault(m.group(1), {})
            field = None
            continue
        if cur is None:
            raise ValueError(f"line {n}: field outside an entry")
        m = re.fullmatch(r"  ([A-Za-z_]+) ?:\s*(.*)", line)    # one entry writes "authors :"
        if m:
            field, value = m.group(1), m.group(2)
            cur[field] = _unquote(value) if value else []
            continue
        m = re.fullmatch(r" {2,}- (.+)", line)       # the file indents list items by 2, 3 or 4 spaces
        if m and field is not None and isinstance(cur.get(field), list):
            cur[field].append(_unquote(m.group(1)))
            continue
        raise ValueError(f"line {n}: not in the supported subset: {raw!r}")
    return out


def _unquote(v: str) -> str:
    v = v.strip()
    if v[:1] not in ("\"", "'"):
        v = re.split(r"\s#", v, maxsplit=1)[0].rstrip()      # a YAML comment after a value ("decl: x # note")
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def formalised(entries: dict[str, dict]) -> list[dict]:
    """Entries with `decl` or `decls`, in the file's order (ids as given)."""
    out = []
    for key, e in entries.items():
        decls = [e["decl"]] if isinstance(e.get("decl"), str) else list(e.get("decls") or [])
        if decls:
            out.append({"id": key, "title": e.get("title", ""), "decls": decls})
    return out


def statements(entries: dict[str, dict]) -> list[dict]:
    return [{"id": k, "title": e.get("title", ""), "statement": e["statement"]}
            for k, e in entries.items() if isinstance(e.get("statement"), str)]


# ---------------------------------------------------------------------------------------------------- the worlds
def bits_of(mask: bytearray) -> int:
    """The closure mask (one byte per place) as an int whose bit i is place i."""
    return int(bytes(mask).translate(TO_BITS)[::-1], 2) if any(mask) else 0


def world_record(graph, wid: str, kind: str, title: str, names: list[str], areas: dict[str, str],
                 compass: dict, source: dict) -> dict:
    places = sorted({graph.id[n] for n in names if n in graph.id})
    unmapped = sorted(n for n in names if n not in graph.id)
    rec = {"id": wid, "kind": kind, "title": title, "source": source, "declarations": names,
           "places": [graph.names[i] for i in places], "unmapped": unmapped}
    if not places:
        rec.update(size=0)
        return rec, None, None, places
    mask = graph.closure(places)
    members = [i for i, v in enumerate(mask) if v]
    ranks = [graph.rank[i] for i in members]
    counts: dict[str, int] = {}
    for i in members:
        a = areas.get(graph.names[i], "Core")
        counts[a] = counts.get(a, 0) + 1
    size = len(members)
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    probs = [c / size for _, c in ordered]
    entropy = -sum(p * math.log(p) for p in probs if p > 0)
    mixedness = entropy / math.log(len(probs)) if len(probs) > 1 else 0.0
    # world type: maximal places among W (none of W stands on them), and nestedness, sampled
    in_w = set(places)
    below = set()
    for i in places:
        sub = graph.closure([i])
        below.update(j for j in places if j != i and sub[j])
    tops = [i for i in places if i not in below]
    canon = sorted(members, key=lambda i: (graph.rank[i], graph.names[i]))
    k = min(NEST_SAMPLES, len(canon))
    sample = [canon[(2 * s + 1) * len(canon) // (2 * k)] for s in range(k)]
    nest = statistics.fmean(sum(graph.closure([i])) / size for i in sample) if sample else 0.0
    dominant = ordered[0][0]
    group = compass["group"].get(dominant, "other")
    angle = compass["angle"].get(group, compass["angle"].get("other"))
    rec.update(size=size, rank_max=max(ranks), rank_median=statistics.median_low(ranks),
               composition=[[a, c] for a, c in ordered[:TOP_AREAS]], other_areas=size - sum(c for _, c in ordered[:TOP_AREAS]),
               world_type={"tops": len(tops), "declared": len(places),
                           "nestedness": round(nest, 6), "nestedness_sample": k,
                           "mixedness": round(mixedness + 0.0, 6)},
               dominant_area=dominant, compass={"group": group, "angle": None if angle is None else round(angle, 6)})
    return rec, mask, bits_of(mask), places


def statement_note(name: str, kinds: dict[str, str], keys_types: dict[str, list[str]]) -> dict:
    proved_by = sorted(keys_types.get(name, []))
    return {"definition_kind": kinds.get(name), "proved_by_in_keys_table": proved_by,
            "note": ("A definition of kind " + str(kinds.get(name)) + " in Mathlib; its closure is land. "
                     "rank/mathlib-keys.tsv (a partial table of statement types) lists "
                     + (", ".join(proved_by) if proved_by else "no declaration") + " whose type is exactly "
                     + name + ". The full check by type over all of Mathlib is a Lean step (design/atlas-large.md).")}


# ----------------------------------------------------------------------------------------------------- the atlas
def mds_positions(ids: list[str], bits: dict[str, int], sizes: dict[str, int]) -> tuple[dict, dict]:
    n = len(ids)
    d = [[0.0] * n for _ in range(n)]
    for a in range(n):
        for b in range(a + 1, n):
            inter = (bits[ids[a]] & bits[ids[b]]).bit_count()
            union = sizes[ids[a]] + sizes[ids[b]] - inter
            d[a][b] = d[b][a] = 1.0 - inter / union if union else 0.0
    axes, vals, iters = ml.classical_mds_iter(d, 2)
    axes = ml.canonical_signs(axes)
    pos = {ids[i]: [round(axes[0][i] + 0.0, 6), round(axes[1][i] + 0.0, 6)] for i in range(n)}
    emb = ml.embedded(axes)
    stress = ml.stress1(d, emb)
    return pos, {"eigen": [round(v, 6) for v in vals[:2]], "iterations": iters, "stress1": round(stress, 6)}, d


def build(args, log=print) -> tuple[dict, dict]:
    t0 = time.time()
    yaml_text = Path(args.yaml).read_text(encoding="utf-8")
    entries = parse_yaml(yaml_text)
    forms = formalised(entries)
    stmts = statements(entries)
    log(f"1000.yaml: {len(entries)} entries, {len(forms)} formalised, {len(stmts)} statement entries")
    graph = gateways.Graph(args.ranks, args.edges)
    log(f"graph: {len(graph.names)} places, {graph.edges} edges ({time.time() - t0:.0f} s)")
    areas = composition.read_areas(args.modules)
    kinds = {}
    with open(args.kinds, encoding="utf-8") as fh:
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2:
                kinds[p[0]] = p[1]
    keys_types: dict[str, list[str]] = {}
    if args.keys:
        with open(args.keys, encoding="utf-8") as fh:
            for line in fh:
                p = line.rstrip("\n").split("\t")
                if len(p) >= 3:
                    keys_types.setdefault(p[2].strip(), []).append(p[0])
    compass = json.loads(Path(args.compass).read_text(encoding="utf-8"))
    yaml_sha = hashlib.sha256(yaml_text.replace("\r\n", "\n").encode("utf-8")).hexdigest()

    worlds, masks, bits, places = [], {}, {}, {}

    def add(rec, mask, b, pl):
        worlds.append(rec)
        if mask is not None:
            masks[rec["id"]], bits[rec["id"]], places[rec["id"]] = mask, b, pl

    for e in forms:
        add(*world_record(graph, e["id"], "theorem", e["title"], e["decls"], areas, compass,
                          {"file": "Mathlib docs/1000.yaml", "entry": e["id"]}))
    for spec in args.scene:
        name, path = spec.split("=", 1)
        names = gateways.read_world_names(path)
        add(*world_record(graph, name, "scene", name, names, areas, compass,
                          {"file": Path(path).as_posix(), "sha256_lf": composition.lf_sha(path)}))
    seen_statements = set()
    for s in stmts + [{"id": n, "title": n, "statement": n} for n in args.statement]:
        if s["statement"] in seen_statements:
            continue
        seen_statements.add(s["statement"])
        rec, mask, b, pl = world_record(graph, "statement:" + s["statement"], "statement", s["title"],
                                        [s["statement"]], areas, compass,
                                        {"file": "Mathlib docs/1000.yaml", "entry": s["id"]} if s["id"] != s["statement"]
                                        else {"given": "--statement"})
        rec["statement"] = statement_note(s["statement"], kinds, keys_types)
        add(rec, mask, b, pl)
    log(f"worlds: {len(worlds)} ({sum(1 for w in worlds if w.get('size'))} with places) ({time.time() - t0:.0f} s)")

    ids = [w["id"] for w in worlds if w["id"] in bits]
    sizes = {w["id"]: w["size"] for w in worlds if w["id"] in bits}
    pos, mds_info, dist = mds_positions(ids, bits, sizes)
    index = {w: k for k, w in enumerate(ids)}
    log(f"MDS of {len(ids)} worlds, stress1 {mds_info['stress1']} ({time.time() - t0:.0f} s)")

    pairs = []
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            inter = (bits[ids[a]] & bits[ids[b]]).bit_count()
            pairs.append({"worlds": [ids[a], ids[b]], "shared": inter, "jaccard_distance": round(dist[a][b] + 0.0, 6)})
    wanted = set()
    for w in ids:
        near = sorted((x for x in ids if x != w), key=lambda x: (dist[index[w]][index[x]], x))[:NEAREST]
        wanted.update(tuple(sorted((w, x))) for x in near)
    for hub in HUBS:
        if hub in index:
            wanted.update(tuple(sorted((hub, x))) for x in ids if x != hub)
    gates = []
    for a, b in sorted(wanted):
        e = gateways.pair_entry(graph, (a, places[a], masks[a]), (b, places[b], masks[b]))
        gates.append({"worlds": e["worlds"], "shared": e["shared"], "gateway_count": e["gateway_count"],
                      "gateways": [{"name": g["name"], "rank": g["rank"], "in_world": g["in_world"]}
                                   for g in e["gateways"][:10]]})
    log(f"gateways for {len(gates)} pairs ({time.time() - t0:.0f} s)")

    for w in worlds:
        if w["id"] in pos:
            w["position"] = {"x": pos[w["id"]][0], "y": pos[w["id"]][1], "height": w["rank_median"]}
    inputs = {"yaml_sha256_lf": yaml_sha, "ranks": Path(args.ranks).name, "edges": Path(args.edges).name,
              "places": len(graph.names), "edges_count": graph.edges}
    catalogue = {"format": CATALOGUE, "source": "Mathlib docs/1000.yaml (1000+ theorems project), at the pin of "
                 "rank/mathlib.tsv", "inputs": inputs,
                 "counts": {"entries": len(entries), "formalised": len(forms), "statement_entries": len(stmts),
                            "worlds": len(worlds), "with_places": len(ids),
                            "unmapped_declarations": sum(len(w["unmapped"]) for w in worlds)},
                 "worlds": worlds}
    atlas = {"format": ATLAS, "inputs": inputs, "layout": {"method": "classical MDS (power iteration) of the "
             "Jaccard distance of world closures; height = median rank", **mds_info},
             "regions": [{"id": w["id"], "title": w["title"], "kind": w["kind"], "size": w["size"],
                          **({"position": w["position"], "dominant_area": w["dominant_area"],
                              "compass": w["compass"]} if "position" in w else {})} for w in worlds],
             "pairs": pairs, "gateways": gates}
    log(f"done in {time.time() - t0:.0f} s")
    return catalogue, atlas


def dump(doc) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=False) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--yaml", required=True)
    ap.add_argument("--ranks", required=True)
    ap.add_argument("--edges", required=True)
    ap.add_argument("--modules", required=True)
    ap.add_argument("--kinds", required=True)
    ap.add_argument("--keys", help="rank/mathlib-keys.tsv: name, hash, statement type (partial)")
    ap.add_argument("--compass", required=True)
    ap.add_argument("--scene", action="append", default=[], help="NAME=scene file")
    ap.add_argument("--statement", action="append", default=[], help="a Prop-valued definition as a statement world")
    ap.add_argument("--out-catalogue", required=True)
    ap.add_argument("--out-atlas", required=True)
    args = ap.parse_args(argv)
    catalogue, atlas = build(args)
    for path, doc in ((args.out_catalogue, catalogue), (args.out_atlas, atlas)):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(dump(doc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
