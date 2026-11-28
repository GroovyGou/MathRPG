"""Tests for world/gateways.py (MR-0031) on a small fixture graph (world/fixtures/gateways/).

The fixture, `a → b` meaning "a stands on b":
  diamond   p → x, y;  q → y, x;  x → z;  y → z        worlds A = {p, "District anchor"}, B = {q}
  chain     c3 → c2 → c1 → z;  d → c2                   worlds C = {c3}, D = {d}
  apart     e → e0                                      world E = {e}
                                                        world F = {c2}, a place inside the chain
`p` also names `Ground.notAPlace`, which is not in the rank table.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gateways  # noqa: E402

FIX = HERE / "fixtures" / "gateways"


def fixture_args():
    envs = [("fixture", str(FIX / "edges.tsv"), str(FIX / "ranks.tsv"), None, None)]
    worlds = [(w, "fixture", str(FIX / f"world-{w}.txt")) for w in "abcdef"]
    return envs, worlds


class Graph(unittest.TestCase):
    def setUp(self):
        self.g = gateways.Graph(FIX / "ranks.tsv", FIX / "edges.tsv")

    def ids(self, *names):
        return [self.g.id[n] for n in names]

    def names(self, marks):
        return {self.g.names[i] for i in range(len(marks)) if marks[i]}

    def test_reads_places_edges_and_counts_unknown_names(self):
        self.assertEqual(len(self.g.names), 11)
        self.assertEqual(self.g.unknown, 1)  # Ground.notAPlace
        self.assertEqual(sorted(self.g.names[j] for j in self.g.down(self.g.id["p"])), ["x", "y"])
        self.assertEqual(list(self.g.down(self.g.id["z"])), [])

    def test_closure(self):
        self.assertEqual(self.names(self.g.closure(self.ids("p"))), {"p", "x", "y", "z"})
        self.assertEqual(self.names(self.g.closure(self.ids("c3"))), {"c3", "c2", "c1", "z"})
        self.assertEqual(self.names(self.g.closure(self.ids("d", "e"))), {"d", "c2", "c1", "z", "e", "e0"})

    def test_duplicate_lines_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            edges = Path(tmp) / "edges.tsv"
            edges.write_text("x\tz\nx\tz\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                gateways.Graph(FIX / "ranks.tsv", edges)


class Pairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        envs, worlds = fixture_args()
        cls.atlas = gateways.build(envs, worlds, log=lambda *_: None)
        env = cls.atlas["environments"][0]
        cls.worlds = env["worlds"]
        cls.pairs = {tuple(p["worlds"]): p for p in env["pairs"]}

    def gates(self, a, b):
        return [(g["name"], g["rank"]) for g in self.pairs[(a, b)]["gateways"]]

    def test_diamond_has_two_gateways_both_stood_on_directly(self):
        pair = self.pairs[("a", "b")]
        self.assertEqual(pair["shared"], 3)  # x, y, z
        self.assertEqual(self.gates("a", "b"), [("x", 1), ("y", 1)])  # z lies below both: not maximal
        for g in pair["gateways"]:
            self.assertEqual(g["stood_on_directly_by"]["a"], {"count": 1, "places": ["p"]})
            self.assertEqual(g["stood_on_directly_by"]["b"], {"count": 1, "places": ["q"]})

    def test_chain_gives_the_highest_shared_link(self):
        self.assertEqual(self.pairs[("c", "d")]["shared"], 3)  # c2, c1, z
        self.assertEqual(self.gates("c", "d"), [("c2", 2)])
        self.assertEqual(self.gates("a", "c"), [("z", 0)])
        # C reaches c2 only through c3; D stands on it directly.
        g = self.pairs[("c", "d")]["gateways"][0]["stood_on_directly_by"]
        self.assertEqual((g["c"]["places"], g["d"]["places"]), (["c3"], ["d"]))

    def test_gateway_inside_a_world_and_reached_only_through_others(self):
        g = self.pairs[("d", "f")]["gateways"][0]
        self.assertEqual((g["name"], g["in_world"]), ("c2", {"d": False, "f": True}))
        self.assertEqual(g["stood_on_through"]["f"], {"count": 0, "nearest": []})
        g = self.pairs[("a", "c")]["gateways"][0]  # z: A reaches it through x and y, C through c2 and c1
        self.assertEqual(g["stood_on_directly_by"]["a"]["count"], 0)
        self.assertEqual(g["stood_on_through"]["a"], {"count": 1, "nearest": ["p"]})
        self.assertEqual(g["stood_on_through"]["c"], {"count": 1, "nearest": ["c3"]})

    def test_disjoint_worlds_have_no_gateway(self):
        for other in "abcd":
            pair = self.pairs[(other, "e")]
            self.assertEqual((pair["shared"], pair["gateway_count"], pair["gateways"]), (0, 0, []))

    def test_world_figures_and_names_that_are_not_places(self):
        a = self.worlds["a"]
        self.assertEqual((a["names"], a["places"], a["not_places"], a["closure"]), (2, 1, 1, 4))
        self.assertEqual(a["not_places_listed"], ["District anchor"])
        self.assertEqual((a["median_rank"], a["highest_rank"]), (2, 2))

    def test_closure_source(self):
        g = gateways.Graph(FIX / "ranks.tsv", FIX / "edges.tsv")
        entry, places, _ = gateways.world_entry(g, "closure:c3")
        self.assertEqual((entry["places"], entry["closure"]), (4, 4))
        self.assertEqual(sorted(g.names[i] for i in places), ["c1", "c2", "c3", "z"])


class Determinism(unittest.TestCase):
    def test_same_inputs_same_bytes(self):
        envs, worlds = fixture_args()
        one = gateways.dump(gateways.build(envs, worlds, log=lambda *_: None))
        two = gateways.dump(gateways.build(envs, list(reversed(worlds))[::-1], log=lambda *_: None))
        self.assertEqual(one, two)
        self.assertEqual(json.loads(one)["format"], "mathrpg-atlas/1")

    def test_cli_writes_the_same_bytes_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            outs = []
            for k in range(2):
                out = Path(tmp) / f"atlas{k}.json"
                cmd = [sys.executable, "-I", str(HERE / "gateways.py"), "--out", str(out),
                       "--env", "fixture", str(FIX / "edges.tsv"), str(FIX / "ranks.tsv"), "", ""]
                for w in "abcdef":
                    cmd += ["--world", w, "fixture", str(FIX / f"world-{w}.txt")]
                done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stderr)
                outs.append(out.read_bytes())
            self.assertEqual(outs[0], outs[1])
            self.assertNotIn(b"\r\n", outs[0])

    def test_different_pins_are_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, rev in (("m1", "aaa"), ("m2", "bbb")):
                (Path(tmp) / f"{name}.json").write_text(json.dumps({"packages": [{"name": "mathlib", "rev": rev}]}),
                                                        encoding="utf-8")
            envs = [(n, str(FIX / "edges.tsv"), str(FIX / "ranks.tsv"), str(Path(tmp) / f"{n}.json"), None)
                    for n in ("m1", "m2")]
            atlas = gateways.build(envs, [("a", "m1", str(FIX / "world-a.txt"))], log=lambda *_: None)
            self.assertEqual(atlas["pin_difference"]["pins"], {"m1": {"mathlib": "aaa"}, "m2": {"mathlib": "bbb"}})


if __name__ == "__main__":
    unittest.main()
