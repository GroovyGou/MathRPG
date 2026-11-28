"""Tests for world/interval_dim.py: the Myrheim–Meyer function and sprinklings of known dimension.

    py -3 world/test_interval_dim.py
"""
import importlib.util
import math
import random
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("interval_dim", ROOT / "world" / "interval_dim.py")
mm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mm)


def diamond_sprinkling(d, n, seed):
    """n random points in the causal diamond of (1+(d-1))-dimensional Minkowski space between (0,0) and (2,0),
    with the order "q stands on p" when q is in the causal future of p. Returns down-lists (all relations)."""
    rng = random.Random(seed)
    pts = []
    while len(pts) < n:
        t = rng.uniform(0, 2)
        x = [rng.uniform(-1, 1) for _ in range(d - 1)]
        r = math.sqrt(sum(c * c for c in x))
        if r <= t and r <= 2 - t:
            pts.append((t, x))

    def before(p, q):
        dt = q[0] - p[0]
        return dt > 0 and math.sqrt(sum((a - b) ** 2 for a, b in zip(p[1], q[1]))) <= dt
    return [[j for j in range(n) if before(pts[j], pts[i])] for i in range(n)]


class MyrheimMeyer(unittest.TestCase):
    def test_known_values(self):
        self.assertAlmostEqual(mm.ordering_fraction_of_dimension(1), 1.0, places=9)
        self.assertAlmostEqual(mm.ordering_fraction_of_dimension(2), 0.5, places=9)
        self.assertAlmostEqual(mm.ordering_fraction_of_dimension(4), 0.1, places=9)
        for d in (1.5, 2, 3, 4, 6):
            self.assertAlmostEqual(mm.dimension_of_fraction(mm.ordering_fraction_of_dimension(d)), d, places=6)

    def test_sprinklings_give_their_dimension(self):
        for d in (2, 3, 4):
            down = diamond_sprinkling(d, 500, seed=d)
            h = mm.heights(down)
            related, n = mm.ordering_fraction(list(range(len(down))), down, dict(enumerate(h)))
            est = mm.dimension_of_fraction(related / (n * (n - 1) / 2))
            self.assertAlmostEqual(est, d, delta=0.35, msg=f"d = {d}")

    def test_transitive_closure_is_counted(self):
        # a chain given only by its covers still has every pair related: f = 1, d = 1
        down = [[i - 1] if i else [] for i in range(30)]
        h = mm.heights(down)
        related, n = mm.ordering_fraction(list(range(30)), down, dict(enumerate(h)))
        self.assertEqual(related, 30 * 29 // 2)

    def test_sampled_intervals_on_a_sprinkling(self):
        down = diamond_sprinkling(2, 600, seed=7)
        up = [[] for _ in down]
        for p, qs in enumerate(down):
            for q in qs:
                up[q].append(p)
        h = mm.heights(down)
        s = mm.summary(mm.sample_intervals(down, up, h, 40, random.Random(1)))
        self.assertGreater(s["intervals"], 10)
        self.assertAlmostEqual(s["median_d"], 2.0, delta=0.4)


if __name__ == "__main__":
    unittest.main()
