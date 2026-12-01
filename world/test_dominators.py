import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dominators as dm  # noqa: E402


def graph(edges):
    return lambda v: edges.get(v, [])


class Dominators(unittest.TestCase):
    def test_a_single_gate_dominates(self):
        g = graph({0: [1], 1: [2, 3], 2: [4], 3: [4]})
        self.assertEqual(dm.dominator_chain(g, 0), [1, 4])

    def test_two_routes_leave_no_gate(self):
        g = graph({0: [1, 2], 1: [3], 2: [4]})
        self.assertEqual(dm.dominator_chain(g, 0), [])

    def test_gates_in_series(self):
        g = graph({0: [1], 1: [2], 2: [3, 4], 3: [5], 4: [5]})
        self.assertEqual(dm.dominator_chain(g, 0), [1, 2, 5])

    def test_a_second_leaf_breaks_a_lower_gate(self):
        g = graph({0: [1, 9], 1: [2], 2: [3]})
        self.assertEqual(dm.dominator_chain(g, 0), [])
        g = graph({0: [1], 1: [2, 9], 2: [3]})
        self.assertEqual(dm.dominator_chain(g, 0), [1])

    def test_detour_counts_corridors_and_doors(self):
        g = graph({0: [1, 2], 1: [3], 2: [3], 3: [4, 5], 4: [6], 5: [6]})
        analytic = {3, 4, 5, 6}.__contains__
        r = dm.detour(g, 0, analytic)
        self.assertTrue(r["detour"])
        self.assertEqual(r["corridors"], [3, 6])
        self.assertEqual(r["doors"], 1)
        g2 = graph({0: [7], 7: [3], 3: [4, 5], 4: [6], 5: [6]})
        self.assertEqual(dm.detour(g2, 0, analytic)["corridors"], [3, 6])

    def test_a_cycle_is_handled(self):
        g = graph({0: [1], 1: [2], 2: [3, 4], 3: [2, 5], 4: [5]})
        self.assertEqual(dm.dominator_chain(g, 0), [1, 2, 5])

    def test_statement_side_corridors(self):
        g = graph({0: [1, 2], 1: [3], 2: [3], 3: [4, 5]})
        r = dm.statement_corridors(g, 0, {4, 5}.__contains__)
        self.assertEqual(r["doors"], [4, 5])
        self.assertEqual(r["corridors"], [3])
        g = graph({0: [1, 2], 1: [4], 2: [5]})
        self.assertEqual(dm.statement_corridors(g, 0, {4, 5}.__contains__)["corridors"], [])
        g = graph({0: [1], 1: [4], 4: [9]})
        self.assertEqual(dm.statement_corridors(g, 0, {4}.__contains__)["corridors"], [1, 4])
        self.assertEqual(dm.statement_corridors(graph({0: [1]}), 0, lambda v: False), {"doors": [], "corridors": []})

    def test_no_detour(self):
        r = dm.detour(graph({0: [1], 1: [2]}), 0, lambda v: False)
        self.assertFalse(r["detour"])
        self.assertEqual(r["closure"], 2)

    def test_control_verdict(self):
        ok = {"a": {"detour": True, "corridors": [1]}, "b": {"detour": False, "corridors": []}}
        self.assertEqual(dm.control_verdict(ok), "holds")
        self.assertEqual(dm.control_verdict({"a": {"detour": True, "corridors": []}}), "fails")
        self.assertEqual(dm.control_verdict({"a": {"detour": True, "corridors": list(range(6))}}), "fails")

    def test_analytic_modules(self):
        self.assertTrue(dm.is_analytic_module("Mathlib.NumberTheory.LSeries.PrimesInAP"))
        self.assertFalse(dm.is_analytic_module("Mathlib.Order.Filter.Basic"))
        self.assertFalse(dm.is_analytic_module("Mathlib.NumberTheory.SumTwoSquares"))


if __name__ == "__main__":
    unittest.main()
