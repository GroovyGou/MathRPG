"""The world audit (tools/world_audit.py) in the normal suite: what every world tells the player matches its data.

Run alone with py -3 -B -m unittest discover -s world -p test_world_audit.py
"""

import importlib.util
import json
from pathlib import Path
import shutil
import unittest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("world_audit", ROOT / "tools/world_audit.py")
audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit)

# Errors that are known and reported, not fixed (records/reviews/mathrpg-world-audit-20261128.md). The two FLT text
# errors were fixed on 28.11 (world/reciprocity.py scene3d --flt title and info), so none is expected now.
KNOWN: set[tuple[str, str]] = set()


class WorldAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manifest = json.loads((ROOT / "worlds/manifest.json").read_text(encoding="utf-8"))
        missing = [e["scene"] for e in manifest["worlds"] if not (ROOT / e["scene"]).exists()]
        if missing:
            raise unittest.SkipTest(f"{len(missing)} catalogue pages missing (python3 world/worlds.py scenes)")
        cls.result = audit.run(use_node=bool(shutil.which("node")))

    def test_no_unknown_errors(self):
        errors = [f for f in self.result["findings"] if f["severity"] == "error"]
        unknown = [f for f in errors if (f["world"], f["code"]) not in KNOWN]
        self.assertEqual(unknown, [], audit.summary(self.result))
        # A known error that is gone should leave the list too.
        self.assertEqual({(f["world"], f["code"]) for f in errors}, KNOWN)

    def test_every_world_opened_and_checked(self):
        self.assertEqual(self.result["opened"], self.result["worlds"])
        for category in ("structure", "kind", "layout", "counts", "text", "catalogue"):
            self.assertGreater(self.result["checks"].get(category, 0), 200, category)
        if self.result["node"]:
            self.assertGreater(self.result["checks"]["mapfacts"], 4 * self.result["opened"])
            self.assertEqual(self.result["checks"]["raids"], 2)

    def test_layered_worlds_say_what_depth_is(self):
        # The layered worlds' Height line said "Left-right and depth are layout only: they mean nothing", but
        # world/topology.py scene puts depth at 0.6 x the namespace's alphabetical index (28.11).
        topology = audit._module(ROOT / "world/topology.py", "topology")
        height = next(line for line in topology.INFO_WITH_BEDROCK if line.startswith("Height:"))
        self.assertNotIn("layout only", height)
        self.assertIn("namespace", height)
        self.assertFalse([f for f in self.result["findings"] if f["category"] == "text" and f["world"] != "flt"])

    def test_data_findings_are_the_reported_ones(self):
        # Data findings are reported, not fixed; a new kind of data finding needs a look and a line in the report.
        kinds = {f["code"] for f in self.result["findings"] if f["severity"] == "data"}
        self.assertLessEqual(kinds, {"ranks", "top-not-highest", "places-with-anchors", "catalogue", "mapfacts"})


if __name__ == "__main__":
    unittest.main()
