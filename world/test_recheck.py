"""Tests for world/recheck.py: the records (module, Lean version, exit, time, .olean and source hashes), the staleness
rule, and with Lean (unless MATHRPG_SKIP_LEAN is set) a live leanchecker run on MathRPGLean.Basic.

    py -3 -m unittest test_recheck      (from world/)
"""
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("recheck", ROOT / "world" / "recheck.py")
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)


def fake_tree(folder: Path, module: str = "Pkg.Mod", olean: bytes = b"olean", src: str = "theorem x : True := ⟨⟩"):
    o = rc.olean(module, folder)
    o.parent.mkdir(parents=True, exist_ok=True)
    o.write_bytes(olean)
    s = rc.source(module, folder)
    s.parent.mkdir(parents=True, exist_ok=True)
    s.write_text(src, encoding="utf-8")


class Records(unittest.TestCase):
    def run_fake(self, code=0, err="kernel error\n"):
        calls = []

        def run(argv, **kw):
            calls.append(argv)
            if argv[-1] == "--version":
                return subprocess.CompletedProcess(argv, 0, "Lean (version 4.36.0, x86_64-w64-windows-gnu)\n", "")
            return subprocess.CompletedProcess(argv, code, "", "" if code == 0 else err)
        return run, calls

    def test_record_fields_and_file(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            fake_tree(folder)
            run, calls = self.run_fake()
            out = folder / "data" / "recheck.json"
            data = rc.recheck(["Pkg.Mod"], folder=folder, out=out, run=run, wait=lambda: 0)
            r = data["records"][0]
            self.assertEqual(calls[-1], ["lake", "env", "leanchecker", "Pkg.Mod"])
            self.assertEqual((r["module"], r["exit"], r["result"], r["state"], r["fresh"]),
                             ("Pkg.Mod", 0, "ok", "ok", False))
            self.assertEqual(r["lean"], "Lean (version 4.36.0, x86_64-w64-windows-gnu)")
            self.assertEqual(r["olean"], ".lake/build/lib/lean/Pkg/Mod.olean")
            self.assertEqual(r["olean_sha256"], rc.sha256(rc.olean("Pkg.Mod", folder)))
            self.assertEqual(len(r["source_sha256"]), 64)
            self.assertIn("seconds", r)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8")), data)
            # current while both files match; stale after a rebuild or an edit
            self.assertEqual(len(rc.current_records(out, folder)), 1)
            rc.source("Pkg.Mod", folder).write_text("edited", encoding="utf-8")
            self.assertEqual(rc.current_records(out, folder), [])
            fake_tree(folder, olean=b"rebuilt")
            self.assertEqual(rc.current_records(out, folder), [])

    def test_failure_and_missing_olean(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            fake_tree(folder)
            run, _ = self.run_fake(code=1)
            r = rc.recheck(["Pkg.Mod"], folder=folder, out=None, run=run, wait=lambda: 0)["records"][0]
            self.assertEqual((r["exit"], r["result"], r["state"]), (1, "failed", "rejected"))
            self.assertIn("kernel error", r["tail"])
            run, _ = self.run_fake()
            r = rc.recheck(["Pkg.Other"], folder=folder, out=None, run=run, wait=lambda: 0)["records"][0]
            self.assertEqual((r["result"], r["state"], r["olean_sha256"]), ("failed", "no-olean", None))
            self.assertIn("no .olean", r["note"])
            self.assertFalse(rc.usable(r))

    def test_a_crash_is_not_a_rejection(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            fake_tree(folder)
            run, _ = self.run_fake(code=3221225477, err="")      # Windows access violation, nothing printed
            r = rc.recheck(["Pkg.Mod"], folder=folder, out=None, run=run, wait=lambda: 0)["records"][0]
            self.assertEqual((r["state"], r["result"]), ("checker-crashed", "failed"))
            self.assertFalse(rc.usable(r))
        self.assertEqual(rc.state_of(139, ["Segmentation fault"]), "checker-crashed")
        self.assertEqual(rc.state_of(1, ["uncaught exception: (kernel) declaration type mismatch"]), "rejected")
        self.assertEqual(rc.state_of(0, []), "ok")
        # older records without `state` (world/trust.py): judged by exit and output
        self.assertFalse(rc.usable({"result": "failed", "exit": 3221225477, "tail": []}))
        self.assertTrue(rc.usable({"result": "failed", "exit": 1, "tail": ["(kernel) unknown constant"]}))
        self.assertTrue(rc.usable({"result": "ok", "exit": 0}))

    def test_a_record_covers_its_own_module_only(self):
        r = {"module": "MathRPGLean", "fresh": False}
        self.assertTrue(rc.covers(r, "MathRPGLean"))
        self.assertFalse(rc.covers(r, "MathRPGLean.EpsDelta"))
        self.assertFalse(rc.covers(r, ""))
        self.assertTrue(rc.covers({**r, "fresh": True}, "MathRPGLean.EpsDelta"))

    def test_defaults_and_header(self):
        self.assertEqual(rc.DEFAULT_MODULES, ["MathRPGLean.EpsDelta", "MathRPGLean.Basic"])
        self.assertEqual(rc.OUT, ROOT / "world" / "data" / "recheck.json")
        doc = rc.__doc__
        self.assertIn("same kernel implementation", doc)
        self.assertIn("future work", doc)
        self.assertIn("access violation", doc)
        self.assertEqual(rc.current_records(Path(tempfile.gettempdir()) / "no-such-recheck.json"), [])


def lean_skip() -> str:
    if os.environ.get("MATHRPG_SKIP_LEAN"):
        return "MATHRPG_SKIP_LEAN is set: the Lean tests did not run"
    if not rc.olean("MathRPGLean.Basic").is_file():
        return "MathRPGLean.Basic is not built (.lake/build): run lake build first"
    return ""


@unittest.skipIf(lean_skip(), lean_skip())
class WithLean(unittest.TestCase):
    def test_leanchecker_on_basic(self):
        rec = rc._load("proof_audit")
        rec.wait_until_idle()
        r = rc.recheck_one("MathRPGLean.Basic")
        self.assertEqual((r["exit"], r["result"], r["state"]), (0, "ok", "ok"), r["tail"])
        self.assertIn("4.36.0", r["lean"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
