import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lean_axioms as la  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

SAMPLE = """'A.one' depends on axioms: [propext, Classical.choice, Quot.sound]
'A.two' does not depend on any axioms
'A.three' depends on axioms: [propext, sorryAx]
some other line
"""


class Parse(unittest.TestCase):
    def test_lines(self):
        t = la.parse(SAMPLE)
        self.assertEqual(t["A.one"], ["propext", "Classical.choice", "Quot.sound"])
        self.assertEqual(t["A.two"], [])
        self.assertEqual(t["A.three"], ["propext", "sorryAx"])
        self.assertEqual(len(t), 3)

    def test_record_flags(self):
        r = la.record("x.lean", SAMPLE, "v")
        self.assertFalse(r["standard_only"])
        self.assertTrue(r["sorry"])
        ok = la.record("x.lean", SAMPLE.splitlines()[0], "v")
        self.assertTrue(ok["standard_only"])
        self.assertFalse(ok["sorry"])

    def test_shipped_selftune_record(self):
        doc = json.loads((ROOT / "rank" / "selftune-axioms.json").read_text(encoding="utf-8"))
        self.assertTrue(doc["standard_only"])
        self.assertFalse(doc["sorry"])
        names = {"SelfTune.reaches_cycle", "SelfTune.flip_eq_fog", "SelfTune.stops_iff_fog_zero",
                 "SelfTune.price_of_consistency", "SelfTune.fog_floor", "SelfTune.accuracy_bound"}
        self.assertEqual(set(doc["theorems"]), names)
        text = (ROOT / doc["file"]).read_text(encoding="utf-8")
        for n in names:
            self.assertIn(f"#print axioms {n}", text)
        self.assertNotIn("sorry", text)


if __name__ == "__main__":
    unittest.main()
