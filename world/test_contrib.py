"""Tests for world/contrib.py (mathrpg-log/1): chain, priority and corrections.

    python3 world/test_contrib.py
"""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "world"))
import contrib as cb  # noqa: E402

H = {n: cb.sha256(n) for n in ("decl-ivt", "decl-evt", "file-a", "proof-1", "proof-2", "demo-1", "audit-1")}
HUMAN = {"mode": "human"}
AI = {"mode": "ai-recorded", "model": "example-model", "version": "0", "demo": H["demo-1"]}


def t(minute):
    return f"2026-11-23T10:{minute:02d}:00Z"


def sample():
    log = []
    cb.append(log, "ada", [H["decl-ivt"], H["proof-1"]], HUMAN, "fog", t(0), on=[H["file-a"]])
    cb.append(log, "bob", [H["decl-ivt"], H["proof-2"]], AI, "route", t(1), on=[H["decl-ivt"]])
    cb.append(log, "cy", [H["audit-1"]], {"mode": "ai-declared", "note": "used a chat assistant"}, "audit", t(2),
              on=[H["proof-2"]])
    return log


class Chain(unittest.TestCase):
    def test_valid_log(self):
        log = sample()
        self.assertEqual(cb.verify(log), [])
        self.assertEqual(log[0]["prev"], cb.GENESIS)
        self.assertEqual(log[1]["prev"], log[0]["hash"])

    def test_round_trip_file(self):
        log = sample()
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "log.jsonl"
            cb.dump(log, p)
            self.assertEqual(cb.load(p), log)
            self.assertEqual(cb.main(["verify", str(p)]), 0)

    def test_tampered_entry(self):
        log = sample()
        log[1]["who"] = "eve"
        self.assertTrue(any("hash does not match" in p for p in cb.verify(log)))

    def test_reordered_entries(self):
        log = sample()
        log[0], log[1] = log[1], log[0]
        self.assertTrue(any("prev does not match" in p for p in cb.verify(log)))

    def test_deleted_entry(self):
        log = sample()
        del log[1]
        self.assertTrue(any("prev does not match" in p for p in cb.verify(log)))

    def test_time_goes_back(self):
        log = sample()
        with self.assertRaises(ValueError):
            cb.append(log, "ada", [H["proof-1"]], HUMAN, "route", t(0))

    def test_bad_shapes_refused(self):
        log = []
        with self.assertRaises(ValueError):
            cb.append(log, "ada", [H["proof-1"]], HUMAN, "lemma", t(0))  # not an F6 kind
        with self.assertRaises(ValueError):
            cb.append(log, "ada", [H["proof-1"]], {"mode": "ai-recorded"}, "route", t(0))  # model, version missing
        with self.assertRaises(ValueError):
            cb.append(log, "Ada@example", [H["proof-1"]], HUMAN, "route", t(0))  # not a member id
        with self.assertRaises(ValueError):
            cb.append(log, "ada", ["not-a-hash"], HUMAN, "route", t(0))
        with self.assertRaises(ValueError):
            cb.append(log, "ada", [], HUMAN, "route", t(0))
        self.assertEqual(log, [])


class Priority(unittest.TestCase):
    def test_first_entry_holds_priority(self):
        log = sample()
        self.assertEqual(cb.priority(log, H["decl-ivt"])["who"], "ada")
        self.assertEqual(cb.priority(log, H["proof-2"])["who"], "bob")
        self.assertIsNone(cb.priority(log, H["decl-evt"]))

    def test_retraction_passes_priority_on(self):
        log = sample()
        cb.correct(log, "ada", log[0]["hash"], {"retract": True}, t(3))
        self.assertEqual(cb.verify(log), [])
        self.assertEqual(cb.priority(log, H["decl-ivt"])["who"], "bob")
        self.assertEqual(log[0]["who"], "ada")  # nothing rewritten

    def test_withdrawing_a_hash(self):
        log = sample()
        cb.correct(log, "ada", log[0]["hash"], {"set": {"what": [H["proof-1"]]}}, t(3))
        self.assertEqual(cb.priority(log, H["decl-ivt"])["who"], "bob")
        self.assertEqual(cb.priority(log, H["proof-1"])["who"], "ada")

    def test_correction_cannot_back_date(self):
        log = sample()
        with self.assertRaises(ValueError):
            cb.correct(log, "ada", log[0]["hash"], {"set": {"what": [H["proof-1"], H["decl-evt"]]}}, t(3))
        cb.append(log, "bob", [H["decl-evt"]], HUMAN, "fog", t(4))
        self.assertEqual(cb.priority(log, H["decl-evt"])["seq"], 3)

    def test_who_cannot_be_corrected(self):
        log = sample()
        with self.assertRaises(ValueError):
            cb.correct(log, "ada", log[0]["hash"], {"set": {"who": "bob"}}, t(3))


class Corrections(unittest.TestCase):
    def test_amend_how_and_kind(self):
        log = sample()
        cb.correct(log, "bob", log[1]["hash"], {"set": {"how": {"mode": "ai-declared"}, "kind": "replicate"}}, t(3))
        view, disputes = cb.effective(log)
        e = dict(view)[log[1]["hash"]]
        self.assertEqual(e["how"], {"mode": "ai-declared"})
        self.assertEqual(e["kind"], "replicate")
        self.assertEqual(disputes, [])
        self.assertEqual(len(view), 3)  # corrections are not entries of the view

    def test_correction_by_another_member_is_a_dispute(self):
        log = sample()
        c = cb.correct(log, "eve", log[0]["hash"], {"retract": True}, t(3))
        view, disputes = cb.effective(log)
        self.assertFalse(dict(view)[log[0]["hash"]]["retracted"])
        self.assertEqual(disputes, [c])
        self.assertEqual(cb.priority(log, H["decl-ivt"])["who"], "ada")
        # an editor's correction is applied
        self.assertEqual(cb.priority(log, H["decl-ivt"], editors=["eve"])["who"], "bob")

    def test_retraction_is_final(self):
        log = sample()
        cb.correct(log, "ada", log[0]["hash"], {"retract": True}, t(3))
        cb.correct(log, "ada", log[0]["hash"], {"set": {"kind": "route"}}, t(4))
        view, _ = cb.effective(log)
        e = dict(view)[log[0]["hash"]]
        self.assertTrue(e["retracted"])
        self.assertEqual(e["kind"], "fog")

    def test_corrections_target_earlier_non_correction_entries(self):
        log = sample()
        c = cb.correct(log, "ada", log[0]["hash"], {"retract": True}, t(3))
        with self.assertRaises(ValueError):
            cb.correct(log, "ada", c["hash"], {"retract": True}, t(4))
        with self.assertRaises(ValueError):
            cb.correct(log, "ada", H["proof-1"], {"retract": True}, t(4))

    def test_tampered_correction_detected(self):
        log = sample()
        cb.correct(log, "ada", log[0]["hash"], {"retract": True}, t(3))
        bad = copy.deepcopy(log)
        bad[3]["corrects"] = log[1]["hash"]
        self.assertTrue(any("hash does not match" in p for p in cb.verify(bad)))


class Category(unittest.TestCase):
    """The run category (log-1.md §3a, MR-0057)."""

    def test_round_trip(self):
        log = sample()
        cb.append(log, "ada", [H["proof-1"]], HUMAN, "route", t(3), category="human")
        cb.append(log, "bob", [H["proof-2"]], {"mode": "ai-declared"}, "route", t(4), category="automated")
        cb.append(log, "cy", [H["demo-1"]], AI, "route", t(5), category="ai-assisted")
        self.assertEqual(cb.verify(log), [])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "log.jsonl"
            cb.dump(log, path)
            back = cb.load(path)
        self.assertEqual(back, log)
        self.assertEqual(cb.verify(back), [])
        self.assertEqual([cb.category_of(e) for e in back[3:]], ["human", "automated", "ai-assisted"])
        tampered = copy.deepcopy(back)
        tampered[4]["category"] = "human"     # the category is under the hash like every other field
        self.assertTrue(any("hash does not match" in p or "does not agree" in p for p in cb.verify(tampered)))

    def test_how_mapping_for_entries_without_category(self):
        log = sample()
        self.assertEqual([cb.category_of(e) for e in log], ["human", "ai-assisted", "ai-assisted"])
        self.assertTrue(all("category" not in e for e in log))

    def test_automated_is_never_inferred(self):
        for how in (HUMAN, AI, {"mode": "ai-declared", "note": "a script did all of it"}):
            self.assertNotEqual(cb.category_of({"how": how}), "automated")

    def test_category_must_agree_with_how(self):
        for how, cat in ((HUMAN, "ai-assisted"), (HUMAN, "automated"), (AI, "human"),
                         ({"mode": "ai-declared"}, "human")):
            with self.assertRaises(ValueError):
                cb.append(sample(), "ada", [H["proof-1"]], how, "route", t(3), category=cat)
        with self.assertRaises(ValueError):
            cb.append(sample(), "ada", [H["proof-1"]], HUMAN, "route", t(3), category="robot")

    def test_correcting_the_category(self):
        log = sample()
        e = cb.append(log, "bob", [H["proof-2"]], {"mode": "ai-declared"}, "route", t(3), category="ai-assisted")
        cb.correct(log, "bob", e["hash"], {"set": {"category": "automated"}}, t(4))
        self.assertEqual(cb.verify(log), [])
        view = dict(cb.effective(log)[0])
        self.assertEqual(cb.category_of(view[e["hash"]]), "automated")
        with self.assertRaises(ValueError):     # a corrected how must still agree with the category
            cb.correct(log, "bob", e["hash"], {"set": {"how": HUMAN}}, t(5))
        cb.correct(log, "bob", e["hash"], {"set": {"how": HUMAN, "category": "human"}}, t(5))
        self.assertEqual(cb.verify(log), [])

    def test_a_correction_carries_no_category_field(self):
        log = sample()
        with self.assertRaises(ValueError):
            cb.append(log, "ada", [], HUMAN, cb.CORRECTION, t(3), corrects=log[0]["hash"], fix={"retract": True},
                      category="human")

    def test_old_logs_still_verify(self):
        """Logs written before the field: the paper fixture and every other log in the repository's fixtures."""
        old = sorted((ROOT / "world" / "fixtures").rglob("*.jsonl"))
        logs = [p for p in old if p.read_text(encoding="utf-8").lstrip().startswith('{"') and
                '"v": "mathrpg-log/1"' in p.read_text(encoding="utf-8")]
        self.assertTrue(logs, "no mathrpg-log/1 fixture found")
        for p in logs:
            log = cb.load(p)
            self.assertEqual(cb.verify(log), [], p)
            self.assertTrue(all("category" not in e for e in log), p)
            self.assertTrue(all(cb.category_of(e) in ("human", "ai-assisted") for e in log), p)


if __name__ == "__main__":
    unittest.main(verbosity=2)
