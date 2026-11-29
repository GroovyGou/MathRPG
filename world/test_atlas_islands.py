from __future__ import annotations

import importlib.util
import json
import math
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
_spec = importlib.util.spec_from_file_location("atlas_islands", HERE / "atlas_islands.py")
islands = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(islands)


def small():
    worlds = [("a1", "A", "Mathlib.Analysis.X.a1", 5), ("a2", "A", "Mathlib.Analysis.Y.a2", 9),
              ("a3", "A", "Mathlib.Analysis.Z.a3", 7), ("a4", "B", "Mathlib.Analysis.Z.a4", 3),
              ("n1", "B", "Mathlib.NumberTheory.P.n1", 20), ("n2", "B", "Mathlib.NumberTheory.P.n2", 11),
              ("n3", "B", "Mathlib.NumberTheory.Q.n3", 12), ("n4", "A", "Mathlib.NumberTheory.Q.n4", 1),
              ("g1", "A", "Mathlib.Geometry.R.g1", 4)]
    atlas = {"regions": [{"id": w, "position": {"x": 0, "y": 0}, "compass": {"group": g}} for w, g, _, _ in worlds] +
             [{"id": "nowhere"}], "pairs": []}
    ids = [w for w, *_ in worlds]
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            near = a[0] == b[0]
            atlas["pairs"].append({"worlds": [a, b], "jaccard_distance": 0.2 if near else 0.9})
    catalogue = {"worlds": [{"id": w, "declarations": [f"decl_{w}"]} for w, *_ in worlds] +
                 [{"id": "nowhere", "declarations": []}]}
    modules = {f"decl_{w}": m for w, _, m, _ in worlds}
    ranks = {f"decl_{w}": str(r) for w, _, _, r in worlds}
    return atlas, catalogue, modules, ranks


class Islands(unittest.TestCase):
    def setUp(self):
        self.doc = islands.build(*small())

    def test_folder_regions_gather_small_folders(self):
        worlds = self.doc["groupings"]["folder"]["worlds"]
        self.assertEqual({w["region"] for w in worlds.values()}, {"Mathlib.Analysis", "Mathlib.NumberTheory", "Other"})
        self.assertEqual(worlds["g1"]["region"], "Other")
        self.assertNotIn("nowhere", worlds)

    def test_compass_regions_follow_the_group(self):
        worlds = self.doc["groupings"]["compass"]["worlds"]
        self.assertEqual(worlds["n1"]["region"], "B")
        self.assertEqual(worlds["a1"]["region"], "A")

    def test_statement_rank_and_folder(self):
        self.assertEqual(self.doc["statement"]["n1"], {"folder": "Mathlib.NumberTheory", "rank": 20})

    def test_islands_never_overlap_and_hold_their_worlds(self):
        for grouping in self.doc["groupings"].values():
            regions = {r["id"]: r for r in grouping["regions"]}
            for i, a in enumerate(grouping["regions"]):
                for b in grouping["regions"][i + 1:]:
                    apart = math.dist((a["x"], a["y"]), (b["x"], b["y"]))
                    self.assertGreaterEqual(apart + 1e-6, a["radius"] + b["radius"])
            for world in grouping["worlds"].values():
                region = regions[world["region"]]
                self.assertLessEqual(math.dist((world["x"], world["y"]), (region["x"], region["y"])),
                                     region["radius"] + 1e-6)

    def test_deterministic(self):
        self.assertEqual(json.dumps(self.doc, sort_keys=True), json.dumps(islands.build(*small()), sort_keys=True))

    def test_labels(self):
        self.assertEqual(islands.label("Mathlib.MeasureTheory"), "Measure theory")
        self.assertEqual(islands.label("Core"), "Core")
        self.assertEqual(islands.folder_of("Init.Data.Nat"), "Core")
        self.assertEqual(islands.folder_of("Mathlib.Analysis.Calculus.Deriv"), "Mathlib.Analysis")


class Committed(unittest.TestCase):
    def test_committed_islands_match_the_atlas(self):
        doc = json.loads((ROOT / "topology/atlas-islands.json").read_text(encoding="utf-8"))
        atlas = json.loads((ROOT / "topology/atlas-large.json").read_text(encoding="utf-8"))
        placed = {r["id"] for r in atlas["regions"] if r.get("position")}
        self.assertEqual(doc["format"], islands.FORMAT)
        for grouping in doc["groupings"].values():
            self.assertEqual(set(grouping["worlds"]), placed)
        self.assertEqual(set(doc["statement"]), placed)


if __name__ == "__main__":
    unittest.main()
