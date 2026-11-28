"""MR-0049 tests: the batch list from a catalogue fixture, the manifest round trip, a scene from a small cone.

    python3 -m unittest world/test_worlds.py

The small cone is the committed `ivt-cone.json` (Export.lean, depth 2), dressed as a batch world.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("worlds", HERE / "worlds.py")
worlds = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(worlds)

CATALOGUE = {"format": "mathrpg-catalogue/1", "worlds": [
    {"id": "Q1", "kind": "theorem", "title": "One", "places": ["intermediate_value_Icc"]},
    {"id": "Q2", "kind": "theorem", "title": "Unmapped", "places": []},
    {"id": "Q3", "kind": "theorem", "title": "Family", "places": ["a.b", "c₂"]},
    {"id": "statement:S", "kind": "statement", "title": "S", "places": ["S"]},
]}


def cone(root: str, roots: list[str], n: int = 3) -> dict:
    return {"root": root, "depth": 6, "lean": "4.36.0", "roots": roots, "missing": [], "requestedDepth": 6,
            "sizes": [n] * 7, "cut": False,
            "declarations": [{"name": f"{root}.d{k}", "kind": "theorem"} for k in range(n)]}


class Batch(unittest.TestCase):
    def test_list_from_catalogue(self):
        ws, skipped = worlds.batch_worlds(CATALOGUE)
        self.assertEqual([(w, s) for w, s, _ in ws], [("Q1", "Q1"), ("Q3", "Q3"), ("statement:S", "statement-S")])
        self.assertEqual(skipped, ["Q2"])
        lines = worlds.batch_text(CATALOGUE).splitlines()
        self.assertTrue(lines[0].startswith("#"))
        self.assertEqual(lines[1:], ["Q1\tintermediate_value_Icc", "Q3\ta.b c₂", "statement-S\tS"])
        self.assertEqual(worlds.batch_text(CATALOGUE, ["Q3"]).splitlines()[1:], ["Q3\ta.b c₂"])

    def test_rejects_clashing_stems_and_spaces(self):
        clash = {"worlds": [{"id": "a:b", "places": ["x"]}, {"id": "a-b", "places": ["y"]}]}
        with self.assertRaises(ValueError):
            worlds.batch_worlds(clash)
        with self.assertRaises(ValueError):
            worlds.batch_worlds({"worlds": [{"id": "Q", "places": ["a b"]}]})

    def test_real_catalogue(self):
        cat = json.loads(worlds.CATALOGUE.read_text(encoding="utf-8"))
        ws, skipped = worlds.batch_worlds(cat)
        self.assertEqual(len(ws), cat["counts"]["with_places"])
        self.assertEqual(len(ws) + len(skipped), len(cat["worlds"]))


class Manifest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base)
        (self.base / "worlds").mkdir()
        self.cat_path = self.base / "catalogue.json"
        self.cat_path.write_text(json.dumps(CATALOGUE), encoding="utf-8")
        for wid, s, roots in worlds.batch_worlds(CATALOGUE)[0]:
            (self.base / "worlds" / f"{s}.cone.json").write_text(json.dumps(cone(roots[0], roots), indent=1),
                                                                 encoding="utf-8", newline="\n")

    def round_trip(self) -> dict:
        m = worlds.build_manifest(CATALOGUE, self.cat_path, self.base / "worlds")
        worlds.write_json(self.base / "worlds" / "manifest.json", m)
        return json.loads((self.base / "worlds" / "manifest.json").read_text(encoding="utf-8"))

    def test_round_trip(self):
        m = self.round_trip()
        self.assertEqual(m["format"], worlds.FORMAT)
        self.assertEqual([e["file"] for e in m["worlds"]],
                         ["worlds/Q1.cone.json", "worlds/Q3.cone.json", "worlds/statement-S.cone.json"])
        self.assertEqual(m["skipped"], ["Q2"])
        e = m["worlds"][1]
        self.assertEqual((e["declarations"], e["depth"], e["roots"], e["cut"]), (3, 6, 2, False))
        self.assertEqual(len(e["sha256"]), 64)
        self.assertEqual(worlds.check_manifest(m, CATALOGUE, self.base), [])
        self.assertEqual(worlds.build_manifest(CATALOGUE, self.cat_path, self.base / "worlds"), m)   # stable

    def test_crlf_digest_is_lf(self):
        m = self.round_trip()
        p = self.base / "worlds" / "Q1.cone.json"
        lf = p.read_bytes()
        p.write_bytes(lf.replace(b"\n", b"\r\n"))
        self.assertNotEqual(p.read_bytes(), lf)
        self.assertEqual(worlds.check_manifest(m, CATALOGUE, self.base), [])

    def test_check_finds_problems(self):
        m = self.round_trip()
        (self.base / "worlds" / "Q3.cone.json").write_text(json.dumps(cone("a.b", ["a.b"], 4)), encoding="utf-8")
        (self.base / "worlds" / "statement-S.cone.json").unlink()
        problems = worlds.check_manifest(m, CATALOGUE, self.base)
        self.assertEqual(len(problems), 2)
        self.assertIn("SHA-256 differs", problems[0])
        self.assertIn("missing", problems[1])
        bigger = {"worlds": CATALOGUE["worlds"] + [{"id": "Q9", "places": ["z"]}]}
        self.assertTrue(any("differ from the catalogue" in p for p in worlds.check_manifest(m, bigger, self.base)))

    def test_missing_cone_raises(self):
        (self.base / "worlds" / "Q1.cone.json").unlink()
        with self.assertRaises(FileNotFoundError):
            worlds.build_manifest(CATALOGUE, self.cat_path, self.base / "worlds")


class Scene(unittest.TestCase):
    def test_scene_from_small_cone(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        doc = json.loads((HERE.parent / "ivt-cone.json").read_text(encoding="utf-8"))
        # the first root is not in the cone: the scene falls back to the next root that is a place
        doc.update(roots=["NotAPlace.anywhere", "intermediate_value_Icc"], missing=[], world="Q1")
        src = tmp / "Q1.cone.json"
        src.write_text(json.dumps(doc), encoding="utf-8")
        topology = worlds.load_topology()
        info = worlds.build_scene(topology, src, tmp / "Q1-world-3d.html")
        self.assertEqual(info["root"], "intermediate_value_Icc")
        self.assertGreater(info["places"], 10)
        html = (tmp / "Q1-world-3d.html").read_text(encoding="utf-8")
        self.assertIn('"root":"intermediate_value_Icc"', html)
        self.assertNotIn("/*SCENE*/null", html)
        worlds.build_scene(topology, src, tmp / "again.html")
        self.assertEqual((tmp / "again.html").read_bytes(), (tmp / "Q1-world-3d.html").read_bytes())

    def test_no_place_root_fails(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        doc = json.loads((HERE.parent / "ivt-cone.json").read_text(encoding="utf-8"))
        doc.update(roots=["NotAPlace.anywhere"])
        src = tmp / "X.cone.json"
        src.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaises(ValueError):
            worlds.build_scene(worlds.load_topology(), src, tmp / "X.html")


class Timing(unittest.TestCase):
    def test_per_ten(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        lines = [f"world {k} W{k}: roots 1 missing 0 depth 6 declarations 5 ms 1000 total {k * 1000}"
                 for k in range(1, 24)]
        (tmp / "log").write_text("exported\n" + "\n".join(lines) + "\n", encoding="utf-8")
        self.assertEqual(worlds.per_ten(tmp / "log"), [10.0, 10.0, 3.0])


if __name__ == "__main__":
    unittest.main()
