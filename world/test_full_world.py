"""Tests for world/full_world.py: the places under a summit scene, on its ground."""
from __future__ import annotations

import gzip
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location("full_world", Path(__file__).with_name("full_world.py"))
fw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fw)

# top (3) on a (2) and b (1); a on c (0); "off" (5) stands on c but is not under top.
RANKS = "top\t3\ta\na\t2\tc\nb\t1\t\nc\t0\t\noff\t5\tc\n"
EDGES = "top\ta\tb\na\tc\noff\tc\n"
LAYOUT = "top\t3\t0\t0\na\t2\t1\t0\nb\t1\t0\t1\nc\t0\t2\t2\noff\t5\t9\t9\n"
SCENE = {"root": "top", "nodes": [{"name": "top"}, {"name": "a"}],
         "ground": {"cx": 1.0, "cz": 0.0, "scale": 10.0, "height": 1.0}}


class Full(unittest.TestCase):
    def test_lower_places_on_the_scene_ground(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "r.tsv").write_text(RANKS, encoding="utf-8")
            with gzip.open(t / "e.tsv.gz", "wt", encoding="utf-8") as f:
                f.write(EDGES)
            (t / "l.tsv").write_text(LAYOUT, encoding="utf-8")
            (t / "s.json").write_text(json.dumps(SCENE), encoding="utf-8")
            out = t / "o.tsv.gz"
            self.assertEqual(fw.main([str(t / "r.tsv"), str(t / "e.tsv.gz"), str(t / "l.tsv"), str(t / "s.json"),
                                      "--out", str(out)]), 0)
            lines = gzip.open(out, "rt", encoding="utf-8").read().splitlines()
        self.assertEqual(lines[0], fw.FORMAT_LINE)
        # b and c only: top and a are in the scene, off is not under top; highest first; (x-1)*10, (z-0)*10
        self.assertEqual(lines[1:], ["b\t1\t-10\t10", "c\t0\t10\t20"])

    def test_missing_layout_is_refused(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "r.tsv").write_text(RANKS, encoding="utf-8")
            (t / "e.tsv").write_text(EDGES, encoding="utf-8")
            g = fw.gw.Graph(t / "r.tsv", t / "e.tsv")
        with self.assertRaises(ValueError):
            fw.lower_places(g, "top", SCENE, {"b": (0.0, 0.0)})


if __name__ == "__main__":
    unittest.main()
