"""Tests for world/summit_world.py (MR-0072): the summit scene from cut-down rank and edge files."""
from __future__ import annotations

import gzip
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location("summit_world", Path(__file__).with_name("summit_world.py"))
sw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sw)

# top (5) stands on A.a (4) and B.b (3); A.a on A.c (2); B.b on A.c; "Lone.x" (4) is in the summit but not under top.
RANKS = "top\t5\tA.a\nA.a\t4\tA.c\nLone.x\t4\tA.c\nB.b\t3\tA.c\nA.c\t2\t\n"
EDGES = "top\tA.a\tB.b\nA.a\tA.c\nB.b\tA.c\nLone.x\tA.c\nA.c\n"
LAYOUT = "top\t5\t0.0\t0.0\nA.a\t4\t1.0\t0.0\nLone.x\t4\t5.0\t5.0\nB.b\t3\t0.0\t1.0\nA.c\t2\t1.0\t1.0\n"


class Summit(unittest.TestCase):
    def files(self, t: Path):
        with gzip.open(t / "r.tsv.gz", "wt", encoding="utf-8") as f:
            f.write(RANKS)
        (t / "e.tsv").write_text(EDGES, encoding="utf-8")
        (t / "l.tsv").write_text(LAYOUT, encoding="utf-8")
        return t / "r.tsv.gz", t / "e.tsv", t / "l.tsv"

    def test_scene_keeps_what_the_top_stands_on(self):
        with tempfile.TemporaryDirectory() as t:
            r, e, l = self.files(Path(t))
            out = Path(t) / "s.json"
            self.assertEqual(sw.main([str(r), str(e), "top", "--out", str(out), "--layout", str(l), "--floor", "2"]), 0)
            s = json.loads(out.read_text(encoding="utf-8"))
        names = [n["name"] for n in s["nodes"]]
        self.assertEqual(names, ["top", "A.a", "B.b", "A.c"])          # Lone.x is not under top; highest first
        roles = {n["name"]: n["role"] for n in s["nodes"]}
        self.assertEqual((roles["top"], roles["A.a"], roles["A.c"]), ("top", "chain", "chain"))
        self.assertTrue(roles["B.b"].startswith("d"))
        idx = {n: i for i, n in enumerate(names)}
        edges = {(names[p], names[q]): k for p, q, k in s["edges"]}
        self.assertEqual(edges, {("top", "A.a"): 1, ("top", "B.b"): 0, ("A.a", "A.c"): 1, ("B.b", "A.c"): 0})
        self.assertEqual([n["y"] for n in s["nodes"]], [5.0, 4.0, 3.0, 2.0])   # height is the rank
        xs = [n["x"] for n in s["nodes"]]
        self.assertAlmostEqual(max(xs) - min(xs), sw.SPAN)               # the layout is scaled to the span
        self.assertEqual(s["style"]["navigate"], "group")
        self.assertIn("from rank 2 to 5", s["style"]["subtitle"])
        self.assertEqual(idx["top"], 0)

    def test_full_chain_reaches_below_the_floor(self):
        # summit cut at rank 3: top (5) > A.a (4) > B.b (3) is the summit chain; L.y (1) and L.z (0) lie below it
        ranks = {"top": 5, "A.a": 4, "B.b": 3}
        witness = {"top": "A.a", "A.a": "B.b"}
        down = {"top": ["A.a"], "A.a": ["B.b"]}
        layout = {"top": (0.0, 0.0), "A.a": (1.0, 0.0), "B.b": (1.0, 1.0), "L.y": (0.0, 1.0)}
        full = [("top", 5), ("A.a", 4), ("B.b", 3), ("L.y", 1), ("L.z", 0)]
        s = sw.build(ranks, witness, down, "top", layout, floor=3, full_chain=full)
        names = [n["name"] for n in s["nodes"]]
        self.assertEqual(names, ["top", "A.a", "B.b", "L.y", "L.z"])
        by = {n["name"]: n for n in s["nodes"]}
        self.assertEqual((by["L.z"]["role"], by["L.z"]["y"]), ("chain", 0.0))
        self.assertEqual((by["L.z"]["x"], by["L.z"]["z"]), (by["L.y"]["x"], by["L.y"]["z"]))   # no coordinates: under the one above
        edges = {(names[p], names[q]): k for p, q, k in s["edges"]}
        self.assertEqual(edges[("B.b", "L.y")], 1)
        self.assertEqual(edges[("L.y", "L.z")], 1)
        self.assertIn("down to rank 0", s["style"]["subtitle"])
        self.assertIn("3 places from rank 3", s["style"]["subtitle"])
        with self.assertRaises(ValueError):
            sw.build(ranks, witness, down, "top", layout, full_chain=[("top", 5), ("B.b", 3)])

    def test_without_layout_and_unknown_top(self):
        ranks, witness = {"t": 2, "a": 1}, {"t": "a"}
        s = sw.build(ranks, witness, {"t": ["a"]}, "t")
        self.assertEqual([n["role"] for n in s["nodes"]], ["top", "chain"])
        with self.assertRaises(ValueError):
            sw.build(ranks, witness, {"t": ["a"]}, "missing")


if __name__ == "__main__":
    unittest.main()
