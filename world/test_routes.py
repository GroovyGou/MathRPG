"""Tests for world/routes.py on a hand-made key file.

    py -3 -I world/test_routes.py
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("routes", ROOT / "world" / "routes.py")
routes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(routes)

KEYS = "\n".join([
    # same statement, three names, ranks 9, 4, 6; the lowest in the latest module: a shortcut, gap 5
    "A.old\t111\t∀ (x_0 : ℝ), x_0 + 0 = x_0\tMathlib.Old\t10",
    "B.new\t111\t∀ (x_0 : ℝ),  x_0 + 0 = x_0\tMathlib.New\t40",
    "C.mid\t111\t∀ (x_0 : ℝ), x_0 + 0 = x_0\tMathlib.Mid\t20",
    # a hash collision: same hash, different statements
    "D.one\t222\t∀ (x_0 : ℕ), x_0 ≤ x_0\tMathlib.D\t5",
    "D.two\t222\t∀ (x_0 : ℤ), 0 ≤ x_0 * x_0\tMathlib.D\t6",
    # a route alone
    "E.alone\t333\tTrue ∨ False\tMathlib.E\t7",
    # same statement, the lowest route older: no shortcut, gap 2
    "F.low\t444\t1 + 1 = 2\tMathlib.F\t3",
    "F.high\t444\t1 + 1 = 2\tMathlib.G\t9",
]) + "\n"
RANKS = "\n".join(["A.old\t9\tX", "B.new\t4\tX", "C.mid\t6\tX", "D.one\t3\tX", "D.two\t8\tX", "E.alone\t2\tX",
                   "F.low\t1\tX", "F.high\t3\tX"]) + "\n"
EDGES = "\n".join(["A.old\tP\tQ\tR", "B.new\tP\tS", "C.mid\tP\tQ", "F.low\tT", "F.high\tT\tU"]) + "\n"


class Routes(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        (d / "keys.tsv").write_text(KEYS, encoding="utf-8")
        (d / "ranks.tsv").write_text(RANKS, encoding="utf-8")
        (d / "edges.tsv").write_text(EDGES, encoding="utf-8")
        self.d = d
        self.groups, self.stats = routes.find_groups(routes.read_keys(d / "keys.tsv"), routes.read_ranks(d / "ranks.tsv"))
        self.by_first = {g["routes"][0]["name"]: g for g in self.groups}

    def tearDown(self):
        self.dir.cleanup()

    def test_same_statement_different_ranks_is_one_group_with_the_gap(self):
        g = self.by_first["B.new"]
        self.assertEqual([r["name"] for r in g["routes"]], ["B.new", "C.mid", "A.old"])
        self.assertEqual([r["rank"] for r in g["routes"]], [4, 6, 9])
        self.assertEqual(g["gap"], 5)
        self.assertEqual(g["routes"][0]["module"], "Mathlib.New")
        self.assertTrue(g["shortcut"])

    def test_lowest_route_older_is_no_shortcut(self):
        g = self.by_first["F.low"]
        self.assertEqual(g["gap"], 2)
        self.assertFalse(g["shortcut"])

    def test_hash_collision_with_different_statements_gives_no_group(self):
        names = {r["name"] for g in self.groups for r in g["routes"]}
        self.assertNotIn("D.one", names)
        self.assertNotIn("D.two", names)
        self.assertEqual(self.stats["hash_collisions"], 1)

    def test_one_route_alone_gives_no_group(self):
        names = {r["name"] for g in self.groups for r in g["routes"]}
        self.assertNotIn("E.alone", names)
        self.assertEqual(len(self.groups), 2)

    def test_whole_run_writes_counts_top_and_differences(self):
        summary = self.d / "summary.json"
        summary.write_text(json.dumps({"asked": [{"name": "F.high"}, {"name": "E.alone"}]}), encoding="utf-8")
        out = self.d / "routes.json"
        code = routes.main([str(self.d / "keys.tsv"), str(self.d / "ranks.tsv"), str(out),
                            "--summary", str(summary), "--edges", str(self.d / "edges.tsv")])
        self.assertEqual(code, 0)
        doc = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(doc["counts"]["groups"], 2)
        self.assertEqual(doc["counts"]["routes"], 5)
        self.assertEqual(doc["counts"]["shortcuts"], 1)
        self.assertEqual(doc["counts"]["gap_distribution"], [[2, 1], [5, 1]])
        self.assertEqual(doc["top_by_gap"][0]["gap"], 5)
        self.assertEqual([l["landmark"] for l in doc["landmarks"]], ["F.high"])
        self.assertEqual(doc["landmarks_without_second_route"], ["E.alone"])
        top = {r["name"]: r for r in doc["top_by_gap"][0]["routes"]}
        self.assertEqual(top["A.old"]["only_here"], ["R"])
        self.assertEqual(top["B.new"]["only_here"], ["S"])
        self.assertEqual(top["C.mid"]["only_here"], [])


if __name__ == "__main__":
    unittest.main()
