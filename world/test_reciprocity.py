"""Tests for world/reciprocity.py on a small world whose answers are known by hand.

    py -3 world/test_reciprocity.py
"""
import importlib.util
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("reciprocity", ROOT / "world" / "reciprocity.py")
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)

#   ground g0 < g1;  district A = {a1, a2} on g1;  district B = {b1} on g0;  bridge x on a2 and b1;  y on a1 only
NAMES = ["g0", "g1", "a1", "a2", "b1", "x", "y"]
DOWN = {"g0": [], "g1": ["g0"], "a1": ["g1"], "a2": ["a1"], "b1": ["g0"], "x": ["a2", "b1"], "y": ["a1"]}
RANKS = {"g0": 0, "g1": 1, "a1": 2, "a2": 3, "b1": 1, "x": 4, "y": 3}
MODS = {"g0": "M.G", "g1": "M.G", "a1": "M.A.One", "a2": "M.A.Two", "b1": "M.B", "x": "M.X", "y": "M.Y"}
LADDER = [("A", ["M.A"]), ("B", ["M.B"]), ("Empty", ["M.Nothing"])]


def world():
    idx = {n: i for i, n in enumerate(NAMES)}
    down = [[idx[q] for q in DOWN[n]] for n in NAMES]
    return rc.analyse(NAMES, down, [RANKS[n] for n in NAMES], [MODS[n] for n in NAMES], ladder=LADDER, focus=("A", "B"))


class SmallWorld(unittest.TestCase):
    def test_prefixes_match_whole_components(self):
        self.assertTrue(rc.in_prefix("M.A.One", ["M.A"]))
        self.assertTrue(rc.in_prefix("M.A", ["M.A"]))
        self.assertFalse(rc.in_prefix("M.AB", ["M.A"]))

    def test_shared_ground_and_bridges(self):
        f = world()["focus"]
        self.assertEqual(f["shared_ground"], 1)                    # g0 only: A stands on g1 and g0, B on g0
        self.assertEqual(f["highest_shared"], [["g0", 0]])
        self.assertEqual(f["bridges"], 1)                          # x; y stands on A only
        self.assertEqual(f["lowest_bridges"], [["x", 4]])

    def test_district_rows(self):
        rows = {r["district"]: r for r in world()["districts"]}
        self.assertEqual(rows["A"]["places"], 2)
        self.assertEqual(rows["A"]["highest"], [["a2", 3]])
        self.assertEqual(rows["A"]["stands_on"]["B"], 0)
        self.assertEqual(rows["Empty"]["places"], 0)

    def test_no_bridge_is_reported_as_zero(self):
        pairs = world()["pairs"]
        self.assertEqual(pairs["A | Empty"]["bridges"], 0)

    def test_3d_scene_heights_and_fog(self):
        idx = {n: i for i, n in enumerate(NAMES)}
        down = [[idx[q] for q in DOWN[n]] for n in NAMES]
        ranks, mods = [RANKS[n] for n in NAMES], [MODS[n] for n in NAMES]
        res = rc.analyse(NAMES, down, ranks, mods, ladder=LADDER, focus=("A", "B"))
        sc = rc.scene3d(NAMES, down, ranks, mods, res, ladder=LADDER)
        shown = {n["name"]: n for n in sc["nodes"] if not n.get("hidden")}
        self.assertEqual(set(shown), {"a1", "a2", "b1", "x"})        # districts and the bridge x; y stands on A only
        for n in shown.values():
            self.assertAlmostEqual(n["y"], RANKS[n["name"]] * 0.45)  # height is the rank
        self.assertEqual(shown["x"]["role"], "bridge")


FIX = ROOT / "world" / "fixtures" / "kinds"


def scene_without_district_display(scene):
    scene["style"].pop("labels")
    scene["nodes"] = [n for n in scene["nodes"] if n["role"] != "anchor"]
    return scene


class Kinds(unittest.TestCase):
    """MR-0030: `--kinds` gives every place of the 3D scene its declaration kind (world/fixtures/kinds/: a Legendre
    district, a modular-forms district with one place missing from kinds.tsv, a Galois class and a bridge)."""

    def run_main(self, *extra, metric=None, use_named=False):
        import subprocess
        import sys
        import tempfile
        with tempfile.TemporaryDirectory(dir=ROOT) as t:
            out = Path(t) / "scene.json"
            if metric is not None:
                layout = Path(t) / "metric.json"
                layout.write_text(json.dumps({"format": "mathrpg-layout/1", "places": metric,
                    "method": {"embedding": "fixture"}, "measures": {"stress1_scaled": 0.2, "spearman": 0.9}}),
                    encoding="utf-8")
                extra += (("--layout", f"metric={layout}") if use_named else ("--metric", str(layout)))
                extra += ("--layout", f"residual={layout}", "--layout", f"custom={layout}")
            r = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "world" / "reciprocity.py"), str(FIX / "edges.tsv"),
                                str(FIX / "ranks.tsv"), str(FIX / "modules.tsv"), "--json", str(out), *extra],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            return out.read_bytes(), r.stdout

    def test_without_flag_output_is_byte_identical(self):
        # expected-scene.json was written by world/reciprocity.py as it was before --kinds (git HEAD 124ea3b)
        data, printed = self.run_main()
        self.assertEqual(data, (FIX / "expected-scene.json").read_bytes())
        self.assertNotIn('"kind"', data.decode("utf-8"))
        self.assertNotIn("kinds", printed)

    def test_kind_appears_with_flag(self):
        data, printed = self.run_main("--kinds", str(FIX / "kinds.tsv"))
        nodes = {n["name"]: n for n in json.loads(data)["nodes"]}
        self.assertEqual(nodes["legendreSym"]["kind"], "def")
        self.assertEqual(nodes["legendreSym.quadratic_reciprocity"]["kind"], "theorem")
        self.assertEqual(nodes["ModularForm"]["kind"], "structure")
        self.assertEqual(nodes["IsGalois"]["kind"], "class")
        self.assertEqual(nodes["Bridge.thm"]["kind"], "theorem")             # bridges get theirs too
        for n in nodes.values():
            if n["role"] == "anchor":
                self.assertNotIn("kind", n)                                 # district anchors are not places
            elif "kind" in n:
                self.assertIn(n["kind"], rc.KINDS)
        self.assertIn("6 places annotated, 1 missing", printed)

    def test_flag_adds_only_kind(self):
        plain, _ = self.run_main()
        kinded, _ = self.run_main("--kinds", str(FIX / "kinds.tsv"))
        stripped = json.loads(kinded)
        for n in stripped["nodes"]:
            n.pop("kind", None)
        self.assertEqual(stripped, json.loads(plain))

    def test_composition_flag_embeds_counts_and_normalizes_source_digest(self):
        plain, _ = self.run_main()
        names = [n["name"] for n in json.loads(plain)["nodes"] if n["role"] != "anchor"]
        doc = {
            "format": "mathrpg-composition/1", "areas": ["Core", "Mathlib.Order"],
            "corners": [{"name": names[0]}],
            "world_closure": {"size": len(names) + 1, "areas": [["Mathlib.Order", len(names)], ["Core", 1]]},
            "places": [{"name": name, "size": 2, "dominant": "Mathlib.Order", "areas": [[1, 1], [0, 1]],
                        "other": 0, "corner_overlap": [2 if i == 0 else 1]} for i, name in enumerate(names)],
        }
        lf = (json.dumps(doc, indent=1) + "\n").encode()
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            path = Path(tmp) / "composition.json"
            path.write_bytes(lf.replace(b"\n", b"\r\n"))
            annotated, _ = self.run_main("--composition", str(path))
        scene = json.loads(annotated)
        composition = scene.pop("composition")
        self.assertEqual(composition["sha256"], hashlib.sha256(lf).hexdigest())
        self.assertEqual(composition["corners"], [names[0]])
        self.assertEqual(composition["worldClosure"], doc["world_closure"])
        for node in scene["nodes"]:
            if node["role"] == "anchor":
                self.assertNotIn("composition", node)
            else:
                self.assertEqual(node.pop("composition"),
                                 [2, 1, [[1, 1], [0, 1]], 0, [2 if node["name"] == names[0] else 1]])
        self.assertEqual(scene, json.loads(plain))

    def test_missing_name_is_counted_not_invented(self):
        data, printed = self.run_main("--kinds", str(FIX / "kinds.tsv"))
        nodes = {n["name"]: n for n in json.loads(data)["nodes"]}
        self.assertIn("ModularForm.missing_kind", nodes)
        self.assertNotIn("kind", nodes["ModularForm.missing_kind"])
        self.assertIn("1 missing from the kinds file", printed)
        scene = {"nodes": [{"name": "a", "role": "d0"}, {"name": "b", "role": "bridge"}, {"name": "c", "role": "anchor"}]}
        self.assertEqual(rc.annotate_kinds(scene, {"a": "axiom"}), (1, 1))
        self.assertEqual([n.get("kind") for n in scene["nodes"]], ["axiom", None, None])

    def test_metric_flag_composes_with_kinds_and_counts_fallback(self):
        kinds = ("--kinds", str(FIX / "kinds.tsv"))
        plain, _ = self.run_main(*kinds)
        places = [n for n in json.loads(plain)["nodes"] if n["role"] != "anchor"]
        metric = {n["name"]: [i * 10, 3 - i] for i, n in enumerate(places)}
        for missing in (None, "ModularForm.missing_kind"):
            with self.subTest(missing=missing):
                offsets = {name: point for name, point in metric.items() if name != missing}
                exported, printed = self.run_main(*kinds, metric=offsets)
                self.assertIn(f"{len(offsets)} places annotated, {int(missing is not None)} missing", printed)
                named, _ = self.run_main(*kinds, metric=offsets, use_named=True)
                scene, named_scene = json.loads(exported), json.loads(named)
                layouts = scene.pop("layouts")
                named_layouts = named_scene.pop("layouts")
                for records in (layouts, named_layouts):
                    for record in records.values():
                        record["file"] = Path(record["file"]).name
                self.assertEqual(layouts, named_layouts)
                self.assertEqual(scene, named_scene)
                self.assertEqual(list(layouts), ["metric", "residual", "custom"])
                for record in layouts.values():
                    for i, node in enumerate(scene["nodes"]):
                        if node["role"] != "anchor":
                            self.assertEqual(record["positions"][2 * i:2 * i + 2],
                                             offsets.get(node["name"], [None, None]))
                self.assertEqual(scene_without_district_display(scene),
                                 scene_without_district_display(json.loads(plain)))

    def test_layout_medoids_include_missing_places_at_classic_positions(self):
        raw, _ = self.run_main()
        plain = json.loads(raw)
        fallback = next(n for n in plain["nodes"] if n["name"] == "ModularForm.missing_kind")
        x, z = fallback["x"], fallback["z"]
        exported, _ = self.run_main(metric={"ModularForm": [x - 3, z], "ModularForm.coe_add": [x + 7, z],
                                           "legendreSym": [0, 1], "legendreSym.quadratic_reciprocity": [9, 2]})
        scene = json.loads(exported)
        nodes = scene["nodes"]
        labels = scene["style"]["labels"]
        self.assertFalse(any(label["districtSize"] == 0 for label in labels))
        expected = {"Modular forms": "ModularForm.missing_kind", "Quadratic reciprocity": "legendreSym",
                    "Galois theory": "IsGalois"}
        self.assertEqual({label["district"]: nodes[i]["name"]
                          for label, i in zip(labels, scene["layouts"]["metric"]["medoids"])}, expected)
        modular = next(label for label in labels if label["district"] == "Modular forms")
        anchor = modular["anchor"]
        self.assertEqual(scene["layouts"]["metric"]["positions"][2 * anchor:2 * anchor + 2], [x, z])

    def test_reader_skips_the_header(self):
        kinds = rc.read_kinds(FIX / "kinds.tsv")
        self.assertNotIn("name", kinds)
        self.assertEqual(len(kinds), 7)


class Fog(unittest.TestCase):
    def export(self, *extra, metric=None):
        import subprocess
        import sys
        import tempfile
        fixture = ROOT / "world" / "fixtures" / "fog"
        with tempfile.TemporaryDirectory(dir=fixture) as tmp:
            output = Path(tmp) / "scene.json"
            if metric is not None:
                layout = Path(tmp) / "layout.json"
                layout.write_text(json.dumps({
                    "format": "mathrpg-layout/1", "method": "fixture", "places": metric,
                    "measures": {"stress1_scaled": 0, "spearman": 1},
                }), encoding="utf-8")
                extra += ("--metric", str(layout))
            run = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "world" / "reciprocity.py"),
                                  *(str(fixture / name) for name in ("edges.tsv", "ranks.tsv", "modules.tsv")),
                                  "--json", str(output), *extra], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            return output.read_bytes()

    def test_without_fog_matches_pre_change_bytes(self):
        fixture = ROOT / "world" / "fixtures" / "fog"
        self.assertEqual(self.export(), (fixture / "expected-scene.json").read_bytes())
        flt = json.loads(self.export("--flt"))
        self.assertFalse(any({"fog", "conditional", "fogDistance", "unproved"} & node.keys()
                             for node in flt["nodes"]))

    def test_raid_sources_and_distinct_transitive_dependencies(self):
        fixture = ROOT / "world" / "fixtures" / "fog"
        scene = json.loads(self.export("--flt", "--fog", str(fixture / "raid.json")))
        nodes = {node["name"]: node for node in scene["nodes"] if not node.get("hidden")}
        self.assertEqual({name for name, node in nodes.items() if node.get("fog") == "assumed"}, {"sorry", "axiom"})
        self.assertEqual({name: node["conditional"] for name, node in nodes.items() if "conditional" in node},
                         {"left": 1, "right": 1, "axiom": 1, "second": 2, "third": 2, "fourth": 2, "target": 2})
        self.assertEqual({name: node["fogDistance"] for name, node in nodes.items() if "fogDistance" in node},
                         {"left": 1, "right": 1, "axiom": 1, "second": 1, "third": 2, "target": 1})
        self.assertEqual(nodes["fourth"]["unproved"], ["axiom", "sorry"])
        self.assertEqual(nodes["target"]["group"], "Other FLT proof places")
        for node in scene["nodes"]:
            if node.get("hidden") or node["name"] in {"clear", "unrelated"}:
                self.assertFalse({"fog", "conditional", "fogDistance", "unproved"} & node.keys())

    def test_metric_preserves_fog_fields(self):
        fixture = ROOT / "world" / "fixtures" / "fog"
        flags = ("--flt", "--fog", str(fixture / "raid.json"))
        plain = json.loads(self.export(*flags))
        positions = {node["name"]: [i * 2, -i] for i, node in enumerate(plain["nodes"])
                     if node["role"] not in ("anchor", "bedrock", "axiom")}
        metric = json.loads(self.export(*flags, metric=positions))
        record = metric.pop("layouts")["metric"]
        for i, node in enumerate(metric["nodes"]):
            if node["name"] in positions:
                self.assertEqual(record["positions"][2 * i:2 * i + 2], positions[node["name"]])
        self.assertEqual(scene_without_district_display(metric), scene_without_district_display(plain))


if __name__ == "__main__":
    unittest.main()
