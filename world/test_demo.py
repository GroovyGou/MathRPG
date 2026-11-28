"""Tests for world/demo.py (mathrpg-demo/1) on the tiny fixture in world/fixtures/demo/.

    python3 world/test_demo.py              # fast tests; the Lean test runs when `lake` and the built Mathlib are here
    MATHRPG_SKIP_LEAN=1 python3 world/test_demo.py

The Lean test starts one `lake env lean` process (10 minutes at most) on a core-only file. It is skipped when
MATHRPG_SKIP_LEAN is set or the project's Mathlib (.lake/packages/mathlib) is not built, so it never starts a download.
"""
import copy
import importlib.util
import json
import os
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "world"))
import demo as dm  # noqa: E402

FIXTURE = ROOT / "world" / "fixtures" / "demo" / "tiny.demo.json"
spec = importlib.util.spec_from_file_location("make_fixture", ROOT / "world" / "fixtures" / "demo" / "make_fixture.py")
mf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mf)


def fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def rechain(d):
    """Recompute seq, prev and hash of every event (what a forger with no witnesses could do)."""
    prev = dm.sha256(dm.canonical(d["header"]))
    for i, e in enumerate(d["events"]):
        e["seq"], e["prev"] = i, prev
        e["hash"] = dm.entry_hash(e)
        prev = e["hash"]
    return d


def problems(d):
    r = dm.verify(d)
    return r["ok"], [p for ps in r["steps"].values() for p in ps]


class Fixture(unittest.TestCase):
    def test_fixture_verifies_and_replays(self):
        r = dm.verify(fixture())
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["events"], 9)
        self.assertEqual(r["witnesses"], 2)
        final, errs = dm.replay(fixture())
        self.assertEqual(errs, [])
        self.assertEqual(final["Tiny.lean"], mf.STEP2)

    def test_fixture_is_what_the_generator_writes(self):
        self.assertEqual(fixture(), mf.build())

    def test_cli_exit_codes(self):
        self.assertEqual(dm.main(["verify", str(FIXTURE)]), 0)

    def test_no_keystrokes_timing_or_screen(self):
        fields = set().union(*dm.EVENT_FIELDS.values()) | dm.COMMON
        for banned in ("at", "time", "t", "ms", "duration", "keys", "keystrokes", "screen", "frame", "cursor", "mouse"):
            self.assertNotIn(banned, fields)
        for e in fixture()["events"]:
            self.assertLessEqual(set(e), fields)
        # the only times in a demo are the server's witness times
        self.assertEqual(set(fixture()["header"]), {"session", "who", "start"})


class Rejections(unittest.TestCase):
    def test_tampered_event(self):
        d = fixture()
        d["events"][2]["tactic"] = "decide"
        ok, ps = problems(d)
        self.assertFalse(ok)
        self.assertTrue(any("tampered" in p for p in ps), ps)

    def test_tampered_start_text(self):
        d = fixture()
        d["header"]["start"]["Tiny.lean"]["text"] += "-- extra\n"
        ok, ps = problems(d)
        self.assertFalse(ok)
        self.assertTrue(any("start Tiny.lean" in p for p in ps), ps)

    def test_reordered_events(self):
        d = fixture()
        d["events"][1], d["events"][2] = d["events"][2], d["events"][1]
        ok, ps = problems(d)
        self.assertFalse(ok)
        self.assertTrue(any("reordered" in p for p in ps), ps)

    def test_removed_event(self):
        d = fixture()
        del d["events"][5]
        ok, ps = problems(d)
        self.assertFalse(ok)
        self.assertTrue(any("prev does not match" in p for p in ps), ps)

    def test_rewritten_after_witness_loses_the_witness(self):
        # A forger rewrites an early tactic and rebuilds the whole chain: chain and replay pass,
        # but the first witnessed head is no longer in the chain.
        d = fixture()
        d["events"][1]["tactic"] = "decide"
        rechain(d)
        ok, ps = problems(d)
        self.assertFalse(ok)
        self.assertTrue(any("missing witnessed event" in p for p in ps), ps)
        self.assertEqual(dm.check_chain(d), [])

    def test_missing_witnesses(self):
        d = fixture()
        d["witnesses"] = []
        ok, ps = problems(d)
        self.assertFalse(ok)
        self.assertTrue(any("no witnesses" in p for p in ps), ps)

    def test_witnesses_out_of_order(self):
        d = fixture()
        d["witnesses"].reverse()
        ok, ps = problems(d)
        self.assertFalse(ok)
        self.assertTrue(any("out of chain order" in p for p in ps), ps)

    def test_last_witness_must_be_end(self):
        d = fixture()
        d["witnesses"].pop()
        ok, ps = problems(d)
        self.assertFalse(ok)
        self.assertTrue(any("last witness" in p for p in ps), ps)

    def _replay_mismatch_demo(self):
        """A demo whose chain and witnesses are intact but whose edit does not produce the recorded file."""
        r = dm.Recorder("s", "m", {mf.PATH: mf.START})
        e = r.edit(mf.PATH, mf.STEP1)
        e["diff"][0]["add"] = ["  decide\n"]  # recorded after-hash still says `rfl`
        e["hash"] = dm.entry_hash(e)
        r.end()
        r.witness("2026-11-23T10:00:00Z")
        return r.demo()

    def test_replay_mismatch(self):
        d = self._replay_mismatch_demo()
        self.assertEqual(dm.check_chain(d), [])
        self.assertEqual(dm.check_witnesses(d), [])
        ok, ps = problems(d)
        self.assertFalse(ok)
        self.assertTrue(any("replay mismatch" in p for p in ps), ps)

    def test_end_files_mismatch(self):
        d = fixture()
        d["events"][-1]["files"]["Tiny.lean"] = dm.sha256("something else")
        rechain(d)
        d["witnesses"] = [{"head": d["events"][-1]["hash"], "at": "2026-11-23T10:05:00Z"}]
        ok, ps = problems(d)
        self.assertFalse(ok)
        self.assertTrue(any("end: recorded final files" in p for p in ps), ps)

    def test_diff_that_does_not_match(self):
        with self.assertRaises(dm.DemoError):
            dm.apply_diff("a\nb\n", [{"at": 0, "del": ["x\n"], "add": ["y\n"]}])

    def test_unknown_field_rejected(self):
        d = fixture()
        d["events"][0]["at"] = "2026-11-23T10:00:00Z"
        ok, ps = problems(d)
        self.assertFalse(ok)


class Diffs(unittest.TestCase):
    def test_round_trip(self):
        cases = [("", "a\n"), ("a\nb\nc\n", "a\nc\nd"), ("x", "x\n"), ("a\r\nb\r\n", "a\r\nB\r\n"), ("q\n", "")]
        for old, new in cases:
            self.assertEqual(dm.apply_diff(old, dm.make_diff(old, new)), new, (old, new))

    def test_recorder_refuses_after_end(self):
        r = dm.Recorder("s", "m", {})
        r.end()
        with self.assertRaises(dm.DemoError):
            r.read("x", "y")


VERDICT = {"compiles": True, "sorry": False, "axioms": ["propext"], "axioms_known": True, "standard_axioms": True,
           "statement_ok": True, "accepted": True}


def checked_session():
    """A session with check events (MR-0057): a failed check, an edit, an accepted check with a goal."""
    r = dm.Recorder("check-session", "fixture-member", {mf.PATH: mf.START})
    r.check(mf.PATH, "done", dict(VERDICT, compiles=False, axioms=["sorryAx"], sorry=True, accepted=False))
    r.witness("2026-11-23T10:00:00Z")
    r.edit(mf.PATH, mf.STEP1)
    r.check(mf.PATH, "failed", None)
    r.edit(mf.PATH, mf.STEP2)
    r.check(mf.PATH, "done", VERDICT, goal="no goals")
    r.witness("2026-11-23T10:01:00Z")
    r.end()
    r.witness("2026-11-23T10:02:00Z")
    return r.demo()


class Checks(unittest.TestCase):
    def test_check_events_verify(self):
        d = checked_session()
        ok, ps = problems(d)
        self.assertTrue(ok, ps)
        checks = [e for e in d["events"] if e["type"] == "check"]
        self.assertEqual([c["state"] for c in checks], ["done", "failed", "done"])
        self.assertEqual(checks[2]["file"], dm.sha256(mf.STEP2))
        self.assertEqual(checks[2]["goal"], dm.sha256("no goals"))

    def test_check_of_another_file_state_is_rejected(self):
        d = checked_session()
        c = next(e for e in d["events"] if e["type"] == "check" and e["state"] == "failed")
        c["file"] = dm.sha256(mf.STEP2)
        rehash(d)
        ok, ps = problems(d)
        self.assertFalse(ok)
        self.assertTrue(any("checked" in p for p in ps), ps)

    def test_check_shape(self):
        for change in ({"state": "maybe"}, {"verdict": {"accepted": True}}, {"goal": "no goals"},
                       {"state": "done", "verdict": None}):
            d = checked_session()
            c = next(e for e in d["events"] if e["type"] == "check" and e["state"] == "failed")
            c.update(change)
            rehash(d)
            ok, _ = problems(d)
            self.assertFalse(ok, change)

    def test_no_client_time_in_check_events(self):
        for e in checked_session()["events"]:
            self.assertFalse({"at", "time", "client_time", "duration", "keys"} & set(e))


def rehash(d):
    """Re-chain the events after a change, so a test reaches the step it is about (not the hash check)."""
    prev = dm.sha256(dm.canonical(d["header"]))
    for e in d["events"]:
        e["prev"] = prev
        e["hash"] = dm.entry_hash(e)
        prev = e["hash"]
    d["witnesses"] = [{"head": d["events"][-1]["hash"], "at": "2026-11-23T10:02:00Z"}]


def lean_skip() -> str:
    """Why the Lean tests do not run here, or "" when they can. They never start a download: without the project's
    Mathlib (.lake/packages/mathlib), `lake` would first fetch Mathlib and its packages (several GB)."""
    if os.environ.get("MATHRPG_SKIP_LEAN"):
        return "MATHRPG_SKIP_LEAN is set: the Lean tests did not run"
    if shutil.which("lake") is None:
        return "lake is not on PATH: the Lean tests did not run"
    if not (ROOT / ".lake" / "packages" / "mathlib").is_dir():
        return "the project's Mathlib is not built here (.lake/packages/mathlib): the Lean tests did not run"
    return ""


@unittest.skipIf(lean_skip(), lean_skip())
class Lean(unittest.TestCase):
    def test_lean_rebuild_and_axioms(self):
        r = dm.verify(fixture(), lean=True)
        self.assertTrue(r["ok"], r)
        (res,) = r["lean"]
        self.assertEqual(res["axioms"]["two_add_two"], [])
        self.assertEqual(set(res["axioms"]["em_demo"]), {"propext", "Classical.choice", "Quot.sound"})
        self.assertFalse(res["sorry"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
