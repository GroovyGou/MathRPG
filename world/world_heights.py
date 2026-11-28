"""What height means on each layered world, measured against the whole of Mathlib (D1 of the 28.11 world audit).
Standard library only.

    py -3 world/world_heights.py measure     # topology/world-heights.json from the scenes and rank/mathlib*.tsv
    py -3 world/world_heights.py apply       # write each record into its page (scene `height` and the Height line)
    py -3 world/world_heights.py apply --dry-run

A layered world (world/topology.py) is drawn from a cone export (Export.lean): the top and every declaration it reaches
in at most `depth` steps of Lean's own dependencies, the constants a type or proof uses, instances and other plumbing
included (world/worlds.py DEPTH; a cone over the cap is cut shallower). The map then folds the plumbing away, so it
reaches fewer steps of places than `depth` (measured in world/aphorism_lab.py: a 6-step cone of places gives
Pythagoras rank 118, the 6-step export 54). A place at the cone's rim keeps
none of its own foundations, so the longest chain below a place counted inside the cone is shorter than the same
chain in all of Mathlib. The scene's heights are therefore ranks *inside the map*. This tool measures, per world,
the top's rank here and in Mathlib (rank/mathlib.tsv, `#math_rank`) and how many places of Mathlib the top stands
on (closure in rank/mathlib-edges.tsv, `#place_edges`), and writes the result into the page so the map says it
itself: the scene gets a `height` record and its Height info line states the numbers. The viewer's Map facts block
reads the record (web/world3d/renderer.js worldFacts).

`apply` rewrites an existing page only when the current template reproduces it byte for byte, so nothing else in the
page changes; world/worlds.py adds the same record when it builds a page from its cone.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORDS = ROOT / "topology/world-heights.json"
FORMAT = "mathrpg-heights/1"
NOT_PLACES = ("anchor", "bedrock", "axiom")


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def number(n: int) -> str:
    return f"{n:,}"


def height_line(rec: dict) -> str:
    """The world's Height info line: what its heights are, with its own numbers."""
    depth = rec["depth"]
    uses = ("one step" if depth == 1 else f"at most {depth} steps") +         " of Lean's own dependencies (instances and other plumbing count as steps; the map folds them away)"
    cut = (f"; the full cone of depth {rec['requested_depth']} was over {number(rec['cap'])} places, so it was cut to "
           f"depth {depth}") if rec.get("cut") else ""
    here, there = rec["top_rank"], rec["mathlib_rank"]
    if here == there:
        compare = f"Here the top's rank is {here}, the same as in all of Mathlib."
    else:
        compare = (f"So ranks here run lower than in all of Mathlib: the top stands at rank {here} here and at rank "
                   f"{there} in Mathlib.")
    tops, them = ("the top", "it") if rec["roots"] == 1 else (f"the world's {rec['roots']} results", "them")
    others = rec["shown"] - 1 - rec["shown_below_top"]
    why = ("they belong to the world's other results, or " if rec["roots"] > 1 else "")
    extra = (f" {number(others)} of the places drawn are not among the top's foundations in Mathlib's place table: "
             f"{why}the cone export reached them through uses that table does not count.") if others > 0 else ""
    return (f"Height: the rank inside this map, the longest chain of places below counted among the places drawn. "
            f"The map holds {tops} and every declaration reached from {them} in {uses}{cut}; a place at that rim keeps "
            f"none of its own foundations. {compare} In all of Mathlib the top stands on "
            f"{number(rec['mathlib_places'])} places; this map shows {number(rec['shown_below_top'])} of them.{extra}")


def apply(scene: dict, rec: dict) -> dict:
    """The scene with the record and its two info lines (Height; Left-right and depth) in place of the old Height line."""
    info = list(scene["style"]["info"])
    k = next((i for i, line in enumerate(info) if line.startswith("Height:")), None)
    if k is None:
        raise ValueError(f"{scene['root']}: no Height info line")
    old = info[k]
    # The old line also says what left-right and depth mean; that part becomes its own line (an applied page has it).
    info[k:k + 1] = [height_line(rec)] + ([old[old.index("Left-right:"):]] if "Left-right:" in old else [])
    out = dict(scene)
    out["style"] = dict(scene["style"], info=info)
    out["height"] = rec
    return out


def shown(scene: dict) -> int:
    return sum(1 for n in scene["nodes"] if n["role"] not in NOT_PLACES)


def below(scene: dict, graph, mask: bytearray) -> int:
    """Places of the scene, other than the top, that the top stands on in Mathlib."""
    top = scene["root"]
    return sum(1 for n in scene["nodes"] if n["role"] not in NOT_PLACES and n["name"] != top
               and n["name"] in graph.id and mask[graph.id[n["name"]]])


def worlds() -> list[tuple[str, Path, int, bool, int]]:
    """(id, page, cone depth, cut, roots) for every layered world the game shows (tools/world_audit.py worlds)."""
    audit = _module(ROOT / "tools/world_audit.py", "world_audit")
    manifest = json.loads((ROOT / "worlds/manifest.json").read_text(encoding="utf-8"))
    cones = {e["id"]: e for e in manifest["worlds"]}
    out = []
    for wid, kind, path in audit.worlds():
        if kind != "layered":
            continue
        e = cones.get(wid)
        if e is None or ROOT / e["scene"] != path:           # ivt: its committed page, from ivt-cone-d6.json (one root)
            e = {"depth": manifest["requestedDepth"], "cut": False, "roots": 1}
        out.append((wid, path, e["depth"], e["cut"], e["roots"]))
    return out


def measure() -> dict:
    gw = _module(ROOT / "world/gateways.py", "gateways")
    audit = _module(ROOT / "tools/world_audit.py", "world_audit")
    manifest = json.loads((ROOT / "worlds/manifest.json").read_text(encoding="utf-8"))
    graph = gw.Graph(ROOT / "rank/mathlib.tsv", ROOT / "rank/mathlib-edges.tsv")
    records, missing = {}, []
    for wid, path, depth, cut, roots in worlds():
        scene = audit.read_scene(path)
        top = scene["root"]
        if top not in graph.id:
            missing.append(wid)
            continue
        i = graph.id[top]
        mask = graph.closure([i])
        records[wid] = {"top": top, "depth": depth, "cut": cut, "requested_depth": manifest["requestedDepth"],
                        "cap": manifest["cap"], "top_rank": next(n["rank"] for n in scene["nodes"] if n["name"] == top),
                        "mathlib_rank": graph.rank[i], "mathlib_places": sum(mask) - 1, "roots": roots,
                        "shown": shown(scene), "shown_below_top": below(scene, graph, mask)}
    return {"format": FORMAT, "source": "rank/mathlib.tsv, rank/mathlib-edges.tsv; tools/world_audit.py worlds",
            "worlds": records, "not_in_mathlib_table": missing}


def page_bytes(template: str, scene: dict) -> bytes:
    literal = json.dumps(scene, ensure_ascii=False, separators=(",", ":"))
    return template.replace("/*SCENE*/null", literal.replace("</", "<\\/")).encode("utf-8")


def apply_pages(dry_run: bool = False) -> int:
    audit = _module(ROOT / "tools/world_audit.py", "world_audit")
    template = (ROOT / "world/topology_viewer.html").read_text(encoding="utf-8")
    records = json.loads(RECORDS.read_text(encoding="utf-8"))["worlds"]
    changed = same = refused = 0
    for wid, path, *_ in worlds():
        rec = records.get(wid)
        if rec is None or not path.exists():
            print(f"{wid}: {'no record' if rec is None else 'page missing'}")
            refused += 1
            continue
        old = path.read_bytes()
        scene = audit.embedded(old.decode("utf-8"))
        if scene["root"] != rec["top"]:
            print(f"{wid}: the page's top {scene['root']} is not the record's {rec['top']}: refused")
            refused += 1
            continue
        if page_bytes(template, scene) != old.replace(b"\r\n", b"\n"):
            print(f"{wid}: the current template does not reproduce this page byte for byte: refused")
            refused += 1
            continue
        new = apply(scene, rec)
        if new == scene:
            same += 1
            continue
        if not dry_run:
            path.write_bytes(page_bytes(template, new))
        changed += 1
    print(f"apply: {changed} pages {'would change' if dry_run else 'rewritten'}, {same} already current, {refused} refused")
    return 1 if refused else 0


def record_for(root: str) -> dict | None:
    """The stored record of the world whose top is `root` (world/worlds.py uses it when it builds a page)."""
    if not RECORDS.exists():
        return None
    for rec in json.loads(RECORDS.read_text(encoding="utf-8"))["worlds"].values():
        if rec["top"] == root:
            return rec
    return None


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["measure", "apply"])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.command == "measure":
        doc = measure()
        RECORDS.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        w = doc["worlds"].values()
        lower = sum(1 for r in w if r["top_rank"] < r["mathlib_rank"])
        print(f"measure: {len(doc['worlds'])} worlds, {lower} with the top lower here than in Mathlib, "
              f"not in the table: {doc['not_in_mathlib_table']}")
        return 0
    return apply_pages(a.dry_run)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
