import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mining_test as mt  # noqa: E402


def row(**kw):
    r = {"name": "x", "kind": "Π", "n": "2", "hidden": "0", "fun_n": "0", "module": "Mathlib.Analysis.Normed.Basic"}
    r.update(kw)
    return r


class MiningTest(unittest.TestCase):
    def test_places_skip_excluded_and_reused_names(self):
        lit = {"excluded_names": {"C": ""}, "with_mathlib": [
            {"id": "a", "theorem": "t", "mathlib": ["A", "B"]}, {"id": "b", "theorem": "t", "mathlib": ["A", "D"]},
            {"id": "c", "theorem": "t", "mathlib": ["C"]}]}
        self.assertEqual([(r["id"], r["place"]) for r in mt.places(lit)], [("a", "A"), ("b", "D")])

    def test_split_is_fixed_and_covers_everything(self):
        rows = [{"place": f"p{i}"} for i in range(7)]
        a1, b1 = mt.split(rows)
        a2, b2 = mt.split(list(reversed(rows)))
        self.assertEqual(a1, a2)
        self.assertEqual(len(a1), 4)
        self.assertEqual(sorted(r["place"] for r in a1 + b1), sorted(r["place"] for r in rows))

    def test_form_rule(self):
        self.assertTrue(mt.fits(row()))
        self.assertTrue(mt.fits(row(n="1", hidden="2")))
        self.assertFalse(mt.fits(row(n="1", hidden="0")))
        self.assertFalse(mt.fits(row(kind="Σ")))
        self.assertFalse(mt.fits(row(fun_n="2")))
        self.assertFalse(mt.fits(row(fun_n="")))
        self.assertFalse(mt.fits(row(module="Mathlib.Data.Fintype.Card")))
        self.assertFalse(mt.fits(None))


if __name__ == "__main__":
    unittest.main()
