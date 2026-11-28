"""Tests for the clean-room ASCII art kit (web/art/). Standard library only.

    py -3 world/test_art.py

Runs the pinned fixtures through Node (`node web/art/run_fixtures.js`) when Node is
installed; otherwise validates all fixture files and module invariants directly.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ART_DIR = ROOT / "web" / "art"
FIXTURES_DIR = ART_DIR / "fixtures"

EXPECTED_MODULES = [
    "ramp.js",
    "halfblock.js",
    "braille.js",
    "iso.js",
    "scenery.js",
    "fog.js",
    "foldin.js",
    "run_fixtures.js",
]

EXPECTED_FIXTURES = [
    "dithered_gradient.json",
    "halfblock_bands.json",
    "braille_parabola.json",
    "iso_three_pillars.json",
    "scenery_strip.json",
    "fog_distance.json",
    "foldin_frames.json",
]

ALLOWED_NODE_BUILTINS = {"assert", "fs", "path"}


def assert_rectangular_lines(test_case: unittest.TestCase, lines: list, label: str) -> None:
    test_case.assertIsInstance(lines, list, f"{label}: expected list of lines")
    test_case.assertGreater(len(lines), 0, f"{label}: expected at least one line")
    widths = {len(line) for line in lines}
    test_case.assertEqual(len(widths), 1, f"{label}: lines must have equal width, got {widths}")
    test_case.assertGreater(next(iter(widths)), 0, f"{label}: lines must be non-empty")


class ArtKitFilesAndConstraints(unittest.TestCase):
    def test_all_modules_readme_and_fixtures_exist(self):
        for name in EXPECTED_MODULES:
            self.assertTrue((ART_DIR / name).is_file(), f"missing web/art/{name}")
        self.assertTrue((ART_DIR / "README.md").is_file(), "missing web/art/README.md")
        for name in EXPECTED_FIXTURES:
            self.assertTrue((FIXTURES_DIR / name).is_file(), f"missing web/art/fixtures/{name}")

    def test_no_math_random_and_no_external_libraries(self):
        for js_path in sorted(ART_DIR.glob("*.js")):
            src = js_path.read_text(encoding="utf-8")
            self.assertIsNone(
                re.search(r"Math\.random\s*\(", src),
                f"{js_path.name} must not call Math.random",
            )
            for match in re.finditer(r"""require\(\s*["']([^"']+)["']\s*\)""", src):
                target = match.group(1)
                if js_path.name == "run_fixtures.js":
                    ok = target.startswith("./") or target in ALLOWED_NODE_BUILTINS
                else:
                    ok = target.startswith("./")
                self.assertTrue(ok, f"{js_path.name} has disallowed require({target!r})")
            self.assertIsNone(
                re.search(r"^\s*import\s+.*from\s+['\"](?!\./)", src, re.MULTILINE),
                f"{js_path.name} must not import external libraries",
            )


class ArtFixturesValidation(unittest.TestCase):
    def test_dithered_gradient_fixture(self):
        fx = json.loads((FIXTURES_DIR / "dithered_gradient.json").read_text(encoding="utf-8"))
        self.assertEqual(fx["module"], "ramp")
        self.assertGreaterEqual(len(fx["cases"]), 3)
        for case in fx["cases"]:
            assert_rectangular_lines(self, case["expected"], case["id"])
            allowed = set(case["ramp"])
            for line in case["expected"]:
                self.assertTrue(set(line) <= allowed, f"{case['id']}: char outside ramp")

    def test_halfblock_fixture(self):
        fx = json.loads((FIXTURES_DIR / "halfblock_bands.json").read_text(encoding="utf-8"))
        self.assertEqual(fx["module"], "halfblock")
        assert_rectangular_lines(self, fx["expectedLines"], "halfblock_bands")
        allowed = {" ", "▀", "▄", "█"}
        for r, row in enumerate(fx["expectedCells"]):
            self.assertEqual("".join(c["ch"] for c in row), fx["expectedLines"][r])
            for cell in row:
                self.assertIn(cell["ch"], allowed)
                self.assertIn("fg", cell)
                self.assertIn("bg", cell)

    def test_braille_parabola_fixture(self):
        fx = json.loads((FIXTURES_DIR / "braille_parabola.json").read_text(encoding="utf-8"))
        self.assertEqual(fx["module"], "braille")
        assert_rectangular_lines(self, fx["expected"], "braille_parabola")
        for line in fx["expected"]:
            for ch in line:
                cp = ord(ch)
                self.assertTrue(0x2800 <= cp <= 0x28FF, f"non-braille char U+{cp:04X}")

    def test_iso_three_pillars_fixture(self):
        fx = json.loads((FIXTURES_DIR / "iso_three_pillars.json").read_text(encoding="utf-8"))
        self.assertEqual(fx["module"], "iso")
        self.assertEqual(len(fx["input"]["pillars"]), 3)
        assert_rectangular_lines(self, fx["expected"], "iso_three_pillars")
        allowed = {" ", "░", "▒", "▓", "█"}
        for line in fx["expected"]:
            self.assertTrue(set(line) <= allowed, f"iso: unexpected char in {line!r}")

    def test_scenery_strip_fixture(self):
        fx = json.loads((FIXTURES_DIR / "scenery_strip.json").read_text(encoding="utf-8"))
        self.assertEqual(fx["module"], "scenery")
        assert_rectangular_lines(self, fx["expected"], "scenery_strip")
        self.assertNotEqual(str(fx["input"]["options"]["seed"]), str(fx["input"]["otherSeed"]))

    def test_fog_distance_fixture(self):
        fx = json.loads((FIXTURES_DIR / "fog_distance.json").read_text(encoding="utf-8"))
        self.assertEqual(fx["module"], "fog")
        grid = fx["input"]["grid"]
        distances = fx["input"]["distances"]
        self.assertEqual(len(grid), 8)
        for row in grid:
            self.assertEqual(len(row), 12)
        self.assertEqual(sorted(distances.values()), [0, 1, 3])
        assert_rectangular_lines(self, fx["expected"], "fog_distance")
        self.assertEqual(len(fx["expected"]), 8)
        self.assertEqual(len(fx["expected"][0]), 12)

        jittered = fx["jittered"]["expected"]
        assert_rectangular_lines(self, jittered, "fog_distance_jittered")
        self.assertEqual(len(jittered), 8)
        self.assertEqual(len(jittered[0]), 12)
        self.assertNotEqual(jittered, fx["expected"])
        self.assertNotEqual(str(fx["jittered"]["options"]["seed"]), str(fx["jittered"]["otherSeed"]))

        density_of = {"░": 1, "▒": 2, "▓": 3}
        for r in range(8):
            for c in range(12):
                ch_base = fx["expected"][r][c]
                ch_jit = jittered[r][c]
                self.assertEqual(
                    density_of.get(ch_jit, 0),
                    density_of.get(ch_base, 0),
                    f"fog jitter changed density class at ({r}, {c}): {ch_base!r} -> {ch_jit!r}",
                )
                cell_id = grid[r][c]
                if cell_id is not None:
                    d = distances[cell_id]
                    if d == 0:
                        self.assertEqual(ch_base, cell_id[0])
                        self.assertEqual(ch_jit, cell_id[0])
                    elif d == 1:
                        self.assertEqual(ch_base, "░")
                        self.assertEqual(ch_jit, "░")
                    elif d >= 3:
                        self.assertEqual(ch_base, "▓")
                        self.assertEqual(ch_jit, "▓")

    def test_foldin_frames_fixture(self):
        fx = json.loads((FIXTURES_DIR / "foldin_frames.json").read_text(encoding="utf-8"))
        self.assertEqual(fx["module"], "foldin")
        frame_a = fx["input"]["frameA"]
        keep_mask = fx["input"]["keepMask"]
        steps = fx["input"]["steps"]
        assert_rectangular_lines(self, frame_a, "foldin_frameA")
        self.assertEqual(len(frame_a), 6)
        self.assertEqual(len(frame_a[0]), 10)
        self.assertEqual(len(keep_mask), 6)
        for row in keep_mask:
            self.assertEqual(len(row), 10)
        self.assertEqual(steps, 4)

        frames = fx["expected"]
        self.assertEqual(len(frames), steps)
        for i, frame in enumerate(frames):
            assert_rectangular_lines(self, frame, f"foldin_frame_{i}")
            self.assertEqual(len(frame), 6)
            self.assertEqual(len(frame[0]), 10)
            for r in range(6):
                for c in range(10):
                    if keep_mask[r][c]:
                        self.assertEqual(frame[r][c], frame_a[r][c])
        self.assertEqual(frames[0], frame_a)
        for r in range(6):
            for c in range(10):
                if not keep_mask[r][c]:
                    self.assertEqual(frames[-1][r][c], " ")


class NodeFixtureRunner(unittest.TestCase):
    def test_run_fixtures_through_node_if_installed(self):
        node = shutil.which("node")
        if node is None:
            # Per MR-0002: if Node is absent, fixture validity tests above suffice.
            return
        proc = subprocess.run(
            [node, str(ART_DIR / "run_fixtures.js")],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"node web/art/run_fixtures.js failed (exit {proc.returncode}):\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}",
        )
        self.assertIn("OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
