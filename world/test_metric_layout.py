"""Tests for world/metric_layout.py (MR-0038): the Jaccard metric on closures and its deterministic MDS layout.

    python3 world/test_metric_layout.py
"""
import importlib.util
import json
import math
import random
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("metric_layout", ROOT / "world" / "metric_layout.py")
ml = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ml)

FIX = json.loads((ROOT / "world" / "fixtures" / "metric" / "fixtures.json").read_text(encoding="utf-8"))
IVT = json.loads((ROOT / "ivt-cone.json").read_text(encoding="utf-8"))


def random_order(seed: int, n: int, p: float = 0.15):
    """A random order: place i may stand on any earlier place; ranks as longest chains."""
    rng = random.Random(seed)
    names = [f"p{i:03d}" for i in range(n)]
    down = {names[i]: {names[j] for j in range(i) if rng.random() < p} for i in range(n)}
    ranks = {}
    for nm in names:
        ranks[nm] = 1 + max((ranks[q] for q in down[nm]), default=-1)
    return down, ranks


class Jaccard(unittest.TestCase):
    def test_identical_closures_give_0_and_disjoint_give_1(self):
        self.assertEqual(ml.jaccard(0b1011, 0b1011), 0.0)
        self.assertEqual(ml.jaccard(0b0011, 0b1100), 1.0)

    def test_known_distances_on_the_diamond(self):
        f = FIX["diamond"]
        down = {k: set(v) for k, v in f["down"].items()}
        order, c = ml.closures(down, f["ranks"])
        for a, b, want in f["expected"]:
            self.assertAlmostEqual(ml.jaccard(c[a], c[b]), want, places=12)

    def test_triangle_inequality_on_random_orders(self):
        for seed in range(6):
            down, ranks = random_order(seed, 30)
            order, c = ml.closures(down, ranks)
            d = ml.distance_matrix(order, c)
            n = len(order)
            for i in range(n):
                self.assertEqual(d[i][i], 0.0)
                for j in range(n):
                    self.assertEqual(d[i][j], d[j][i])
                    if i != j:
                        self.assertGreater(d[i][j], 0.0)       # closures include the place: distinct places differ
                    for k in range(n):
                        self.assertLessEqual(d[i][k], d[i][j] + d[j][k] + 1e-12)


class MinHash(unittest.TestCase):
    def test_error_on_ivt_within_bounds(self):
        # k = 256: the standard error of one estimate is at most 1 / (2 sqrt k) = 0.031
        down, ranks, _ = ml.world_order(IVT)
        order, c = ml.closures(down, ranks)
        err = ml.minhash_error(order, ml.distance_matrix(order, c), ml.minhash_signatures(down, ranks))
        self.assertEqual(err["k"], 256)
        self.assertLess(err["mean_abs"], 0.03)
        self.assertLess(err["max_abs"], 0.15)

    def test_error_on_a_larger_random_order(self):
        down, ranks = random_order(7, 120, 0.05)
        order, c = ml.closures(down, ranks)
        err = ml.minhash_error(order, ml.distance_matrix(order, c), ml.minhash_signatures(down, ranks))
        self.assertLess(err["mean_abs"], 0.03)
        self.assertLess(err["max_abs"], 0.2)

    def test_signatures_are_deterministic(self):
        down, ranks = random_order(3, 20)
        self.assertEqual(ml.minhash_signatures(down, ranks), ml.minhash_signatures(down, ranks))
        self.assertEqual(ml.minhash_params()[:3], ml.minhash_params()[:3])


class Embedding(unittest.TestCase):
    def test_mds_is_deterministic_and_ignores_input_order(self):
        down, ranks, _ = ml.world_order(IVT)
        one = ml.metric_layout(down, ranks)["coords"]
        two = ml.metric_layout(down, ranks)["coords"]
        self.assertEqual(one, two)
        keys = list(down)
        random.Random(1).shuffle(keys)
        shuffled = ml.metric_layout({k: down[k] for k in keys}, dict(sorted(ranks.items(), reverse=True)))["coords"]
        self.assertEqual(one, shuffled)

    def test_height_stays_the_rank(self):
        down, ranks, _ = ml.world_order(IVT)
        for p, v in ml.metric_layout(down, ranks)["coords"].items():
            self.assertEqual(v["rank"], ranks[p])

    def test_canonical_sign_rule(self):
        down, ranks, _ = ml.world_order(IVT)
        axes = ml.metric_layout(down, ranks)["_axes"]
        for ax in axes:
            big = max(ax, key=abs)
            self.assertGreater(big, 0)
        flipped = ml.canonical_signs([[-v for v in ax] for ax in axes])
        self.assertEqual(flipped, axes)
        self.assertEqual(ml.canonical_signs([[1.0, -3.0, 2.0], [-0.5, 0.5, 0.1]]), [[-1.0, 3.0, -2.0], [0.5, -0.5, -0.1]])

    def test_exactly_planar_distances_give_stress_about_0(self):
        pts = FIX["planar"]
        d = [[math.dist(a, b) for b in pts] for a in pts]
        axes, vals = ml.classical_mds(d)
        e = ml.embedded(axes)
        self.assertLess(ml.stress1(d, e), 1e-9)
        self.assertLess(abs(vals[2]), 1e-9)                    # nothing beyond two dimensions
        # the fixture has exact ties (several pairs 5 apart); float noise in e splits them, so rho is just under 1
        self.assertGreater(ml.spearman(ml.pairs(d), ml.pairs(e)), 0.999)
        piv = ml.pivot_mds([[row[j] for row in d] for j in range(len(pts))])
        self.assertLess(ml.stress1(d, ml.embedded(piv)), 1e-9)

    def test_pivot_mds_with_every_place_as_pivot_equals_classical(self):
        down, ranks, _ = ml.world_order(IVT)
        order, c = ml.closures(down, ranks)
        d = ml.distance_matrix(order, c)
        axes, _ = ml.classical_mds(d)
        piv = ml.pivot_mds(d)                                   # d is symmetric: columns = rows
        for a, b in zip(axes, piv):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, places=6)

    def test_pivot_method_runs_and_is_deterministic(self):
        down, ranks = random_order(11, 80, 0.06)
        one = ml.metric_layout(down, ranks, method="pivot", pivots=12)
        two = ml.metric_layout(down, ranks, method="pivot", pivots=12)
        self.assertEqual(one["coords"], two["coords"])
        self.assertEqual(len(one["pivots"]), 12)


class Quality(unittest.TestCase):
    def test_spearman_known_values(self):
        self.assertAlmostEqual(ml.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertAlmostEqual(ml.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)
        self.assertAlmostEqual(ml.spearman([1, 1, 2], [1, 1, 2]), 1.0)

    def test_crossings_match_topology_py_for_the_barycentre_layout(self):
        r = ml.report(IVT)
        self.assertEqual(r["crossings"]["barycentre"], r["crossings"]["barycentre_topology_py"])

    def test_ivt_report_matches_the_stored_fixture(self):
        r = ml.report(IVT)
        stored = json.loads((ROOT / "world" / "fixtures" / "metric" / "ivt-jaccard-layout.json").read_text(encoding="utf-8"))
        self.assertEqual(r["coords"], stored["coords"])
        self.assertEqual(r["crossings"], stored["crossings"])
        self.assertAlmostEqual(r["stress1"], stored["stress1"], places=9)


GFIX = ROOT / "world" / "fixtures" / "gateways"
SCENE = ROOT / "world" / "fixtures" / "metric" / "scene-small.json"


def write_graph(tmp: Path, down: dict, ranks: dict) -> tuple[Path, Path]:
    """A random order as the two Lean exports: ranks (name, rank, chain) and edges (name, then its supports)."""
    r, e = tmp / "ranks.tsv", tmp / "edges.tsv"
    r.write_text("".join(f"{p}\t{ranks[p]}\t\n" for p in sorted(ranks)), encoding="utf-8")
    e.write_text("".join("\t".join([p, *sorted(down[p])]) + "\n" for p in sorted(down)), encoding="utf-8")
    return r, e


class SceneWorlds(unittest.TestCase):
    """MR-0040: layouts of scene worlds over the full graph (the MR-0031 fixture graph)."""

    def setUp(self):
        self.graph = ml.gateways.Graph(GFIX / "ranks.tsv", GFIX / "edges.tsv")
        self.scene = ml.scene_nodes(SCENE)

    def test_closures_are_taken_in_the_full_graph(self):
        g = self.graph
        places = [g.id[n] for n in ("p", "q", "c3", "d")]
        c, info = ml.world_bitsets(g, places)
        self.assertEqual(info["closure_size"], 9)            # p q x y z c3 d c2 c1
        self.assertEqual(info["cycle_edges_cut"], 0)
        # p and q share x, y, z, which are not among these four places: C(p) = {p,x,y,z}, C(q) = {q,x,y,z}
        self.assertAlmostEqual(ml.jaccard(c[g.id["p"]], c[g.id["q"]]), 1 - 3 / 5)
        self.assertAlmostEqual(ml.jaccard(c[g.id["c3"]], c[g.id["d"]]), 1 - 3 / 5)
        self.assertAlmostEqual(ml.jaccard(c[g.id["p"]], c[g.id["c3"]]), 1 - 1 / 7)   # only z in common

    def test_layout_covers_every_place_and_lists_the_rest(self):
        lay = ml.scene_layout(self.graph, self.scene, log=lambda *_: None)
        self.assertEqual(sorted(lay["places"]), ["c3", "d", "e", "p", "q", "x", "y"])
        self.assertEqual(lay["not_places"], ["District anchor"])
        self.assertEqual(lay["format"], "mathrpg-layout/1")
        self.assertIn("one", lay["measures"]["district_cohesion"]["districts"])

    def test_scale_matches_the_old_spread_and_centre(self):
        lay = ml.scene_layout(self.graph, self.scene, log=lambda *_: None)
        old = [(n["x"], n["z"]) for n in self.scene["nodes"] if n["name"] in lay["places"]]
        (ocx, ocz), osp = ml.spread(old)
        (ncx, ncz), nsp = ml.spread([tuple(v) for v in lay["places"].values()])
        self.assertAlmostEqual(nsp, osp, delta=0.01)
        self.assertAlmostEqual(ncx, ocx, delta=0.01)
        self.assertAlmostEqual(ncz, ocz, delta=0.01)

    def test_deterministic_bytes(self):
        one = json.dumps(ml.scene_layout(self.graph, self.scene, log=lambda *_: None), sort_keys=True)
        two = json.dumps(ml.scene_layout(ml.gateways.Graph(GFIX / "ranks.tsv", GFIX / "edges.tsv"),
                                         ml.scene_nodes(SCENE), log=lambda *_: None), sort_keys=True)
        self.assertEqual(one, two)

    def test_bitsets_and_minhash_agree(self):
        import tempfile
        down, ranks = random_order(41, 120, 0.06)
        with tempfile.TemporaryDirectory() as tmp:
            r, e = write_graph(Path(tmp), down, ranks)
            g = ml.gateways.Graph(r, e)
        places = sorted(g.id[p] for p in ranks if ranks[p] >= 3)
        c, _ = ml.world_bitsets(g, places)
        sig = ml.world_minhash(g, places)
        errs = [abs(ml.jaccard(c[a], c[b]) - ml.minhash_distance(sig[a], sig[b]))
                for i, a in enumerate(places) for b in places[i + 1:]]
        self.assertLess(sum(errs) / len(errs), 0.03)
        self.assertLess(max(errs), 0.2)

    def test_iterative_classical_mds_matches_jacobi(self):
        order, c = ml.closures(*random_order(42, 60, 0.1))
        d = ml.distance_matrix(order, c)
        a1, _ = ml.classical_mds(d)
        a2, _, _ = ml.classical_mds_iter(d)
        e1, e2 = ml.embedded(a1), ml.embedded(a2)
        worst = max(abs(e1[i][j] - e2[i][j]) for i in range(len(d)) for j in range(len(d)))
        self.assertLess(worst, 1e-6)

    def test_crossings_and_near_pairs_match_brute_force(self):
        rng = random.Random(43)
        rank = {i: rng.randrange(4) for i in range(40)}
        xs = {i: rng.choice([0.0, 0.5, 1.0, 1.5, 2.0, rng.random()]) for i in range(40)}
        roads = [(rng.randrange(40), rng.randrange(40)) for _ in range(150)]
        norm = []
        for p, q in roads:
            hi, lo = (p, q) if rank[p] > rank[q] else (q, p)
            if rank[hi] != rank[lo]:
                norm.append((rank[hi], rank[lo], xs[lo], xs[hi]))
        brute = sum(1 for i in range(len(norm)) for j in range(i + 1, len(norm))
                    if norm[i][:2] == norm[j][:2] and (norm[i][2] - norm[j][2]) * (norm[i][3] - norm[j][3]) < 0)
        self.assertEqual(ml.road_crossings(roads, rank, xs), brute)
        pts = {i: (rng.random(), rng.random()) for i in range(200)}
        r = 0.05
        bf = sum(1 for i in range(200) for j in range(i + 1, 200)
                 if (pts[i][0] - pts[j][0]) ** 2 + (pts[i][1] - pts[j][1]) ** 2 < r * r)
        self.assertEqual(ml.near_pairs(pts, r), bf)


if __name__ == "__main__":
    unittest.main()
