"""World audit (28.11.2026): does every world tell the player the truth about its own data? Standard library only.

    py -3 tools/world_audit.py                 # every world: data checks, then the viewer's Map facts through Node
    py -3 tools/world_audit.py --no-node       # the Python checks only
    py -3 tools/world_audit.py --json out.json # also write every result as JSON
    py -3 tools/world_audit.py refresh-info    # rewrite the catalogue worlds' old Height info line (see below)

The worlds: the catalogue worlds of worlds/manifest.json (worlds/<id>-world-3d.html; git-ignored, made by
`python3 world/worlds.py scenes`), ivt and reciprocity (topology/*-world-3d.html), flt (topology/flt-world-3d.json) and
rh (topology/rh-world-3d.json), plus the atlas files (topology/catalogue.json, atlas-large.json, atlas.json).

What is checked, per world (each check is one category in the summary):
* structure  nodes and edges are well formed (indices in range, finite coordinates, unique names, one top);
* kind       how the file was made, recognised exactly as web/world3d/renderer.js groundKind() does, is the kind the
             world must have (layered: world/topology.py `scene`; ring: world/reciprocity.py `scene3d`; summit:
             world/summit_world.py);
* layout     the ground really is made the way the Map facts and the info lines say: layered y = 1.5 x rank,
             z = 0.6 x namespace index, x = evenly spaced slots inside each rank; ring discs on a ring of radius 70 in
             ladder order, a place's spot on its disc from the hash of its name, y = 0.45 x rank;
* counts     every number in the title, subtitle, legend, district labels and info lines against the nodes and edges;
* text       the info lines say nothing the generator contradicts (the layered worlds' old "Left-right and depth are
             layout only" line);
* catalogue  topology/catalogue.json, atlas-large.json and atlas.json against each other and against the scene;
* ranks      the scene's ranks against Mathlib's rank table where the scene is a cut of it (a data finding);
* mapfacts   (Node) the viewer's own worldFacts() rows and groundKind() for every world file, against the counts here;
* raids      (Node) every raid world of web/play/shell.js `raids` opens a scene through the atlas.

A finding is an `error` (what the player reads contradicts the data: fix the text or the viewer) or `data` (the data
itself differs from what the game means by a word; reported, never "fixed" here). Exit status 1 when there is an
error.

`refresh-info`: the catalogue worlds' pages are written by world/topology.py from their cone exports, which are not
kept (worlds/*.cone.json are git-ignored and large). When only the Height info line changed in topology.py, this
rewrites the embedded scene's line with world/topology.py's own text and template, and refuses to write a page whose
bytes would change anywhere else.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import re
import shutil
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GROUND_ROLES = {"bedrock", "axiom"}
OLD_HEIGHT = ("Height: the mathematical rank, the longest chain of places below. Left-right and depth are layout only: "
              "they mean nothing.")
REPORTS = {"reciprocity": ROOT / "rank/reciprocity.json", "flt": ROOT / "rank/reciprocity-flt.json"}
NUMBER = re.compile(r"\((\d[\d,]*)\)\s*$")


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def embedded(text: str) -> dict:
    match = re.search(r"^const S = (.+);\r?$", text, re.MULTILINE)
    if not match:
        raise ValueError("no `const S = {...};` line")
    return json.loads(match[1])


def read_scene(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    return json.loads(text) if path.suffix == ".json" else embedded(text)


def worlds() -> list[tuple[str, str, Path]]:
    """(id, expected kind, scene file) for every world the game can open."""
    out = [("ivt", "layered", ROOT / "topology/ivt-world-3d.html"),
           ("reciprocity", "ring", ROOT / "topology/reciprocity-world-3d.html"),
           ("flt", "ring", ROOT / "topology/flt-world-3d.json"),
           ("rh", "summit", ROOT / "topology/rh-world-3d.json")]
    manifest = json.loads((ROOT / "worlds/manifest.json").read_text(encoding="utf-8"))
    catalogue = json.loads((ROOT / "topology/catalogue.json").read_text(encoding="utf-8"))
    # A scene world of the catalogue (ivt, reciprocity) opens its committed scene (web/world3d/atlas.js uses
    # `source.file`), not the cone page worlds.py also writes for it, so that page is not one the game shows.
    scene_worlds = {w["id"] for w in catalogue["worlds"] if w["kind"] == "scene"}
    out += [(e["id"], "layered", ROOT / e["scene"]) for e in manifest["worlds"] if e["id"] not in scene_worlds]
    return out


class Audit:
    def __init__(self):
        self.checks = Counter()        # category -> checks run
        self.findings: list[dict] = []

    def check(self, category: str, world: str, ok: bool, message: str, severity: str = "error", code: str = "") -> bool:
        """`code` names a finding that is known and reported (world/test_world_audit.py KNOWN)."""
        self.checks[category] += 1
        if not ok:
            self.findings.append({"category": category, "world": world, "severity": severity, "message": message,
                                  "code": code or category})
        return ok

    def failed(self, category: str) -> int:
        return sum(1 for f in self.findings if f["category"] == category)


# ---------------------------------------------------------------- the kind, as renderer.js groundKind() decides it

def is_fact_place(node: dict) -> bool:
    return not node.get("gateway") and node.get("role") not in ("bedrock", "axiom", "anchor")


def ground_kind(scene: dict) -> str:
    if scene.get("format") == "mathrpg-summit/1":
        return "summit"
    places = [n for n in scene["nodes"] if is_fact_place(n)]
    if not places:
        return "unknown"
    if scene.get("style", {}).get("navigate") == "group" and any(
            n["role"] == "bridge" or re.fullmatch(r"d\d+", n["role"]) for n in places):
        return "ring"
    heads = sorted({n["name"].split(".")[0] for n in places})
    row = {h: round(i * 0.6 * 1000) / 1000 for i, h in enumerate(heads)}
    ok = all(abs(n["y"] - n["rank"] * 1.5) < 1e-6 and abs(n["z"] - row[n["name"].split(".")[0]]) < 1e-6
             for n in places)
    return "layered" if ok else "unknown"


# ---------------------------------------------------------------- per world

def structure(audit: Audit, wid: str, scene: dict) -> None:
    nodes, edges = scene.get("nodes") or [], scene.get("edges") or []
    audit.check("structure", wid, bool(nodes) and bool(edges), "no nodes or no edges")
    bad = [e for e in edges if not (0 <= e[0] < len(nodes) and 0 <= e[1] < len(nodes))]
    audit.check("structure", wid, not bad, f"{len(bad)} edges point outside the node list")
    finite = all(all(isinstance(n.get(k), (int, float)) and math.isfinite(n[k]) for k in ("x", "y", "z", "rank"))
                 for n in nodes)
    audit.check("structure", wid, finite, "a node without finite x, y, z or rank")
    names = Counter(n["name"] for n in nodes)
    dup = [n for n, c in names.items() if c > 1]
    audit.check("structure", wid, not dup, f"{len(dup)} names occur twice, e.g. {dup[:3]}")
    if "root" in scene and scene["root"] != "Reciprocity":
        root = [n for n in nodes if n["name"] == scene["root"]]
        audit.check("structure", wid, len(root) == 1 and root[0]["role"] == "top",
                    f"the root {scene['root']} is not one node with role top")
        if root:
            high = max((n for n in nodes if n["role"] not in GROUND_ROLES | {"anchor"}), key=lambda n: n["rank"])
            audit.check("structure", wid, root[0]["rank"] == high["rank"],
                        f"the place marked \"top of the cone\" ({root[0]['name']}, rank {root[0]['rank']}) is not the "
                        f"highest: {high['name']} has rank {high['rank']} (a world of several declarations; "
                        "world/worlds.py takes the first root that is a place as the top)", severity="data",
                        code="top-not-highest")


def layered(audit: Audit, wid: str, scene: dict) -> None:
    nodes = scene["nodes"]
    places = [n for n in nodes if n["role"] not in GROUND_ROLES]
    ground = [n for n in nodes if n["role"] in GROUND_ROLES]
    heads = sorted({n["name"].split(".")[0] for n in places})
    index = {h: i for i, h in enumerate(heads)}
    audit.check("layout", wid, all(n["y"] == n["rank"] * 1.5 for n in nodes), "height is not 1.5 x rank")
    audit.check("layout", wid, all(abs(n["z"] - round(index[n["name"].split(".")[0]] * 0.6, 3)) < 1e-9 for n in places),
                "depth is not 0.6 x the namespace's alphabetical index")
    audit.check("layout", wid, all(n["rank"] < 0 and n["z"] == 0 for n in ground), "Lean's ground is not below rank 0")
    layers = defaultdict(list)
    for n in places:
        layers[n["rank"]].append(n["x"])
    width = max(len(v) for v in layers.values())
    slots = all(sorted(xs) == [round((i + 0.5) * width / len(xs), 3) for i in range(len(xs))]
                for xs in layers.values())
    audit.check("layout", wid, slots, "left-right is not one evenly spaced slot per place inside each rank")
    audit.check("counts", wid, scene.get("places") == len(places),
                f"`places` is {scene.get('places')} but {len(places)} places are drawn (title, Key)")
    info = scene["style"].get("info", [])
    audit.check("text", wid, OLD_HEIGHT not in info,
                "info line says left-right and depth are layout only, but depth is the namespace row "
                "(world/topology.py scene: z = 0.6 x namespace index)")
    ground = next((line for line in info if line.startswith("Left-right:") or
                   (line.startswith("Height:") and "Left-right:" in line)), "")
    audit.check("text", wid, "namespace" in ground and "alphabetical" in ground,
                f"no info line says what depth is: {ground!r}")
    labels = scene["style"].get("labels") or []
    heads_count = Counter(n["name"].split(".")[0] for n in places)
    for label in labels:
        m = NUMBER.search(label["text"])
        if m:
            audit.check("counts", wid, int(m[1].replace(",", "")) == heads_count[label["district"]],
                        f"label {label['text']!r}: {heads_count[label['district']]} places in that namespace")


def ring(audit: Audit, wid: str, scene: dict, reciprocity) -> None:
    nodes, style = scene["nodes"], scene["style"]
    legend = [(role, text) for role, _, text in style["legend"] if re.fullmatch(r"d\d+", role)]
    labels = [text for _, text in legend]
    district = defaultdict(list)
    for n in nodes:
        m = re.fullmatch(r"(?:d|top)(\d+)", n["role"])
        if m:
            district[int(m[1])].append(n)
    places = [n for n in nodes if n["role"] != "anchor"]
    anchors = [n for n in nodes if n["role"] == "anchor"]
    audit.check("counts", wid, scene.get("places") == len(places),
                f"`places` is {scene.get('places')}: {len(places)} places and {len(anchors)} hidden district anchors "
                "(the viewer's Key counted `places` until 28.11; it now counts the places drawn)", severity="data",
                code="places-with-anchors")
    audit.check("layout", wid, all(abs(n["y"] - round(n["rank"] * 0.45, 2)) < 1e-9 for n in places),
                "height is not 0.45 x rank")
    wrong = 0
    for k, label in enumerate(labels):
        a = 2 * math.pi * k / len(labels)
        cx, cz = 70.0 * math.cos(a), 70.0 * math.sin(a)
        members = district[k]
        disc = 2 + 0.3 * math.sqrt(len(members))
        for n in members:
            t, r = 2 * math.pi * reciprocity._unit(n["name"], "a"), disc * math.sqrt(reciprocity._unit(n["name"], "r"))
            if abs(n["x"] - round(cx + r * math.cos(t), 2)) > 0.011 or abs(n["z"] - round(cz + r * math.sin(t), 2)) > 0.011:
                wrong += 1
        audit.check("counts", wid, all(n.get("group") == label for n in members),
                    f"district d{k} ({label}) has places of another group")
    audit.check("layout", wid, wrong == 0,
                f"{wrong} district places are not at their name's hash spot on a disc of the ring (ladder order)")
    bridges = [n for n in nodes if n["role"] == "bridge"]
    for text in style.get("labels") or []:
        m = NUMBER.search(text["text"])
        name = text["text"][:m.start()].strip() if m else None
        if m and name in labels:
            audit.check("counts", wid, int(m[1]) == len(district[labels.index(name)]),
                        f"label {text['text']!r}: the district has {len(district[labels.index(name)])} places")
    sub = style.get("subtitle", "")
    m = re.search(r"(\d+) district places, (\d+) bridges shown; (.+?) \| (.+?): (\d+) bridges", sub)
    if audit.check("counts", wid, bool(m), f"subtitle not understood: {sub!r}"):
        total = sum(len(v) for v in district.values())
        audit.check("counts", wid, int(m[1]) == total, f"subtitle says {m[1]} district places; {total} drawn")
        audit.check("counts", wid, int(m[2]) == len(bridges), f"subtitle says {m[2]} bridges; {len(bridges)} drawn")
        # The pair's count is over the whole library (world/reciprocity.py analyse: in or above both districts), so it
        # is checked against the measured report, not against the bridges drawn.
        report = json.loads(REPORTS[wid].read_text(encoding="utf-8"))
        focus = report.get("focus", {})
        audit.check("counts", wid, focus.get("pair") == f"{m[3]} | {m[4]}" and focus.get("bridges") == int(m[5]),
                    f"subtitle says {m[3]} | {m[4]}: {m[5]} bridges; {REPORTS[wid].name} says {focus.get('bridges')}")
        sizes = {row["district"]: row["places"] for row in report["districts"]}
        for k, label in enumerate(labels):
            if label in sizes:
                audit.check("counts", wid, sizes[label] == len(district[k]),
                            f"district {label}: {len(district[k])} drawn, {sizes[label]} in {REPORTS[wid].name}")
    info = style.get("info", [])
    mathlib_only = any("one Lean declaration of Mathlib that" in line for line in info)   # "of Mathlib or of the FLT project" is fine
    outside = [k for k, (_, text) in enumerate(legend) if text.startswith("FLT") or text == "Other FLT proof places"]
    audit.check("text", wid, not (mathlib_only and outside),
                f"info says every place is a declaration of Mathlib, but {len(outside)} districts are the FLT "
                "project's (world/reciprocity.py scene3d text)", code="ring-vertex-mathlib")
    if wid == "flt":
        audit.check("text", wid, "Reciprocity" not in style.get("title", ""),
                    f"the FLT world's title is {style.get('title')!r} (world/reciprocity.py scene3d writes one title "
                    "for both ring worlds)", code="flt-title")


def summit(audit: Audit, wid: str, scene: dict) -> None:
    nodes, style = scene["nodes"], scene["style"]
    places = [n for n in nodes if n["role"] not in GROUND_ROLES]
    sub = style.get("subtitle", "")
    m = re.search(r"(\d+) places from rank (\d+) to (\d+), (\d+) roads", sub)
    if audit.check("counts", wid, bool(m), f"subtitle not understood: {sub!r}"):
        floor, high = int(m[2]), int(m[3])
        shown = [n for n in places if floor <= n["rank"] <= high]
        audit.check("counts", wid, int(m[1]) == len(shown), f"subtitle: {m[1]} places from rank {floor}; {len(shown)}")
        audit.check("counts", wid, high == max(n["rank"] for n in places), "subtitle's highest rank")
        audit.check("counts", wid, int(m[4]) == len(scene["edges"]), f"subtitle: {m[4]} roads; {len(scene['edges'])}")
        below = [n for n in places if n["rank"] < floor and n["role"] not in ("chain", "top")]
        audit.check("counts", wid, not below, f"{len(below)} places below rank {floor} that are not on the chain")
        sizes = Counter((n["name"].split(".")[0] if "." in n["name"] else "(no namespace)") for n in shown)
        named = set()
        for role, _, text in style["legend"]:
            lm = NUMBER.search(text)
            if role.startswith("d") and lm:
                name = text[:lm.start()].strip()
                named.add(name)
                audit.check("counts", wid, int(lm[1]) == sizes[name], f"legend {text!r}: {sizes[name]} places")
            elif role == "other" and lm:
                rest = sum(c for d, c in sizes.items() if d not in named)
                audit.check("counts", wid, int(lm[1]) == rest, f"legend {text!r}: {rest} places")
        chain = [n for n in places if n["role"] == "chain"]
        lm = re.search(r"\((\d+) links shown, down to rank (\d+)\)", next(t for r, _, t in style["legend"] if r == "chain"))
        if audit.check("counts", wid, bool(lm), "chain legend not understood"):
            audit.check("counts", wid, int(lm[1]) == len(chain) and int(lm[2]) == min(n["rank"] for n in chain),
                        f"chain legend: {len(chain)} links, lowest rank {min(n['rank'] for n in chain)}")
            ranks = sorted(n["rank"] for n in chain + [n for n in places if n["role"] == "top"])
            audit.check("counts", wid, ranks == list(range(ranks[0], ranks[-1] + 1)),
                        "the chain does not hold one place per rank from its bottom to the top")
        for line in style.get("info", []):
            im = re.search(r"places of rank (\d+) or more", line)
            if im:
                audit.check("counts", wid, int(im[1]) == floor, f"info says rank {im[1]} or more; subtitle {floor}")
    audit.check("structure", wid, scene.get("places") == len(places),
                f"`places` is {scene.get('places')}; {len(places)} places drawn")


def ranks_against_mathlib(audit: Audit, rows: list[tuple[str, int, int]], scenes: dict[str, dict]) -> dict:
    """rows: (world, top's rank in the scene, its rank in Mathlib's rank table). A layered world is a cone export, so
    its ranks are chains inside the cone; that is fine as long as the map says so: the scene's `height` record
    (world/world_heights.py) must hold these two ranks and its Height line must be the one made from the record."""
    heights = _module(ROOT / "world/world_heights.py", "world_heights")
    lower = [(w, s, m) for w, s, m in rows if s < m]
    for w, s, m in rows:
        rec = scenes[w].get("height")
        if not audit.check("ranks", w, rec is not None,
                           f"the top stands at rank {s} here and {m} in Mathlib, but the map has no height record that "
                           "says its ranks are counted inside the cone (py -3 world/world_heights.py apply)"):
            continue
        audit.check("ranks", w, (rec["top_rank"], rec["mathlib_rank"]) == (s, m),
                    f"height record: ranks {rec['top_rank']}/{rec['mathlib_rank']}, measured {s}/{m}")
        audit.check("ranks", w, rec["shown"] == sum(1 for n in scenes[w]["nodes"] if n["role"] not in heights.NOT_PLACES),
                    "height record: shown places differ from the scene")
        audit.check("text", w, heights.height_line(rec) in scenes[w]["style"]["info"],
                    "the Height info line is not the one made from the height record")
    return {"worlds": len(rows), "lower": len(lower),
            "median_ratio": round(statistics.median(s / m for w, s, m in rows if m), 3) if rows else None}


def catalogue_checks(audit: Audit, scenes: dict[str, dict]) -> None:
    cat = json.loads((ROOT / "topology/catalogue.json").read_text(encoding="utf-8"))
    large = json.loads((ROOT / "topology/atlas-large.json").read_text(encoding="utf-8"))
    legacy = json.loads((ROOT / "topology/atlas.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "worlds/manifest.json").read_text(encoding="utf-8"))
    entries = {w["id"]: w for w in cat["worlds"]}
    regions = {r["id"]: r for r in large["regions"]}
    audit.check("catalogue", "atlas", set(entries) == set(regions), "catalogue and atlas-large list different worlds")
    with_places = {w["id"] for w in cat["worlds"] if w.get("places")}
    in_manifest = {e["id"] for e in manifest["worlds"]} | set(manifest["skipped"])
    audit.check("catalogue", "atlas", in_manifest == set(entries), "manifest (worlds and skipped) differs from the catalogue")
    for wid, w in entries.items():
        r = regions.get(wid)
        if r is None:
            continue
        for key, a, b in (("title", w["title"], r["title"]), ("kind", w["kind"], r["kind"]), ("size", w["size"], r["size"]),
                          ("dominant area", w.get("dominant_area"), r.get("dominant_area")),
                          ("compass", w.get("compass"), r.get("compass")), ("position", w.get("position"), r.get("position"))):
            audit.check("catalogue", wid, a == b, f"{key}: catalogue {a!r}, atlas-large {b!r}")
        audit.check("catalogue", wid, bool(w["title"].strip()), "empty title")
        if w.get("position"):
            audit.check("catalogue", wid, w["position"]["height"] == w["rank_median"],
                        f"atlas height {w['position']['height']} is not the median rank {w['rank_median']}")
            audit.check("catalogue", wid, w["dominant_area"] == w["composition"][0][0],
                        f"dominant area {w['dominant_area']} is not the largest composition entry {w['composition'][0]}")
        audit.check("catalogue", wid, bool(w.get("position")) == (wid in with_places) or w["kind"] == "statement",
                    "on the map without places, or places without a position")
        scene = scenes.get(wid)
        if scene is not None and w["kind"] != "scene":
            audit.check("catalogue", wid, scene["root"] in w["places"], f"scene top {scene['root']} is not a catalogue place")
            places = sum(1 for n in scene["nodes"] if n["role"] not in GROUND_ROLES)
            audit.check("catalogue", wid, places <= w["size"], f"scene shows {places} places, closure has {w['size']}")
    for wid in ("ivt", "reciprocity"):
        scene = scenes[wid]
        places = sum(1 for n in scene["nodes"] if is_fact_place(n))
        audit.check("catalogue", wid, entries[wid]["source"]["file"] == f"topology/{wid}-world-3d.html", "scene file")
        rec = legacy["environments"][0]["worlds"][wid]
        audit.check("catalogue", wid, rec["places"] == places, f"atlas.json says {rec['places']} places; {places} drawn")
    rh = scenes["rh"]
    rec = next(e["worlds"]["rh"] for e in legacy["environments"] if "rh" in e["worlds"])
    places = sum(1 for n in rh["nodes"] if is_fact_place(n))
    audit.check("catalogue", "rh", rec["places"] == places,
                f"atlas.json (gateways) read {rec['places']} places from rh's scene; the scene now draws {places} (the "
                "chain below the summit was added after the gateways were computed)", severity="data")
    flt = next(e["worlds"]["flt"] for e in legacy["environments"] if "flt" in e["worlds"])
    audit.check("catalogue", "flt", flt["source"].startswith("closure:") and
                any(n["name"] == flt["source"][len("closure:"):] for n in scenes["flt"]["nodes"]),
                f"atlas.json's flt source {flt['source']} is not a place of topology/flt-world-3d.json")


def mathlib_ranks(names: set[str]) -> dict[str, int]:
    out = {}
    path = ROOT / "rank/mathlib.tsv"
    if not path.exists():
        return out
    with path.open(encoding="utf-8") as f:
        for line in f:
            name, _, rest = line.partition("\t")
            if name in names:
                out[name] = int(rest.split("\t", 1)[0])
    return out


# ---------------------------------------------------------------- the viewer's own words (Node)

NODE = r'''
import { readFileSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { groundKind, worldFacts } from "./web/world3d/renderer.js";
import { World } from "./web/world3d/scene.js";
import { loadLegacyAtlas, loadAtlas } from "./web/world3d/atlas.js";
const files = JSON.parse(process.argv.at(-2)), maps = JSON.parse(process.argv.at(-1));
const scene = path => {
  const text = readFileSync(path, "utf8");
  return path.endsWith(".json") ? JSON.parse(text) : JSON.parse(text.match(/const S = ([^\r\n]+);/)[1]);
};
const out = { worlds: {}, raids: {} };
for (const [id, path] of files) {
  const s = scene(path), world = new World(s), rows = Object.fromEntries(worldFacts(world));
  out.worlds[id] = { kind: groundKind(s), places: rows.Places, rank: rows.Rank ?? null, roads: rows.Roads,
    layout: rows["Layout (classic)"], colour: rows.Colour, height: rows.Height };
}
globalThis.fetch = async url => {
  const path = fileURLToPath(url);
  if (!existsSync(path)) return { ok: false, status: 404 };
  return { ok: true, json: async () => JSON.parse(readFileSync(path, "utf8")), text: async () => readFileSync(path, "utf8") };
};
const atlas = await loadAtlas();
for (const id of maps) {
  const region = atlas.regions.get(id);
  const path = region?.source ? fileURLToPath(region.source) : null;
  let nodes = 0;
  if (path && existsSync(path)) nodes = scene(path).nodes.length;
  out.raids[id] = { region: Boolean(region), source: path ? path.replace(/\\/g, "/").split("/").slice(-2).join("/") : null, nodes };
}
console.log(JSON.stringify(out));
'''


def raid_maps() -> list[str]:
    text = (ROOT / "web/play/shell.js").read_text(encoding="utf-8")
    block = text[text.index("const raids"):]
    block = block[:block.index("\n};") + 3]
    return re.findall(r'\bmap:\s*"([^"]+)"', block)


def node_checks(audit: Audit, files: list[tuple[str, str, Path]], scenes: dict[str, dict]) -> dict | None:
    if not shutil.which("node"):
        audit.check("mapfacts", "-", False, "Node.js not found: Map facts not checked", severity="data")
        return None
    maps = raid_maps()
    listing = json.dumps([[wid, path.relative_to(ROOT).as_posix()] for wid, _, path in files if wid in scenes])
    command = ["node", "--input-type=module", "--eval", NODE, "--", listing, json.dumps(maps)]
    run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if not audit.check("mapfacts", "-", run.returncode == 0, f"Node failed: {run.stderr[-800:]}"):
        return None
    out = json.loads(run.stdout.strip().splitlines()[-1])
    kinds = {wid: kind for wid, kind, _ in files}
    for wid, row in out["worlds"].items():
        scene = scenes[wid]
        audit.check("mapfacts", wid, row["kind"] == kinds[wid], f"Map facts reads this world as {row['kind']!r}")
        places = [n for n in scene["nodes"] if is_fact_place(n)]
        ground = sum(1 for n in scene["nodes"] if n["role"] in GROUND_ROLES)
        want = f"{len(places):,} shown" + (f", and {ground:,} of Lean's ground below rank 0" if ground else "")
        audit.check("mapfacts", wid, row["places"] == want, f"Map facts Places {row['places']!r}, data {want!r}")
        want = f"{min(n['rank'] for n in places):,} to {max(n['rank'] for n in places):,}"
        audit.check("mapfacts", wid, row["rank"] == want, f"Map facts Rank {row['rank']!r}, data {want!r}")
        audit.check("mapfacts", wid, row["roads"].startswith(f"{len(scene['edges']):,},"),
                    f"Map facts Roads {row['roads']!r}, data {len(scene['edges'])}")
        audit.check("mapfacts", wid, "not recorded" not in row["layout"], f"Map facts layout: {row['layout']!r}")
        h = scene.get("height")
        if h:
            audit.check("mapfacts", wid, row["height"].startswith("The rank inside this map") and
                        f"{h['mathlib_rank']} in all of Mathlib" in row["height"] or
                        f"same in all of Mathlib" in row["height"], f"Map facts Height {row['height']!r}")
    for wid in maps:
        r = out["raids"].get(wid, {})
        audit.check("raids", wid, r.get("region") and r.get("nodes", 0) > 0,
                    f"the raid world {wid} opens no scene (atlas region {r.get('region')}, source {r.get('source')})")
    return out


# ---------------------------------------------------------------- run

def run(use_node: bool = True) -> dict:
    audit = Audit()
    reciprocity = _module(ROOT / "world/reciprocity.py", "reciprocity")
    files = worlds()
    scenes: dict[str, dict] = {}
    for wid, kind, path in files:
        if not audit.check("structure", wid, path.exists(),
                           f"{path.relative_to(ROOT).as_posix()} missing (python3 world/worlds.py scenes)"):
            continue
        scene = scenes[wid] = read_scene(path)
        structure(audit, wid, scene)
        audit.check("kind", wid, ground_kind(scene) == kind, f"recognised as {ground_kind(scene)!r}, made as {kind!r}")
        {"layered": layered, "summit": summit}.get(kind, lambda a, w, s: ring(a, w, s, reciprocity))(audit, wid, scene)
    catalogue_checks(audit, scenes)
    layered_ids = [wid for wid, kind, _ in files if kind == "layered" and wid in scenes]
    tops = {wid: scenes[wid]["root"] for wid in layered_ids}
    table = mathlib_ranks(set(tops.values()))
    rows = []
    for wid in layered_ids:
        top = tops[wid]
        if top in table:
            rows.append((wid, next(n["rank"] for n in scenes[wid]["nodes"] if n["name"] == top), table[top]))
    rank_summary = ranks_against_mathlib(audit, rows, scenes) if table else None
    node = node_checks(audit, files, scenes) if use_node else None
    return {"worlds": len(files), "opened": len(scenes), "checks": dict(audit.checks), "findings": audit.findings,
            "ranks": rank_summary, "node": node is not None}


def summary(result: dict) -> str:
    lines = [f"world audit: {result['opened']} of {result['worlds']} worlds opened", "",
             "| Category | Checks | Errors | Data findings |", "|---|---:|---:|---:|"]
    for cat in ("structure", "kind", "layout", "counts", "text", "catalogue", "ranks", "mapfacts", "raids"):
        if cat not in result["checks"]:
            continue
        errors = sum(1 for f in result["findings"] if f["category"] == cat and f["severity"] == "error")
        data = sum(1 for f in result["findings"] if f["category"] == cat and f["severity"] == "data")
        lines.append(f"| {cat} | {result['checks'][cat]} | {errors} | {data} |")
    by = defaultdict(list)
    for f in result["findings"]:
        by[(f["severity"], f["category"], f["code"] if f["code"] != f["category"] else
            re.sub(r"\d[\d,.]*", "N", f["message"]))].append(f)
    lines.append("")
    for (severity, cat, _), group in sorted(by.items()):
        ids = ", ".join(f["world"] for f in group[:6]) + (f" and {len(group) - 6} more" if len(group) > 6 else "")
        lines.append(f"{severity} [{cat}] {len(group)} world(s) ({ids}): {group[0]['message']}")
    if result.get("ranks"):
        r = result["ranks"]
        lines.append(f"ranks: {r['lower']} of {r['worlds']} layered worlds show their top lower than its Mathlib rank "
                     f"(median scene/Mathlib ratio {r['median_ratio']}); each map says so in its Height line")
    errors = sum(1 for f in result["findings"] if f["severity"] == "error")
    lines.append(f"errors: {errors}")
    return "\n".join(lines)


def refresh_info(dry_run: bool = False) -> int:
    """Rewrite the catalogue pages' old Height line with world/topology.py's text, changing nothing else."""
    topology = _module(ROOT / "world/topology.py", "topology")
    template = (ROOT / "world/topology_viewer.html").read_text(encoding="utf-8")
    new = next(line for line in topology.INFO_WITH_BEDROCK if line.startswith("Height:"))
    if new == OLD_HEIGHT:
        print("world/topology.py still has the old Height line: nothing to do")
        return 1
    manifest = json.loads((ROOT / "worlds/manifest.json").read_text(encoding="utf-8"))
    changed = same = refused = 0
    for e in manifest["worlds"]:
        path = ROOT / e["scene"]
        if not path.exists():
            print(f"{e['id']}: {e['scene']} missing")
            refused += 1
            continue
        old_bytes = path.read_bytes()
        scene = embedded(old_bytes.decode("utf-8"))
        info = scene["style"]["info"]
        if new in info:
            same += 1
            continue
        if [new if line == OLD_HEIGHT else line for line in info] != topology.INFO_WITH_BEDROCK:
            print(f"{e['id']}: its info lines differ from world/topology.py beyond the Height line: refused")
            refused += 1
            continue
        def page(data):
            literal = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            return template.replace("/*SCENE*/null", literal.replace("</", "<\\/")).encode("utf-8")
        if page(scene) != old_bytes.replace(b"\r\n", b"\n"):
            print(f"{e['id']}: the current template does not reproduce this page byte for byte: refused")
            refused += 1
            continue
        scene["style"]["info"] = [new if line == OLD_HEIGHT else line for line in info]
        out = page(scene)
        expected = old_bytes.replace(b"\r\n", b"\n").replace(json.dumps(OLD_HEIGHT, ensure_ascii=False).encode(),
                                                             json.dumps(new, ensure_ascii=False).encode(), 1)
        if out != expected:
            print(f"{e['id']}: the new page differs elsewhere than the Height line: refused")
            refused += 1
            continue
        if not dry_run:
            path.write_bytes(out)
        changed += 1
    print(f"refresh-info: {changed} pages {'would change' if dry_run else 'rewritten'} (only the Height line), "
          f"{same} already current, {refused} refused")
    return 1 if refused else 0


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", nargs="?", default="check", choices=["check", "refresh-info"])
    ap.add_argument("--no-node", action="store_true", help="skip the checks that run the viewer's code in Node")
    ap.add_argument("--json", type=Path, help="write the full result as JSON")
    ap.add_argument("--dry-run", action="store_true", help="refresh-info: report, write nothing")
    args = ap.parse_args(argv)
    if args.command == "refresh-info":
        return refresh_info(args.dry_run)
    result = run(use_node=not args.no_node)
    print(summary(result))
    if args.json:
        args.json.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return 1 if any(f["severity"] == "error" for f in result["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
