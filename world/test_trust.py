"""Tests for world/trust.py and MathRank.lean's `#place_modules` (MR-0010): the ledger on a fixture with one `sorry`,
one `native_decide` and one clean theorem, propagation and its reasons, the kernel re-check record, the scene
annotation, the transitive axioms against the IVT cone export, and zero assumed places in Mathlib.

    py -3 -I world/test_trust.py

The Lean tests (the fixture built for real, the IVT cone) need `lake` and the project's Mathlib (`.lake`); the
Mathlib test needs rank/mathlib-edges.tsv and rank/mathlib-modules.tsv. They are skipped, with the reason, otherwise.
"""
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("trust", ROOT / "world" / "trust.py")
tr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tr)

F = "TrustFixture."
FIXTURE = """
namespace TrustFixture
theorem clean (n : Nat) : n + 0 = n := rfl
theorem classical_em (p : Prop) : p ∨ ¬p := Classical.em p
theorem with_sorry : (2 : Nat) + 2 = 5 := sorry
theorem with_native : (2 : Nat) ^ 10 = 1024 := by native_decide
theorem on_sorry : (2 : Nat) + 2 = 5 ∧ True := ⟨with_sorry, trivial⟩
theorem on_native : (2 : Nat) ^ 10 = 1024 ∧ True := ⟨with_native, trivial⟩
theorem on_clean (n : Nat) : n + 0 = n ∧ True := ⟨clean n, trivial⟩
end TrustFixture
"""
FIXTURE_NAMES = [F + n for n in ("clean", "classical_em", "with_sorry", "with_native", "on_sorry", "on_native",
                                 "on_clean")]
ASSUMED = {F + "with_sorry", F + "with_native", F + "on_sorry", F + "on_native"}
FIRST = {F + "with_sorry": (F + "with_sorry", 0), F + "with_native": (F + "with_native", 0),
         F + "on_sorry": (F + "with_sorry", 1), F + "on_native": (F + "with_native", 1)}

# what the Lean commands print for the fixture (edges: stands on, plumbing contracted; modules: four columns)
EDGES = "".join(f"{line}\n" for line in [
    F + "clean", F + "classical_em", F + "with_sorry\tsorryAx", F + "with_native",
    F + "on_sorry\t" + F + "with_sorry", F + "on_native\t" + F + "with_native", F + "on_clean\t" + F + "clean",
    "sorryAx"])
MODULES = "".join(f"{n}\t(this file)\t{flags}\t{axioms}\n" for n, flags, axioms in [
    (F + "clean", "", ""), (F + "classical_em", "", "Classical.choice,Quot.sound,propext"),
    (F + "with_sorry", "sorry", "sorryAx"), (F + "with_native", "", "Lean.ofReduceBool"),
    (F + "on_sorry", "", "sorryAx"), (F + "on_native", "", "Lean.ofReduceBool"), (F + "on_clean", "", "")])


def ledger_of(edges: str, modules: str, records=None) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        e, m = Path(tmp) / "e.tsv", Path(tmp) / "m.tsv"
        e.write_text(edges, encoding="utf-8")
        m.write_text(modules, encoding="utf-8")
        names, down = tr.fractal.read_edges(str(e))
        return tr.build(names, down, tr.read_modules(m), records)


def lean_skip() -> str:
    if os.environ.get("MATHRPG_SKIP_LEAN"):
        return "MATHRPG_SKIP_LEAN is set: the Lean tests did not run"
    return "" if tr.lean_available() else "lake or the project's Mathlib (.lake/packages/mathlib) is not available"


class FixtureLedger(unittest.TestCase):
    def check_fixture(self, res: dict, exact_axioms: bool = True):
        led = res["ledger"]
        self.assertEqual({n for n in FIXTURE_NAMES if led[n]["assumed"]}, ASSUMED)
        for n, (first, steps) in FIRST.items():
            self.assertEqual((led[n]["first_assumption"], led[n]["steps"]), (first, steps), n)
        self.assertEqual(led[F + "with_sorry"]["reason"], "rests on sorry")
        self.assertIn("native_decide", led[F + "with_native"]["reason"])
        self.assertEqual(led[F + "on_sorry"]["reason"], f"stands on {F}with_sorry (1 step down), which rests on sorry")
        self.assertTrue(led[F + "on_native"]["reason"].startswith(f"stands on {F}with_native (1 step down), which "
                                                                  "rests on native_decide"))
        for n in (F + "clean", F + "on_clean", F + "classical_em"):
            self.assertNotIn("first_assumption", led[n])
            self.assertTrue(set(led[n]["axioms"]) <= set(tr.LAND), n)
        self.assertTrue(led[F + "classical_em"]["reason"].startswith("axioms within the whitelist: "))
        self.assertIn("Classical.choice", led[F + "classical_em"]["axioms"])
        if exact_axioms:
            self.assertEqual(led[F + "clean"]["reason"], "no axioms")
        self.assertNotIn("sorryAx", led)
        self.assertIn("sorryAx", res["core_axioms_left_out"])
        for n in FIXTURE_NAMES:
            self.assertEqual(led[n]["kernel"], "not rechecked")    # "(this file)": no module to replay

    def test_fixture_marks_exactly_the_right_places(self):
        res = ledger_of(EDGES, MODULES)
        self.check_fixture(res)
        self.assertEqual((res["places"], res["assumed"], res["sources"], res["land"]), (7, 4, 2, 0))

    def test_three_column_table_propagates_direct_flags(self):
        three = "".join(f"{n}\t(this file)\t{flags}\n" for n, flags in [
            (F + "clean", ""), (F + "with_sorry", "sorry"), (F + "with_native", "native_decide"), (F + "on_sorry", ""),
            (F + "on_native", ""), (F + "on_clean", ""), (F + "classical_em", "")])
        led = ledger_of(EDGES, three)["ledger"]
        self.assertEqual({n for n in FIXTURE_NAMES if led[n]["assumed"]}, ASSUMED)
        self.assertEqual(led[F + "with_native"]["reason"], "rests on native_decide (Lean.ofReduceBool)")
        self.assertNotIn("axioms", led[F + "clean"])
        self.assertIn("three-column", led[F + "clean"]["reason"])

    def test_newer_native_decide_auxiliary_axiom_is_scaffolding(self):
        aux = F + "with_native._native.native_decide.ax_1_1"
        led = ledger_of(EDGES, MODULES.replace("Lean.ofReduceBool", aux))["ledger"]
        self.assertEqual(led[F + "with_native"]["reason"], f"rests on native_decide ({aux})")
        self.assertTrue(led[F + "on_native"]["assumed"])

    def test_trust_compiler_and_project_axioms(self):
        edges = "A.uses\tFLT.knownin1980s\nFLT.knownin1980s\nB.compiled\nC.top\tA.uses\tB.compiled\n"
        modules = ("FLT.knownin1980s\tFLT.Basic\t\tFLT.knownin1980s\n"
                   "A.uses\tFLT.Basic\taxiom:FLT.knownin1980s\tFLT.knownin1980s,propext\n"
                   "B.compiled\tFLT.Basic\ttrustCompiler\tLean.trustCompiler\n"
                   "C.top\tFLT.Basic\t\tFLT.knownin1980s,Lean.trustCompiler,propext\n")
        led = ledger_of(edges, modules)["ledger"]
        self.assertEqual(led["FLT.knownin1980s"]["reason"], "is itself the axiom FLT.knownin1980s")
        self.assertEqual(led["A.uses"]["reason"], "rests on the axiom FLT.knownin1980s")
        self.assertEqual(led["B.compiled"]["reason"], "rests on trustCompiler (Lean.trustCompiler)")
        # two sources one step down: the smaller name wins
        self.assertEqual((led["C.top"]["first_assumption"], led["C.top"]["steps"]), ("A.uses", 1))

    def test_nearest_source_and_cycle(self):
        edges = "top\tmid\tfar\nmid\tsrc_b\nfar\tx\nx\tsrc_a\nsrc_a\nsrc_b\nc1\tc2\nc2\tc1\n"
        modules = "".join(f"{n}\tM.A\t{flags}\t{axioms}\n" for n, flags, axioms in [
            ("top", "", "sorryAx"), ("mid", "", "sorryAx"), ("far", "", "sorryAx"), ("x", "", "sorryAx"),
            ("src_a", "sorry", "sorryAx"), ("src_b", "sorry", "sorryAx"), ("c1", "", "Other.ax"), ("c2", "", "Other.ax")])
        led = ledger_of(edges, modules)["ledger"]
        self.assertEqual((led["top"]["first_assumption"], led["top"]["steps"]), ("src_b", 2))
        self.assertEqual((led["far"]["first_assumption"], led["far"]["steps"]), ("src_a", 2))
        for n in ("c1", "c2"):       # scaffolding inside a cycle with no source below: each is its own
            self.assertEqual((led[n]["first_assumption"], led[n]["steps"]), (n, 0))
            self.assertEqual(led[n]["reason"], "rests on the axiom Other.ax")

    def test_kernel_recheck_status_and_failure(self):
        edges = "Mathlib.A.x\tMathlib.B.y\nMathlib.B.y\nLocal.z\tMathlib.A.x\n"
        modules = ("Mathlib.A.x\tMathlib.A\t\tpropext\nMathlib.B.y\tMathlib.B.Sub\t\t\n"
                   "Local.z\t(this file)\t\t\n")
        ok = {"module": "Mathlib.B", "fresh": False, "result": "ok", "version": "v1"}
        res = ledger_of(edges, modules, [ok])
        led = res["ledger"]
        self.assertEqual([led[n]["kernel"] for n in ("Mathlib.A.x", "Mathlib.B.y", "Local.z")],
                         ["not rechecked", "rechecked", "not rechecked"])
        self.assertEqual(res["assumed"], 0)
        self.assertEqual(res["land"], 1)
        fresh = {"module": "Mathlib", "fresh": True, "result": "failed"}
        res = ledger_of(edges, modules, [fresh])
        led = res["ledger"]
        self.assertEqual(led["Mathlib.B.y"]["kernel"], "failed")
        self.assertEqual(led["Mathlib.B.y"]["reason"], "its kernel re-check failed (leanchecker)")
        self.assertTrue(led["Local.z"]["assumed"])
        self.assertEqual(led["Local.z"]["kernel"], "not rechecked")
        self.assertEqual(led["Local.z"]["first_assumption"], "Mathlib.A.x")
        self.assertEqual(res["recheck"], [fresh])


class Recheck(unittest.TestCase):
    def fake(self, code=0):
        calls = []

        def run(argv, **kw):
            calls.append((argv, kw))
            if argv[-1] == "--version":
                return SimpleNamespace(returncode=0, stdout="Lean (version 4.36.0)\n", stderr="")
            return SimpleNamespace(returncode=code, stdout="checking\n", stderr="" if code == 0 else "error: bad\n")
        return run, calls

    def test_command_and_record(self):
        run, calls = self.fake()
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "lake-manifest.json").write_text(json.dumps(
                {"packages": [{"name": "lean4checker", "rev": "abc123"}]}), encoding="utf-8")
            rec = tr.recheck("ivt", "MathRPGLean", Path(tmp), fresh=True, run=run)
        self.assertEqual(calls[1][0], ["lake", "env", "leanchecker", "--fresh", "MathRPGLean"])
        self.assertEqual(rec["checker"], "leanchecker")
        self.assertNotIn("shell", calls[1][1])
        self.assertEqual((rec["result"], rec["version"], rec["lean"], rec["fresh"]),
                         ("ok", "abc123", "Lean (version 4.36.0)", True))

    def test_bundled_checker_records_the_toolchain_version(self):
        run, calls = self.fake()
        with tempfile.TemporaryDirectory() as tmp:
            rec = tr.recheck("ivt", "MathRPGLean", Path(tmp), run=run)
        self.assertEqual(calls[1][0], ["lake", "env", "leanchecker", "MathRPGLean"])
        self.assertEqual((rec["checker"], rec["version"]), ("leanchecker", "bundled with Lean (version 4.36.0)"))

    def test_failure_and_given_version(self):
        run, _ = self.fake(1)
        rec = tr.recheck("flt", "FLT", ROOT, checker="/opt/lean4checker", version="v4.36.0", run=run)
        self.assertEqual((rec["result"], rec["exit"], rec["version"]), ("failed", 1, "v4.36.0"))
        self.assertIn("error: bad", rec["tail"])

    def test_bad_values_are_refused(self):
        for module in ("Mathlib; rm -rf ~", "-x", "a b", "", "$(id)"):
            with self.assertRaises(ValueError):
                tr.recheck_command(module)
        with self.assertRaises(ValueError):
            tr.recheck_command("Mathlib", checker="--help")


class Scenes(unittest.TestCase):
    def trust(self):
        return ledger_of(EDGES, MODULES)

    def test_annotate_scene_json_and_relief(self):
        trust = self.trust()
        scene = {"nodes": [{"name": F + "on_sorry"}, {"name": F + "clean", "assumed": True}, {"name": "elsewhere"}],
                 "edges": []}
        self.assertEqual(tr.annotate(scene, trust), 2)
        self.assertTrue(scene["nodes"][0]["assumed"])
        self.assertEqual(scene["nodes"][0]["ledger"]["first_assumption"], F + "with_sorry")
        self.assertNotIn("assumed", scene["nodes"][1])
        self.assertEqual(scene["nodes"][1]["ledger"]["reason"], "no axioms")
        self.assertNotIn("ledger", scene["nodes"][2])
        relief = {"entities": [{"name": F + "with_native"}]}
        tr.annotate(relief, trust)
        self.assertTrue(relief["entities"][0]["assumed"])

    def test_annotate_files(self):
        trust = self.trust()
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            html = t / "w.html"
            html.write_text('<script>\nconst S = {"nodes":[{"name":"' + F + 'on_native"}]};\n</script>\n',
                            encoding="utf-8")
            self.assertEqual(tr.annotate_file(html, trust, t / "out.html"), 1)
            text = (t / "out.html").read_text(encoding="utf-8")
            self.assertIn('"assumed":true', text)
            self.assertTrue(text.endswith(";\n</script>\n"))
            js = t / "data.js"
            js.write_text('// Generated\nwindow.MATHRPG = {"entities":[{"name":"' + F + 'clean"}]};\n', encoding="utf-8")
            tr.annotate_file(js, trust, t / "out.js")
            self.assertIn('"kernel":"not rechecked"', (t / "out.js").read_text(encoding="utf-8"))
            sj = t / "s.json"
            sj.write_text(json.dumps({"nodes": [{"name": F + "with_sorry"}]}), encoding="utf-8")
            tr.annotate_file(sj, trust, t / "s2.json")
            self.assertTrue(json.loads((t / "s2.json").read_text(encoding="utf-8"))["nodes"][0]["assumed"])


class CommandLine(unittest.TestCase):
    def test_ledger_main_writes_trust_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "e.tsv").write_text(EDGES, encoding="utf-8")
            (t / "m.tsv").write_text(MODULES, encoding="utf-8")
            (t / "r.json").write_text(json.dumps({"module": "Mathlib", "fresh": True, "result": "ok"}), encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                code = tr.main(["ledger", "fixture", "--edges", str(t / "e.tsv"), "--modules", str(t / "m.tsv"),
                                "--recheck", str(t / "r.json"), "--out", str(t / "fixture-trust.json")])
            self.assertEqual(code, 0)
            res = json.loads((t / "fixture-trust.json").read_text(encoding="utf-8"))
            self.assertEqual((res["world"], res["assumed"]), ("fixture", 4))
            self.assertIn("4 assumed (2 sources)", out.getvalue())
            self.assertEqual(tr.main(["ledger", "Bad;name", "--edges", "x", "--modules", "y"]), 2)

    def test_lean_names_and_runner_text(self):
        self.assertEqual(tr.lean_ident("Set.Icc"), "«Set».«Icc»")
        self.assertEqual(tr.lean_ident("Set.«term_∈_»"), "«Set».«term_∈_»")
        self.assertEqual(tr.lean_ident("a.«b.c».d'"), "«a».«b.c».«d'»")
        self.assertIsNone(tr.lean_ident("_private.Mathlib.X.0.y"))
        cmd = tr.modules_command(Path("/tmp/o.tsv"), ["Set.Icc", "_private.A.0.b"])
        self.assertEqual(cmd, 'set_option maxHeartbeats 0 in\n#place_modules "/tmp/o.tsv" «Set».«Icc»\n')
        text = tr.runner_text(FIXTURE + cmd)
        self.assertTrue(text.index("import Mathlib") < text.index("end MathRank") < text.index("namespace TrustFixture"))
        self.assertNotIn('#math_rank_of "rank/', text)      # the head only: no command of MathRank.lean runs

    def test_mathrank_head_flags_native_decide_and_trust_compiler(self):
        head = tr._load("dominion").mathrank_head((ROOT / "MathRank.lean").read_text(encoding="utf-8"))
        for needle in ("`Lean.ofReduceBool", "`Lean.trustCompiler", '"native_decide"', '"trustCompiler"',
                       'elab "#place_modules " path:str names:ident*', "def axiomsOf", "ax.toList"):
            self.assertIn(needle, head)


class LeanRuns(unittest.TestCase):
    @unittest.skipIf(lean_skip(), lean_skip())
    def test_fixture_project_in_lean(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            body = FIXTURE + "\n" + tr.modules_command(t / "m.tsv", FIXTURE_NAMES) + "\n" + \
                tr.edges_command(t / "e.tsv", FIXTURE_NAMES)
            proc = tr.run_lean(tr.runner_text(body), timeout=3600)
            self.assertEqual(proc.returncode, 0, (proc.stdout or "") + (proc.stderr or ""))
            rows = tr.read_modules(t / "m.tsv")
            self.assertEqual(set(rows), set(FIXTURE_NAMES))
            self.assertEqual(rows[F + "with_sorry"]["flags"], ["sorry"])
            self.assertTrue(any(tr.is_native(a) for a in rows[F + "with_native"]["axioms"]))
            self.assertIn("sorryAx", rows[F + "on_sorry"]["axioms"])
            names, down = tr.fractal.read_edges(str(t / "e.tsv"))
            FixtureLedger.check_fixture(self, tr.build(names, down, rows), exact_axioms=True)

    @unittest.skipIf(lean_skip(), lean_skip())
    def test_transitive_axioms_equal_the_ivt_cone_export(self):
        cone = json.loads((ROOT / "ivt-cone.json").read_text(encoding="utf-8"))
        want = {d["name"]: sorted(d["axioms"]) for d in cone["declarations"] if "axioms" in d}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cone.tsv"
            proc = tr.run_lean(tr.runner_text(tr.modules_command(out, sorted(want))), timeout=3600)
            self.assertEqual(proc.returncode, 0, (proc.stdout or "") + (proc.stderr or ""))
            rows = tr.read_modules(out)
        self.assertIn(cone["root"], rows)
        self.assertGreaterEqual(len(rows), 20)
        for n, r in rows.items():
            self.assertEqual(sorted(r["axioms"]), want[n], n)
        print(f"\n  IVT cone: transitive axioms equal the export for {len(rows)} places "
              f"({len(want)} declarations in the cone)", file=sys.stderr)


MATHLIB = [ROOT / "rank" / "mathlib-edges.tsv", ROOT / "rank" / "mathlib-modules.tsv"]


class Mathlib(unittest.TestCase):
    @unittest.skipUnless(all(p.exists() for p in MATHLIB), "rank/mathlib-edges.tsv or rank/mathlib-modules.tsv missing")
    def test_mathlib_has_no_assumed_place(self):
        """No Mathlib place rests on `sorry`, `native_decide` or a project axiom. With the four-column table
        (28.11.2026, transitive axioms) a few programming places do rest on Lean's own compiler axioms (`lcProof`
        reached through `unsafeCast`, `FP.*`, `FloatArray.*Unsafe`, Verso's `code`/`cite`): the ledger marks them,
        and they are the only assumed places allowed here. With a three-column table there are none."""
        res = tr.ledger_files(*MATHLIB)
        led = res["ledger"]
        compiler = lambda a: a.startswith("lc") or a in ("Quot.lcInv", "isScalarObj")
        assumed = [n for n, e in led.items() if e["assumed"]]
        other = [n for n in assumed
                 if not all(compiler(a) for a in (led[led[n]["first_assumption"]].get("axioms") or ["?"])
                            if a not in tr.LAND)]
        self.assertEqual(other[:20], [])
        self.assertLess(len(assumed), 100)
        self.assertGreater(res["places"], 100000)
        print(f"\n  Mathlib: {res['places']:,} places, {len(assumed)} assumed (all on Lean's compiler axioms); axioms "
              f"listed for {res['axioms_listed']:,}; core axioms left out: {res['core_axioms_left_out']}", file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
