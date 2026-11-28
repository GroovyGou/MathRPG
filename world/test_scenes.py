"""Tests for world/scenes.py (MR-0026): scene specs `mathrpg-scene/1`. Standard library only, no Lean, no Manim.

    python3 -I world/test_scenes.py
"""
import copy
import importlib.util
import json
import re
import tempfile
import unittest
from fractions import Fraction as Q
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("scenes", ROOT / "world" / "scenes.py")
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)
engine = sc.engine

FIXTURES = ROOT / "world" / "fixtures" / "scenes"
CONE5 = FIXTURES / "cone-5.json"
SCENES = ROOT / "scenes"
OK, EXPLICIT, FAILED, PLAIN = ("SceneFixture.okPlace315", "SceneFixture.explicitPlace42",
                               "SceneFixture.failedPlace13", "intermediate_value_Icc")
CHECKED = "kernel's statement (checked)"


def encounters_by_id():
    return {e["id"]: e for e in engine.load()["encounter"]}


def ops(spec, op):
    return [s for s in spec["steps"] if s["op"] == op]


class SceneTex(unittest.TestCase):
    def test_verdict_exact_and_approximate(self):
        encounters = encounters_by_id()
        self.assertEqual(
            sc.verdict_tex(encounters["step"], Q(1, 2), Q(-1, 2), False),
            r"x=-\tfrac{1}{2},\quad f(x)=0,\quad |f(x)-1|=1\ge\varepsilon=\tfrac{1}{2}",
        )
        self.assertEqual(
            sc.verdict_tex(encounters["sum"], Q(1), Q(1343, 640), True),
            r"x=\tfrac{1343}{640},\quad f(x)\approx 10.6988,\quad |f(x)-10|\approx 0.698752<\varepsilon=1",
        )
        self.assertEqual(sc.tex_value(Q(1, 9999)), r"=\tfrac{1}{9999}")
        self.assertEqual(sc.tex_value(Q(1, 10000)), r"\approx 0.000100000")

    def test_markdown_and_escaping(self):
        markup = r"**Bold** `x_1` $\frac{1}{2}$ & # % { } ^ ~ \ $"
        tex = sc.caption_tex(markup)
        self.assertEqual(
            tex,
            r"\textbf{Bold} \texttt{x\_1} $\frac{1}{2}$ \& \# \% \{ \} \textasciicircum{} \textasciitilde{} \textbackslash{} \$",
        )
        sc.validate_tex(tex)
        self.assertEqual(sc.caption_tex(r"**Use `x_1` and $x^2$.**"),
                         r"\textbf{Use \texttt{x\_1} and $x^2$.}")

    def test_allowlist_and_limits(self):
        for value in (r"\input{x}", r"\include{x}", r"\write18{x}", r"\openout",
                      r"\immediate", r"\catcode", r"\csname", r"\unknown",
                      r"^^5cinput{x}", r"x% comment", "}", "x" * 401):
            with self.subTest(value=value), self.assertRaises(ValueError):
                sc.validate_tex(value)
        with self.assertRaisesRegex(ValueError, "forbidden TeX"):
            sc.caption_tex(r"$\input{x}$")


class Validator(unittest.TestCase):
    def good(self):
        s = sc.place_scene(OK, FIXTURES)              # a V0 card with every V0 op, the five-node cone added
        s["steps"].append(sc.step(16, "cone", **sc.cone_step(json.loads(CONE5.read_text(encoding="utf-8")))))
        return s

    def test_good_spec_passes(self):
        self.assertEqual(sc.validate(self.good()), [])
        for s in sc.encounter_scenes():
            self.assertEqual(sc.validate(s), [], s["id"])
            self.assertTrue(all("tex" in step for step in s["steps"] if step["op"] in sc.TEX_OPS))

    def test_unknown_op(self):
        s = self.good()
        s["steps"].append({"at": "20", "op": "explode", "text": "boom"})
        self.assertTrue(any("unknown op" in e for e in sc.validate(s)))

    def test_unknown_field(self):
        s = self.good()
        s["steps"][0]["colour"] = "red"
        self.assertTrue(any("unknown field 'colour'" in e for e in sc.validate(s)))
        s = self.good()
        s["extra"] = 1
        self.assertTrue(any("unknown field 'extra'" in e for e in sc.validate(s)))

    def test_float(self):
        s = sc.encounter_scenes()[0]
        band = ops(s, "band")[0]
        band["half"] = 0.5
        errors = sc.validate(s)
        self.assertTrue(any("float" in e for e in errors), errors)
        s = self.good()
        s["steps"][0]["at"] = 0.0
        self.assertTrue(any("float" in e for e in sc.validate(s)))

    def test_non_canonical_number(self):
        s = sc.encounter_scenes()[0]
        ops(s, "band")[0]["half"] = "2/4"
        self.assertTrue(sc.validate(s))

    def test_unsorted(self):
        s = self.good()
        s["steps"][0]["at"], s["steps"][1]["at"] = s["steps"][1]["at"], s["steps"][0]["at"]
        self.assertTrue(any("sorted by at" in e for e in sc.validate(s)))

    def test_too_long(self):
        s = self.good()                                   # V0: 60 s
        s["steps"].append({"at": "61", "op": "caption", "text": "late"})
        self.assertTrue(any("limit of 60" in e for e in sc.validate(s)))
        v1 = sc.encounter_scenes()[0]                     # V1: 90 s
        v1["steps"].append({"at": "90", "op": "caption", "text": "just in time"})
        self.assertEqual(sc.validate(v1), [])
        v1["steps"].append({"at": "181/2", "op": "caption", "text": "late"})
        self.assertTrue(any("limit of 90" in e for e in sc.validate(v1)))

    def test_banner_and_write_refuse(self):
        s = self.good()
        s["banner"] = "proof"
        self.assertTrue(sc.validate(s))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                sc.write(s, tmp)
            self.assertEqual(list(Path(tmp).iterdir()), [])


class EncounterReplays(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.specs = {s["id"].removeprefix("encounter-"): s for s in sc.encounter_scenes()}
        cls.encs = encounters_by_id()

    def test_all_encounters(self):
        self.assertEqual(set(self.specs), set(self.encs))
        self.assertEqual(len(self.specs), 7)

    def test_samples_equal_f(self):
        for eid, s in self.specs.items():
            enc, f = self.encs[eid], engine.FUNCTIONS[self.encs[eid]["f"]]
            (axes,) = ops(s, "axes")
            (plot,) = ops(s, "plot")
            lo, hi = map(Q, axes["x"])
            xs = [Q(x) for x, _ in plot["samples"]]
            self.assertEqual(len(xs), 17)
            self.assertEqual(xs, [lo + (hi - lo) * Q(i, 16) for i in range(17)])
            for x, y in plot["samples"]:
                self.assertEqual(Q(y), f(Q(x)), eid)

    def test_rounds_equal_engine(self):
        for eid, s in self.specs.items():
            enc = self.encs[eid]
            cert = enc["certified"]
            strat = engine.STRATEGIES[cert["strategy"]]
            bands, windows, points, verdicts = (ops(s, o) for o in ("band", "window", "point", "verdict"))
            self.assertEqual(len(bands), 3)
            for b, w, p, v in zip(bands, windows, points, verdicts):
                eps, delta, x = Q(b["half"]), Q(w["half"]), Q(p["x"])
                self.assertEqual(Q(b["center"]), Q(enc["L"]))
                self.assertEqual(Q(w["center"]), Q(enc["x0"]))
                self.assertEqual(Q(p["y"]), engine.FUNCTIONS[enc["f"]](x))
                if cert["side"] == "Prover":
                    self.assertEqual(delta, strat["delta"](eps), eid)
                    found = engine.search_breach(enc, eps, delta)
                    self.assertEqual(x, found if found is not None else
                                     engine.simplest(enc, eps, delta, Q(enc["x0"]) + delta * Q(63, 64)))
                else:
                    self.assertEqual(eps, strat["eps"]())
                    self.assertEqual(x, strat["x"](Q(enc["x0"]), delta))
                self.assertLess(abs(x - Q(enc["x0"])), delta)
                holds, line = sc.engine_verdict(enc, eps, x)
                self.assertEqual(v["holds"], holds, eid)
                self.assertEqual(v["text"], line)
            if cert["side"] == "Prover":
                self.assertEqual([Q(b["half"]) for b in bands], engine.REFUTER_SCHEDULE)
                self.assertTrue(all(v["holds"] for v in verdicts), eid)
            else:
                self.assertFalse(any(v["holds"] for v in verdicts), eid)
                self.assertEqual(len({w["half"] for w in windows}), 3)   # several δ

    def test_sum_is_the_allies_minimum(self):
        for b, w in zip(ops(self.specs["sum"], "band"), ops(self.specs["sum"], "window")):
            eps = Q(b["half"])
            self.assertEqual(Q(w["half"]), min(engine.square_delta(eps / 2), engine.linear_delta(eps / 2)))

    def test_certificate(self):
        records, _ = sc.recorded_axioms()
        for eid, s in self.specs.items():
            cert = s["steps"][-1]
            self.assertEqual(cert["op"], "certificate")
            self.assertEqual(cert["name"], self.encs[eid]["certified"]["lean_certificate"])
            # every certificate's axioms are recorded, and they are the three standard ones
            self.assertEqual(sorted(cert["axioms"]), ["Classical.choice", "Quot.sound", "propext"], eid)
            self.assertEqual(cert["axioms"], records[cert["name"]])

    def test_axiom_records_read_word_for_word(self):
        lines = json.loads((ROOT / "world" / "data" / "axiom-records.json").read_text(encoding="utf-8"))["lean_output"]
        handover = ROOT / "tasks" / "MR-0020-basic-theorems-pack-1.md"       # the planning notes (not in a public copy)
        if handover.is_file():
            text = handover.read_text(encoding="utf-8")
            for line in lines:
                self.assertIn(f"`{line}`", text)                              # the data file quotes the handover
        records, _ = sc.recorded_axioms()
        for name in ("constDelta_wins", "identityDelta_wins", "linearDelta_wins", "sumDelta_wins", "productDelta_wins"):
            self.assertIn(f"'MathRPG.EpsDelta.{name}' depends on axioms: [propext, Classical.choice, Quot.sound]", lines)
            self.assertEqual(records[f"MathRPG.EpsDelta.{name}"], ["propext", "Classical.choice", "Quot.sound"])
        for name in ("squareDelta_wins", "step_refuter_wins"):
            self.assertEqual(records[f"MathRPG.EpsDelta.{name}"], ["propext", "Classical.choice", "Quot.sound"])

    def test_statement_is_the_engines_reading(self):
        lean = (ROOT / "MathRPGLean" / "EpsDelta.lean").read_text(encoding="utf-8")
        for eid, s in self.specs.items():
            (st,) = ops(s, "statement")
            self.assertEqual(":" + " " + st["text"], engine.lean_claim_text(lean, self.encs[eid]["lean_claim"]))
            self.assertNotIn("checked", st["label"])

    def test_seed_is_the_table(self):
        raw = sc.ENCOUNTERS.read_text(encoding="utf-8")
        tables = sc.toml_tables(raw)
        for table, (eid, enc) in zip(tables, self.encs.items()):
            self.assertIn(f'id = "{eid}"', table)
            self.assertEqual(self.specs[eid]["seed"], sc.seed_of(table))
        self.assertEqual(len({s["seed"] for s in self.specs.values()}), 7)

    def test_lengths(self):
        for s in self.specs.values():
            self.assertLessEqual(Q(s["steps"][-1]["at"]), 90)
            self.assertEqual(s["banner"], "picture, not proof")


class CardScenes(unittest.TestCase):
    def label(self, name):
        (st,) = ops(sc.place_scene(name, FIXTURES), "statement")
        return st

    def test_round_trip_rule(self):
        shard = json.loads((FIXTURES / "be.json").read_text(encoding="utf-8"))
        self.assertEqual(self.label(OK), {"at": "3", "op": "statement", "text": shard[OK]["statement"],
                                          "label": "Lean · same as the kernel's statement (checked)"})
        self.assertEqual(self.label(EXPLICIT)["text"], shard[EXPLICIT]["statementExplicit"])
        self.assertEqual(self.label(EXPLICIT)["label"], "Lean · explicit form (the shorter form could not be checked)")
        self.assertEqual(self.label(FAILED)["text"], shard[FAILED]["statementExplicit"])
        self.assertEqual(self.label(FAILED)["label"], "Lean · not checked")
        self.assertEqual(self.label(PLAIN)["text"], shard[PLAIN]["statement"])
        self.assertEqual(self.label(PLAIN)["label"], "Lean · printed view (not checked)")

    def test_checked_only_for_ok(self):
        shard = json.loads((FIXTURES / "be.json").read_text(encoding="utf-8"))
        self.assertEqual(len(shard), 4)
        outcomes = set()
        for name, entry in shard.items():
            outcome = (entry.get("roundTrip") or {}).get("outcome")
            outcomes.add(outcome)
            text = sc.dumps(sc.place_scene(name, FIXTURES))
            self.assertEqual(CHECKED in text, outcome == "ok", name)
        self.assertEqual(outcomes, {"ok", "explicit", "failed", None})
        # failed without an explicit text, and explicit whose explicit text was not stored
        self.assertEqual(sc.statement_and_label({"statement": "s", "roundTrip": {"outcome": "failed"}}),
                         ("s", "Lean · not checked"))
        self.assertEqual(sc.statement_and_label({"statement": "s", "roundTrip": {"outcome": "explicit"}}),
                         ("s", "Lean · printed view (not checked)"))

    def test_fixture_shard_is_a_real_shard(self):
        for name in json.loads((FIXTURES / "be.json").read_text(encoding="utf-8")):
            self.assertEqual(sc.place_texts.shard_of(name), "be")

    def test_caption_first_sentence(self):
        caps = ops(sc.place_scene(OK, FIXTURES), "caption")
        self.assertEqual([c["text"] for c in caps], ["A fixture place whose statement round-trips."])
        self.assertEqual(ops(sc.place_scene(FAILED, FIXTURES), "caption"), [])

    def test_cone(self):
        s = sc.place_scene("SceneFixture.okPlace315", FIXTURES)
        self.assertEqual(ops(s, "cone"), [])
        cone = json.loads(CONE5.read_text(encoding="utf-8"))
        st = sc.cone_step(cone)
        self.assertEqual(len(st["nodes"]), 5)
        ranks = {n["name"]: n["rank"] for n in st["nodes"]}
        self.assertEqual(ranks, {"SceneFixture.crossing": "4", "SceneFixture.connected": "3",
                                 "SceneFixture.Interval": "2", "SceneFixture.Order": "1", "SceneFixture.Carrier": "0"})
        self.assertEqual(st["path"], ["SceneFixture.crossing", "SceneFixture.connected", "SceneFixture.Interval",
                                      "SceneFixture.Order", "SceneFixture.Carrier"])
        self.assertIn(["SceneFixture.crossing", "SceneFixture.Interval"], st["edges"])
        with self.assertRaises(ValueError):          # the cone must belong to the place
            sc.place_scene(OK, FIXTURES, CONE5)

    def test_ivt_scene(self):
        s = json.loads((SCENES / "place-intermediate_value_Icc.json").read_text(encoding="utf-8"))
        self.assertEqual(s["layer"], "V0")
        self.assertEqual([x["path"] for x in s["sources"]], ["world/fixtures/scenes/be.json", "ivt-cone.json"])
        (cone,) = ops(s, "cone")
        self.assertEqual(cone["path"][0], "intermediate_value_Icc")
        self.assertNotIn(CHECKED, sc.dumps(s))


class Determinism(unittest.TestCase):
    def test_twice_identical(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            for d in (a, b):
                for s in sc.encounter_scenes():
                    sc.write(s, d)
                sc.write(sc.place_scene(PLAIN, FIXTURES, ROOT / "ivt-cone.json"), d)
            names = sorted(p.name for p in Path(a).iterdir())
            self.assertEqual(len(names), 8)
            for n in names:
                self.assertEqual((Path(a) / n).read_bytes(), (Path(b) / n).read_bytes(), n)
                self.assertNotIn(b"\r", (Path(a) / n).read_bytes())

    def test_committed_outputs_are_current(self):
        with tempfile.TemporaryDirectory() as d:
            for s in sc.encounter_scenes():
                sc.write(s, d)
            sc.write(sc.place_scene(PLAIN, FIXTURES, ROOT / "ivt-cone.json"), d)
            for p in sorted(Path(d).iterdir()):
                self.assertEqual(p.read_bytes(), (SCENES / p.name).read_bytes(), p.name)

    def test_seed_follows_source_text(self):
        raw = sc.ENCOUNTERS.read_text(encoding="utf-8")
        tables = sc.toml_tables(raw)
        changed = tables[0].replace("Squaring Gate", "Squaring Gates")
        self.assertNotEqual(sc.seed_of(tables[0]), sc.seed_of(changed))
        shard = json.loads((FIXTURES / "be.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as d:
            shard2 = copy.deepcopy(shard)
            shard2[OK]["statement"] += " "
            (Path(d) / "be.json").write_text(json.dumps(shard2, ensure_ascii=False), encoding="utf-8")
            self.assertNotEqual(sc.place_scene(OK, d)["seed"], sc.place_scene(OK, FIXTURES)["seed"])
            self.assertEqual(sc.place_scene(OK, FIXTURES)["seed"], sc.seed_of(shard[OK]["statement"]))


class Check(unittest.TestCase):
    def test_committed_scenes_pass(self):
        self.assertEqual(sc.check(SCENES), [])
        self.assertEqual(len(list(SCENES.glob("encounter-*.json"))), 7)
        self.assertEqual(len(list(SCENES.glob("place-*.json"))), 1)

    def test_check_finds_problems(self):
        with tempfile.TemporaryDirectory() as d:
            s = sc.encounter_scenes()[0]
            p = sc.write(s, d)
            self.assertEqual(sc.check(d), [])
            p.write_text(p.read_text(encoding="utf-8").replace('"op": "band"', '"op": "blast"'), encoding="utf-8")
            self.assertTrue(any("unknown op" in e for e in sc.check(d)))
            s["sources"][0]["sha256"] = "0" * 64
            p.unlink()
            sc.write(s, d)
            self.assertTrue(any("changed since" in e for e in sc.check(d)))

    def test_cli_check(self):
        self.assertEqual(sc.main(["check", str(SCENES)]), 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
