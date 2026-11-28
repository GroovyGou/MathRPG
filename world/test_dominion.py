"""Tests for world/dominion.py: TOML validation, the plan, the command lines (no shell, injections refused), the
runner made from MathRank.lean's head, the copy-back of exports and the measure on a small dominion.

    py -3 world/test_dominion.py
"""
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("dominion", ROOT / "world" / "dominion.py")
dm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dm)

FLT = tomllib.loads((ROOT / "dominions" / "flt.toml").read_text(encoding="utf-8"))
INJECTIONS = ["x; rm -rf ~", "$(touch /tmp/owned)", "`id`", "a\nb", "a b", "-o", "x' || '", "x\"y", "a|b", "a&b",
              "a>b", "$HOME", "..", ""]


def flt(**over):
    d = dict(FLT)
    d.update(over)
    return d


def recheck_stub(records):
    """world/recheck.py itself, with `current_records` answering `records` (no .olean needed)."""
    mod = dm._recheck()
    mod.current_records = lambda path, folder=None: records
    return mod


def problems(data, **kw):
    try:
        dm.validate(data, **kw)
    except dm.DominionError as e:
        return e.problems
    return []


class Validation(unittest.TestCase):
    def test_flt_toml_is_valid(self):
        dom = dm.load("flt")
        self.assertEqual(dom["commit"], "019805815d7d")
        self.assertEqual(dom["toolchain"], "leanprover/lean4:v4.35.0")
        self.assertEqual(dom["expected"], {"places": 291500, "flagged": 49, "assumed": 113})
        self.assertEqual(dom["roots"], ["FLT", "FermatsLastTheorem"])

    def test_flt_matches_third_party_and_rank(self):
        rows = dm.third_party_rows()
        self.assertEqual(rows[FLT["third_party"]], "Apache-2.0")
        self.assertIn(FLT["commit"], (ROOT / "THIRD_PARTY.md").read_text(encoding="utf-8"))
        summary = json.loads((ROOT / "rank" / "flt.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["places"], FLT["expected"]["places"])
        self.assertEqual("leanprover/lean4:v" + summary["lean"], FLT["toolchain"])
        self.assertEqual([a["name"] for a in summary["asked"]], FLT["landmarks"])

    def test_pinned_commit_required(self):
        d = flt()
        del d["commit"]
        self.assertTrue(any("commit is required" in p for p in problems(d)))
        for bad in ["main", "master", "v1.0", "HEAD", "019805815D7D", "0198058", "01980", "g" * 40, "a" * 41, 12345]:
            if bad == "0198058":
                self.assertEqual(problems(flt(commit=bad)), [])          # 7 hex digits is the shortest pin
                continue
            self.assertTrue(any("pinned commit" in p for p in problems(flt(commit=bad))), bad)
        self.assertEqual(problems(flt(commit="0123456789abcdef0123456789abcdef01234567")), [])

    def test_toolchain_format(self):
        for good in ["leanprover/lean4:v4.35.0", "leanprover/lean4:v4.36.0-rc1"]:
            self.assertEqual(problems(flt(toolchain=good)), [], good)
        for bad in ["v4.35.0", "leanprover/lean4:4.35.0", "leanprover/lean4:nightly", "leanprover/lean4:v4.35",
                    "leanprover/lean4:v4.35.0\n", "other/lean4:v4.35.0", "leanprover/lean4:v4.35.0; id"]:
            self.assertTrue(any("toolchain" in p for p in problems(flt(toolchain=bad))), bad)

    def test_required_and_unknown_keys(self):
        ps = problems({"name": "flt"})
        for k in ["repository", "commit", "toolchain", "licence", "third_party", "imports", "landmarks"]:
            self.assertTrue(any(p.startswith(k + " is required") for p in ps), k)
        self.assertTrue(any("unknown key 'build_command'" in p for p in problems(flt(build_command="make"))))
        self.assertTrue(any("[estimate] unknown key" in p for p in problems(flt(estimate={"cpu": 1}))))
        self.assertTrue(any("[expected] places" in p for p in problems(flt(expected={"places": -1}))))

    def test_name_matches_file(self):
        self.assertTrue(any("differs from the file name" in p for p in problems(flt(), stem="rh")))
        with self.assertRaises(dm.DominionError):
            dm.load("../flt")
        with self.assertRaises(dm.DominionError):
            dm.load("nosuch")

    def test_third_party_row_and_licence(self):
        self.assertTrue(any("not a row of THIRD_PARTY.md" in p for p in problems(flt(third_party="RH claim"))))
        self.assertTrue(any("differs from THIRD_PARTY.md" in p for p in problems(flt(licence="MIT"))))

    def test_injections_refused_in_every_value(self):
        for v in INJECTIONS:
            self.assertTrue(problems(flt(name=v)), f"name {v!r}")
            if v not in ("", "-o"):                                   # x/-o is a harmless path inside a URL
                self.assertTrue(problems(flt(repository="https://github.com/x/" + v)), f"url {v!r}")
            self.assertTrue(problems(flt(commit=v)), f"commit {v!r}")
            self.assertTrue(problems(flt(toolchain="leanprover/lean4:v4.35.0" + v)) or v == "", f"tc {v!r}")
            self.assertTrue(problems(flt(imports=["FLT", v])), f"import {v!r}")
            self.assertTrue(problems(flt(landmarks=[v])), f"landmark {v!r}")
        for url in ["http://github.com/x/y", "file:///etc", "https://github.com/x/../y", "https://github.com//y",
                    "ssh://git@github.com/x", "-uhttps://x/y", "https://github.com/x/y --upload-pack=id",
                    "https://evil.example/$(id)"]:
            self.assertTrue(problems(flt(repository=url)), url)
        self.assertTrue(problems(flt(title="two\nlines")))

    def test_unicode_lean_names_allowed(self):
        self.assertEqual(problems(flt(landmarks=["Nat.Prime.two_le", "ζ_spec'", "List.get!"])), [])


class Plan(unittest.TestCase):
    def test_plan_lists_download_build_and_commands_and_runs_nothing(self):
        dom = dm.load("flt")
        with mock.patch.object(subprocess, "run", side_effect=AssertionError("plan ran something")), \
             mock.patch.object(subprocess, "Popen", side_effect=AssertionError("plan ran something")):
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(dm.main(["plan", "flt"]), 0)
        text = buf.getvalue()
        self.assertEqual(text, dm.plan_text(dom))
        for needle in ["https://github.com/ImperialCollegeLondon/FLT", "019805815d7d", "leanprover/lean4:v4.35.0",
                       "Apache-2.0", "download about 6 GB", "disk about 9 GB", "about 45 minutes", "lake exe cache get",
                       "lake build", f"wsl.exe --distribution {dm.DISTRO} --user agent --exec /bin/bash -s --",
                       "flt-edges.tsv", "flt-modules.tsv", "places 291,500", "flagged 49", "nothing was downloaded",
                       "short pin", "lake env leanchecker --fresh FLT", "lake env leanchecker --fresh FermatsLastTheorem",
                       "flt-recheck.json", "rank/flt-trust.json"]:
            self.assertIn(needle, text)

    def test_plan_refuses_bad_toml(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "bad.toml").write_text('name = "bad"\ncommit = "main"\n', encoding="utf-8")
            with self.assertRaises(dm.DominionError) as e:
                dm.load("bad", folder=Path(t))
            self.assertTrue(any("pinned commit" in p for p in e.exception.problems))


class Commands(unittest.TestCase):
    def test_argv_has_no_shell_and_values_are_separate_arguments(self):
        dom = dm.load("flt")
        argv = dm.build_command(dom)
        self.assertEqual(argv[:7], ["wsl.exe", "--distribution", dm.DISTRO, "--user", "agent", "--exec",
                                    "/bin/bash"])
        self.assertEqual(argv[7:9], ["-s", "--"])
        self.assertEqual(argv[9:], [dom["name"], dom["repository"], dom["commit"], dom["toolchain"]])
        self.assertNotIn("-c", argv)
        for a in argv:
            self.assertNotIn(" ", a)
        self.assertEqual(dm.build_command(dom, in_vm=True), ["/bin/bash", "-s", "--", *argv[9:]])

    def test_script_is_fixed_and_uses_values_only_quoted(self):
        s = dm.BUILD_SCRIPT
        for v in [FLT["repository"], FLT["commit"], FLT["toolchain"], "flt"]:
            self.assertNotIn(v, s)
        self.assertNotIn("eval", s)
        self.assertNotIn("bash -c", s)
        for i, line in enumerate(s.splitlines()):
            dq = sq = False
            for k, c in enumerate(line):
                if c == '"' and not sq:
                    dq = not dq
                elif c == "'" and not dq:
                    sq = not sq
                elif c == "$":
                    for var in ["name", "url", "commit", "toolchain"]:
                        if re.match(re.escape(var) + r"\b", line[k + 1:]):
                            self.assertTrue(dq, f"unquoted ${var} on line {i + 1}: {line}")
        self.assertIn('name="$1"; url="$2"; commit="$3"; toolchain="$4"', s)
        self.assertIsNone(re.search(r"(?<![$^])\{[A-Za-z_]+\}", s))          # no format placeholders

    @mock.patch.object(dm.sys, "platform", "linux")   # the VM side of --in-vm; Windows refuses it (tested apart)
    def test_build_runs_only_the_argv_with_the_script_on_stdin(self):
        dom = dm.load("flt")
        calls = []

        def fake_run(argv, **kw):
            calls.append((argv, kw))
            out = root / "out"
            out.mkdir(parents=True, exist_ok=True)
            for f in dm.exports("flt"):
                (out / f).write_text("x\t0\t\n", encoding="utf-8")
            (out / "lake-build.olean").write_bytes(b"\0")          # a built file must not come back
            return subprocess.CompletedProcess(argv, 0)
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "vm" / "flt"
            dest = Path(t) / "back"
            with mock.patch.object(dm, "vm_root", return_value=root), redirect_stdout(io.StringIO()):
                self.assertEqual(dm.build(dom, out=dest, in_vm=True, run=fake_run, recheck="none"), 0)
            (argv, kw), = calls
            self.assertEqual(argv, dm.build_command(dom, in_vm=True))
            self.assertEqual(kw["input"], dm.BUILD_SCRIPT.encode("utf-8"))
            self.assertNotIn("shell", kw)
            self.assertEqual(sorted(p.name for p in dest.iterdir()), sorted(dm.exports("flt")))
            self.assertEqual((root / dm.RUNNER).read_text(encoding="utf-8"), dm.runner(dom))

    @mock.patch.object(dm.sys, "platform", "linux")   # the VM side of --in-vm; Windows refuses it (tested apart)
    def test_failed_build_copies_nothing(self):
        dom = dm.load("flt")
        with tempfile.TemporaryDirectory() as t:
            root, dest = Path(t) / "vm", Path(t) / "back"
            with mock.patch.object(dm, "vm_root", return_value=root), redirect_stdout(io.StringIO()), \
                 mock.patch("sys.stderr", io.StringIO()):
                rc = dm.build(dom, out=dest, in_vm=True, run=lambda a, **k: subprocess.CompletedProcess(a, 3))
            self.assertEqual(rc, 3)
            self.assertFalse(dest.exists())

    def test_in_vm_refused_on_windows(self):
        with mock.patch.object(sys, "platform", "win32"):
            with self.assertRaises(dm.DominionError):
                dm.build(dm.load("flt"), in_vm=True, run=lambda *a, **k: None)

    def test_bad_distro_or_user_refused(self):
        dom = dm.load("flt")
        for d in ["sandbox agents", "a;b", "$(id)", ""]:
            with self.assertRaises(dm.DominionError):
                dm.build_command(dom, distro=d)
        for u in ["root;id", "Agent", "-u", "a b", ""]:
            with self.assertRaises(dm.DominionError):
                dm.build_command(dom, user=u)

    def test_windows_side_path_is_the_wsl_share(self):
        p = dm.vm_root(dm.load("flt"), "mathrpg-sandbox", "agent", in_vm=False)
        self.assertEqual(str(p).replace("/", "\\"), "\\\\wsl.localhost\\mathrpg-sandbox\\home\\agent\\dominions\\flt")

    def test_only_regular_export_files_come_back(self):
        with tempfile.TemporaryDirectory() as t:
            out, dest = Path(t) / "out", Path(t) / "dest"
            out.mkdir()
            for f in dm.exports("flt"):
                (out / f).write_text("a\n", encoding="utf-8")
            (out / "secret.olean").write_text("no", encoding="utf-8")
            self.assertEqual(sorted(p.name for p in dm.fetch_exports(out, dest, "flt")), sorted(dm.exports("flt")))
            self.assertEqual(sorted(p.name for p in dest.iterdir()), sorted(dm.exports("flt")))
            (out / "flt.json").unlink()
            (out / "flt.json").mkdir()
            with self.assertRaises(dm.DominionError):
                dm.fetch_exports(out, dest, "flt")
            (out / "flt.json").rmdir()
            if hasattr(os, "symlink"):
                try:
                    os.symlink(out / "secret.olean", out / "flt.json")
                except OSError:
                    return
                with self.assertRaises(dm.DominionError):
                    dm.fetch_exports(out, dest, "flt")


class Recheck(unittest.TestCase):
    """The kernel re-check after a build (MR-0015): world/trust.py `recheck` through the VM, skipped without
    leanchecker."""

    def fake(self, found=True, exit_code=0):
        calls = []

        def run(argv, **kw):
            calls.append((list(argv), kw))
            if argv[-3:-1] == ["probe", "leanchecker"] or "probe" in argv:
                return subprocess.CompletedProcess(argv, 0 if found else 1, "", "")
            if "--version" in argv:
                return subprocess.CompletedProcess(argv, 0, "Lean (version 4.35.0)\n", "")
            return subprocess.CompletedProcess(argv, exit_code, "checked\n", "" if exit_code == 0 else "kernel error\n")
        return run, calls

    def test_build_runs_recheck_after_the_build_with_leanchecker_in_the_vm(self):
        dom = dm.load("flt")
        run, calls = self.fake()

        def build_then(argv, **kw):
            if kw.get("input") == dm.BUILD_SCRIPT.encode("utf-8"):
                calls.append((list(argv), kw))
                out = root / "out"
                out.mkdir(parents=True, exist_ok=True)
                for f in dm.exports("flt"):
                    (out / f).write_text("x\t0\t\n", encoding="utf-8")
                return subprocess.CompletedProcess(argv, 0)
            return run(argv, **kw)
        with tempfile.TemporaryDirectory() as t:
            root, dest = Path(t) / "vm" / "flt", Path(t) / "back"
            with mock.patch.object(dm, "vm_root", return_value=root), redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(dm.build(dom, out=dest, run=build_then), 0)     # Windows side: through wsl.exe
            argvs = [a for a, _ in calls]
            self.assertEqual(argvs[0], dm.build_command(dom))                     # the build first
            wsl = ["wsl.exe", "--distribution", dm.DISTRO, "--user", "agent", "--exec", "/bin/bash", "-s", "--",
                   "flt"]
            self.assertEqual(argvs[1], wsl + ["lake", "env", "bash", "-c", dm.PROBE, "probe", "leanchecker"])
            self.assertEqual(argvs[2:], [wsl + ["lake", "env", "lean", "--version"],
                                         wsl + ["lake", "env", "leanchecker", "--fresh", "FLT"],
                                         wsl + ["lake", "env", "lean", "--version"],
                                         wsl + ["lake", "env", "leanchecker", "--fresh", "FermatsLastTheorem"]])
            for a, kw in calls[1:]:
                self.assertEqual(kw["input"], dm.VM_EXEC_SCRIPT)                 # text mode: the script as str
                self.assertNotIn("shell", kw)
            records = json.loads((dest / "flt-recheck.json").read_text(encoding="utf-8"))
            self.assertEqual([(r["module"], r["fresh"], r["result"], r["checker"]) for r in records],
                             [("FLT", True, "ok", "leanchecker"), ("FermatsLastTheorem", True, "ok", "leanchecker")])
            self.assertEqual(records[0]["version"], "bundled with Lean (version 4.35.0)")
            self.assertIn("recheck leanchecker on FLT (fresh): ok", buf.getvalue())

    def test_missing_leanchecker_skips_with_a_message(self):
        dom = dm.load("flt")
        run, calls = self.fake(found=False)
        with tempfile.TemporaryDirectory() as t:
            dest = Path(t) / "back"
            (dest).mkdir()
            (dest / "flt-recheck.json").write_text('[{"module": "FLT", "fresh": true, "result": "ok"}]', encoding="utf-8")
            with mock.patch.object(dm, "vm_root", return_value=Path(t) / "vm"), redirect_stdout(io.StringIO()) as buf:
                self.assertIsNone(dm.recheck_dominion(dom, dest, "fresh", run=run))
            self.assertEqual(len(calls), 1)                                       # only the probe ran
            self.assertIn("recheck skipped: leanchecker was not found", buf.getvalue())
            self.assertEqual(json.loads((dest / "flt-recheck.json").read_text(encoding="utf-8")), [])   # stale gone

    def test_in_vm_runs_in_the_built_tree_and_quick_mode(self):
        dom = dm.load("flt")
        run, calls = self.fake(exit_code=1)
        with tempfile.TemporaryDirectory() as t:
            root, dest = Path(t) / "vm" / "flt", Path(t) / "back"
            with mock.patch.object(dm, "vm_root", return_value=root), redirect_stdout(io.StringIO()), \
                 mock.patch("sys.stderr", io.StringIO()) as err:
                records = dm.recheck_dominion(dom, dest, "quick", in_vm=True, run=run)
            for a, kw in calls:
                self.assertEqual(kw["cwd"], root / "src")
                self.assertNotIn("input", kw)
            self.assertIn(["lake", "env", "leanchecker", "FLT"], [a for a, _ in calls])
            self.assertEqual([r["result"] for r in records], ["failed", "failed"])
            self.assertIn("recheck leanchecker on FLT: failed", err.getvalue())

    def test_none_and_bad_modes(self):
        dom = dm.load("flt")
        with tempfile.TemporaryDirectory() as t:
            with redirect_stdout(io.StringIO()):
                self.assertIsNone(dm.recheck_dominion(dom, Path(t), "none", run=None))
            self.assertFalse((Path(t) / "flt-recheck.json").exists())
            with self.assertRaises(dm.DominionError):
                dm.recheck_dominion(dom, Path(t), "fresh; id", run=None)
            with self.assertRaises(dm.DominionError):
                dm.build(dom, in_vm=False, run=None, recheck="sometimes")

    def test_exec_script_is_fixed_and_uses_values_only_quoted(self):
        s = dm.VM_EXEC_SCRIPT
        self.assertNotIn("eval", s)
        self.assertNotIn("bash -c", s)
        self.assertIn('exec "$@"', s)
        self.assertIsNone(re.search(r"(?<![$^])\{[A-Za-z_]+\}", s))
        for line in s.splitlines():
            for m in re.finditer(r"\$(name|src|@)", line):
                self.assertEqual(line[:m.start()].count('"') % 2, 1, f"unquoted ${m[1]}: {line}")


class Runner(unittest.TestCase):
    def test_runner_is_mathrank_head_with_imports_and_commands(self):
        dom = dm.load("flt")
        text = dm.runner(dom)
        mathrank = (ROOT / "MathRank.lean").read_text(encoding="utf-8")
        head = dm.mathrank_head(mathrank)
        self.assertTrue(head.rstrip().endswith("end MathRank"))
        self.assertFalse(any(line.startswith("#math_rank_of") for line in head.splitlines()))   # the elab may name it; no command may run it
        self.assertIn("import Mathlib\nimport FLT\nimport FermatsLastTheorem\n", text)
        self.assertIn('#math_rank "../out/flt.tsv" "../out/flt.json" PNat.pow_add_pow_ne_pow '
                      'legendreSym.quadratic_reciprocity intermediate_value_Icc', text)
        self.assertIn('#place_edges "../out/flt-edges.tsv"', text)
        self.assertIn('#place_modules "../out/flt-modules.tsv"', text)
        self.assertNotIn("ivt-world", text)

    def test_runner_head_is_the_hand_made_fltrank(self):
        """FLTRank.lean (how rank/flt.json was made) is the same file up to its first comment and the output paths."""
        flt_rank = (ROOT / "FLTRank.lean").read_text(encoding="utf-8").splitlines(keepends=True)[1:]
        made = dm.runner(dm.load("flt")).splitlines(keepends=True)[1:]
        hand_head = dm.mathrank_head("".join(flt_rank))
        self.assertEqual(dm.mathrank_head("".join(made)), hand_head)

    def test_head_requires_end(self):
        with self.assertRaises(ValueError):
            dm.mathrank_head("import Mathlib\nnamespace MathRank\n")


class Measure(unittest.TestCase):
    #  FLT.A: a1 on m0 (Mathlib); a2 on a1, rests on sorry;  FLT.B: b1 on m0;  root module FLT: top on a2 and b1
    def write(self, folder: Path, places: int):
        rows = {"m0": ("Mathlib.Base", 0, "", []), "a1": ("FLT.A.One", 1, "", ["m0"]),
                "a2": ("FLT.A.Two", 2, "sorry", ["a1"]), "b1": ("FLT.B", 1, "", ["m0"]),
                "top": ("FLT", 3, "", ["a2", "b1"])}
        (folder / "toy.tsv").write_text("".join(f"{n}\t{r[1]}\t\n" for n, r in rows.items()), encoding="utf-8")
        (folder / "toy-modules.tsv").write_text("".join(f"{n}\t{r[0]}\t{r[2]}\n" for n, r in rows.items()),
                                                encoding="utf-8")
        (folder / "toy-edges.tsv").write_text("".join("\t".join([n, *r[3]]) + "\n" for n, r in rows.items()),
                                              encoding="utf-8")
        (folder / "toy.json").write_text(json.dumps({"places": places}), encoding="utf-8")

    def toy(self, **expected):
        return dm.validate(flt(name="toy", imports=["FLT"], roots=["FLT"], expected=expected))

    def test_districts_from_top_level_modules(self):
        self.assertEqual(dm.district_of("FLT.Patching.Over", ["FLT"]), "FLT.Patching")
        self.assertEqual(dm.district_of("FLT", ["FLT"]), "FLT._root")
        self.assertEqual(dm.district_of("Mathlib.Algebra", ["FLT"]), "")

    def test_measure_counts_and_reproduction(self):
        with tempfile.TemporaryDirectory() as t:
            self.write(Path(t), 5)
            res = dm.measure(self.toy(places=5, flagged=1, assumed=2), Path(t))
            self.assertEqual((res["places"], res["flagged"], res["assumed"]), (5, 1, 2))   # a2 and top
            self.assertTrue(res["reproduces"])
            self.assertEqual([r["district"] for r in res["districts"]], ["FLT.A", "FLT.B", "FLT._root"])
            self.assertEqual(res["assumed_in_district"], {"FLT.A": 1, "FLT.B": 0, "FLT._root": 1})
            self.assertEqual(res["pairs"]["FLT.A | FLT.B"]["bridges"], 1)
            self.assertEqual(res["pairs"]["FLT.A | FLT.B"]["bridges_proved"], 0)
            bad = dm.measure(self.toy(places=6, flagged=1), Path(t))
            self.assertFalse(bad["reproduces"])
            self.assertEqual(bad["mismatches"], ["places: measured 5, expected 6"])

    def test_measure_runs_the_ledger_and_checks_ledger_assumed(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            self.write(folder, 5)
            trust_out = folder / "rank" / "toy-trust.json"
            res = dm.measure(self.toy(ledger_assumed=2), folder, trust_out=trust_out)
            self.assertTrue(res["reproduces"], res["mismatches"])
            self.assertEqual(res["ledger_assumed"], 2)
            self.assertEqual((res["ledger"]["assumed"], res["ledger"]["sources"]), (2, 1))
            self.assertEqual(res["ledger"]["kernel"], {"rechecked": 0, "failed": 0, "not rechecked": 5})
            led = json.loads(trust_out.read_text(encoding="utf-8"))
            self.assertEqual(led["world"], "toy")
            self.assertEqual(led["ledger"]["top"]["first_assumption"], "a2")
            self.assertEqual(led["ledger"]["a2"]["reason"], "rests on sorry")
            self.assertFalse(led["ledger"]["b1"]["assumed"])
            # a failed re-check of FLT.B makes b1 a source too (and top stands on it); a fresh one covers everything
            rejected = {"module": "FLT.B", "fresh": False, "result": "failed", "exit": 1,
                        "tail": ["uncaught exception: (kernel) declaration type mismatch, FLT.B.x"]}
            (folder / "toy-recheck.json").write_text(json.dumps([rejected]), encoding="utf-8")
            res = dm.measure(self.toy(ledger_assumed=2), folder)
            self.assertEqual(res["ledger_assumed"], 3)
            self.assertEqual(res["mismatches"], ["ledger_assumed: measured 3, expected 2"])
            self.assertEqual(res["ledger"]["kernel"]["failed"], 1)
            self.assertEqual(res["ledger"]["recheck"], [{"module": "FLT.B", "fresh": False, "result": "failed",
                                                         "version": None}])
            (folder / "toy-recheck.json").write_text(json.dumps([{"module": "FLT", "fresh": True, "result": "ok"}]),
                                                     encoding="utf-8")
            res = dm.measure(self.toy(), folder)
            self.assertEqual(res["ledger"]["kernel"]["rechecked"], 5)
            self.assertEqual(res["ledger"]["land"], 3)

    def test_own_recheck_records_mark_their_modules_rechecked(self):
        # world/recheck.py's current records (world/data/recheck.json): only those covering a ledger module count, and
        # never as a fresh replay of the dominion (the MathRPGLean record below says fresh, and still covers nothing)
        own = [{"module": "FLT.B", "fresh": False, "result": "ok", "version": "bundled with Lean 4.36.0"},
               {"module": "MathRPGLean", "fresh": True, "result": "ok"}]
        stub = recheck_stub(own)
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            self.write(folder, 5)
            local = folder / "recheck.json"
            local.write_text("{}", encoding="utf-8")
            with mock.patch.object(dm, "_recheck", return_value=stub):
                led = dm.ledger(self.toy(), folder, local=local)
            self.assertEqual(led["kernel"], {"rechecked": 1, "failed": 0, "not rechecked": 4})
            self.assertEqual(led["ledger"]["b1"]["kernel"], "rechecked")
            self.assertEqual(led["recheck"], [own[0]])
            self.assertEqual((led["assumed"], led["land"]), (2, 1))
            # with a build's own record too, both count; a missing local file leaves only the build's
            (folder / "toy-recheck.json").write_text(
                json.dumps([{"module": "FLT.A.One", "fresh": False, "result": "ok", "exit": 0}]), encoding="utf-8")
            with mock.patch.object(dm, "_recheck", return_value=stub):
                led = dm.ledger(self.toy(), folder, local=local)
            self.assertEqual(led["kernel"]["rechecked"], 2)
            led = dm.ledger(self.toy(), folder, local=folder / "missing.json")
            self.assertEqual(led["kernel"]["rechecked"], 1)

    def test_a_record_covers_its_own_module_only(self):
        # FLT (the root module) re-checked non-fresh vouches for `top` only, not for FLT.A.* or FLT.B
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            self.write(folder, 5)
            (folder / "toy-recheck.json").write_text(
                json.dumps([{"module": "FLT", "fresh": False, "result": "ok", "exit": 0}]), encoding="utf-8")
            led = dm.ledger(self.toy(), folder, local=folder / "missing.json")
            self.assertEqual(led["kernel"], {"rechecked": 1, "failed": 0, "not rechecked": 4})
            self.assertEqual(led["ledger"]["top"]["kernel"], "rechecked")
            self.assertEqual(led["ledger"]["a1"]["kernel"], "not rechecked")
            # a rejection of FLT likewise fails `top` only
            (folder / "toy-recheck.json").write_text(json.dumps([{"module": "FLT", "fresh": False, "result": "failed",
                                                                  "exit": 1, "tail": ["(kernel) unknown constant"]}]),
                                                     encoding="utf-8")
            led = dm.ledger(self.toy(), folder, local=folder / "missing.json")
            self.assertEqual(led["kernel"], {"rechecked": 0, "failed": 1, "not rechecked": 4})

    def test_a_checker_crash_is_not_a_kernel_failure(self):
        crashes = [{"module": "FLT.B", "fresh": False, "result": "failed", "exit": 3221225477, "tail": []},
                   {"module": "FLT.A.One", "fresh": False, "result": "failed", "state": "checker-crashed", "exit": 139,
                    "tail": ["Segmentation fault"]},
                   {"module": "FLT", "fresh": True, "result": "failed", "exit": 1, "tail": ["object file not found"]}]
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            self.write(folder, 5)
            (folder / "toy-recheck.json").write_text(json.dumps(crashes), encoding="utf-8")
            led = dm.ledger(self.toy(), folder, local=folder / "missing.json")
            self.assertEqual(led["kernel"], {"rechecked": 0, "failed": 0, "not rechecked": 5})
            self.assertEqual((led["assumed"], led["sources"]), (2, 1))       # only the sorry, as without records
            self.assertEqual(len(led["recheck"]), 3)                          # still listed, for the record
            stub = recheck_stub([{**crashes[0], "state": "checker-crashed"}])
            local = folder / "recheck.json"
            local.write_text("{}", encoding="utf-8")
            (folder / "toy-recheck.json").unlink()
            with mock.patch.object(dm, "_recheck", return_value=stub):
                led = dm.ledger(self.toy(), folder, local=local)
            self.assertEqual(led["kernel"]["failed"], 0)
            self.assertEqual(led["ledger"]["b1"]["kernel"], "not rechecked")

    def test_local_records_filter(self):
        stub = recheck_stub([{"module": "MathRPGLean.EpsDelta", "fresh": True, "result": "ok"},
                             {"module": "Other", "result": "ok"}, {"module": "MathRPGLean", "result": "ok"}])
        with tempfile.TemporaryDirectory() as t, mock.patch.object(dm, "_recheck", return_value=stub):
            local = Path(t) / "recheck.json"
            self.assertEqual(dm.local_recheck_records({"x": {"module": "MathRPGLean.EpsDelta"}}, local), [])  # no file
            local.write_text("{}", encoding="utf-8")
            got = dm.local_recheck_records({"x": {"module": "MathRPGLean.EpsDelta"}}, local)
        self.assertEqual(got, [{"module": "MathRPGLean.EpsDelta", "fresh": False, "result": "ok"}])

    def test_main_measure_writes_measure_and_trust(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            self.write(folder, 5)
            toy = self.toy(places=5, ledger_assumed=2)
            with mock.patch.object(dm, "load", return_value=toy), redirect_stdout(io.StringIO()) as buf:
                rc = dm.main(["measure", "toy", "--in", t, "--trust-out", str(folder / "toy-trust.json")])
            self.assertEqual(rc, 0, buf.getvalue())
            self.assertIn("ledger: 2 assumed (1 sources), 0 land", buf.getvalue())
            self.assertIn("reproduces [expected]", buf.getvalue())
            self.assertEqual(json.loads((folder / "toy-measure.json").read_text(encoding="utf-8"))["ledger_assumed"], 2)
            self.assertTrue((folder / "toy-trust.json").is_file())

    def test_expected_ledger_assumed_is_validated(self):
        self.assertEqual(problems(flt(expected={"ledger_assumed": 113})), [])
        self.assertTrue(any("[expected] ledger_assumed" in p for p in problems(flt(expected={"ledger_assumed": -1}))))


if __name__ == "__main__":
    unittest.main(verbosity=1)
