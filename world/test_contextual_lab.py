import importlib.util
import itertools
import json
import random
import unittest
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("contextual_lab", ROOT / "world/contextual_lab.py")
cl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cl)
_spec = importlib.util.spec_from_file_location("aphorism_lab", ROOT / "world/aphorism_lab.py")
lab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lab)

CHSH = [("a0", "b0"), ("a0", "b1"), ("a1", "b0"), ("a1", "b1")]
BITS = {m: [0, 1] for m in ("a0", "a1", "b0", "b1")}


def box(fn):
    """Bell box over the CHSH contexts: fn(x, y) -> {(a, b): probability}."""
    return {(f"a{x}", f"b{y}"): fn(x, y) for x in (0, 1) for y in (0, 1)}


def pr(x, y):
    return {(a, b): F(1, 2) for a in (0, 1) for b in (0, 1) if a ^ b == x * y}


def uniform(x, y):
    return {(a, b): F(1, 4) for a in (0, 1) for b in (0, 1)}


def mix(p, m1, m2):
    out = {}
    for c in m1:
        keys = set(m1[c]) | set(m2[c])
        out[c] = {s: p * m1[c].get(s, 0) + (1 - p) * m2[c].get(s, 0) for s in keys}
    return out


class Simplex(unittest.TestCase):
    def test_textbook_lp(self):
        # max 3x + 5y, x <= 4, 2y <= 12, 3x + 2y <= 18  ->  36 at (2, 6)
        value, x = cl.simplex_max([3, 5], [[1, 0], [0, 2], [3, 2]], [4, 12, 18])
        self.assertEqual((value, x), (36, [2, 6]))

    def test_degenerate_lp_terminates(self):
        # a classic cycling example under the largest-coefficient rule (Beale 1955); Bland's rule terminates
        c = [F(3, 4), -150, F(1, 50), -6]
        A = [[F(1, 4), -60, F(-1, 25), 9], [F(1, 2), -90, F(-1, 50), 3], [0, 0, 1, 0]]
        value, x = cl.simplex_max(c, A, [0, 0, 1])
        self.assertEqual(value, F(1, 20))

    def test_negative_rhs_refused(self):
        with self.assertRaises(ValueError):
            cl.simplex_max([1], [[1]], [-1])


class ContextualFraction(unittest.TestCase):
    def test_noncontextual_box(self):
        det = box(lambda x, y: {(0, 0): F(1)})
        self.assertEqual(cl.contextual_fraction(det, BITS)["CF"], 0)
        self.assertEqual(cl.contextual_fraction(box(uniform), BITS)["CF"], 0)

    def test_pr_box_is_strongly_contextual(self):
        self.assertEqual(cl.contextual_fraction(box(pr), BITS)["CF"], 1)

    def test_mixtures(self):
        det = box(lambda x, y: {(0, 0): F(1)})                 # saturates CHSH = 2
        for p in (F(1, 4), F(1, 2), F(3, 4)):
            self.assertEqual(cl.contextual_fraction(mix(p, box(pr), det), BITS)["CF"], p)
        # isotropic: p PR + (1 - p) uniform has CHSH 4p, CF = max(0, 2p - 1)
        self.assertEqual(cl.contextual_fraction(mix(F(1, 2), box(pr), box(uniform)), BITS)["CF"], 0)
        self.assertEqual(cl.contextual_fraction(mix(F(3, 4), box(pr), box(uniform)), BITS)["CF"], F(1, 2))

    def test_sample_lemma(self):
        # context-independent values on the same samples: always a global section
        rng = random.Random(7)
        samples = [{m: rng.randint(0, 1) for m in BITS} for _ in range(37)]
        rows = {c: [tuple(s[m] for m in c) for s in samples] for c in CHSH}
        model = cl.empirical(rows)
        self.assertEqual(cl.contextual_fraction(model, BITS)["CF"], 0)
        self.assertEqual(cl.signalling(model)["max"], 0)

    def test_signalling_bound_and_cbd(self):
        # a deterministic model where b0 reads 1 with a0 and 0 with a1: CF 1, all of it forced by signalling
        model = {("a0", "b0"): {(0, 1): F(1)}, ("a0", "b1"): {(0, 0): F(1)},
                 ("a1", "b0"): {(0, 0): F(1)}, ("a1", "b1"): {(0, 0): F(1)}}
        self.assertEqual(cl.signalling(model)["max"], 1)
        self.assertEqual(cl.contextual_fraction(model, BITS)["CF"], 1)
        self.assertFalse(cl.cbd_cyclic(model, ["a0", "b0", "a1", "b1"], plus=1)["contextual"])

    def test_cbd_pr_box_and_deterministic_systems(self):
        order = ["a0", "b0", "a1", "b1"]
        r = cl.cbd_cyclic(box(pr), order, plus=1)
        self.assertEqual((r["s_odd"], r["bound"], r["contextual"]), (4, 2, True))
        self.assertFalse(cl.cbd_cyclic(box(uniform), order, plus=1)["contextual"])
        # every deterministic system is noncontextual in CbD, whatever its signalling
        for values in itertools.product((0, 1), repeat=8):
            model = {c: {(values[2 * k], values[2 * k + 1]): F(1)} for k, c in enumerate(CHSH)}
            self.assertFalse(cl.cbd_cyclic(model, order, plus=1)["contextual"], values)

    def test_signalling_lower_bounds_cf(self):
        rng = random.Random(3)
        for _ in range(30):
            model = {}
            for c in CHSH:
                w = [rng.randint(0, 3) for _ in range(4)]
                w[0] += 1
                model[c] = {s: F(k, sum(w)) for s, k in zip(itertools.product((0, 1), repeat=2), w)}
            self.assertGreaterEqual(cl.contextual_fraction(model, BITS)["CF"], cl.signalling(model)["max"])


class WorldValues(unittest.TestCase):
    class Toy:
        """t stands on a and b; a on c; b on c and d; c on e (the aphorism lab's toy)."""
        def __init__(self):
            self.names = ["t", "a", "b", "c", "d", "e"]
            self.id = {n: i for i, n in enumerate(self.names)}
            self.rank = [3, 2, 2, 1, 0, 0]
            self._down = {0: [1, 2], 1: [3], 2: [3, 4], 3: [5], 4: [], 5: []}

        def down(self, i):
            return self._down[i]

        def closure(self, seeds):
            seen = bytearray(6)
            stack = list(seeds)
            for s in seeds:
                seen[s] = 1
            while stack:
                for u in self._down[stack.pop()]:
                    if not seen[u]:
                        seen[u] = 1
                        stack.append(u)
            return seen

    def test_chain_on_a_cut_map(self):
        g = self.Toy()
        full = lab.cone(g, 0, None)
        self.assertEqual(cl.chain_on(g, lab, 0, full, "small"), [0, 1, 3, 5])
        cut = lab.cone(g, 0, 2)                                  # e is cut off: the chain ends at c
        self.assertEqual(cl.chain_on(g, lab, 0, cut, "small"), [0, 1, 3])
        self.assertEqual(cl.chain_on(g, lab, 0, cut, "large"), [0, 2, 4])   # the cut makes c and d tie


class Results(unittest.TestCase):
    def test_committed_results(self):
        path = ROOT / "rank/aphorism-contextual.json"
        if not path.exists():
            self.skipTest("rank/aphorism-contextual.json not written yet")
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], cl.FORMAT)
        for name, r in doc["versions"]["mathlib"].items():      # the sample lemma on real data
            self.assertEqual(r["CF"], 0, name)
            self.assertEqual(r["signalling_max"], 0, name)
        for version in doc["versions"].values():
            for r in version.values():
                self.assertGreaterEqual(r["CF"] + 1e-12, r["signalling_max"])


if __name__ == "__main__":
    unittest.main()
