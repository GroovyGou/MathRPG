"""Tests for world/layout_methods.py (MR-0043).

    python3 world/test_layout_methods.py
"""
import importlib.util
import json
import math
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("layout_methods", HERE / "layout_methods.py")
lm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lm)

GFIX = HERE / "fixtures" / "gateways"
CFIX = HERE / "fixtures" / "composition"
SCENE = HERE / "fixtures" / "metric" / "scene-small.json"

SQUARE = {"format": "mathrpg-compass/1", "order": ["A", "B", "C", "D"],
          "angle": {"A": 0.0, "B": math.pi / 2, "C": math.pi, "D": 3 * math.pi / 2},
          "group": {"A": "A", "B": "B", "C": "C", "D": "D"}}


def fixture_inputs():
    graph = lm.ml.gateways.Graph(GFIX / "ranks.tsv", GFIX / "edges.tsv")
    areas = lm.composition.read_areas(CFIX / "modules.tsv")
    scene = lm.ml.scene_nodes(SCENE)
    metric = json.loads((CFIX / "layout.json").read_text(encoding="utf-8"))
    comp = lm.composition.build(graph, areas, scene, metric, log=lambda *_: None)
    compass = lm.build_compass(graph, areas, log=lambda *_: None)
    return graph, scene, metric, comp, compass


class Compass(unittest.TestCase):
    def test_fiedler_orders_a_chain(self):
        sim = [[0, 1, 0, 0], [1, 0, 1, 0], [0, 1, 0, 1], [0, 0, 1, 0]]   # a path 0 - 1 - 2 - 3
        self.assertEqual(lm.fiedler_order(["A", "B", "C", "D"], sim), ["A", "B", "C", "D"])
        # labelled C - A - D - B: the path order comes back, read so that the first label by name (A) is on the
        # smaller side of the Fiedler vector
        self.assertEqual(lm.fiedler_order(["C", "A", "D", "B"], sim), ["C", "A", "D", "B"])

    def test_compass_from_the_fixture_graph_is_deterministic_and_complete(self):
        graph, *_ , compass = fixture_inputs()
        again = lm.build_compass(graph, lm.composition.read_areas(CFIX / "modules.tsv"), log=lambda *_: None)
        self.assertEqual(json.dumps(compass, sort_keys=True), json.dumps(again, sort_keys=True))
        self.assertEqual(sorted(compass["order"]), sorted(set(compass["group"].values())))
        self.assertEqual(sum(compass["places"].values()), compass["total_places"])
        angles = [compass["angle"][a] for a in compass["order"]]
        self.assertEqual(angles, sorted(angles))
        self.assertEqual(angles[0], 0.0)


class Methods(unittest.TestCase):
    def test_procrustes_undoes_a_rotation_and_a_mirror(self):
        base = {"a": (1.0, 0.0), "b": (0.0, 1.0), "c": (-1.0, 0.0), "d": (0.0, -1.0)}
        shares = {"a": {"A": 1.0}, "b": {"B": 1.0}, "c": {"C": 1.0}, "d": {"D": 1.0}}
        for mirror in (False, True):
            t = 0.7
            turned = {}
            for n, (x, z) in base.items():
                if mirror:
                    z = -z
                turned[n] = (math.cos(t) * x - math.sin(t) * z, math.sin(t) * x + math.cos(t) * z)
            back, info = lm.procrustes(turned, shares, SQUARE)
            for n in base:
                self.assertAlmostEqual(back[n][0], base[n][0], places=9)
                self.assertAlmostEqual(back[n][1], base[n][1], places=9)

    def test_compass_positions_by_hand(self):
        pts = lm.compass_positions({"p": {"A": 0.5, "B": 0.5}, "q": {"C": 1.0}}, SQUARE)
        self.assertAlmostEqual(pts["p"][0], 0.5)
        self.assertAlmostEqual(pts["p"][1], 0.5)
        self.assertAlmostEqual(pts["q"][0], -1.0)

    def test_polar_rules(self):
        comp = {"areas": ["A", "B"], "places": [
            {"name": "one", "areas": [[0, 10]], "mixedness": 0.0},
            {"name": "two", "areas": [[0, 6], [1, 2]], "mixedness": 0.5}]}
        pts = lm.polar_positions(comp, SQUARE)
        self.assertAlmostEqual(pts["one"][0], 1.0)
        self.assertAlmostEqual(pts["one"][1], 0.0)
        th = (math.pi / 2) / 2 * 2 / 8                        # sector/2 * s2 / (s1 + s2), towards B
        self.assertAlmostEqual(math.atan2(pts["two"][1], pts["two"][0]), th)
        self.assertAlmostEqual(math.hypot(*pts["two"]), 0.5)

    def test_regression_recovers_planted_coefficients(self):
        beta = [0.2, 0.01, 0.3]
        rows = [(1.0, a, b) for a in range(5) for b in (0.1, 0.5, 1.5)]
        xtx = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
        xty = [sum(r[i] * sum(bb * rr for bb, rr in zip(beta, r)) for r in rows) for i in range(3)]
        got = lm._solve3(xtx, xty)
        for g, b in zip(got, beta):
            self.assertAlmostEqual(g, b, places=9)

    def test_layouts_cover_every_place_and_are_deterministic(self):
        graph, scene, metric, comp, compass = fixture_inputs()
        one = lm.build_layouts(graph, scene, metric, comp, compass, log=lambda *_: None)
        two = lm.build_layouts(graph, scene, metric, comp, compass, log=lambda *_: None)
        self.assertEqual(json.dumps(one, sort_keys=True), json.dumps(two, sort_keys=True))
        self.assertEqual(sorted(one), sorted(lm.METHODS))
        for method, doc in one.items():
            self.assertEqual(sorted(doc["places"]), sorted(metric["places"]), method)
            self.assertIn("stress1_scaled", doc["measures"])
            self.assertIn("spearman", doc["measures"])
        # aligned keeps every distance of the metric layout
        a = one["aligned"]["places"]
        for p in metric["places"]:
            for q in metric["places"]:
                self.assertAlmostEqual(math.dist(a[p], a[q]), math.dist(metric["places"][p], metric["places"][q]),
                                       delta=0.002)


if __name__ == "__main__":
    unittest.main()
