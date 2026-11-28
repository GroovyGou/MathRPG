"""Tests for world/topology.py on posets whose answers are known by hand.

    py -3 world/test_topology.py
"""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("topology", ROOT / "world" / "topology.py")
topo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(topo)


def poset(down):
    """down: name -> what it stands on (any, not only covers); ranks computed as longest chains."""
    ranks = {}

    def r(p):
        if p not in ranks:
            ranks[p] = 0 if not down[p] else 1 + max(r(q) for q in down[p])
        return ranks[p]
    for p in down:
        r(p)
    below = topo.below_sets(down, ranks)
    return ranks, below, topo.hasse(down, below)


class KnownPosets(unittest.TestCase):
    def test_chain(self):
        # a < b < c: Hasse is a path, no loops; open interval (0^, c) = {a, b} is a chain, contractible: mu = 0
        ranks, below, h = poset({"a": set(), "b": {"a"}, "c": {"a", "b"}})
        self.assertEqual(h["c"], {"b"})                     # c -> a is implied, removed
        self.assertEqual(topo.graph_betti(set(ranks), [(p, q) for p, qs in h.items() for q in qs]), (1, 0))
        self.assertEqual(topo.mobius_to_top("c", below), 0)

    def test_two_routes_make_a_loop(self):
        # top stands on two lemmas that both stand on one definition: one loop (two ways down)
        ranks, below, h = poset({"d": set(), "l1": {"d"}, "l2": {"d"}, "t": {"l1", "l2", "d"}})
        edges = [(p, q) for p, qs in h.items() for q in qs]
        self.assertEqual(topo.graph_betti(set(ranks), edges), (1, 1))
        # (0^, t) = {d, l1, l2} has a bottom d: contractible, mu = 0
        self.assertEqual(topo.mobius_to_top("t", below), 0)

    def test_two_points_below_top(self):
        # t over two incomparable points: (0^, t) is two points, a 0-sphere, reduced Euler characteristic 1
        ranks, below, h = poset({"x": set(), "y": set(), "t": {"x", "y"}})
        self.assertEqual(topo.mobius_to_top("t", below), 1)

    def test_layout_keeps_height_equal_to_rank(self):
        ranks, below, h = poset({"d": set(), "e": set(), "l1": {"d", "e"}, "l2": {"d"}, "t": {"l1", "l2"}})
        coords, before, after = topo.layout(h, ranks)
        for p, (height, _x) in coords.items():
            self.assertEqual(height, ranks[p])
        self.assertLessEqual(after, before)


class IVTWorld(unittest.TestCase):
    def test_ivt_cone_runs_and_every_hasse_edge_goes_down(self):
        env = json.loads((ROOT / "ivt-cone.json").read_text(encoding="utf-8"))
        a = topo.analyse(env)
        self.assertEqual(a["b0"], 1)
        for p, qs in a["hasse"].items():
            for q in qs:
                self.assertGreater(a["ranks"][p], a["ranks"][q])


    def test_3d_outputs_mark_the_top_and_have_solids(self):
        import tempfile
        env = json.loads((ROOT / "ivt-cone.json").read_text(encoding="utf-8"))
        a = topo.analyse(env)
        with tempfile.TemporaryDirectory() as d:
            obj, html = Path(d) / "w.obj", Path(d) / "w.html"
            topo.write_obj(str(obj), a, env)
            topo.write_viewer(str(html), a, env)
            text = obj.read_text(encoding="utf-8")
            self.assertIn(f"o TOP_{a['root']}", text)
            self.assertTrue(any(line.startswith("f ") for line in text.splitlines()))   # faces: viewers show solids
            self.assertTrue((Path(d) / "w.mtl").exists())
            page = html.read_text(encoding="utf-8")
            self.assertNotIn("/*SCENE*/null", page)
            self.assertIn(a["root"], page)


    def test_bedrock_lies_below_and_ends_in_axioms(self):
        env = json.loads((ROOT / "ivt-cone.json").read_text(encoding="utf-8"))
        sc = topo.scene(topo.analyse(env), env)
        roles = {n["role"] for n in sc["nodes"]}
        self.assertIn("axiom", roles)
        for p, q, kind in sc["edges"]:
            if kind == 4:   # a place stands on bedrock
                self.assertGreaterEqual(sc["nodes"][p]["y"], 0)
                self.assertLess(sc["nodes"][q]["y"], 0)
            if kind == 5:   # inside the bedrock, still downwards
                self.assertGreater(sc["nodes"][p]["y"], sc["nodes"][q]["y"])
        self.assertFalse(any(n["name"].startswith("Lean.") for n in sc["nodes"] if n["y"] < 0))

if __name__ == "__main__":
    unittest.main()
