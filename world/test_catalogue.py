"""MR-0048 tests on a hand-made graph and a yaml in the shape of Mathlib's docs/1000.yaml."""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures" / "catalogue"
_spec = importlib.util.spec_from_file_location("catalogue", HERE / "catalogue.py")
catalogue = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(catalogue)


def run(tmp: Path):
    args = catalogue.argparse.Namespace(
        yaml=str(FIX / "mini.yaml"), ranks=str(FIX / "ranks.tsv"), edges=str(FIX / "edges.tsv"),
        modules=str(FIX / "modules.tsv"), kinds=str(FIX / "kinds.tsv"), keys=str(FIX / "keys.tsv"),
        compass=str(FIX / "compass.json"), scene=[], statement=["norm"],
        out_catalogue=str(tmp / "c.json"), out_atlas=str(tmp / "a.json"))
    return catalogue.build(args, log=lambda *_: None)


class Yaml(unittest.TestCase):
    def test_subset(self):
        e = catalogue.parse_yaml((FIX / "mini.yaml").read_text(encoding="utf-8"))
        self.assertEqual(list(e), ["Q1", "Q2", "Q3", "Q4", "Q5"])
        self.assertEqual(e["Q2"]["title"], "Infinitude of primes")             # quotes removed
        self.assertEqual(e["Q2"]["decls"], ["inf_primes", "mul_comm"])
        self.assertEqual(e["Q4"]["comment"], "on-going: see elsewhere")
        self.assertEqual([f["id"] for f in catalogue.formalised(e)], ["Q1", "Q2", "Q5"])
        self.assertEqual(catalogue.statements(e), [{"id": "Q4", "title": "A statement", "statement": "PropDef"}])

    def test_list_indent_and_spaced_colon(self):
        e = catalogue.parse_yaml("Q9:\n  title: T\n  authors : A, B\n  decls:\n   - a\n    - b\n  - c\n")
        self.assertEqual(e["Q9"]["decls"], ["a", "b", "c"])
        self.assertEqual(e["Q9"]["authors"], "A, B")

    def test_rejects_unknown_shape(self):
        with self.assertRaises(ValueError):
            catalogue.parse_yaml("Q1:\n title: one space\n")


class Worlds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.cat, cls.atlas = run(cls.tmp)
        cls.w = {w["id"]: w for w in cls.cat["worlds"]}

    def test_counts_and_unmapped(self):
        self.assertEqual(self.cat["counts"]["formalised"], 3)
        self.assertEqual(self.w["Q5"]["unmapped"], ["no_such_decl"])
        self.assertEqual(self.w["Q5"]["size"], 0)
        self.assertNotIn("Q5", {r["id"] for r in self.atlas["regions"] if "position" in r})
        self.assertIn("Q5", {r["id"] for r in self.atlas["regions"]})                  # listed, never dropped

    def test_closures_and_union(self):
        self.assertEqual(self.w["Q1"]["size"], 6)       # binom, pow, mul, add_comm, add, Nat
        # Q2 = inf_primes ∪ mul_comm: inf_primes, prime, mul, add, Nat, add_comm, mul_comm
        self.assertEqual(self.w["Q2"]["size"], 7)
        self.assertEqual(self.w["Q2"]["world_type"]["declared"], 2)
        self.assertEqual(self.w["Q2"]["world_type"]["tops"], 2)
        self.assertEqual(self.w["Q1"]["world_type"]["tops"], 1)
        self.assertEqual(self.w["Q1"]["rank_max"], 4)

    def test_statement_worlds(self):
        s = self.w["statement:PropDef"]
        self.assertEqual(s["kind"], "statement")
        self.assertEqual(s["statement"]["proved_by_in_keys_table"], ["propdef_holds"])
        self.assertEqual(self.w["statement:norm"]["statement"]["proved_by_in_keys_table"], [])

    def test_pairs_match_brute_force(self):
        import importlib
        g = catalogue.gateways.Graph(str(FIX / "ranks.tsv"), str(FIX / "edges.tsv"))
        def clos(names):
            m = g.closure([g.id[n] for n in names])
            return {g.names[i] for i, v in enumerate(m) if v}
        sets = {w["id"]: clos(w["places"]) for w in self.cat["worlds"] if w.get("size")}
        got = {tuple(p["worlds"]): p for p in self.atlas["pairs"]}
        for a, b in combinations(sorted(sets, key=lambda k: [x["id"] for x in self.cat["worlds"]].index(k)), 2):
            p = got[(a, b)]
            inter = len(sets[a] & sets[b])
            self.assertEqual(p["shared"], inter)
            self.assertAlmostEqual(p["jaccard_distance"], 1 - inter / len(sets[a] | sets[b]), places=6)

    def test_positions_and_compass(self):
        r = {x["id"]: x for x in self.atlas["regions"]}
        self.assertEqual(r["Q1"]["position"]["height"], self.w["Q1"]["rank_median"])
        self.assertIn(self.w["Q2"]["dominant_area"], ("Mathlib.Algebra", "Mathlib.NumberTheory"))

    def test_determinism(self):
        tmp2 = Path(tempfile.mkdtemp())
        c2, a2 = run(tmp2)
        self.assertEqual(catalogue.dump(c2), catalogue.dump(self.cat))
        self.assertEqual(catalogue.dump(a2), catalogue.dump(self.atlas))


if __name__ == "__main__":
    unittest.main()
