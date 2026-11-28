"""Tests for world/fractal.py on graphs whose dimension is known.

    py -3 world/test_fractal.py
"""
import importlib.util
import random
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("fractal", ROOT / "world" / "fractal.py")
fr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fr)


def path_graph(n):
    return [[i - 1] if i else [] for i in range(n)]


def grid(n):
    down = []
    for i in range(n):
        for j in range(n):
            d = []
            if i:
                d.append((i - 1) * n + j)
            if j:
                d.append(i * n + j - 1)
            down.append(d)
    return down


def binary_tree(depth):
    n = 2 ** (depth + 1) - 1
    return [[(i - 1) // 2] if i else [] for i in range(n)]


class KnownDimensions(unittest.TestCase):
    def test_path_is_one_dimensional(self):
        res = fr.measure(path_graph(400), samples=60)
        self.assertAlmostEqual(res["box_counting"]["d_B"], 1.0, delta=0.15)
        self.assertAlmostEqual(res["mass_radius"]["d_f"], 1.0, delta=0.15)

    def test_grid_is_two_dimensional(self):
        res = fr.measure(grid(80), samples=60)
        self.assertAlmostEqual(res["box_counting"]["d_B"], 2.0, delta=0.35)
        self.assertAlmostEqual(res["mass_radius"]["d_f"], 2.0, delta=0.35)
        self.assertIn("power law", res["mass_radius"]["verdict"])

    def test_tree_grows_exponentially(self):
        # a binary tree is the opposite of fractal: balls grow like 2^r
        # (seeds are mostly leaves, so balls grow like sqrt(2)^r; the exponential must fit better than a power)
        res = fr.measure(binary_tree(13), samples=60)
        self.assertGreater(res["mass_radius"]["exp_R2"], res["mass_radius"]["power_R2"])

    def test_cone_growth_on_a_chain(self):
        # in a chain the cone of the place at rank r has r + 1 members: k = 1
        down = path_graph(300)
        res = fr.measure(down, ranks=list(range(300)), cone_samples=100)
        self.assertAlmostEqual(res["cone_growth"]["k"], 1.0, delta=0.05)

    def test_reads_the_lean_edge_format(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "e.tsv"
            p.write_text("t\tl1\tl2\nl1\td\nl2\td\nd\n", encoding="utf-8")
            names, down = fr.read_edges(str(p))
            self.assertEqual(len(names), 4)
            self.assertEqual(sorted(names[q] for q in down[names.index("t")]), ["l1", "l2"])


if __name__ == "__main__":
    unittest.main()
