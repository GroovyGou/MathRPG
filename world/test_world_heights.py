import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("world_heights", ROOT / "world/world_heights.py")
wh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wh)

REC = {"top": "t", "depth": 6, "cut": False, "requested_depth": 6, "cap": 20000, "top_rank": 54, "mathlib_rank": 142,
       "mathlib_places": 6320, "roots": 1, "shown": 1504, "shown_below_top": 1480}
OLD = ("Height: the mathematical rank, the longest chain of places below. Left-right: the place's slot in its rank. "
       "Depth: the first part of the name, one row per namespace in alphabetical order.")


class HeightLine(unittest.TestCase):
    def test_states_both_ranks_and_the_closure(self):
        line = wh.height_line(REC)
        for part in ("rank 54 here", "rank 142 in Mathlib", "6,320 places", "shows 1,480 of them", "at most 6 steps of Lean's own dependencies",
                     "23 of the places drawn"):
            self.assertIn(part, line)

    def test_same_rank_and_several_results(self):
        line = wh.height_line(dict(REC, top_rank=5, mathlib_rank=5, roots=4, shown=470, shown_below_top=26))
        self.assertIn("the same as in all of Mathlib", line)
        self.assertIn("the world's 4 results", line)
        self.assertIn("other results", line)

    def test_cut_cone(self):
        line = wh.height_line(dict(REC, depth=1, cut=True, shown=1481))
        self.assertIn("one step of Lean's own dependencies (instances and other plumbing count as steps; the map folds them away); the full cone of depth 6 was over 20,000 places, so it was cut to depth 1;", line)
        self.assertNotIn("of the places drawn are not", line)

    def test_apply_splits_the_old_line_once(self):
        scene = {"root": "t", "style": {"info": ["Vertex: v", OLD, "Colour: c"]}}
        once = wh.apply(scene, REC)
        self.assertEqual(once["style"]["info"][1], wh.height_line(REC))
        self.assertTrue(once["style"]["info"][2].startswith("Left-right:"))
        self.assertEqual(once["height"], REC)
        self.assertEqual(wh.apply(once, REC), once)
        self.assertEqual(scene["style"]["info"][1], OLD)        # the input is not changed


class Records(unittest.TestCase):
    def test_every_layered_world_has_a_record(self):
        doc = json.loads(wh.RECORDS.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], wh.FORMAT)
        ids = {wid for wid, *_ in wh.worlds()}
        self.assertEqual(set(doc["worlds"]), ids)
        for wid, rec in doc["worlds"].items():
            self.assertLessEqual(rec["top_rank"], rec["mathlib_rank"], wid)
            self.assertLessEqual(rec["shown_below_top"], rec["mathlib_places"], wid)

    def test_committed_ivt_page_says_it(self):
        audit_spec = importlib.util.spec_from_file_location("world_audit", ROOT / "tools/world_audit.py")
        audit = importlib.util.module_from_spec(audit_spec)
        audit_spec.loader.exec_module(audit)
        scene = audit.read_scene(ROOT / "topology/ivt-world-3d.html")
        rec = json.loads(wh.RECORDS.read_text(encoding="utf-8"))["worlds"]["ivt"]
        self.assertEqual(scene["height"], rec)
        self.assertIn(wh.height_line(rec), scene["style"]["info"])


if __name__ == "__main__":
    unittest.main()
