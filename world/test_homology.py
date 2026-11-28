"""Tests for world/homology.py on posets whose homology is known by hand.

    py -3 world/test_homology.py
"""
import importlib.util
import itertools
import json
import random
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("homology", ROOT / "world" / "homology.py")
hom = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hom)
topo = hom.topo


def poset(down):
    """down: name -> what it stands on (any, not only covers); returns the strictly-below sets (topology.below_sets)."""
    ranks = {}

    def r(p):
        if p not in ranks:
            ranks[p] = 0 if not down[p] else 1 + max(r(q) for q in down[p])
        return ranks[p]
    for p in down:
        r(p)
    return topo.below_sets(down, ranks)


def with_top(down):
    """The same poset with a top "T" above everything: its proper part is the original poset."""
    return poset({**down, "T": set(down)})


def face_poset(vertices, faces_of_top):
    """Nonempty faces of a simplicial complex given by its maximal faces, ordered by inclusion."""
    faces = set()
    for f in faces_of_top:
        for k in range(1, len(f) + 1):
            faces |= {frozenset(c) for c in itertools.combinations(sorted(f), k)}
    name = lambda f: "".join(sorted(f))
    return {name(f): {name(g) for g in faces if g < f} for f in faces}


def nonzero(betti):
    return {k: b for k, b in betti.items() if b}


class KnownPosets(unittest.TestCase):
    def test_chain_is_contractible(self):
        down = {"a": set(), "b": {"a"}, "c": {"a", "b"}, "d": {"a", "b", "c"}}
        below = with_top(down)
        for reduce in (True, False):
            h = hom.homology(below["T"], below, reduce=reduce)
            self.assertEqual(nonzero(h["betti"]), {})
        self.assertEqual(hom.homology(below["T"], below)["core"], 1)       # a chain reduces to one point
        self.assertEqual(hom.realm("T", below)["euler_ok"], True)

    def test_two_incomparable_points_are_s0(self):
        below = with_top({"x": set(), "y": set()})
        r = hom.realm("T", below)
        self.assertEqual(nonzero(r["betti"]), {0: 1})
        self.assertEqual(r["mu"], 1)
        self.assertTrue(r["euler_ok"])
        self.assertEqual(r["removed"], 0)                                  # S0 is already a core

    def test_hollow_triangle_is_a_circle(self):
        below = poset(face_poset("abc", ["ab", "bc", "ac"]))
        self.assertEqual(len(below), 6)
        for reduce in (True, False):
            self.assertEqual(nonzero(hom.homology(below, below, reduce=reduce)["betti"]), {1: 1})

    def test_tetrahedron_boundary_is_a_2_sphere(self):
        # the proper part of the face lattice of the tetrahedron's boundary: the 14 nonempty faces of dimension <= 2
        down = face_poset("abcd", ["abc", "abd", "acd", "bcd"])
        self.assertEqual(len(down), 14)
        below = with_top(down)
        r = hom.realm("T", below)
        self.assertEqual(nonzero(r["betti"]), {2: 1})
        self.assertEqual(r["mu"], 1)
        self.assertTrue(r["euler_ok"])
        self.assertEqual(nonzero(hom.homology(below["T"], below, reduce=False)["betti"]), {2: 1})

    def test_empty_proper_part(self):
        below = poset({"T": set()})
        r = hom.realm("T", below)
        self.assertEqual(r["betti"], {-1: 1})
        self.assertEqual(r["mu"], -1)
        self.assertTrue(r["euler_ok"])

    def test_too_many_chains_is_refused_with_a_message(self):
        down = {f"p{i}": {f"p{j}" for j in range(i)} for i in range(12)}     # a 12-chain: 4095 chains
        below = with_top(down)
        with self.assertRaises(hom.TooManyChains) as caught:
            hom.order_complex(below["T"], below, max_chains=100)
        self.assertIn("4,095 chains", str(caught.exception))
        self.assertIn("refused", hom.realm("T", below, max_chains=0)["refused"])
        self.assertEqual(hom.chain_counts(below["T"], below)[:2], [12, 66])


def random_down(rng, n, p):
    names = [f"v{i}" for i in range(n)]
    return {names[i]: {names[j] for j in range(i) if rng.random() < p} for i in range(n)}


class Reduction(unittest.TestCase):
    def test_reduction_keeps_betti_numbers(self):
        cases = [poset(face_poset("abc", ["ab", "bc", "ac"])),
                 poset(face_poset("abcd", ["abc", "abd", "acd", "bcd"])),
                 poset(face_poset("abcde", ["ab", "bc", "cd", "de", "ea", "ac"])),     # two loops: b~1 = 2
                 poset({"d": set(), "l1": {"d"}, "l2": {"d"}, "t": {"l1", "l2", "d"}})]
        rng = random.Random(20261122)
        cases += [poset(random_down(rng, rng.randint(3, 11), rng.choice((0.2, 0.35, 0.5)))) for _ in range(60)]
        removed_any = False
        for below in cases:
            full = hom.homology(below, below, reduce=False)
            red = hom.homology(below, below, reduce=True)
            self.assertEqual(nonzero(red["betti"]), nonzero(full["betti"]))
            self.assertEqual(red["core"] + red["removed"], full["size"])
            removed_any |= red["removed"] > 0
        self.assertTrue(removed_any)
        self.assertEqual(nonzero(hom.homology(cases[2], cases[2])["betti"]), {1: 2})


class EulerPoincare(unittest.TestCase):
    def test_alternating_sum_equals_mobius_on_random_posets(self):
        rng = random.Random(6)
        for _ in range(80):
            below = with_top(random_down(rng, rng.randint(1, 10), rng.choice((0.15, 0.3, 0.5, 0.7))))
            for reduce in (True, False):
                h = hom.homology(below["T"], below, reduce=reduce)
                self.assertEqual(h["euler"], topo.mobius_to_top("T", below), below)


class IVTWorld(unittest.TestCase):
    def test_ivt_realm_passes_euler_poincare(self):
        env = json.loads((ROOT / "ivt-cone.json").read_text(encoding="utf-8"))
        ranks, below, root = hom.world_order(env)
        self.assertEqual(root, topo.analyse(env)["root"])
        r = hom.realm(root, below)
        if "refused" in r:
            self.skipTest(r["refused"])
        self.assertTrue(r["euler_ok"], r)
        self.assertEqual(r["mu"], 1)
        self.assertLess(r["core"], r["size"])


if __name__ == "__main__":
    unittest.main()
