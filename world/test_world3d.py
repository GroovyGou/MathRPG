"""Export and fixture checks for the WebGL2 world. Run with py -3 -I world/test_world3d.py."""

import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
VECTORS = ROOT / "web/world3d/test_vectors_world3d.json"
MATHLIB = [ROOT / "rank" / name for name in ("mathlib-edges.tsv", "mathlib.tsv", "mathlib-modules.tsv")]
# The committed IVT and Reciprocity scenes and their layout frames are still rank rule v1 (rank/RULES.md): the
# IVT cone ivt-cone-d6.json holds List.TFAE.out, a place under rule v2. Regenerate them with rule v1 until the
# frames and this file's vectors are rebuilt.
RULE_V1 = {**os.environ, "MATHRPG_RANK_RULE": "v1"}


def embedded(path):
    text = path.read_text(encoding="utf-8")
    return json.loads(re.search(r"^const S = (.+);$", text, re.MULTILINE)[1])


class SceneExports(unittest.TestCase):
    def compare(self, generator, inputs, folder, additional=()):
        html, data = folder / "scene.html", folder / "scene.json"
        command = [sys.executable, "-I", "-B", str(ROOT / "world" / generator),
                   *map(str, inputs), str(html), *map(str, additional), "--json", str(data)]
        run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env=RULE_V1)
        self.assertEqual(run.returncode, 0, run.stderr or run.stdout)
        exported = json.loads(data.read_text(encoding="utf-8"))
        # Comparing canonical encodings keeps large assertion failures small and detects type changes.
        self.assertTrue(json.dumps(exported, sort_keys=True) == json.dumps(embedded(html), sort_keys=True))
        self.assertTrue(exported["nodes"])
        self.assertTrue(exported["edges"])
        return exported

    def test_ivt_export_equals_embedded(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            data = self.compare("topology.py", [ROOT / "ivt-cone-d6.json"], Path(tmp))
            # Digests of the JSON and HTML fixtures from the pre-metric generator (28.11: the Height line says that
            # ranks are counted inside the cone, with the IVT's numbers from topology/world-heights.json, and a
            # second line says what left-right and depth are; the bytes are otherwise those of the earlier digests).
            # 28.11 evening: rank rule v2 measured the IVT's closure in Mathlib again (981 -> 1,011 places in its
            # height record and Height line); the scene itself is regenerated with rule v1 (RULE_V1 above).
            for filename, digest in [
                ("scene.json", "24f5e174e142df066e7ce98d2c312c8d1bcbb730713aa1ec1ab03297fde106b9"),
                ("scene.html", "e8f324bd995b12bf08296331050c286620b7104cdc3b93a267829fc1ef1e50ca"),
            ]:
                # LF as git stores it: on Windows the generator writes CRLF
                raw = (Path(tmp) / filename).read_bytes().replace(b"\r\n", b"\n")
                self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            self.assertEqual(data, self.without_layouts(embedded(ROOT / "topology/ivt-world-3d.html")))

    @staticmethod
    def without_layouts(data):
        data.pop("layouts", None)
        data.pop("compass", None)
        data["style"].pop("labels", None)  # IVT only adds its namespace labels when a layout is requested
        data.pop("composition", None)
        for node in data["nodes"]:
            node.pop("composition", None)
        return data

    def test_ivt_layout_export_matches_committed_scene(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            flags = ["--metric", "topology/ivt-metric.json"]
            for name in ("polar", "aligned", "residual", "compass"):
                flags.extend(("--layout", f"{name}=topology/ivt-layout-{name}.json"))
            folder = Path(tmp)
            self.compare("topology.py", [ROOT / "ivt-cone-d6.json"], folder, flags)
            raw = (folder / "scene.html").read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(raw).hexdigest(),
                             "26f021715de3eb4fbde1c990678a675bce545e6e0e2cde0d51344df7751c0c4c")
            data = self.compare("topology.py", [ROOT / "ivt-cone-d6.json"], folder,
                                [*flags, "--composition", "topology/ivt-composition.json"])
            self.assertEqual(data, embedded(ROOT / "topology/ivt-world-3d.html"))

    def test_committed_composition_matches_every_source_count(self):
        compass = json.loads((ROOT / "world/data/compass.json").read_bytes())
        fixtures = json.loads(VECTORS.read_bytes())["composition"]["worlds"]
        for world, vector in fixtures.items():
            with self.subTest(world=world):
                scene = embedded(ROOT / "topology" / f"{world}-world-3d.html")
                raw = (ROOT / "topology" / f"{world}-composition.json").read_bytes().replace(b"\r\n", b"\n")
                source = json.loads(raw)
                composition = scene["composition"]
                self.assertEqual(composition["sha256"], hashlib.sha256(raw).hexdigest())
                self.assertEqual(composition["corners"], [corner["name"] for corner in source["corners"]])
                self.assertEqual(composition["worldClosure"], source["world_closure"])
                self.assertEqual(composition["areas"], [
                    [area, compass["angle"][compass["group"].get(area, "other")]] for area in source["areas"]
                ])
                places = {n["name"]: n["composition"] for n in scene["nodes"] if "composition" in n}
                self.assertEqual(len(places), len(source["places"]))
                for place in source["places"]:
                    counts = places[place["name"]]
                    self.assertEqual(counts, [place["size"], source["areas"].index(place["dominant"]),
                                             place["areas"], place["other"], place["corner_overlap"]])
                    self.assertEqual(sum(count for _, count in counts[2]) + counts[3], counts[0])
                size, _, areas, other, overlaps = places[vector["place"]]
                self.assertEqual([size, sorted([n for _, n in areas] + ([other] if other else []), reverse=True), overlaps],
                                 [vector["size"], vector["shares"], vector["overlaps"]])

    def test_layout_flag_order_does_not_change_the_bytes(self):
        """Integration fix: the scene lists layouts in the viewer's order, whatever the flag order."""
        outputs = []
        for names in (("aligned", "compass", "residual", "polar"), ("polar", "residual", "compass", "aligned")):
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                flags = ["--metric", "topology/ivt-metric.json"]
                for name in names:
                    flags.extend(("--layout", f"{name}=topology/ivt-layout-{name}.json"))
                html = Path(tmp) / "scene.html"
                run = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "world" / "topology.py"),
                                      str(ROOT / "ivt-cone-d6.json"), str(html), *flags],
                                     cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env=RULE_V1)
                self.assertEqual(run.returncode, 0, run.stderr)
                outputs.append(html.read_bytes())
        self.assertEqual(outputs[0], outputs[1])

    def test_committed_layout_coverage_and_district_medoids(self):
        compass = json.loads((ROOT / "world/data/compass.json").read_bytes())
        for world in ("ivt", "reciprocity"):
            scene = embedded(ROOT / "topology" / f"{world}-world-3d.html")
            self.assertEqual(scene["compass"], [[area, compass["angle"][area]] for area in compass["order"]])
            self.assertEqual(set(scene["layouts"]), {"metric", "aligned", "compass", "residual", "polar"})
            nodes = scene["nodes"]
            groups = {}
            for i, node in enumerate(nodes):
                if node["role"] in ("anchor", "axiom", "bedrock"):
                    continue
                group = node["name"].split(".")[0] if world == "ivt" else node["group"]
                groups.setdefault(group, []).append(i)
            if world == "reciprocity":
                groups.pop("bridge", None)
            labels = scene["style"]["labels"]
            self.assertCountEqual([label["district"] for label in labels], groups.keys())
            for name in ("classic", *scene["layouts"]):
                with self.subTest(world=world, layout=name):
                    self.check_medoids(nodes, groups, labels, scene["layouts"].get(name))
            for name, record in scene["layouts"].items():
                with self.subTest(world=world, layout=name):
                    suffix = "metric" if name == "metric" else f"layout-{name}"
                    source = ROOT / "topology" / f"{world}-{suffix}.json"
                    raw = source.read_bytes().replace(b"\r\n", b"\n")
                    layout = json.loads(raw)
                    self.assertEqual(record["file"], f"topology/{world}-{suffix}.json")
                    self.assertEqual(record["sha256"], hashlib.sha256(raw).hexdigest())
                    self.assertEqual(record["method"], layout["method"])
                    self.assertEqual(record["measures"], layout["measures"])
                    self.assertEqual(len(record["positions"]), 2 * len(nodes))
                    for i, node in enumerate(nodes):
                        point = record["positions"][2 * i:2 * i + 2]
                        self.assertNotIn("mx", node)
                        self.assertNotIn("mz", node)
                        if node["role"] in ("axiom", "bedrock"):
                            self.assertEqual(point, [None, None])
                        elif node["role"] != "anchor":
                            original = layout["places"][node["name"]]
                            self.assertEqual(point, [round(value, 3) for value in original])

    def check_medoids(self, nodes, groups, labels, record):
        if record:
            source = json.loads((ROOT / record["file"]).read_bytes())["places"]
            medoids = record["medoids"]
            self.assertEqual(len(medoids), len(labels))
        else:
            source = {}
            medoids = [label["medoid"] for label in labels]
        for label, medoid in zip(labels, medoids):
            ids = groups[label["district"]]
            self.assertEqual(label["districtSize"], len(ids))
            self.assertIn(medoid, ids)
            ordered = sorted(ids, key=lambda i: (nodes[i]["rank"], nodes[i]["name"]))
            candidates = [ordered[k * len(ids) // min(len(ids), 400)] for k in range(min(len(ids), 400))]
            coordinates = {i: source.get(nodes[i]["name"], (nodes[i]["x"], nodes[i]["z"])) for i in ids}
            expected = min(candidates, key=lambda i: math.fsum(math.dist(coordinates[i], point)
                                                               for point in coordinates.values()))
            self.assertEqual(medoid, expected)
            anchor = label.get("anchor")
            if not record:
                for axis in "xyz":
                    self.assertEqual(label[axis], nodes[medoid][axis])
                    if anchor is not None:
                        self.assertEqual(nodes[anchor][axis], nodes[medoid][axis])
            elif anchor is not None:
                self.assertEqual(record["positions"][2 * anchor:2 * anchor + 2],
                                 record["positions"][2 * medoid:2 * medoid + 2])

    def test_medoid_fixture_uses_euclidean_distance_and_rank_then_name(self):
        spec = importlib.util.spec_from_file_location("topology", ROOT / "world" / "topology.py")
        topology = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(topology)
        nodes = [{"name": name, "rank": rank} for name, rank in [("b", 1), ("a", 1), ("z", 0), ("d", 2), ("e", 3)]]
        points = [(0, 0), (0, 0), (0, 0), (4, 0), (15, 0)]
        # The score at 0 is 19, at 4 it is 23, and at 15 it is 56. Squared distances would pick 4.
        self.assertEqual(topology.district_medoid([4, 1, 3, 0, 2], nodes, points), 2)
        self.assertEqual(topology.district_medoid([4, 3, 0, 1], nodes, points), 1)

    def test_reciprocity_export_equals_embedded_on_small_input(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            folder = Path(tmp)
            edges, ranks, modules = (folder / name for name in ("edges.tsv", "ranks.tsv", "modules.tsv"))
            edges.write_text("c\ta\tb\na\tg\nb\tg\ng\n", encoding="utf-8")
            ranks.write_text("c\t2\na\t1\nb\t1\ng\t0\n", encoding="utf-8")
            modules.write_text("a\tMathlib.NumberTheory.LegendreSymbol.Test\n"
                               "b\tMathlib.NumberTheory.ModularForms.Test\n", encoding="utf-8")
            report = folder / "report.json"
            scene = self.compare("reciprocity.py", [edges, ranks, modules], folder, additional=[report])
            self.assertEqual(scene["style"]["navigate"], "group")
            self.assertNotIn("nodes", json.loads(report.read_text(encoding="utf-8")))

    def test_reciprocity_html_without_layout_is_byte_identical(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            folder = Path(tmp)
            fixture = ROOT / "world/fixtures/kinds"
            self.compare("reciprocity.py", [fixture / f"{name}.tsv" for name in ("edges", "ranks", "modules")], folder)
            raw = (folder / "scene.html").read_bytes().replace(b"\r\n", b"\n")
            # Baseline for the committed kinds fixture, exported without flags.
            self.assertEqual(hashlib.sha256(raw).hexdigest(),
                             "dfc6fefed92dc74c659140f0261f6fbe0c47747f8f888f37f65a646da49bcc9c")

    @staticmethod
    def ledger(folder, entries):
        """A small trust ledger in world/trust.py's format: name -> (assumed, first_assumption or None)."""
        led = {}
        for name, (assumed, first) in entries.items():
            e = {"kernel": "not rechecked", "assumed": assumed,
                 "reason": f"stands on {first} (1 step down), which rests on sorry" if assumed else "no axioms"}
            if assumed:
                e.update(first_assumption=first, steps=1)
            led[name] = e
        path = folder / "trust.json"
        path.write_text(json.dumps({"world": "test", "assumed": sum(a for a, _ in entries.values()), "sources": 1,
                                    "land": 0, "kernel": {}, "ledger": led}), encoding="utf-8")
        return path

    def test_ivt_export_carries_the_trust_ledger(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            folder = Path(tmp)
            plain = self.without_layouts(embedded(ROOT / "topology/ivt-world-3d.html"))
            places = [n["name"] for n in plain["nodes"] if n["role"] not in ("bedrock", "axiom")]
            top, clean = plain["root"], next(n for n in places if n != plain["root"])
            trust = self.ledger(folder, {top: (True, clean), clean: (False, None)})
            data = self.compare("topology.py", [ROOT / "ivt-cone-d6.json"], folder, additional=["--trust", trust])
            by = {n["name"]: n for n in data["nodes"]}
            self.assertIs(by[top]["assumed"], True)
            self.assertEqual(by[top]["ledger"]["first_assumption"], clean)
            self.assertEqual(by[top]["ledger"]["kernel"], "not rechecked")
            self.assertNotIn("assumed", by[clean])
            self.assertEqual(by[clean]["ledger"], {"kernel": "not rechecked", "reason": "no axioms"})
            self.assertEqual(sum("ledger" in n for n in data["nodes"]), 2)
            # apart from the two annotated places the scene is the plain one
            for n in data["nodes"]:
                n.pop("ledger", None)
                n.pop("assumed", None)
            self.assertEqual(data, plain)

    def test_reciprocity_export_carries_the_trust_ledger(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            folder = Path(tmp)
            edges, ranks, modules = (folder / name for name in ("edges.tsv", "ranks.tsv", "modules.tsv"))
            edges.write_text("c\ta\tb\na\tg\nb\tg\ng\n", encoding="utf-8")
            ranks.write_text("c\t2\na\t1\nb\t1\ng\t0\n", encoding="utf-8")
            modules.write_text("a\tMathlib.NumberTheory.LegendreSymbol.Test\n"
                               "b\tMathlib.NumberTheory.ModularForms.Test\n", encoding="utf-8")
            trust = self.ledger(folder, {"c": (True, "a"), "a": (True, "a"), "b": (False, None)})
            report = folder / "report.json"
            scene = self.compare("reciprocity.py", [edges, ranks, modules], folder,
                                 additional=[report, "--trust", trust])
            by = {n["name"]: n for n in scene["nodes"]}
            self.assertIs(by["a"]["assumed"], True)
            self.assertIs(by["c"]["assumed"], True)                 # the bridge over both districts
            self.assertNotIn("assumed", by["b"])
            self.assertEqual(by["b"]["ledger"]["reason"], "no axioms")
            summary = json.loads(report.read_text(encoding="utf-8"))["trust"]
            self.assertEqual((summary["assumed"], summary["annotated"], summary["assumed_shown"]), (2, 3, 2))

    @unittest.skipUnless(all(path.exists() for path in MATHLIB), "full Mathlib TSV inputs unavailable")
    def test_full_reciprocity_export_equals_embedded(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            data = self.compare("reciprocity.py", MATHLIB, Path(tmp))
            self.assertEqual(data["root"], "Reciprocity")


class Vectors(unittest.TestCase):
    def test_large_atlas_replays_generated_scenes(self):
        fixture = json.loads(VECTORS.read_text(encoding="utf-8"))["largeAtlas"]
        spec = importlib.util.spec_from_file_location("worlds", ROOT / "world/worlds.py")
        worlds = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(worlds)
        manifest = json.loads((ROOT / "worlds/manifest.json").read_text(encoding="utf-8"))
        entries = [entry for entry in manifest["worlds"] if entry["id"] in fixture["fixtureRoots"]]
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            base = Path(tmp)
            out = base / "worlds"
            out.mkdir()
            worlds.write_json(out / "manifest.json", {**manifest, "worlds": entries})
            # Small synthetic cones exercise the real scene exporter. Only the roots and the
            # route's gateway names come from the catalogue. The dependencies are fixtures.
            for entry in entries:
                root = fixture["fixtureRoots"][entry["id"]]
                declarations = [
                    {"name": root, "kind": "definition" if entry["id"].startswith("statement:") else "theorem",
                     "depsInCone": ["Fixture.base"]},
                    {"name": "Fixture.base", "kind": "theorem", "depsInCone": []},
                ]
                worlds.write_json(base / entry["file"], {
                    "root": root, "roots": [root], "lean": "fixture", "depth": 6, "declarations": declarations,
                })
            with patch.multiple(worlds, ROOT=base, OUT=out):
                self.assertEqual(worlds.main(["scenes", "--catalogue", str(ROOT / "topology/catalogue.json")]), 0)
            runner = """
import { existsSync, readFileSync } from 'node:fs';
import { basename, join } from 'node:path';
import { loadAtlas, loadLegacyAtlas } from './web/world3d/atlas.js';
import { checkAtlasVectors, checkLargeAtlasVectors } from './web/world3d/renderer.js';
import { loadScene } from './web/world3d/scene.js';
globalThis.fetch = async url => {
  const local = join(process.argv[1], basename(url.pathname));
  const use = url.pathname.endsWith('-world-3d.html') && existsSync(local) ? local : url;
  if (use === url && !existsSync(use)) return {ok: false, status: 404};
  return {ok: true, json: () => JSON.parse(readFileSync(use, 'utf8')), text: () => readFileSync(use, 'utf8')};
};
const vectors = JSON.parse(readFileSync('web/world3d/test_vectors_world3d.json', 'utf8'));
const atlas = await loadAtlas();
const legacy = await loadLegacyAtlas();
const scenes = new Map();
for (const id of ['ivt', 'reciprocity']) scenes.set(id, await loadScene(id));
let checks = 0;
function check(assertion, label) {
  if (!assertion) throw new Error(label);
  checks++;
}
checkAtlasVectors(legacy, vectors.atlas, scenes, check);
const replay = await checkLargeAtlasVectors(atlas, vectors.largeAtlas, check, id => atlas.cache.get(id));
console.log(`Atlas self-test replay passed (${checks} checks; ${vectors.largeAtlas.replayFrames} frames, ` +
  `${replay.ms.toFixed(2)} ms CPU, max ${replay.peak} instances)`);
"""
            command = ["node", "--experimental-default-type=module", "--input-type=module", "-e", runner, str(out)]
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            if result.returncode and "bad option: --experimental-default-type" in result.stderr:
                command.remove("--experimental-default-type=module")     # Node 24 removed it (integration fix)
                result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            print(result.stdout.strip())

    def test_atlas_roads_survive_loaded_previews(self):
        if len(list((ROOT / "worlds").glob("*-world-3d.html"))) < 200:
            self.skipTest("the world pages are not built in this copy (git ignores them; the public copy ships them)")
        # 28.11: zooming in on the real atlas made roads vanish. The preview points of the nearby worlds shared one
        # bounded heap with the roads and, being nearer the middle of the view, pushed them out (Pythagorean theorem,
        # zoom x4: 83 of 289 roads kept). Now every road and world in view stays, with the real scenes as previews.
        runner = """
import { existsSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { AtlasFrame, loadAtlas } from './web/world3d/atlas.js';
import { atlasImpostors } from './web/world3d/scene.js';
globalThis.fetch = async url => {
  const path = fileURLToPath(url);
  if (!existsSync(path)) return {ok: false, status: 404};
  return {ok: true, json: async () => JSON.parse(readFileSync(path, 'utf8')), text: async () => readFileSync(path, 'utf8')};
};
const atlas = await loadAtlas();
const frame = new AtlasFrame(atlas), all = new AtlasFrame(atlas, 1 << 16, 0);
const [width, height] = [1280, 640], fit = Math.min(width / frame.mapWidth, height / frame.mapHeight);
const previews = new Map();
let checked = 0, withPoints = 0;
for (const id of ['Q11518', 'reciprocity', 'ivt']) {
  const centre = frame.byId.get(id);
  for (const zoom of [2, 4, 8, 16, 32]) {
    const scale = fit * zoom;
    for (let pass = 0; pass < 3; pass++) {
      frame.update(width, height, centre.x, centre.y, scale, previews);
      for (const item of frame.nearby) {
        if (!item || previews.has(item.region.id)) continue;
        const preview = atlasImpostors(await atlas.cache.get(item.region.id));
        for (const point of [...preview.districts, ...preview.places]) point.owner = item;
        previews.set(item.region.id, preview);
      }
    }
    frame.update(width, height, centre.x, centre.y, scale, previews);
    all.update(width, height, centre.x, centre.y, scale, previews);
    const kept = frame.items.slice(0, frame.count), expected = all.items.slice(0, all.count);
    const count = (items, key) => items.filter(item => item[key]).length;
    const points = kept.filter(item => item.owner).length;
    if (count(kept, 'road') !== count(expected, 'road') || count(kept, 'region') !== count(expected, 'region')) {
      throw new Error(`${id} at zoom ${zoom}: kept ${count(kept, 'road')} of ${count(expected, 'road')} roads, ` +
        `${count(kept, 'region')} of ${count(expected, 'region')} worlds, with ${points} preview points`);
    }
    if (points > frame.pointBudget) throw new Error(`${id} at zoom ${zoom}: ${points} preview points`);
    if (points) withPoints++;
    checked++;
  }
}
if (!withPoints) throw new Error('no view had preview points; the check would prove nothing');
console.log(`Atlas roads with real previews: ${checked} views, ${withPoints} with preview points, every road kept`);
"""
        command = ["node", "--experimental-default-type=module", "--input-type=module", "-e", runner]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if result.returncode and "bad option: --experimental-default-type" in result.stderr:
            command.remove("--experimental-default-type=module")
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        print(result.stdout.strip())

    def test_every_raid_map_world_opens_a_scene(self):
        # 28.11: #/world/flt?raid=1 said "This catalogue world has no mapped places": atlas.json measures flt from a
        # closure (`closure:PNat.pow_add_pow_ne_pow`), so its region had no scene. Every world the shell's raid
        # registry puts a raid on (`map` in web/play/shell.js `raids`) must open a scene through the atlas.
        shell = (ROOT / "web/play/shell.js").read_text(encoding="utf-8")
        block = shell[shell.index("const raids"):]
        maps = re.findall(r'\bmap:\s*"([^"]+)"', block[:block.index("\n};")])
        self.assertEqual(sorted(maps), ["flt", "rh"])
        runner = """
import { existsSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { closureScenes, loadAtlas } from './web/world3d/atlas.js';
import { World } from './web/world3d/scene.js';
globalThis.fetch = async url => {
  const path = fileURLToPath(url);
  if (!existsSync(path)) return {ok: false, status: 404};
  return {ok: true, json: async () => JSON.parse(readFileSync(path, 'utf8')), text: async () => readFileSync(path, 'utf8')};
};
const atlas = await loadAtlas();
const out = {};
for (const id of JSON.parse(process.argv[1])) {
  const region = atlas.regions.get(id);
  if (!region?.source) throw new Error(`${id}: no scene`);
  const scene = await atlas.cache.get(id);
  const world = new World(scene);
  out[id] = { file: fileURLToPath(region.source).replace(/\\\\/g, '/').split('/').slice(-2).join('/'),
    nodes: world.nodes.length, roads: world.roads.length };
}
out.closureScenes = Object.fromEntries(closureScenes);
console.log(JSON.stringify(out));
"""
        command = ["node", "--experimental-default-type=module", "--input-type=module", "-e", runner, json.dumps(maps)]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if result.returncode and "bad option: --experimental-default-type" in result.stderr:
            command.remove("--experimental-default-type=module")
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        out = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(out["flt"]["file"], "topology/flt-world-3d.json")
        self.assertEqual(out["rh"]["file"], "topology/rh-world-3d.json")
        for world in maps:
            self.assertGreater(out[world]["nodes"], 1000, world)
            self.assertGreater(out[world]["roads"], 1000, world)
        # The scene stands in only for a world measured from a closure, and the closure's top is one of its places:
        # the atlas numbers (places, ranks, gateways) stay those world/gateways.py computed from that closure.
        atlas = json.loads((ROOT / "topology/atlas.json").read_text(encoding="utf-8"))
        sources = {world: record["source"] for env in atlas["environments"] for world, record in env["worlds"].items()}
        for world, file in out["closureScenes"].items():
            self.assertTrue(sources[world].startswith("closure:"), world)
            names = {node["name"] for node in json.loads((ROOT / file).read_text(encoding="utf-8"))["nodes"]}
            self.assertIn(sources[world][len("closure:"):], names)

    def test_atlas_fixture_uses_committed_worlds_and_gateways(self):
        fixture = json.loads(VECTORS.read_text(encoding="utf-8"))["atlas"]
        atlas = json.loads((ROOT / "topology/atlas.json").read_text(encoding="utf-8"))
        main, flt, rh = atlas["environments"]          # rh: the Riemann hypothesis summit
        worlds = main["worlds"] | {"flt": flt["worlds"]["flt"], "rh": rh["worlds"]["rh"]}
        for world, rank, size, _ in fixture["regions"]:
            self.assertEqual((rank, size), (worlds[world]["median_rank"], worlds[world]["places"]))
        pairs = {tuple(pair["worlds"]): pair for pair in rh["pairs"] + flt["pairs"] + main["pairs"]}
        for start, end, count, playable in fixture["roads"]:
            self.assertEqual(count, pairs[(start, end)]["gateway_count"])
            self.assertEqual(playable, not ({start, end} & {"flt", "rh"}))   # other pins: preview roads only
        gateway = main["pairs"][0]["gateways"][0]
        live = fixture["liveGate"]
        self.assertEqual((live["name"], live["rank"]), (gateway["name"], gateway["rank"]))
        for world, scale in [("ivt", 1.5), ("reciprocity", 0.45)]:
            nodes = {n["name"]: n for n in embedded(ROOT / worlds[world]["source"])["nodes"]}
            names = gateway["stood_on_directly_by"][world]["places"]
            if not names:
                names = ([gateway["name"]] if gateway["name"] in nodes else
                         gateway["stood_on_through"][world]["nearest"])
            anchors = [nodes[name] for name in names if name in nodes]
            self.assertTrue(anchors)
            self.assertAlmostEqual(live[world][0], sum(n["x"] for n in anchors) / len(anchors))
            self.assertAlmostEqual(live[world][1], gateway["rank"] * scale)
            self.assertAlmostEqual(live[world][2], sum(n["z"] for n in anchors) / len(anchors))

    def test_raid_fixture_matches_the_raid_exporter(self):
        fixture = json.loads(VECTORS.read_text(encoding="utf-8"))["raid"]
        scene, expected = fixture["scene"], fixture["map"]
        names = [node["name"] for node in scene["nodes"]]
        ranks = [node["rank"] for node in scene["nodes"]]
        down = [[] for _ in names]
        for p, q, kind in scene["edges"]:
            if kind != 2:
                down[p].append(q)
        flags = dict(fixture["scaffolds"])
        spec = importlib.util.spec_from_file_location("raid", ROOT / "world" / "raid.py")
        raid = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(raid)
        actual = raid.board(names, down, ranks, [f"M.{name}" for name in names],
                            [flags.get(name, "") for name in names], names.index(expected["target"]))
        self.assertNotEqual(actual["quests"], expected["quests"])
        self.assertEqual([quest["name"] for quest in actual["quests"]], fixture["order"])
        self.assertEqual(actual, {**expected, "quests": sorted(expected["quests"], key=lambda q: -q["impact"])})
        path = [place["name"] for place in actual["critical_path"]]
        self.assertEqual(list(map(list, zip(path, path[1:]))), fixture["critical"])

    def test_vectors_are_well_formed_and_reference_real_places_and_roads(self):
        cases = json.loads(VECTORS.read_text(encoding="utf-8"))["cases"]
        self.assertCountEqual([case["scene"] for case in cases], ["ivt", "reciprocity"])
        for case in cases:
            with self.subTest(scene=case["scene"]):
                scene = embedded(ROOT / "topology" / f"{case['scene']}-world-3d.html")
                nodes = scene["nodes"]
                by_name = {n["name"]: i for i, n in enumerate(nodes)}
                roads = {(nodes[p]["name"], nodes[q]["name"]) for p, q, kind in scene["edges"] if kind != 2}
                coords = [tuple(n[axis] for axis in "xyz") for n in nodes]
                span = max(1, math.hypot(*(max(axis) - min(axis) for axis in zip(*coords))))
                width, height = case["viewport"]
                self.assertEqual((width, height), (1280, 760))
                self.assertEqual(len(case["cameras"]), 2)
                self.assertNotEqual(case["cameras"][0], case["cameras"][1])
                for camera in case["cameras"]:
                    self.assertIn(camera["mode"], ("orbit", "roam"))
                    for key in ("yaw", "pitch", "zoom", "span"):
                        self.assertIsInstance(camera[key], (float, int))
                    for key in ("eye", "center"):
                        self.assertEqual(len(camera[key]), 3)
                        self.assertTrue(all(isinstance(n, (float, int)) for n in camera[key]))

                times_by_road = {}
                for vector in case["phase"]:
                    road = vector["from"], vector["to"]
                    self.assertIn(road, roads)
                    times_by_road.setdefault(road, set()).add(vector["time"])
                    self.assertGreaterEqual(vector["time"], 0)
                    self.assertTrue(0 <= vector["t"] <= 1)
                    p, q = map(by_name.__getitem__, road)
                    length = max(math.dist(coords[p], coords[q]), span / 60)
                    speed = span / 12
                    tail = min(0.5, speed * 0.35 / length)
                    seed = (p * 7919 + q * 104729) % 1000 / 1000
                    expected = (vector["time"] * speed / length + seed - vector["t"]) % (1 + tail)
                    self.assertAlmostEqual(vector["expected"], expected, places=6)
                self.assertEqual(len(case["phase"]), 9)
                self.assertEqual(len(times_by_road), 3)
                self.assertTrue(all(len(times) == 3 for times in times_by_road.values()))

                for key in ("projection", "picking"):
                    self.assertEqual(len(case[key]), 5)
                    self.assertEqual(len({v["name"] for v in case[key]}), 5)
                    for vector in case[key]:
                        self.assertIn(vector["name"], by_name)
                        x, y = vector["point"]
                        self.assertTrue(0 <= x < width and 0 <= y < height)
                        if key == "picking":
                            self.assertEqual(vector["id"], by_name[vector["name"]])
                            self.assertFalse(nodes[vector["id"]].get("hidden", False))
                realm = case["realm"]
                self.assertIn(realm["name"], by_name)
                self.assertEqual(realm["rootCount"], sum(not n.get("hidden", False) for n in nodes))
                self.assertTrue(1 < realm["count"] <= realm["rootCount"])
                x, y = realm["point"]
                self.assertTrue(0 <= x < width and 0 <= y < height)


if __name__ == "__main__":
    unittest.main()
