import itertools
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lrat_check as lc  # noqa: E402
import tseitin as ts  # noqa: E402


def models(nvar, clauses, project=None):
    count = 0
    for bits in itertools.product([False, True], repeat=nvar):
        if all(any(bits[abs(l) - 1] == (l > 0) for l in c) for c in clauses):
            count += 1
    return count


class Encodings(unittest.TestCase):
    def test_odd_charge_is_unsat_and_even_has_the_cycle_space(self):
        k4 = ts.complete(4)
        nvar, cl = ts.cnf(k4, 0)
        self.assertEqual(models(nvar, cl), 0)
        even = [c for v in sorted(ts.incidence(k4)) for c in ts.parity_clauses(ts.incidence(k4)[v], 0)]
        self.assertEqual(models(6, even), 2 ** (6 - 4 + 1))

    def test_split_and_frames_keep_unsatisfiability(self):
        k5 = ts.complete(5)
        for frame in ("split", "shuffle1", "charge_last"):
            nvar, cl = ts.frame_cnf(k5, frame)
            self.assertEqual(models(nvar, cl), 0, frame)
        nvar, cl = ts.cnf(k5, 0, split=True)
        self.assertGreater(nvar, 10)
        self.assertLessEqual(max(len(c) for c in cl), 3)

    def test_gf2_certificate(self):
        for edges in (ts.complete(4), ts.petersen(), ts.grid(3), ts.k3n(3)):
            g = ts.gf2(edges, 0)
            self.assertTrue(g["unsat"])
            self.assertTrue(ts.check_certificate(edges, 0, g["certificate"]))
            self.assertEqual(g["rank"], ts.n_vertices(edges) - 1)
        self.assertFalse(ts.check_certificate(ts.complete(4), 0, [1, 2]))

    def test_graph_measures(self):
        self.assertEqual(ts.treewidth_bound(ts.complete(6)), 5)
        self.assertEqual(ts.treewidth_bound([(0, 1), (1, 2), (1, 3)]), 1)
        self.assertAlmostEqual(ts.lambda2(ts.complete(6)), 6.0, places=3)
        self.assertAlmostEqual(ts.lambda2(ts.petersen()), 2.0, places=3)

    def test_families(self):
        self.assertEqual(len(ts.petersen()), 15)
        self.assertEqual(len(ts.grid(4, torus=True)), 32)
        g = ts.random_regular3(20, 1)
        self.assertEqual(len(g), 30)
        self.assertEqual(g, ts.random_regular3(20, 1))


class Report(unittest.TestCase):
    def test_report_on_made_up_runs(self):
        import tseitin_report as tr
        frames = ["base", "shuffle1"]
        inst = []
        for fam, k in (("grid", 0.05), ("regular3_s1", 0.4)):
            for n in range(8, 40, 4):
                c = int(10 * 2.718 ** (k * n))
                inst.append({"family": fam, "size": n, "vertices": n, "edges": n + 3, "treewidth_bound": n // 4 + (3 if fam != "grid" else 0),
                             "gf2": {"row_ops": n * n, "certificate_checked": True},
                             "frames": {"base": {"status": "unsat", "conflicts": c, "own_check": "verified"},
                                        "shuffle1": {"status": "unsat", "conflicts": c + n, "own_check": "verified"}}})
        rep = tr.report({"frames": frames, "instances": inst})
        self.assertEqual(rep["P1"]["state"], "holds")
        self.assertEqual(rep["P2"]["b"]["state"], "holds")
        self.assertTrue(rep["P3"]["a_ops_within_m3"])
        self.assertEqual(rep["P3"]["b"]["state"], "holds")
        self.assertEqual(rep["P4"]["state"], "holds")
        inst[0]["frames"]["base"]["own_check"] = "refused: x"
        self.assertEqual(tr.report({"frames": frames, "instances": inst})["P4"]["state"], "fails")


class Expanded(unittest.TestCase):
    def test_expanded_graph_is_the_split_cnf(self):
        for g in (ts.complete(5), ts.complete(7), ts.kab(4, 6), ts.random_regular(12, 5, 11), ts.petersen()):
            h, last = ts.expanded_graph(g)
            nv, cl = ts.cnf(g, 0, split=True)
            hv, hcl = ts.cnf(h, last[0])
            self.assertEqual(nv, hv)
            self.assertEqual({frozenset(c) for c in cl}, {frozenset(c) for c in hcl})
            self.assertLessEqual(max(len(x) for x in ts.incidence(h).values()), 3)

    def test_expanded_k5_by_hand(self):
        h, last = ts.expanded_graph(ts.complete(5))
        self.assertEqual(ts.n_vertices(h), 15)
        self.assertEqual(len(h), 10 + 10)
        self.assertEqual(last[0], 2)
        self.assertEqual(ts.expanded_graph(ts.petersen())[0], ts.petersen())

    def test_generators(self):
        for n, d in ((8, 6), (12, 5), (20, 4)):
            g = ts.random_regular(n, d, 11)
            self.assertEqual(len(g), n * d // 2)
            self.assertTrue(all(len(x) == d for x in ts.incidence(g).values()))
            self.assertEqual(g, ts.random_regular(n, d, 11))
        self.assertEqual(ts.random_regular(20, 3, 1), ts.random_regular3(20, 1))
        self.assertEqual(len(ts.kab(4, 6)), 24)
        self.assertEqual(ts.kab(3, 5), ts.k3n(5))
        self.assertEqual(ts.treewidth_bound(ts.kab(4, 4)), 4)
        self.assertTrue(set(ts.FAMILIES_4B) >= {"reg3_s11", "reg6_s13", "kaa", "kaa2"})
        nv, cl = ts.frame_cnf(ts.complete(5), "split_shuffle1")
        self.assertEqual(models(nv, cl), 0)

    def test_report_4b_on_made_up_runs(self):
        import tseitin_report_4b as tr
        inst = []
        for d in (3, 4, 5, 6):
            for s in (11, 12, 13):
                for n in range(8, 22, 2):
                    base = int(10 * 2.718 ** (0.1 * d * n))
                    split = base if d == 3 else int(10 * 2.718 ** (0.25 * n)) + s
                    inst.append({"family": f"reg{d}_s{s}", "size": n, "vertices": n, "edges": n * d // 2,
                                 "treewidth_bound": n // 2 + d, "degree_max": d,
                                 "expanded": {"treewidth_bound": n + (s % 2)}, "split_same_cnf_as_base": d == 3,
                                 "frames": {"base": {"status": "unsat", "conflicts": base, "own_check": "verified"},
                                            "split": {"status": "unsat", "conflicts": split, "own_check": "verified"},
                                            "split_shuffle1": {"status": "unsat", "conflicts": split + 1,
                                                               "own_check": "verified"}}})
        rep = tr.report({"frames": ["base", "split", "split_shuffle1"], "instances": inst})
        self.assertEqual(rep["E1"]["common_size"], 20)
        self.assertEqual(rep["E1"]["state"], "holds")
        self.assertEqual(rep["E1b"]["state"], "holds")
        self.assertEqual(rep["E3"]["state"], "holds")
        self.assertEqual(rep["E4"]["state"], "holds")
        self.assertIn(rep["E2"]["state"], ("holds", "fails", "undecided"))
        inst[-1]["frames"]["base"] = {"status": "timeout", "conflicts": None}
        self.assertEqual(tr.report({"frames": ["base"], "instances": inst})["E1"]["common_size"], 18)
        inst[0]["frames"]["split"]["conflicts"] += 1
        self.assertEqual(tr.report({"frames": ["base"], "instances": inst})["E3"]["state"], "fails")
        inst[1]["frames"]["split"]["own_check"] = "refused: x"
        self.assertEqual(tr.report({"frames": ["base"], "instances": inst})["E4"]["state"], "fails")


class Lrat(unittest.TestCase):
    def test_good_proof(self):
        cl = [[1, 2], [-1, 2], [1, -2], [-1, -2]]
        r = lc.check(cl, ["5 1 0 1 3 0", "6 0 5 2 4 0"])
        self.assertTrue(r["empty_clause"])

    def test_bad_proofs_are_refused(self):
        cl = [[1, 2], [-1, 2], [1, -2], [-1, -2]]
        for proof in (["5 1 0 1 0"], ["5 1 0 2 4 0"], ["5 1 0 -1 0"], ["5 1 0 9 0"]):
            with self.assertRaises(lc.LratError):
                lc.check(cl, proof)

    def test_deletion(self):
        cl = [[1], [-1]]
        with self.assertRaises(lc.LratError):
            lc.check(cl, ["3 d 1 0", "4 0 1 2 0"])


if __name__ == "__main__":
    unittest.main()
