"""Tests for world/place_texts.py and MathRank.lean's `#place_texts` (MR-0016).

    python3 -I world/test_place_texts.py

The Lean tests (a fixture with a documented definition, an undocumented theorem and a structure, run twice for
determinism; `intermediate_value_Icc` from the IVT world) need `lake` and the project's Mathlib (`.lake`). They are
skipped, with the reason, otherwise. The Mathlib test checks web/texts when its shards are there.
"""
import importlib.util
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("place_texts", ROOT / "world" / "place_texts.py")
pt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pt)

F = "PlaceTextsFixture."
FIXTURE = """
namespace PlaceTextsFixture
/-- The double of a number. -/
def double (n : Nat) : Nat := n + n
theorem double_eq (n : Nat) : double n = 2 * n := by unfold double; omega
/-- A pair of numbers. -/
structure Pair where
  fst : Nat
  snd : Nat
end PlaceTextsFixture
"""
NAMES = [F + "double", F + "double_eq", F + "Pair"]


def lean_skip() -> str:
    if os.environ.get("MATHRPG_SKIP_LEAN"):
        return "MATHRPG_SKIP_LEAN is set: the Lean tests did not run"
    return "" if pt.lean_available() else "lake or the project's Mathlib (.lake/packages/mathlib) is not available"


def read_dir(d: Path) -> dict[str, bytes]:
    return {f.name: f.read_bytes() for f in sorted(d.iterdir())}


def entries(d: Path) -> dict:
    out = {}
    for f in sorted(d.iterdir()):
        if pt.SHARD_RE.match(f.name):
            out.update(json.loads(f.read_text(encoding="utf-8")))
    return out


class Hash(unittest.TestCase):
    def test_fnv1a32_reference_values(self):
        # FNV-1a 32 reference vectors (empty string, "a", "foobar")
        self.assertEqual(pt.fnv1a32(""), 0x811C9DC5)
        self.assertEqual(pt.fnv1a32("a"), 0xE40C292C)
        self.assertEqual(pt.fnv1a32("foobar"), 0xBF9CF968)
        self.assertEqual(pt.shard_of("a"), "e4")


class OwnTexts(unittest.TestCase):
    @unittest.skipUnless((ROOT / "tasks" / "MR-0016-place-texts-export.md").is_file(),
                         "the planning notes (tasks/) are not in a public copy; the texts live in world/place_texts.py")
    def test_draft_texts_copied_verbatim(self):
        task = (ROOT / "tasks" / "MR-0016-place-texts-export.md").read_text(encoding="utf-8")
        drafts = dict(re.findall(r'^- \*\*(.+?):\*\* "(.+)"$', task, re.M))
        self.assertEqual(drafts["Definition"], pt.KINDS["definition"])
        self.assertEqual(drafts["Theorem"], pt.KINDS["theorem"])
        self.assertEqual(drafts["Structure or class"], pt.KINDS["structure"])
        self.assertEqual(drafts["Axiom"], pt.KINDS["axiom"])
        self.assertEqual(drafts["Bedrock"], pt.KINDS["bedrock"])
        for ax in ("propext", "Quot.sound", "Classical.choice"):
            self.assertEqual(drafts[ax], pt.AXIOMS[ax])

    def test_texts_files_deterministic(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            pt.write_texts(Path(a))
            pt.write_texts(Path(b))
            self.assertEqual(read_dir(Path(a)), read_dir(Path(b)))
            ax = json.loads((Path(a) / "axioms.json").read_text(encoding="utf-8"))
            self.assertEqual(set(ax["axioms"]), {"propext", "Quot.sound", "Classical.choice"})
            self.assertTrue(ax["bedrock"])


class Check(unittest.TestCase):
    def shard(self, d: Path, names: list[str], pad: int = 0):
        data = {n: {"doc": None, "statement": "x" * pad, "module": None} for n in names}
        k = pt.shard_of(names[0])
        (d / f"{k}.json").write_text(json.dumps(data), encoding="utf-8", newline="\n")
        return k

    def test_clean_passes(self):
        with tempfile.TemporaryDirectory() as t:
            self.shard(Path(t), ["a"])
            errors, stats = pt.check(Path(t))
            self.assertEqual(errors, [])
            self.assertEqual(stats["places"], 1)

    def test_manifest_records_sources_and_verify_finds_changes(self):
        """Integration (22.11): shards stay out of git; the manifest in git proves a rebuild identical."""
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as r:
            d, root = Path(t), Path(r)
            (root / "lean-toolchain").write_text("leanprover/lean4:v4.36.0\n", encoding="utf-8")
            (root / "lake-manifest.json").write_text(json.dumps(
                {"packages": [{"name": "mathlib", "rev": "abc"}, {"name": "batteries", "rev": "def"}]}), encoding="utf-8")
            k = self.shard(d, ["a"])
            m = pt.manifest(d, root)
            self.assertEqual(m["made_from"], {"toolchain": "leanprover/lean4:v4.36.0",
                                              "packages": {"batteries": "def", "mathlib": "abc"}})
            self.assertEqual((m["shards"], m["places"]), (1, 1))
            self.assertEqual(pt.verify(d, m, root), [])
            (d / f"{k}.json").write_text(json.dumps({"a": {"doc": "changed", "statement": "", "module": None}}),
                                         encoding="utf-8", newline="\n")
            self.assertEqual(pt.verify(d, m, root), [f"{k}.json: different bytes"])
            (root / "lake-manifest.json").write_text(json.dumps({"packages": [{"name": "mathlib", "rev": "new"}]}),
                                                     encoding="utf-8")
            self.assertIn("the toolchain or a package revision differs from the manifest", pt.verify(d, m, root))

    def test_refuses_oversized_shard(self):
        with tempfile.TemporaryDirectory() as t:
            k = self.shard(Path(t), ["a"], pad=pt.MAX_BYTES + 1)
            errors, _ = pt.check(Path(t))
            self.assertTrue(any(e.startswith(f"{k}.json:") and "over" in e for e in errors), errors)
            self.assertEqual(pt.main(["--check", "--dir", t]), 1)

    def test_refuses_duplicate_name(self):
        with tempfile.TemporaryDirectory() as t:
            self.shard(Path(t), ["a"])
            other = "ff" if pt.shard_of("a") != "ff" else "00"
            (Path(t) / f"{other}.json").write_text('{"a": {"doc": null, "statement": "", "module": null}}',
                                                   encoding="utf-8")
            errors, _ = pt.check(Path(t))
            self.assertTrue(any("in two shards" in e for e in errors), errors)
            self.assertEqual(pt.main(["--check", "--dir", t]), 1)


@unittest.skipIf(lean_skip(), lean_skip())
class LeanExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = Path(cls.tmp.name)
        cls.run1, cls.run2, cls.ivt = t / "run1", t / "run2", t / "ivt"
        names = " ".join(NAMES)
        body1 = (f"#place_texts {pt.lean_str(cls.run1)} {names}\n"
                 f"set_option maxHeartbeats 0 in\n#place_texts {pt.lean_str(cls.ivt)} intermediate_value_Icc\n")
        body2 = f"#place_texts {pt.lean_str(cls.run2)} {names}\n"
        cls.out = []
        for body in (body1, body2):  # two separate Lean runs
            proc = pt.run_lean(pt.runner_text(body, prelude=FIXTURE), timeout=1200)
            cls.out.append(proc.stdout + proc.stderr)
            assert proc.returncode == 0, proc.stdout + proc.stderr

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_fixture_entries(self):
        e = entries(self.run1)
        self.assertEqual(sorted(e), sorted(NAMES))
        self.assertEqual(e[F + "double"], {"doc": "The double of a number.", "module": None,
                                           "statement": "ℕ → ℕ"})
        self.assertEqual(e[F + "double_eq"], {"doc": None, "module": None,
                                              "statement": "∀ (n : ℕ), PlaceTextsFixture.double n = 2 * n"})
        self.assertEqual(e[F + "Pair"], {"doc": "A pair of numbers.", "module": None, "statement": "Type"})
        errors, stats = pt.check(self.run1)
        self.assertEqual(errors, [])  # every name in the shard Python computes: the Lean and Python hashes agree
        self.assertEqual(stats["places"], 3)

    def test_two_runs_identical_bytes(self):
        a, b = read_dir(self.run1), read_dir(self.run2)
        self.assertEqual(a, b)
        for raw in a.values():
            self.assertNotIn(b"\r", raw)
            raw.decode("utf-8")

    def test_ivt_intermediate_value_icc(self):
        e = entries(self.ivt)["intermediate_value_Icc"]
        self.assertTrue(e["doc"])
        self.assertIn("Icc", e["statement"])
        self.assertEqual(e["module"], "Mathlib.Topology.Order.IntermediateValue")


R = "RoundTripFixture."
RT_FIXTURE = """
namespace RoundTripFixture
theorem plus_zero (n : Nat) : n + 0 = n := rfl
/-- The cast hides where the division happens: `(n / 2 : ℕ)` is divided in ℕ, then cast to ℝ. -/
theorem half_cast : ∀ n : ℕ, ((n / 2 : ℕ) : ℝ) = 1 → ((n / 2 : ℕ) : ℝ) = 1 := fun _ h => h
/-- The same words, the other meaning: cast first, then divide in ℝ. -/
theorem cast_half : ∀ n : ℕ, (n : ℝ) / 2 = 1 → (n : ℝ) / 2 = 1 := fun _ h => h
/-- A proof inside the statement: the default print shows it as `⋯`. -/
theorem trunc_fix : (⟨2, by decide⟩ : {n : ℕ // n % 2 = 0}).val = 2 := rfl
end RoundTripFixture
"""
RT_NAMES = [R + "plus_zero", R + "half_cast", R + "cast_half", R + "trunc_fix"]


class RoundTripSummary(unittest.TestCase):
    ROWS = [
        {"name": "a", "kind": "theorem", "outcome": "ok", "check": "syntactic", "reason": "", "explicitReason": ""},
        {"name": "b", "kind": "theorem", "outcome": "explicit", "check": "reducible",
         "reason": "elaboration error: Unknown identifier `x✝`", "explicitReason": ""},
        {"name": "c", "kind": "definition", "outcome": "failed", "check": "",
         "reason": "elaboration error: Unknown identifier `y✝`", "explicitReason": "truncated: ⋯ in the text"},
    ]

    def test_tally_reads_lean_lines(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "tally.tsv"
            p.write_text("a\ttheorem\tok\tsyntactic\t\t\t0\nc\tdefinition\tfailed\t\tparse error: x\ttruncated: ⋯\t2500\n",
                         encoding="utf-8")
            rows = pt.read_tally(p)
        self.assertEqual([r["outcome"] for r in rows], ["ok", "failed"])
        self.assertEqual(rows[1]["explicitReason"], "truncated: ⋯")
        self.assertEqual(pt.tally_part(rows)["explicit_not_stored"], 1)

    def test_summary_shares_kinds_reasons(self):
        part = {"from": 0, "to": 255, **pt.tally_part(self.ROWS), "round_trip_ms": 4000, "wall_seconds": 9}
        s = pt.summarise([part])
        self.assertTrue(s["complete"])
        self.assertFalse(pt.summarise([{**part, "to": 3}])["complete"])
        self.assertEqual(s["outcomes"], {"ok": 1, "explicit": 1, "failed": 1})
        self.assertEqual(s["shares"]["ok"], round(1 / 3, 4))
        self.assertEqual(s["kinds"]["theorem"]["ok"], 1)
        self.assertEqual(s["kinds"]["definition"]["failed"], 1)
        # the two unknown identifiers are one reason, with the first place as its example
        top = s["top_reasons"][0]
        self.assertEqual((top["count"], top["example"]["name"]), (2, "b"))
        self.assertEqual(s["run_time"], {"lean_seconds": 4, "wall_seconds": 9})
        self.assertEqual(s["card_rule"]["ok"]["label"], "Same as Lean's statement (checked)")
        self.assertEqual(s["card_rule"]["explicit"]["label"], "the shorter form could not be checked")
        self.assertEqual(s["card_rule"]["failed"]["label"], "not checked")


class FakeLean:
    """Stands in for `run_lean` (MR-0021): answers `#statement_round_trip_part` / `#place_texts_part` for the shards it
    is given with a fixed tally (shard s has s % 3 + 1 places, outcomes cycling ok / explicit / failed), and records the
    shard range of every run."""
    RT = re.compile(r'#statement_round_trip_part "[^"]*" "([^"]*)" (\d+) (\d+)')
    PT = re.compile(r'#place_texts_part "[^"]*" (\d+) (\d+)')

    def __init__(self):
        self.runs: list[tuple[int, int]] = []

    @staticmethod
    def rows(lo: int, hi: int) -> list[str]:
        out = []
        for s in range(lo, hi + 1):
            for i in range(s % 3 + 1):
                o = ("ok", "explicit", "failed")[(s + i) % 3]
                c = "syntactic" if o != "failed" else ""
                r = "" if o == "ok" else f"elaboration error: Unknown identifier `x{s}`"
                r2 = "truncated: ⋯ in the text" if o == "failed" else ""
                out.append(f"p{s:02x}_{i}\t{'theorem' if i else 'definition'}\t{o}\t{c}\t{r}\t{r2}\t{0 if o == 'ok' else 2500}")
        return out

    def __call__(self, text: str):
        m = self.RT.search(text)
        if m:
            lo, hi = int(m.group(2)), int(m.group(3))
            rows = self.rows(lo, hi)
            Path(m.group(1)).write_text("".join(l + "\n" for l in rows), encoding="utf-8")
            n = {o: sum(1 for l in rows if l.split("\t")[2] == o) for o in pt.OUTCOMES}
            msg = f"round trip: {len(rows)} places; ok {n['ok']}, explicit {n['explicit']}, failed {n['failed']}; 1000 ms"
        else:
            m = self.PT.search(text)
            lo, hi = int(m.group(1)), int(m.group(2))
            msg = f"place texts: {len(self.rows(lo, hi))} places; 1000 ms"
        self.runs.append((lo, hi))
        return type("Proc", (), {"returncode": 0, "stdout": msg + "\n", "stderr": ""})()


class Chunks(unittest.TestCase):
    """MR-0021: a part runs in chunks of at most --per-process shards, one fresh Lean process each."""

    def test_split(self):
        self.assertEqual(pt.chunks(0, 9), [(0, 3), (4, 7), (8, 9)])
        self.assertEqual(pt.chunks(0, 9, 8), [(0, 7), (8, 9)])
        self.assertEqual(pt.chunks(5, 5, 4), [(5, 5)])
        self.assertEqual(pt.chunks(0, 255, 4)[-1], (252, 255))
        self.assertEqual(len(pt.chunks(0, 255, 4)), 64)
        for bad in (0, 9):
            with self.assertRaises(ValueError):
                pt.chunks(0, 9, bad)

    def test_round_trip_three_runs_same_counts_as_one(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            fake = FakeLean()
            part = pt.round_trip(t / "texts", 0, 9, t / "chunked.json", keep_tally=t / "kept.tsv", run=fake)
            self.assertEqual(fake.runs, [(0, 3), (4, 7), (8, 9)])  # 4 + 4 + 2 shards
            self.assertEqual(part["processes"], 3)
            one = FakeLean()
            # one big run, as before MR-0021 (only a fake may hold 10 shards: chunks() refuses more than 8)
            orig = pt.chunks
            pt.chunks = lambda lo, hi, per=4: [(lo, hi)]
            try:
                pt.round_trip(t / "texts1", 0, 9, t / "one.json", run=one)
            finally:
                pt.chunks = orig
            self.assertEqual(one.runs, [(0, 9)])
            a = json.loads((t / "chunked.json").read_text(encoding="utf-8"))
            b = json.loads((t / "one.json").read_text(encoding="utf-8"))
            for k in ("places", "outcomes", "shares", "kinds", "checks", "top_reasons", "top_explicit_reasons",
                      "explicit_not_stored", "shards_covered"):
                self.assertEqual(a[k], b[k], k)
            self.assertEqual(a["places"], sum(s % 3 + 1 for s in range(10)))
            self.assertEqual(a["run_time"]["lean_seconds"], 3)  # 3 × 1000 ms, against 1 × 1000 ms for one run
            self.assertEqual(len(a["parts"]), 1)  # the chunks make one part 0..9
            self.assertEqual((a["parts"][0]["from"], a["parts"][0]["to"]), (0, 9))
            kept = pt.read_tally(t / "kept.tsv")
            self.assertEqual(len(kept), a["places"])  # every chunk's tally is kept, none overwritten
            index = json.loads((t / "texts" / "index.json").read_text(encoding="utf-8"))
            self.assertEqual([(p["from"], p["to"], p["places"]) for p in index["round_trip_parts"]], [(0, 9, a["places"])])

    def test_export_runs_in_chunks(self):
        with tempfile.TemporaryDirectory() as t:
            fake = FakeLean()
            part = pt.export(Path(t), 0, 9, per_process=4, run=fake)
            self.assertEqual(fake.runs, [(0, 3), (4, 7), (8, 9)])
            self.assertEqual((part["places"], part["place_texts_ms"], part["processes"]),
                             (sum(s % 3 + 1 for s in range(10)), 3000, 3))

    def test_cli_refuses_more_than_eight_per_process(self):
        with self.assertRaises(SystemExit):
            pt.main(["round-trip", "--from", "0", "--to", "9", "--per-process", "9", "--dir", "unused"])


class Sample(unittest.TestCase):
    """MR-0021: rank/round-trip-sample.json compares a tally without and with the recovery of metavariables left."""

    def row(self, name, outcome, check="", reason="", r2=""):
        return {"name": name, "kind": "theorem", "outcome": outcome, "check": check, "reason": reason,
                "explicitReason": r2, "explicitLength": 0}

    def test_before_after_and_recovery_steps(self):
        left = pt.MVARS_LEFT
        before = [self.row("a", "ok", "syntactic"), self.row("b", "explicit", "syntactic", left),
                  self.row("c", "failed", "", left, left), self.row("d", "explicit", "reducible", left),
                  self.row("e", "failed", "", "parse error: x", "truncated: ⋯ in the text")]
        after = [self.row("a", "ok", "syntactic"), self.row("b", "ok", "syntactic+sort"),
                 self.row("c", "ok", "instances+analyze"), self.row("d", "explicit", "reducible", left),
                 self.row("e", "failed", "", "parse error: x", "truncated: ⋯ in the text")]
        s = pt.sample(before, after, 0, 3)
        self.assertEqual(s["before"], {"ok": 1, "explicit": 2, "failed": 2})
        self.assertEqual(s["after"], {"ok": 3, "explicit": 1, "failed": 1})
        m = s["metavariables_left"]
        self.assertEqual((m["before"], m["after"]), (3, 1))
        self.assertEqual(m["became"], {"explicit -> explicit": 1, "ok via analyze": 1, "ok via sort": 1})
        self.assertEqual(s["outcome_changed"], {"places": 2, "other_than_recovery": []})
        self.assertEqual(s["checks_after"]["ok:syntactic+sort"], 1)
        self.assertEqual(s["top_reasons_after"][0]["count"], 1)
        with self.assertRaises(ValueError):
            pt.sample(before, after[:-1], 0, 3)


@unittest.skipIf(lean_skip(), lean_skip())
class LeanRoundTrip(unittest.TestCase):
    """MR-0018: fixtures and the IVT world through `#statement_round_trip`."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = Path(cls.tmp.name)
        cls.fix, cls.ivt = t / "fix", t / "ivt"
        names = " ".join(RT_NAMES)
        body = (f"#statement_round_trip {pt.lean_str(cls.fix)} {pt.lean_str(t / 'fix.tsv')} {names}\n"
                f"set_option maxHeartbeats 0 in\n"
                f"#statement_round_trip {pt.lean_str(cls.ivt)} {pt.lean_str(t / 'ivt.tsv')} intermediate_value_Icc\n")
        proc = pt.run_lean(pt.runner_text(body, prelude=RT_FIXTURE), timeout=1200)
        out = proc.stdout + proc.stderr
        assert proc.returncode == 0, out
        cls.done = pt.parse_rt_done(out)
        cls.e = entries(cls.fix)
        cls.tally = {r["name"]: r for r in pt.read_tally(t / "fix.tsv")}
        # second run: each cast fixture's text against the *other* fixture's type
        half, cast = cls.e[R + "half_cast"]["statement"], cls.e[R + "cast_half"]["statement"]
        cls.texts = {"half_vs_cast": (half, R + "cast_half"), "cast_vs_half": (cast, R + "half_cast"),
                     "half_vs_half": (half, R + "half_cast"),
                     "explicit_half_vs_cast": (cls.e[R + "half_cast"]["statementExplicit"], R + "cast_half"),
                     "explicit_half_vs_half": (cls.e[R + "half_cast"]["statementExplicit"], R + "half_cast"),
                     "explicit_cast_vs_half": (cls.e[R + "cast_half"]["statementExplicit"], R + "half_cast")}
        body2 = "".join(f"#statement_round_trip_text {pt.lean_str(t / (k + '.tsv'))} "
                        f"{json.dumps(text, ensure_ascii=False)} {name}\n" for k, (text, name) in cls.texts.items())
        proc = pt.run_lean(pt.runner_text(body2, prelude=RT_FIXTURE), timeout=1200)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        cls.cross = {k: (t / (k + ".tsv")).read_text(encoding="utf-8").strip() for k in cls.texts}
        cls.ivt_e = entries(cls.ivt)["intermediate_value_Icc"]
        # UTF-8 bytes, not print(): Lean texts hold ⋯ and ℝ, which a Windows console code page cannot encode (and -I
        # ignores PYTHONIOENCODING). Integration fix, 22.11.
        report = ("\nround trip fixtures: " + json.dumps({n: cls.e[n]["roundTrip"] for n in RT_NAMES}, ensure_ascii=False)
                  + "\ncross: " + json.dumps(cls.cross, ensure_ascii=False)
                  + "\nIVT: " + json.dumps(cls.ivt_e["roundTrip"], ensure_ascii=False) + "\n")
        sys.stdout.flush()
        sys.stdout.buffer.write(report.encode("utf-8"))
        sys.stdout.flush()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_default_print_round_trips_ok(self):
        e = self.e[R + "plus_zero"]
        self.assertEqual(e["roundTrip"], {"outcome": "ok", "check": "syntactic"})
        self.assertNotIn("statementExplicit", e)
        self.assertEqual(self.tally[R + "plus_zero"]["kind"], "theorem")

    def test_hidden_coercion_never_equal_to_the_other_term(self):
        half = self.e[R + "half_cast"]
        # the default text drops the ℝ: it cannot say which term it is, so it must not count as ok
        self.assertNotEqual(half["roundTrip"]["outcome"], "ok", half)
        self.assertIn("statementExplicit", half)
        self.assertNotEqual(half["statementExplicit"], self.e[R + "cast_half"]["statementExplicit"])
        for k in ("half_vs_cast", "cast_vs_half", "half_vs_half", "explicit_half_vs_cast"):
            self.assertTrue(self.cross[k].startswith("failed\t"), (k, self.cross))
        # the explicit text says which term: it matches its own type and not the other one
        self.assertTrue(self.cross["explicit_half_vs_half"].startswith("ok\t"), self.cross)

    def test_explicit_numeral_proof_becomes_a_checked_hole(self):
        # `2 : ℝ` carries a `Nat.AtLeastTwo` proof, printed `(⋯ : …)` even explicitly; read as a hole `(_ : …)`
        e = self.e[R + "cast_half"]
        self.assertIn("(⋯ :", e["statementExplicit"])
        self.assertEqual(e["roundTrip"]["outcome"], "explicit", e)
        self.assertTrue(e["roundTrip"]["check"].endswith("+proof-holes"), e)
        # a hole only stands for a proof: with it, the text still does not match the other cast
        self.assertTrue(self.cross["explicit_cast_vs_half"].startswith("failed\t"), self.cross)

    def test_truncated_never_ok(self):
        e = self.e[R + "trunc_fix"]
        self.assertIn("⋯", e["statement"])
        self.assertNotEqual(e["roundTrip"]["outcome"], "ok")
        self.assertTrue(e["roundTrip"]["reason"].startswith("truncated"), e)

    def test_ok_only_with_a_comparison(self):
        for n in RT_NAMES:
            rt = self.e[n]["roundTrip"]
            if rt["outcome"] == "ok":
                # MR-0021: a recovery step is a suffix; the comparison before it is still one of the three
                check = rt["check"].removesuffix("+sort").removesuffix("+analyze")
                self.assertIn(check, ("syntactic", "instances", "reducible"), n)
                if check != rt["check"]:
                    self.assertEqual(rt["reason"], pt.MVARS_LEFT, n)
            elif rt["outcome"] == "explicit":
                self.assertIn(rt["check"].removesuffix("+proof-holes"), ("syntactic", "instances", "reducible"), n)
            else:
                self.assertNotIn("check", rt, n)
        self.assertEqual(self.done["places"], len(RT_NAMES))

    def test_ivt_intermediate_value_icc_not_failed(self):
        self.assertIn(self.ivt_e["roundTrip"]["outcome"], ("ok", "explicit"), self.ivt_e)


@unittest.skipIf(not any(pt.SHARD_RE.match(f.name) for f in pt.DIR.glob("*.json")), "web/texts has no shards")
class MathlibShards(unittest.TestCase):
    def test_check_passes(self):
        errors, stats = pt.check(pt.DIR)
        self.assertEqual(errors, [])
        self.assertEqual(stats["shards"], 256)

    def test_famous_places(self):
        for name in ("intermediate_value_Icc", "legendreSym.quadratic_reciprocity", "irrational_sqrt_two",
                     "Complex.exists_root"):
            e = json.loads((pt.DIR / f"{pt.shard_of(name)}.json").read_text(encoding="utf-8"))[name]
            self.assertTrue(e["doc"], name)
            self.assertTrue(e["statement"], name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
