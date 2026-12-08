import contextlib
import importlib.util
import io
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("aphorism_proof", ROOT / "world/aphorism_proof.py")
ap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ap)

GAP = re.compile(r"^set_option maxHeartbeats (\d+) in example((?: \(hyp_\d+ : \([^()]*\)\))*) : \(([^()]*)\) "
                 r":= by (.*)$")
HYP = re.compile(r"\(hyp_\d+ : \(([^()]*)\)\)")
END = re.compile(r'^#print "aphorism-proof-end (\w+)"$')


def fake_lean(rule, seen=None, sentinel=True, sorry=()):
    """A Lean stand-in: rule(tactic, budget, hypotheses, target) decides each gap line of the generated file."""
    def lean(source):
        msgs = []
        for n, line in enumerate(source.split("\n"), 1):
            m = GAP.match(line)
            if m:
                hyps = frozenset(HYP.findall(m.group(2)))
                if seen is not None:
                    seen.append((m.group(4), int(m.group(1)), hyps, m.group(3)))
                if m.group(3) in sorry:
                    msgs.append({"line": n, "severity": "warning", "text": "declaration uses 'sorry'"})
                elif not rule(m.group(4), int(m.group(1)), hyps, m.group(3)):
                    msgs.append({"line": n, "severity": "error", "text": "unsolved goals"})
            e = END.match(line)
            if e and sentinel:
                msgs.append({"line": n, "severity": "information", "text": f"aphorism-proof-end {e.group(1)}"})
        return {"messages": msgs, "finished": True, "seconds": 0.0}
    return lean


RULES = {"A": [set()], "B": [set()], "C": [set()], "T": [{"A"}, {"B", "C"}]}


def by_rules(rules):
    return lambda tactic, budget, hyps, target: any(r <= hyps for r in rules.get(target, []))


def spec(**kw):
    base = {"id": "toy", "theorem": "T", "checkpoints": ["A", "B", "C", "T"], "closers": ["simp"],
            "budgets": [1000]}
    base.update(kw)
    return ap.load_spec(base)


class Merge(unittest.TestCase):
    def test_orders_give_a_spread(self):
        rec = ap.measure(spec(), fake_lean(by_rules(RULES)))
        frames = {f["order"]: f for f in rec["frames"]}
        self.assertEqual(frames["left-to-right"]["chain"], [1, 2, 3])
        self.assertEqual(frames["left-to-right"]["dropped"], [0])
        self.assertEqual(frames["right-to-left"]["chain"], [0, 3])
        self.assertEqual(frames["right-to-left"]["dropped"], [2, 1])
        self.assertEqual(rec["summary"][0]["k_by_order"], {"left-to-right": 3, "right-to-left": 2})
        self.assertEqual(rec["summary"][0]["spread"], [2, 3])
        self.assertTrue(all(f["closes"] and f["all_necessary"] for f in rec["frames"]))

    def test_each_gap_is_asked_once(self):
        seen = []
        rec = ap.measure(spec(), fake_lean(by_rules(RULES), seen))
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(len(rec["gaps"]), len(seen))
        self.assertLessEqual(len(rec["runs"]), rec["rounds"])
        self.assertTrue(all(c["elaborates"] for c in rec["checkpoints"]))

    def test_necessity_flags_decoration(self):
        rules = {"A": [set()], "C": [set()], "B": [{"A"}], "T": [{"C"}, {"B"}]}
        rec = ap.measure(spec(orders=["left-to-right"]), fake_lean(by_rules(rules)))
        f = rec["frames"][0]
        self.assertEqual(f["chain"], [0, 2, 3])
        self.assertEqual([x["necessary"] for x in f["necessity"]], [False, True, True])
        self.assertFalse(f["all_necessary"])
        self.assertTrue(f["necessity"][-1]["theorem"])

    def test_chain_that_does_not_close(self):
        rules = {"A": [set()], "B": [{"A"}], "C": [{"Z"}], "T": [{"C"}]}
        rec = ap.measure(spec(), fake_lean(by_rules(rules)))
        for f in rec["frames"]:
            self.assertFalse(f["closes"])
            self.assertIsNone(f["k"])
            self.assertEqual(f["failing_targets"], [2])
        self.assertIsNone(rec["summary"][0]["spread"])

    def test_frames_per_closer_and_budget(self):
        def rule(tactic, budget, hyps, target):
            if tactic == "aesop" and budget >= 5000:
                return True
            return by_rules(RULES)(tactic, budget, hyps, target)
        rec = ap.measure(spec(closers=["simp", "aesop"], budgets=[1000, 5000]), fake_lean(rule))
        self.assertEqual(len(rec["frames"]), 8)
        rows = {(r["closer"], r["budget"]): r for r in rec["summary"]}
        self.assertEqual(rows[("aesop", 5000)]["spread"], [1, 1])
        self.assertEqual(rows[("simp", 5000)]["spread"], [2, 3])
        self.assertEqual(rec["frames"][0]["tactic"], "simp")
        self.assertEqual(next(g for g in rec["gaps"] if not g["closes"])["error"], "unsolved goals")

    def test_sorry_warning_does_not_close(self):
        rec = ap.measure(spec(orders=["left-to-right"]), fake_lean(lambda *a: True, sorry=("T",)))
        self.assertFalse(rec["frames"][0]["closes"])

    def test_small_files_give_the_same_answer(self):
        one = ap.measure(spec(), fake_lean(by_rules(RULES)))
        many = ap.measure(spec(), fake_lean(by_rules(RULES)), gaps_per_file=2)
        self.assertEqual(one["frames"], many["frames"])
        self.assertGreater(len(many["runs"]), len(one["runs"]))

    def test_missing_end_marker_fails_closed(self):
        with self.assertRaises(ap.RunIncomplete):
            ap.measure(spec(), fake_lean(lambda *a: True, sentinel=False))

    def test_forged_end_marker_does_not_count(self):
        lean = fake_lean(lambda *a: True)

        def forged(source):
            out = lean(source)
            for m in out["messages"]:
                if m["severity"] == "information":
                    m["text"] = "aphorism-proof-end 0000"
            return out
        with self.assertRaises(ap.RunIncomplete):
            ap.measure(spec(), forged)

    def test_unfinished_run_reports_its_limit(self):
        with self.assertRaises(ap.RunIncomplete) as cm:
            ap.measure(spec(), lambda source: {"finished": False, "limit": "memory"})
        self.assertEqual(cm.exception.limit, "memory")

    def test_stop_between_runs(self):
        with self.assertRaises(ap.RunIncomplete) as cm:
            ap.measure(spec(), fake_lean(lambda *a: True), should_stop=lambda: "cancelled")
        self.assertEqual(cm.exception.limit, "cancelled")


class Files(unittest.TestCase):
    def test_gap_lines(self):
        s = ap.load_spec({"id": "x", "theorem": "(1 : ℕ) + 1 = 2", "checkpoints": ["(1 : ℕ) = 0 + 1"],
                          "closers": ["aesop"], "budgets": [300], "opens": ["Nat"]})
        source, where, end = ap.build_file(s, [("aesop", 300, (0,), 1)], True, "n0")
        lines = source.split("\n")
        self.assertEqual(lines[0], "import Mathlib")
        self.assertEqual(lines[1], "open Nat")
        self.assertEqual(lines[2], "example : Prop := ((1 : ℕ) = 0 + 1)")
        self.assertEqual(lines[4], "set_option maxHeartbeats 300 in example (hyp_1 : ((1 : ℕ) = 0 + 1)) : "
                                   "((1 : ℕ) + 1 = 2) := by aesop")
        self.assertEqual(where[5], ("gap", ("aesop", 300, (0,), 1)))
        self.assertEqual(lines[end - 1], '#print "aphorism-proof-end n0"')

    def test_theorem_is_appended_and_sentences_kept(self):
        s = ap.load_spec({"theorem": "T", "checkpoints": [{"statement": "A", "sentence": "first A", "source": "h1"}]})
        self.assertEqual([c["statement"] for c in s["checkpoints"]], ["A", "T"])
        self.assertTrue(s["checkpoints"][1]["appended"])
        self.assertEqual(s["checkpoints"][0]["sentence"], "first A")
        self.assertEqual(s["closers"], ["simp", "aesop", "exact?"])
        self.assertEqual(len(s["budgets"]), 2)
        s = ap.load_spec({"theorem": "T", "checkpoints": ["A", "  T "]})
        self.assertEqual(len(s["checkpoints"]), 2)

    def test_refusals(self):
        bad = ["sorry", "True -- x", "/- x -/ True", "(True", "True)", "[1, 2) = x", "set_option x 1 in True",
               "\"s\" = \"s\"", "admit", ""]
        for stmt in bad:
            with self.subTest(stmt=stmt), self.assertRaises(ap.SpecError):
                ap.load_spec({"theorem": "T", "checkpoints": [stmt]})
        for kw in ({"closers": ["rfl; sorry"]}, {"closers": ["simp [foo]"]}, {"closers": []}, {"budgets": [0]}, {"budgets": [10 ** 9]},
                   {"budgets": [1.5]}, {"orders": ["random"]}, {"opens": ["Nat; #eval"]}, {"imports": []},
                   {"id": "../x"}, {"checkpoints": ["A"] * 40}):
            with self.subTest(kw=kw), self.assertRaises(ap.SpecError):
                ap.load_spec({"theorem": "T", **kw})
        with self.assertRaises(ap.SpecError) as cm:
            ap.load_spec({"theorem": "T", "checkpoints": ["A"] * 5}, {"checkpoints": 4})
        self.assertEqual(cm.exception.code, "too_large")

    def test_dry_run_prints_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "s.toml"
            f.write_text('id = "d"\ntheorem = "(1 : ℕ) + 1 = 2"\nclosers = ["simp"]\nbudgets = [100, 200]\n'
                         '[[checkpoints]]\nstatement = "(1 : ℕ) + 1 = 1 + 1"\nsentence = "add one"\n',
                         encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(ap.main(["run", str(f), "--dry-run"]), 0)
        text = buf.getvalue()
        self.assertTrue(text.startswith("import Mathlib\n"))
        self.assertEqual(text.count("set_option maxHeartbeats 100 in example"), 2)
        self.assertEqual(text.count("set_option maxHeartbeats 200 in example"), 2)
        self.assertIn("(hyp_1 : ((1 : ℕ) + 1 = 1 + 1)) : ((1 : ℕ) + 1 = 2) := by simp\n", text)

    def test_local_runner_parses_lean_json(self):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            src = Path(cmd[-1]).read_text(encoding="utf-8")
            last = src.rstrip("\n").count("\n") + 1
            nonce = END.match(src.rstrip("\n").split("\n")[-1]).group(1)
            out = json.dumps({"severity": "information", "pos": {"line": last, "column": 0},
                              "data": f"aphorism-proof-end {nonce}"})
            return subprocess.CompletedProcess(cmd, 0, out + "\n", "")
        lean = ap.local_lean(run=run, wait=False)
        rec = ap.measure(spec(orders=["left-to-right"]), lean)
        self.assertEqual(calls[0][:4], ["lake", "env", "lean", "--json"])
        self.assertEqual(rec["frames"][0]["k"], 1)
        self.assertIn("import Mathlib", rec["runs"][0]["source"])
        self.assertEqual(rec["runs"][0]["command"], ["lake", "env", "lean", "--json", "AphorismProof.lean"])


if __name__ == "__main__":
    unittest.main()
