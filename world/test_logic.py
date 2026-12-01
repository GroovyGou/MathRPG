"""Tests for world/logic.py on a small TSV fixture, and MathLogic.lean on hand-checked statements.

    python3 world/test_logic.py

world/fixtures/logic/:
  logic.tsv, ranks.tsv   a #place_logic TSV and a #math_rank TSV of eight made-up places (levels 0, Π1, Π2, Π3, Σ1,
                         one mixed, one without a level, one without a rank)
  topology/              the IVT world's metric layout and composition for those places (Reciprocity missing on purpose)
  LogicFixture.lean      statements whose levels are known by hand (∀∃ Π2, ¬∀ Σ1, a hypothesis with ∃ flips,
                         `Continuous f` a leaf, ↔, …); run with `lake env lean` when MathLogic's olean exists
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
spec = importlib.util.spec_from_file_location("logic", HERE / "logic.py")
logic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(logic)

FIX = HERE / "fixtures" / "logic"
OLEAN = ROOT / ".lake" / "build" / "lib" / "lean" / "MathLogic.olean"
LEAN_CASES = 17


class Summary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = logic.read_tsv(FIX / "logic.tsv")
        cls.doc = logic.summarise(cls.rows, logic.read_ranks(FIX / "ranks.tsv"))

    def test_every_row_read(self):
        self.assertEqual(self.doc["places"], 8)
        self.assertEqual(self.doc["levelled"], 7)

    def test_counts_and_order(self):
        self.assertEqual(self.doc["counts"], [["0", 1], ["Π1", 3], ["Σ1", 1], ["Π2", 1], ["Π3", 1], ["-", 1]])
        self.assertEqual(self.doc["sources"], [["none", 1], ["type", 6], ["value", 1]])
        self.assertEqual(self.doc["mixed"], 1)
        self.assertEqual(self.doc["with_hidden"], 3)
        self.assertAlmostEqual(self.doc["mean_n"], (0 + 1 + 2 + 1 + 1 + 3 + 1) / 7, places=6)

    def test_areas(self):
        areas = {a["area"]: a for a in self.doc["areas"]}
        self.assertEqual(sorted(areas), ["Core", "Mathlib.Algebra", "Mathlib.Topology"])
        self.assertEqual(areas["Mathlib.Topology"]["counts"], [["0", 1], ["Π1", 1], ["Π2", 1]])
        self.assertAlmostEqual(areas["Mathlib.Topology"]["mean_n"], 1.0)
        self.assertAlmostEqual(areas["Mathlib.Algebra"]["share_sigma"], 1 / 3, places=6)
        self.assertAlmostEqual(areas["Mathlib.Algebra"]["share_n_ge_2"], 1 / 3, places=6)
        self.assertEqual(areas["Core"]["places"], 2)
        self.assertEqual(areas["Core"]["levelled"], 1)

    def test_rank_correlation(self):
        r = self.doc["rank"]
        self.assertEqual(r["places"], 6)
        self.assertEqual(r["missing"], 1)
        # n by rank 1..6: 0, 1, 2, 1, 1, 3 -> Spearman over average ranks
        self.assertAlmostEqual(r["spearman_n_vs_rank"], logic.ml.spearman([0, 1, 2, 1, 1, 3], [1, 2, 3, 4, 5, 6]), 6)
        self.assertGreater(r["spearman_n_vs_rank"], 0.5)

    def test_no_ranks_gives_null(self):
        self.assertIsNone(logic.summarise(self.rows, None)["rank"])

    def test_examples_shortest_names_first(self):
        self.assertEqual(self.doc["examples"]["Π1"], ["A.pi1", "D.pi1", "B.mixed"])
        self.assertEqual(self.doc["examples"]["-"], ["C"])

    def test_domain_summary(self):
        rows = [
            {"name": "a", "kind": "Π", "n": "1", "quantifiers": "1", "hidden": "0", "mixed": "0", "source": "type",
             "module": "Mathlib.Analysis.X", "q_fun": "1", "q_type": "0", "fun_kind": "Π", "fun_n": "1"},
            {"name": "b", "kind": "Π", "n": "2", "quantifiers": "3", "hidden": "1", "mixed": "0", "source": "type",
             "module": "Mathlib.Algebra.Y", "q_fun": "0", "q_type": "2", "fun_kind": "0", "fun_n": "0"},
        ]
        for r in rows:
            r["label"] = logic.level_label(r["kind"], r["n"])
            r["level"] = int(r["n"])
            r["fun_label"] = logic.level_label(r["fun_kind"], r["fun_n"])
        d = logic.domain_summary(rows)
        self.assertEqual(d["share_with_fun_or_set_quantifier"], 0.5)
        self.assertEqual(d["share_with_type_or_instance_binder"], 0.5)
        self.assertEqual(dict(map(tuple, d["fun_counts"])), {"0": 1, "Π1": 1})
        self.assertIsNone(logic.summarise(self.rows, None)["domains"])

    def test_header_checked(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.tsv"
            p.write_text("name\tkind\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                logic.read_tsv(p)


class Scenes(unittest.TestCase):
    def test_ivt_report(self):
        rows = logic.read_tsv(FIX / "logic.tsv")
        rep = logic.scene_report({r["name"]: r for r in rows}, FIX / "topology", log=lambda *_: None)
        ivt = rep["ivt"]
        self.assertEqual(ivt["places"], 6)
        self.assertEqual(ivt["levelled"], 4)
        self.assertEqual(ivt["not_in_tsv"], ["Z.unknown"])
        self.assertEqual(ivt["counts"], [["0", 1], ["Π1", 1], ["Π2", 1], ["Π3", 1], ["-", 1], ["?", 1]])
        # levels 0, 1, 2, 3 at x 0, 1, 2, 3 and y 3, 2, 1, 0
        self.assertAlmostEqual(ivt["spearman_n_vs_layout"]["metric"]["x"], 1.0)
        self.assertAlmostEqual(ivt["spearman_n_vs_layout"]["metric"]["y"], -1.0)
        self.assertAlmostEqual(ivt["spearman_n_vs_rank"], 1.0)
        self.assertAlmostEqual(ivt["spearman_n_vs_closure_size"], -1.0)
        self.assertEqual(ivt["top"][0], "B.pi3long")
        self.assertIn("ivt-layout-aligned.json", ivt["missing_inputs"])
        self.assertIn("reciprocity-metric.json", rep["reciprocity"]["missing_inputs"])
        self.assertNotIn("places", rep["reciprocity"])

    def test_cli_writes_json(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "logic.json"
            r = subprocess.run([sys.executable, str(HERE / "logic.py"), "--tsv", str(FIX / "logic.tsv"),
                                "--ranks", str(FIX / "ranks.tsv"), "--scene", "--topology", str(FIX / "topology"),
                                "--out", str(out)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            doc = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(doc["format"], "mathrpg-logic/1")
            self.assertEqual(doc["inputs"]["tsv"]["file"], "logic.tsv")
            self.assertIn("ivt", doc["scenes"])
            self.assertIn("no definition is unfolded", doc["definition"])


@unittest.skipIf(os.environ.get("MATHRPG_SKIP_LEAN"), "MATHRPG_SKIP_LEAN is set: the Lean test did not run")
@unittest.skipUnless(OLEAN.exists(), "MathLogic.olean missing: compile MathLogic.lean first (see its header)")
@unittest.skipIf(os.name == "nt", "the Lean test runs `timeout 30m lake env lean` (GNU timeout): run it under Linux or WSL")
class LeanFixture(unittest.TestCase):
    def test_hand_checked_levels(self):
        r = subprocess.run(["timeout", "30m", "lake", "env", "lean", str(FIX / "LogicFixture.lean")], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8")
        out = r.stdout + r.stderr
        self.assertNotIn("logic FAIL", out)
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(out.count("logic ok "), LEAN_CASES, out)


if __name__ == "__main__":
    unittest.main()
