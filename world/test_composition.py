"""Tests for world/composition.py (MR-0042) on the MR-0031 fixture graph with modules (world/fixtures/composition/).

The graph (a -> b: a stands on b): p -> x, y; q -> y, x; x -> z; y -> z; c3 -> c2 -> c1 -> z; d -> c2; e -> e0.
Areas: p q x Order; y d Topology; z Core (Init); c1 c2 c3 Algebra; e e0 Data.

    python3 world/test_composition.py
"""
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("composition", HERE / "composition.py")
comp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(comp)

GFIX = HERE / "fixtures" / "gateways"
FIX = HERE / "fixtures" / "composition"
SCENE = HERE / "fixtures" / "metric" / "scene-small.json"


def build():
    graph = comp.ml.gateways.Graph(GFIX / "ranks.tsv", GFIX / "edges.tsv")
    areas = comp.read_areas(FIX / "modules.tsv")
    layout = json.loads((FIX / "layout.json").read_text(encoding="utf-8"))
    return comp.build(graph, areas, comp.ml.scene_nodes(SCENE), layout, log=lambda *_: None)


class Composition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = build()
        cls.rec = {r["name"]: r for r in cls.doc["places"]}

    def shares(self, name):
        r = self.rec[name]
        return {self.doc["areas"][a]: v / r["size"] for a, v in r["areas"]}

    def test_area_rule(self):
        self.assertEqual(comp.area_of("Mathlib.Topology.Order.Basic"), "Mathlib.Topology")
        self.assertEqual(comp.area_of("Init.Core"), "Core")
        self.assertEqual(comp.area_of("Batteries.Data.List"), "Core")
        self.assertEqual(self.doc["areas"], ["Core", "Mathlib.Algebra", "Mathlib.Data", "Mathlib.Order",
                                             "Mathlib.Topology"])

    def test_shares_add_up_and_match_hand_counts(self):
        # C(p) = {p, x, y, z}: Order 2, Topology 1, Core 1
        self.assertEqual(self.rec["p"]["size"], 4)
        self.assertEqual(self.shares("p"), {"Mathlib.Order": 0.5, "Mathlib.Topology": 0.25, "Core": 0.25})
        self.assertEqual(self.rec["p"]["dominant"], "Mathlib.Order")
        for r in self.doc["places"]:
            self.assertEqual(sum(v for _, v in r["areas"]) + r["other"], r["size"])

    def test_mixedness_extremes(self):
        # e stands on e0 only: one area -> 0
        self.assertEqual(self.rec["e"]["mixedness"], 0.0)
        h = -(0.5 * math.log(0.5) + 2 * 0.25 * math.log(0.25))
        self.assertAlmostEqual(self.rec["p"]["mixedness"], h / math.log(5), places=6)

    def test_corners_and_overlap(self):
        self.assertEqual(sorted(c["name"] for c in self.doc["corners"]), ["c3", "e", "p"])
        order = [c["name"] for c in self.doc["corners"]]
        # p's foundations shared with corner c3: only z
        self.assertEqual(self.rec["p"]["corner_overlap"][order.index("c3")], 1)
        self.assertEqual(self.rec["p"]["corner_overlap"][order.index("p")], 4)
        self.assertEqual(self.rec["p"]["corner_overlap"][order.index("e")], 0)

    def test_world_closure_rests_on(self):
        w = self.doc["world_closure"]
        self.assertEqual(w["size"], 11)
        self.assertEqual(dict(w["areas"]), {"Mathlib.Order": 3, "Mathlib.Algebra": 3, "Mathlib.Topology": 2,
                                            "Mathlib.Data": 2, "Core": 1})

    def test_deterministic_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            outs = []
            for k in range(2):
                out = Path(tmp) / f"c{k}.json"
                run = subprocess.run([sys.executable, "-I", str(HERE / "composition.py"),
                                      "--edges", str(GFIX / "edges.tsv"), "--ranks", str(GFIX / "ranks.tsv"),
                                      "--modules", str(FIX / "modules.tsv"), "--scene", str(SCENE),
                                      "--layout", str(FIX / "layout.json"), "--out", str(out)],
                                     capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(run.returncode, 0, run.stderr)
                outs.append(out.read_bytes())
            self.assertEqual(outs[0], outs[1])
            self.assertEqual(json.loads(outs[0])["format"], "mathrpg-composition/1")


if __name__ == "__main__":
    unittest.main()
