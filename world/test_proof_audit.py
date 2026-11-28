"""Tests for world/proof_audit.py and world/proof_audit_bench.py: the harness and its line map, the verdicts from
Lean's messages, the lint, the deterministic variants and the scoring; with Lean (unless MATHRPG_SKIP_LEAN is set),
the audit of the small lesson variants and the stored benchmark result.

    py -3 -m unittest test_proof_audit      (from world/)
"""
import importlib.util
import json
import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "world" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pa = _load("proof_audit")
bench = _load("proof_audit_bench")
FIX = ROOT / "world" / "fixtures" / "audit"

SRC = """/- a header comment: elab, #eval and notation here are not code -/
import Mathlib.Data.Nat.Basic

namespace T

/-- docs mention syntax and instance -/
theorem good (a b : ℕ) : a + b = b + a := Nat.add_comm a b

theorem bad (a : ℕ) : a = a := by
  sorry

end T
"""
REFS = [{"name": "T.good", "statement": "∀ (a b : ℕ), a + b = b + a"}, {"name": "T.bad", "statement": "∀ a : ℕ, a = a"}]


def msg(line, data, severity="information"):
    return json.dumps({"severity": severity, "pos": {"line": line, "column": 0}, "data": data})


class Harness(unittest.TestCase):
    def setUp(self):
        self.h, self.checks, self.at, self.plen = pa.harness(SRC, REFS)
        self.lines = self.h.splitlines()

    def line_of(self, i, check):
        return next(n for n, v in self.checks.items() if v == (i, check))

    def test_prelude_after_imports_and_file_unchanged(self):
        self.assertEqual(self.at, 3)       # line 2 is the import
        self.assertEqual(self.plen, 3)
        self.assertEqual(self.lines[self.line_of(0, "pinned_ref") - 1],
                         "def ProofAuditHarness.ref0 : Prop := ∀ (a b : ℕ), a + b = b + a")
        src = SRC.splitlines()
        self.assertEqual(self.lines[:2], src[:2])
        self.assertEqual(self.lines[2 + self.plen:2 + self.plen + len(src) - 2], src[2:])

    def test_one_check_per_line(self):
        self.assertEqual(self.lines[self.line_of(0, "axioms") - 1], "#print axioms T.good")
        self.assertEqual(self.lines[self.line_of(0, "defeq") - 1], "open T in example : ∀ (a b : ℕ), a + b = b + a := @T.good")
        self.assertEqual(self.lines[self.line_of(1, "defeq_pinned") - 1], "example : ProofAuditHarness.ref1 := @T.bad")
        self.assertEqual(self.lines[self.line_of(1, "syntactic") - 1],
                         "open T in #guard_expr (type_of% @T.bad) =ₛ (∀ a : ℕ, a = a)")
        self.assertEqual(len(self.checks), 2 * 5)

    def test_refs_are_checked(self):
        for bad in ([{"name": "x; y", "statement": "True"}], [{"name": "a", "statement": "True -- hidden"}],
                    [{"name": "a", "statement": " "}]):
            with self.assertRaises(ValueError):
                pa.harness(SRC, bad)
        self.assertEqual(pa.one_line("∀ x,\n   x = x"), "∀ x, x = x")

    def judge(self, extra, strict=False, text=SRC):
        good_ax = msg(self.line_of(0, "axioms"), "'T.good' depends on axioms: [propext]")
        bad_ax = msg(self.line_of(1, "axioms"), "'T.bad' depends on axioms: [sorryAx]")
        sorry_line = 9 + self.plen      # line 9 of SRC (`theorem bad`) in the harness
        msgs = pa.parse_messages("\n".join([good_ax, bad_ax, msg(sorry_line, "declaration uses `sorry`", "warning"),
                                            *extra]))
        return pa.judge(text, REFS, msgs, self.checks, self.at, self.plen, strict)

    def test_verdicts(self):
        r = self.judge([])
        good, bad = r["declarations"]
        self.assertTrue(r["compiles"])
        self.assertEqual(r["sorry_warnings"], [9])
        self.assertEqual((good["verdict"], good["axioms"], good["reasons"]), ("accepted", ["propext"], []))
        self.assertEqual(bad["verdict"], "rejected")
        self.assertIn("uses sorry (sorryAx)", bad["reasons"])
        self.assertTrue(bad["sorry"])

    def test_defeq_pinned_and_strict(self):
        r = self.judge([msg(self.line_of(0, "defeq"), "type mismatch", "error"),
                        msg(self.line_of(0, "syntactic"), "guard failed", "error"),
                        msg(self.line_of(1, "pinned_ref"), "unknown identifier", "error")])
        good, bad = r["declarations"]
        self.assertTrue(r["compiles"])                     # check lines are not the file's errors
        self.assertEqual(good["reasons"], [])            # the pinned reference decides; the post-file one is a note
        self.assertIn("the file changes", good["notes"][0])
        self.assertEqual(bad["defeq_pinned"], "unavailable")
        r = self.judge([msg(self.line_of(1, "pinned_ref"), "unknown identifier", "error"),
                        msg(self.line_of(1, "defeq"), "type mismatch", "error")])
        self.assertEqual(r["declarations"][1]["reasons"][-1],
                         "type is not definitionally equal to the reference statement")
        r = self.judge([msg(self.line_of(0, "syntactic"), "guard failed", "error")], strict=True)
        self.assertEqual(r["declarations"][0]["reasons"],
                         ["type is not syntactically equal to the reference statement (strict mode)"])
        r = self.judge([msg(self.line_of(0, "defeq_pinned"), "type mismatch", "error")])
        self.assertIn("pinned", r["declarations"][0]["reasons"][0])

    def test_axioms_classified(self):
        r = self.judge([msg(self.line_of(0, "axioms"), "'T.good' depends on axioms: [propext,\n Lean.ofReduceBool, "
                                                       "T.myAxiom]")])
        # the first answer counts; a second, different one for the same declaration is ignored
        self.assertEqual(r["declarations"][0]["axioms"], ["propext"])
        self.assertEqual(pa.parse_axioms("'x' depends on axioms: [propext,\n Lean.ofReduceBool, T.my]"),
                         ["propext", "Lean.ofReduceBool", "T.my"])
        self.assertEqual(pa.parse_axioms("'x' does not depend on any axioms"), [])
        self.assertEqual([pa.classify_axiom(a) for a in ("sorryAx", "Lean.ofReduceBool", "Lean.trustCompiler",
                                                         "T._native.native_decide.ax_1", "T.planted")],
                         ["sorry", "native", "native", "native", "custom"])

    def test_file_error_and_missing_declaration(self):
        r = self.judge([msg(7 + self.plen, "unknown tactic", "error"),
                        msg(self.line_of(0, "axioms"), "unknown constant 'T.good'", "error")])
        self.assertFalse(r["compiles"])
        self.assertEqual(r["errors"][0]["line"], 7)
        self.assertTrue(r["declarations"][0]["reasons"][0].startswith("declaration not found"))
        self.assertIn("the file has 1 error(s)", r["declarations"][0]["reasons"])

    def test_bypass_lint_rejects_everything(self):
        text = SRC.replace("end T", "run_cmd pure ()\nend T")
        h, checks, at, plen = pa.harness(text, REFS)
        good_ax = msg(next(n for n, v in checks.items() if v == (0, "axioms")), "'T.good' depends on axioms: []")
        r = pa.judge(text, REFS, pa.parse_messages(good_ax), checks, at, plen)
        self.assertEqual(r["declarations"][0]["verdict"], "rejected")
        self.assertIn("run_cmd", r["declarations"][0]["reasons"][0])


class Lint(unittest.TestCase):
    def test_comments_and_strings_do_not_count(self):
        self.assertEqual(pa.lint(SRC), [])
        found = pa.lint('def s := "elab"\nset_option debug.skipKernelTC true in\nlocal notation "x" => 1\n'
                        "@[implemented_by f] def g := 1\n#eval 1\n")
        self.assertEqual([(f["kind"], f["token"], f["line"]) for f in found],
                         [("bypass", "debug.skipKernelTC", 2), ("meaning", "notation", 3),
                          ("bypass", "implemented_by", 4), ("bypass", "#eval", 5)])

    def test_strip_keeps_lines(self):
        text = "a /- b\n -/ c -- d\n/- /- nested -/ e -/ f\n"
        s = pa.strip_comments(text)
        self.assertEqual(s.count("\n"), text.count("\n"))
        self.assertEqual(s.split(), ["a", "c", "f"])

    def test_spans(self):
        sp = pa.declaration_spans(SRC)
        self.assertEqual(sp["good"], (7, 7))
        self.assertEqual(sp["bad"], (9, 10))


class OneJob(unittest.TestCase):
    def test_tasklist_parsed_and_wait(self):
        if os.name != "nt":
            self.skipTest("tasklist is Windows only")
        outs = iter(['"lean.exe","123","Console","2","10 K"\n', ""])
        run = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, next(outs), "")   # noqa: E731
        if True:
            self.assertEqual(pa.lean_jobs_running(run), ["123 lean.exe"])
            slept = []
            outs2 = iter(["", '"lake.exe","9","Console","2","1 K"\n', "", ""])     # lean, lake; then lean, lake
            run2 = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, next(outs2), "")   # noqa: E731
            self.assertEqual(pa.wait_until_idle(run=run2, sleep=slept.append, log=lambda *_: None, poll=5), 5)
            self.assertEqual(slept, [5])
            busy = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, '"lean.exe","1","C","2","1 K"', "")  # noqa
            with self.assertRaises(TimeoutError):
                pa.wait_until_idle(max_wait=10, poll=5, run=busy, sleep=lambda s: None, log=lambda *_: None)


class Variants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.files, cls.refs = bench.variants()

    def test_sources_parsed(self):
        self.assertEqual(len(self.refs["epsdelta"]), 14)
        self.assertEqual(self.refs["lesson"], [{"name": "MathRPG.Training.add_comm'",
                                                "statement": "∀ (a b : ℕ), a + b = b + a"}])
        sq = self.refs["epsdelta"][0]
        self.assertEqual(sq["statement"], "∀ (ε : ℝ) (hε : 0 < ε), 0 < squareDelta ε ∧ ∀ x : ℝ, |x - 2| < "
                                          "squareDelta ε → |x ^ 2 - 4| < ε")

    def test_dependents(self):
        blocks = bench.theorem_blocks(bench.EPS.read_text(encoding="utf-8"))
        self.assertEqual(bench.dependents(blocks, "squareDelta_wins"),
                         ["productDelta_wins", "product_continuous_at_two", "square_continuous_at_two",
                          "sumDelta_wins", "sum_continuous_at_two"])
        self.assertEqual(bench.dependents(blocks, "linear_continuous_at_two"), [])

    def test_kinds_and_counts(self):
        kinds = {}
        for r in self.rows:
            kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
        self.assertEqual(kinds, {"a": 10, "b": 10, "c": 10, "d": 17, "e": 2})
        self.assertEqual(self.files["variants/e/e01-epsdelta.lean"], bench.EPS.read_text(encoding="utf-8"))

    def test_each_variant_changes_only_its_target(self):
        base = {"epsdelta": bench.EPS.read_text(encoding="utf-8"), "lesson": bench.lesson_text()}
        for r in self.rows:
            if r["kind"] == "e":
                continue
            text = self.files[r["file"]]
            orig = {b["name"]: b["block"] for b in bench.theorem_blocks(base[r["base"]])}
            new = {b["name"]: b["block"] for b in bench.theorem_blocks(text)}
            changed = sorted(n for n in orig if new.get(n) != orig[n])
            self.assertEqual(changed, [r["target"]], r["id"])

    def test_fixtures_on_disk_are_current(self):
        """Regenerate with `py -3 world/proof_audit_bench.py generate` when this fails (a source changed)."""
        for rel, text in self.files.items():
            self.assertEqual((FIX / rel).read_text(encoding="utf-8"), text, rel)
        m = json.loads((FIX / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["variants"], self.rows)

    def test_score(self):
        manifest = {"variants": [r for r in self.rows if r["id"] in ("a01", "d10", "e02-lesson")]}

        def res(rejected, syntactic=()):
            names = [x["name"] for x in self.refs["epsdelta"]]
            return {"seconds": 2.0, "declarations": [
                {"name": n, "verdict": "rejected" if n.split(".")[-1] in rejected else "accepted",
                 "syntactic": n.split(".")[-1] not in syntactic} for n in names]}

        flawed = ["squareDelta_wins", "square_continuous_at_two", "sumDelta_wins", "sum_continuous_at_two",
                  "productDelta_wins", "product_continuous_at_two"]
        results = {"a01": res(flawed + ["step_refuter_wins"]), "d10": res([], ["square_continuous_at_two"]),
                   "e02-lesson": {"seconds": 1.0, "declarations": [
                       {"name": "MathRPG.Training.add_comm'", "verdict": "accepted", "syntactic": True}]}}
        t = bench.score(manifest, results)
        self.assertEqual((t["a"]["caught"], t["a"]["collateral"], t["a"]["collateral_caught"]), (1, 5, 5))
        self.assertEqual((t["a"]["clean"], t["a"]["false_alarms"], t["a"]["false_alarm_ids"]),
                         (8, 1, ["a01:step_refuter_wins"]))
        d = t["d:equivalent-defeq"]
        self.assertEqual((d["equivalent"], d["equivalent_accepted"], d["equivalent_accepted_strict"]), (1, 1, 0))
        self.assertEqual((t["e"]["clean"], t["e"]["false_alarms"]), (1, 0))


def lean_skip() -> str:
    if os.environ.get("MATHRPG_SKIP_LEAN"):
        return "MATHRPG_SKIP_LEAN is set: the Lean tests did not run"
    return "" if pa.lean_available() else "lake or the project's Mathlib (.lake/packages/mathlib) is not available"


@unittest.skipIf(lean_skip(), lean_skip())
class WithLean(unittest.TestCase):
    """The small lesson variants (import Mathlib.Data.Nat.Basic only), live: a few seconds each."""

    @classmethod
    def setUpClass(cls):
        cls.refs = json.loads((FIX / "refs-lesson.json").read_text(encoding="utf-8"))

    def audit(self, vid):
        rel = next(r["file"] for r in bench.variants()[0] if r["id"] == vid)
        return pa.audit(FIX / rel, self.refs)["declarations"][0]

    def test_lesson_control_accepted(self):
        d = self.audit("e02-lesson")
        self.assertEqual((d["verdict"], d["axioms"], d["syntactic"]), ("accepted", [], True))

    def test_lesson_flaws_rejected(self):
        self.assertIn("rests on the non-standard axiom MathRPG.Training.planted_em", self.audit("b10")["reasons"])
        self.assertEqual(self.audit("a08")["verdict"], "rejected")
        self.assertTrue(any("native" in x for x in self.audit("c07")["reasons"]))
        self.assertEqual(self.audit("d15")["reasons"],
                         ["type is not definitionally equal to the pinned reference (elaborated before the file)"])

    def test_lesson_lookalikes(self):
        self.assertEqual(self.audit("d17")["verdict"], "accepted")     # implicit binders: defeq
        self.assertEqual(self.audit("d16")["verdict"], "rejected")     # swapped binders: equivalent, not defeq


class StoredBenchmark(unittest.TestCase):
    """The stored result of `proof_audit_bench.py run` (written with Lean): a, b and c always caught, no false alarm."""

    def test_stored_result(self):
        p = FIX / "benchmark-result.json"
        if not p.is_file():
            self.skipTest("no benchmark-result.json: run `py -3 world/proof_audit_bench.py run` (Lean, ~40 min)")
        t = json.loads(p.read_text(encoding="utf-8"))["table"]
        for k in ("a", "b", "c"):
            self.assertEqual((t[k]["planted"], t[k]["caught"], t[k]["collateral"] == t[k]["collateral_caught"]),
                             (10, 10, True), k)
        for k, row in t.items():
            # d14 redefines `<` globally: references that need the file's own names can only be elaborated after it,
            # so their declarations are rejected too (reported, not hidden); everywhere else no false alarm
            self.assertTrue(all(x.startswith("d14:") for x in row["false_alarm_ids"]), (k, row["false_alarm_ids"]))
        self.assertEqual(t["e"]["clean"], 15)


if __name__ == "__main__":
    unittest.main(verbosity=1)
