"""Integration checks for the isolated CLI and its Manim output."""

from fractions import Fraction
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

VIDEO = Path(__file__).resolve().parent
FIXTURES = VIDEO.parent / "world" / "fixtures" / "scenes-render"
BANNER_PIXELS = 220 * 36
ARGUMENT = {
    "spec": "mathrpg-scene/1", "kind": "argument", "id": "argument", "layer": "V0",
    "title": "Adding one", "seed": "0000000000000000", "banner": "picture, not proof", "sources": [],
    "steps": [
        {"tex": "x+1", "caption": "Start with the expression", "transform": {"kind": "write"}},
        {"tex": "x+2", "caption": "Change the constant", "transform": {"kind": "replace", "from": "1", "to": "2"}},
        {"tex": "x+2", "caption": "Focus on the constant", "transform": {"kind": "highlight", "term": "2"}},
        {"tex": "x+2", "caption": "Read the result", "transform": {"kind": "pause"}},
    ],
}


MANIM_PYTHON = Path("/opt/manim/bin/python")     # where render.py looks for Manim (video/render.py, MANIM)


# render.py validates a spec inside Manim's own Python, so even the refusal tests need it.
@unittest.skipUnless(find_spec("manim") is not None or MANIM_PYTHON.is_file(),
                     "Manim is not installed (Manim Community in /opt/manim with FFmpeg, as on the check provider): "
                     "the render tests did not run")
class RenderTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory(prefix=".render-test-", dir=VIDEO)
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)

    def cli(self, fixture, out):
        return subprocess.run(
            [sys.executable, "-I", str(VIDEO / "render.py"), str(fixture),
             "--quality", "low", "--out", str(out)],
            capture_output=True, text=True, timeout=640,
        )

    def render_fixture(self, name, run):
        fixture = FIXTURES / f"{name}.json"
        out = self.scratch / run
        completed = self.cli(fixture, out)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        raw = fixture.read_bytes()
        spec = json.loads(raw)
        video = out / f"{spec['id']}.mp4"
        self.assertTrue(video.is_file())
        self.assertGreater(video.stat().st_size, 0)
        info = json.loads((out / f"{spec['id']}.manifest.json").read_bytes())
        self.assertEqual(info["spec_sha256"], sha256(raw).hexdigest())
        self.assertEqual(info["sources"], spec["sources"])
        self.assertEqual(info["quality"], "low")
        self.assertEqual(info["manim_version"], Path("/opt/manim/VERSION").read_text().strip())
        self.assertTrue(info["ffmpeg_version"])
        if name == "encounter":
            version = subprocess.check_output(["pdflatex", "--version"], text=True, timeout=10)
            self.assertEqual(info["tex_live_version"], version.splitlines()[0])
        else:
            self.assertNotIn("tex_live_version", info)
            self.assertEqual(info["frame_count"], 68)
        expected = float(Fraction(spec["steps"][-1]["at"]) + 2)
        self.assertAlmostEqual(info["duration"], expected, delta=1)
        self.assertAlmostEqual(info["frame_count"] / 15, info["duration"], places=5)
        rss = re.search(r"Maximum resident set size \(kbytes\): (\d+)", completed.stderr)
        elapsed = re.search(r"Elapsed \(wall clock\) time .*?: (\S+)", completed.stderr)
        self.assertIsNotNone(rss, completed.stderr)
        self.assertIsNotNone(elapsed, completed.stderr)
        self.assertLess(int(rss[1]), 3_000_000_000 // 1024)
        print(f"{run}: {info['frame_count']} frames, {info['duration']:.3f} s video, "
              f"render {elapsed[1]}, peak RSS {rss[1]} KiB", flush=True)
        return video, info

    def check_banner(self, video, frame_count):
        # Compare the light glyph pixels in the banner's corner in every decoded frame.
        # Thresholding and overlap allow for small differences from the MP4 encoder.
        pixels = subprocess.check_output([
            "ffmpeg", "-v", "error", "-threads", "1", "-i", str(video),
            "-vf", "crop=220:36:634:444", "-pix_fmt", "gray", "-threads", "1",
            "-f", "rawvideo", "-",
        ], timeout=60)
        self.assertEqual(len(pixels), BANNER_PIXELS * frame_count)

        def glyphs(frame):
            start = frame * BANNER_PIXELS
            return {index for index, value in enumerate(pixels[start:start + BANNER_PIXELS])
                    if value > 160}

        first = glyphs(0)
        self.assertGreater(len(first), 100, "first frame has no visible banner")
        for index in range(frame_count):
            mask = glyphs(index)
            self.assertGreater(len(first & mask) / len(first | mask), 0.88,
                               f"banner changed or disappeared in frame {index}")

    def test_both_fixtures_render_with_manifests_and_persistent_banner(self):
        for name in ("encounter", "card"):
            with self.subTest(name=name):
                video, info = self.render_fixture(name, name)
                self.check_banner(video, info["frame_count"])

    def test_same_spec_renders_same_frame_count(self):
        _, first = self.render_fixture("card", "repeat-1")
        _, second = self.render_fixture("card", "repeat-2")
        self.assertEqual(first["frame_count"], second["frame_count"])

    def assert_rejected(self, spec, error):
        fixture = self.scratch / "invalid.json"
        fixture.write_text(json.dumps(spec), encoding="utf-8")
        completed = self.cli(fixture, self.scratch / "output")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn(error, completed.stderr)
        self.assertEqual(list(self.scratch.rglob("*.mp4")), [])
        self.assertEqual(list(self.scratch.rglob("*.manifest.json")), [])

    def test_unknown_op_is_refused_without_a_movie(self):
        spec = json.loads((FIXTURES / "card.json").read_bytes())
        spec["steps"].append({"at": "3", "op": "made-up"})
        self.assert_rejected(spec, "unknown op 'made-up'")

    def test_missing_banner_is_refused(self):
        spec = json.loads((FIXTURES / "card.json").read_bytes())
        del spec["banner"]
        self.assert_rejected(spec, "expected banner 'picture, not proof'")

    def test_forbidden_tex_is_refused_before_compiler_runs(self):
        sentinel = self.scratch / "compiler-ran"
        for name in ("latex", "pdflatex"):
            compiler = self.scratch / name
            compiler.write_text('#!/bin/sh\ntouch "$(dirname "$0")/compiler-ran"\nexit 1\n')
            compiler.chmod(0o700)
        self.addCleanup(os.environ.__setitem__, "PATH", os.environ["PATH"])
        os.environ["PATH"] = str(self.scratch) + os.pathsep + os.environ["PATH"]
        spec = json.loads((FIXTURES / "encounter.json").read_bytes())
        # The last step must be validated before an earlier, valid caption can run TeX.
        spec["steps"].append({"at": "6", "op": "caption", "text": "bad", "tex": r"\input{file}"})
        self.assert_rejected(spec, r"forbidden TeX command \input")
        self.assertFalse(sentinel.exists())

    def test_statement_cannot_request_tex(self):
        spec = json.loads((FIXTURES / "card.json").read_bytes())
        spec["steps"][1]["tex"] = "x"
        self.assert_rejected(spec, "tex is only allowed on captions and verdicts")

    def test_argument_renders_once(self):
        fixture = self.scratch / "argument.json"
        raw = json.dumps(ARGUMENT).encode()
        fixture.write_bytes(raw)
        completed = self.cli(fixture, self.scratch)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        manifest = json.loads((self.scratch / "argument.manifest.json").read_bytes())
        self.assertEqual(manifest["spec_sha256"], sha256(raw).hexdigest())
        self.assertIn("tex_live_version", manifest)
        self.assertGreater(manifest["frame_count"], 60)
        self.check_banner(self.scratch / "argument.mp4", manifest["frame_count"])
        elapsed = re.search(r"Elapsed \(wall clock\) time .*?: (\S+)", completed.stderr)
        rss = re.search(r"Maximum resident set size \(kbytes\): (\d+)", completed.stderr)
        self.assertIsNotNone(elapsed)
        self.assertIsNotNone(rss)
        print(f"argument: {manifest['frame_count']} frames, {manifest['duration']:.3f} s video, "
              f"render {elapsed[1]}, peak RSS {rss[1]} KiB", flush=True)

    def test_argument_rejects_bad_transforms_and_unsafe_tex(self):
        for index, changes, reason in (
            (0, {"transform": {"kind": "pause"}}, "first step must write"),
            (1, {"tex": "x+3"}, "must match"),
            (2, {"transform": {"kind": "highlight", "term": "9"}}, "exactly once"),
            (3, {"tex": r"\input{file}"}, r"forbidden TeX command \input"),
            (2, {"transform": {"kind": "highlight", "term": r"\write18"}}, r"forbidden TeX command \write"),
        ):
            with self.subTest(reason=reason):
                spec = json.loads(json.dumps(ARGUMENT))
                spec["steps"][index].update(changes)
                self.assert_rejected(spec, reason)


if __name__ == "__main__":
    unittest.main()
