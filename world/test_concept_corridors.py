import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import concept_corridors as cc
import dominators as dm


def graph(edges):
    return lambda v: edges.get(v, [])


class ConceptCorridors(unittest.TestCase):
    def test_two_doors_of_one_concept_make_one_gate(self):
        g = graph({0: [1, 2], 1: [4], 2: [5]})
        self.assertEqual(dm.statement_corridors(g, 0, {4, 5}.__contains__)["corridors"], [])
        r = cc.concept_corridors(g, 0, {4, 5}.__contains__, lambda v: "sqrt")
        self.assertEqual(r["doors"], [4, 5])
        self.assertEqual(r["concepts"], ["sqrt"])
        self.assertEqual(r["corridors"], [("c", "sqrt")])

    def test_two_concepts_stay_split(self):
        g = graph({0: [1, 2], 1: [4], 2: [5]})
        r = cc.concept_corridors(g, 0, {4, 5}.__contains__, {4: "a", 5: "b"}.__getitem__)
        self.assertEqual(r["concepts"], ["a", "b"])
        self.assertEqual(r["corridors"], [])

    def test_identity_map_matches_place_level(self):
        cases = [graph({0: [1, 2], 1: [3], 2: [3], 3: [4, 5]}),
                 graph({0: [1], 1: [4], 4: [9]}),
                 graph({0: [1], 1: [2], 2: [3, 4], 3: [2, 6], 4: [6, 7]})]
        analytic = {4, 5, 6, 7}.__contains__
        for g in cases:
            place = dm.statement_corridors(g, 0, analytic)
            conc = cc.concept_corridors(g, 0, analytic, lambda v: v)
            self.assertEqual(place["doors"], conc["doors"])
            self.assertEqual(place["corridors"], [v[1] if isinstance(v, tuple) else v for v in conc["corridors"]])

    def test_place_gate_kept_and_concept_added(self):
        g = graph({0: [1], 1: [2, 3], 2: [4], 3: [5], 4: [8], 5: [8]})
        r = cc.concept_corridors(g, 0, {4, 5}.__contains__, lambda v: "m")
        self.assertEqual(r["corridors"], [1, ("c", "m")])

    def test_a_door_outside_the_concept_breaks_it(self):
        g = graph({0: [1, 2, 3], 1: [4], 2: [5], 3: [6]})
        r = cc.concept_corridors(g, 0, {4, 5, 6}.__contains__, {4: "m", 5: "m", 6: "n"}.__getitem__)
        self.assertEqual(r["corridors"], [])

    def test_no_door(self):
        self.assertEqual(cc.concept_corridors(graph({0: [1]}), 0, lambda v: False, lambda v: v),
                         {"doors": [], "concepts": [], "corridors": []})

    def test_namespace(self):
        self.assertEqual(cc.namespace("Real.sqrt"), "Real")
        self.assertEqual(cc.namespace("Nat.Prime.two_le"), "Nat.Prime")
        self.assertEqual(cc.namespace("convex_Ioi"), "convex_Ioi")

    def test_q1_needs_two_tested_controls(self):
        one = {"a": {"doors": ["x"], "corridors": ["c"]}, "b": {"doors": [], "corridors": []}, "c": None}
        self.assertEqual(cc.q1_state(one), "undecided")
        two = {**one, "d": {"doors": ["y"], "corridors": ["k"]}}
        self.assertEqual(cc.q1_state(two), "holds")
        self.assertEqual(cc.q1_state({**two, "e": {"doors": ["z"], "corridors": []}}), "fails")

    def test_verdict(self):
        self.assertEqual(cc.verdict_of("holds", "holds"), "holds")
        self.assertEqual(cc.verdict_of("undecided", "holds"), "undecided")
        self.assertEqual(cc.verdict_of("holds", "fails"), "fails")
        self.assertEqual(cc.verdict_of("fails", "undecided"), "fails")

    def test_q2_groups(self):
        rows = [{"analytic_share": 0.01, "k": [1]}, {"analytic_share": 0.02, "k": [1]}, {"analytic_share": 0.5, "k": []},
                {"analytic_share": 0.1, "k": []}]
        state, low, high, ci = cc.q2(rows, "k")
        self.assertEqual(low, {"with_corridor": 1.0, "n": 2})
        self.assertEqual(high, {"with_corridor": 0.0, "n": 1})
        self.assertEqual(len(ci), 2)


if __name__ == "__main__":
    unittest.main()
