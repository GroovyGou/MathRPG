import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("aphorism_spec", ROOT / "world/aphorism_spec.py")
aspec = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(aspec)

TOY = {
    "name": "t",
    "places": {
        "t": ["a", "b"],
        "a": ["c"],
        "b": {"uses": ["c", "d"], "folder": "Alg.B"},
        "c": {"uses": ["e"], "axioms": ["Classical.choice"]},
        "d": {"folder": "Alg"},
    },
}


def relation(**kw):
    spec = {"text": "x", "model": TOY, "statistic": "mean", "x": "rank", "threshold": 0.0}
    spec.update(kw)
    return spec


class ToyModel(unittest.TestCase):
    def setUp(self):
        self.m = aspec.toy_model(TOY, "t")

    def test_ranks_and_implicit_leaf(self):
        r = {n: self.m.rank[self.m.id[n]] for n in self.m.names}
        self.assertEqual(r, {"t": 3, "a": 2, "b": 2, "c": 1, "d": 0, "e": 0})
        self.assertIn("e", self.m.notes[0])

    def test_axioms_propagate_up(self):
        bits = {n: self.m.axbits[self.m.id[n]] for n in self.m.names}
        self.assertEqual({n for n, b in bits.items() if b & 1}, {"t", "a", "b", "c"})

    def test_default_worlds_are_summits(self):
        self.assertEqual(list(self.m.worlds), ["t"])

    def test_cycle_is_named(self):
        with self.assertRaisesRegex(aspec.SpecError, "cycle: (x uses y uses x|y uses x uses y)"):
            aspec.toy_model({"places": {"x": ["y"], "y": ["x"]}}, "c")

    def test_unknown_place_key(self):
        with self.assertRaisesRegex(aspec.SpecError, "unknown keys"):
            aspec.toy_model({"places": {"x": {"use": ["y"]}}}, "c")

    def test_world_top_must_exist(self):
        with self.assertRaisesRegex(aspec.SpecError, "not a place"):
            aspec.toy_model({"places": {"x": []}, "worlds": {"w": "z"}}, "c")


class Validate(unittest.TestCase):
    def test_text_required(self):
        with self.assertRaisesRegex(aspec.SpecError, "'text' is missing"):
            aspec.validate({"statistic": "mean", "x": "rank", "threshold": 0})

    def test_unknown_key(self):
        with self.assertRaisesRegex(aspec.SpecError, "unknown keys"):
            aspec.validate(relation(threshhold=1))

    def test_bad_measure(self):
        with self.assertRaisesRegex(aspec.SpecError, "not a measure"):
            aspec.validate(relation(x="beauty"))
        with self.assertRaisesRegex(aspec.SpecError, "not a measure"):
            aspec.validate(relation(x="folder:<prefix>"))

    def test_spearman_needs_y(self):
        with self.assertRaisesRegex(aspec.SpecError, "'y' is missing"):
            aspec.validate(relation(statistic="spearman"))

    def test_whole_has_no_cut(self):
        with self.assertRaisesRegex(aspec.SpecError, "no cut"):
            aspec.validate(relation(contexts="whole", frames={"cut": [2]}))

    def test_bad_cut_and_tie(self):
        with self.assertRaisesRegex(aspec.SpecError, "neither"):
            aspec.validate(relation(frames={"cut": [0]}))
        with self.assertRaisesRegex(aspec.SpecError, "frames.tie"):
            aspec.validate(relation(frames={"tie": ["random"]}))

    def test_translations_need_two(self):
        with self.assertRaisesRegex(aspec.SpecError, "at least two"):
            aspec.validate({"text": "x", "kind": "translations", "measures": ["rank"]})


class Measures(unittest.TestCase):
    def setUp(self):
        self.m = aspec.toy_model(TOY, "t")
        self.top = self.m.id["t"]

    def values(self, name, cut=None, tie="small"):
        view = aspec.View(self.m, self.top, aspec.view_of(self.m, self.top, cut, False))
        chain = aspec.longest_chain(self.m, self.top, tie)
        return {self.m.names[i]: v for i, v in view.measure(name, chain).items()}

    def test_closure_full_and_cut(self):
        self.assertEqual(self.values("closure")["t"], 5)
        self.assertEqual(self.values("closure", cut=1), {"t": 2, "a": 0, "b": 0})

    def test_rank_in_view(self):
        self.assertEqual(self.values("rank_in_view", cut=2)["t"], 2)
        self.assertEqual(self.values("rank_in_view")["t"], 3)

    def test_chain_depends_on_tie(self):
        self.assertEqual(aspec.longest_chain(self.m, self.top, "small"), [self.m.id[n] for n in "tace"])
        self.assertEqual(aspec.longest_chain(self.m, self.top, "large"), [self.m.id[n] for n in "tbce"])
        self.assertEqual(self.values("on_chain", tie="small")["b"], 0)
        self.assertEqual(self.values("on_chain", tie="large")["b"], 1)

    def test_used_by_distance_folder_name(self):
        self.assertEqual(self.values("used_by")["c"], 2)
        self.assertEqual(self.values("distance")["e"], 3)
        self.assertEqual(self.values("folder:Alg")["b"], 1)
        self.assertEqual(self.values("folder:Alg")["c"], 0)
        self.assertEqual(self.values("name:a")["a"], 1)


class Run(unittest.TestCase):
    def test_share_among_versus(self):
        spec = relation(statistic="share", x="choice", among="folder:Alg.B", versus="folder:Alg")
        m = aspec.toy_model(TOY, "t")
        r = aspec.run(spec, m)
        self.assertAlmostEqual(r["per_context"]["t"]["cut all, tie small"], 1.0 - 0.5)

    def test_summary_and_frames(self):
        spec = relation(statistic="share", x="on_chain", threshold=0.5, frames={"cut": ["all", 1], "tie": ["small", "large"]})
        r = aspec.run(spec, aspec.toy_model(TOY, "t"))
        self.assertEqual(len(r["frames"]), 4)
        values = r["per_context"]["t"]
        self.assertAlmostEqual(values["cut all, tie small"], 4 / 6, places=5)
        self.assertAlmostEqual(values["cut 1, tie small"], 2 / 3, places=5)
        self.assertEqual(r["summary"]["at"], {"contexts": 1, "invariance": 1.0, "universality": 1.0})

    def test_translations_whole(self):
        spec = {"text": "deeper", "kind": "translations", "model": TOY, "contexts": "whole",
                "measures": ["rank", "closure"]}
        r = aspec.run(spec, aspec.toy_model(TOY, "t"))
        self.assertEqual(r["translations"]["worlds"], 6)
        self.assertEqual(r["translations"]["disagreeing_pairs"], 0)

    def test_examples_run(self):
        folder = ROOT / "aphorisms/examples"
        toys = [p for p in sorted(folder.glob("*.toml"))
                if "model" in (spec := aspec.load_spec(p)) and spec["model"] not in ("mathlib",)]
        self.assertGreaterEqual(len(toys), 3)
        for path in toys:
            spec = aspec.load_spec(path)
            r = aspec.run(spec, aspec.load_model(spec, path.parent))
            self.assertEqual(r["format"], aspec.FORMAT, path.name)
            json.dumps(r)

    def test_cli_check_and_error(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = aspec.main(["check", str(ROOT / "aphorisms/examples/chain-spine-toy.toml")])
        self.assertEqual(code, 0)
        self.assertIn("ok:", out.getvalue())
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "bad.toml"
            bad.write_text('text = "x"\nstatistic = "median"\n', encoding="utf-8")
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                code = aspec.main(["check", str(bad)])
        self.assertEqual(code, 2)
        self.assertIn("'statistic'", err.getvalue())

    def test_mathlib_without_tables(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(aspec.SpecError, "made with Lean"):
                aspec.MathlibModel(Path(d))


class LiteTables(unittest.TestCase):
    def test_lite_tables_are_found_and_noted(self):
        import lzma
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "rank").mkdir()
            (root / "topology").mkdir()
            ranks = "t\t2\ta\na\t1\tb\nb\t0\t\n"
            edges = "t\ta\tb\na\tb\n"
            modules = "t\tMathlib.X\na\tMathlib.Y\nb\tMathlib.Y\n"
            for name, text in (("mathlib-lite.tsv.xz", ranks), ("mathlib-lite-edges.tsv.xz", edges),
                               ("mathlib-lite-modules.tsv.xz", modules)):
                (root / "rank" / name).write_bytes(lzma.compress(text.encode()))
            (root / "topology/world-heights.json").write_text(json.dumps({"worlds": {"w": {"top": "t"}}}),
                                                               encoding="utf-8")
            m = aspec.MathlibModel(root)
            self.assertTrue(m.lite)
            self.assertIn("lite tables", m.notes[0])
            self.assertEqual(m.rank[m.id["t"]], 2)
            self.assertEqual(m.folders[m.id["a"]], "Mathlib.Y")
            spec = {"text": "x", "model": "mathlib", "statistic": "share", "x": "folder:Mathlib.Y", "threshold": 0.5}
            r = aspec.run(spec, m)
            self.assertAlmostEqual(r["per_context"]["w"]["cut all, tie small"], 2 / 3, places=5)

    def test_whole_on_mathlib_is_refused(self):
        m = aspec.toy_model(TOY, "t")
        m.label = "mathlib"
        with self.assertRaisesRegex(aspec.SpecError, "toy models"):
            aspec.run(relation(contexts="whole"), m)


class IntervalVerdicts(unittest.TestCase):
    def test_wilson_and_states(self):
        lo, hi = aspec.wilson(0.75, 96, 1.959964)
        self.assertAlmostEqual(lo, 0.655, places=3)
        self.assertAlmostEqual(hi, 0.826, places=3)
        self.assertEqual(aspec.interval_state((0.6, 0.8), 0.5), "holds")
        self.assertEqual(aspec.interval_state((0.2, 0.4), 0.5), "fails")
        self.assertEqual(aspec.interval_state((0.4, 0.6), 0.5), "undecided")
        self.assertEqual(aspec.interval_state(None, 0.5), "undecided")

    def test_spearman_and_difference_intervals(self):
        s = {"statistic": "spearman", "confidence": 0.95}
        lo, hi = aspec.interval(s, (0.5, None, 30), None)
        self.assertTrue(lo < 0.5 < hi and -1 < lo and hi < 1)
        self.assertIsNone(aspec.interval(s, (0.5, None, 3), None))
        s = {"statistic": "share", "confidence": 0.95}
        lo, hi = aspec.interval(s, (0.8, 0.16, 100), (0.5, 0.25, 100))
        self.assertAlmostEqual((lo + hi) / 2, 0.3)

    def test_mean_interval_uses_t(self):
        s = {"statistic": "mean", "confidence": 0.95}
        lo, hi = aspec.interval(s, (0.6, 0.01, 5), None)
        self.assertAlmostEqual(hi - 0.6, 2.776 * (0.01 / 5) ** 0.5, places=6)
        self.assertAlmostEqual(aspec.t_quantile(500, 0.95), 1.959964, places=5)

    def test_summary_counts_undecided(self):
        per = {"a": {"f1": {"value": 0.9, "ci": [0.7, 0.95]}, "f2": {"value": 0.8, "ci": [0.6, 0.9]}},
               "b": {"f1": {"value": 0.55, "ci": [0.4, 0.7]}, "f2": {"value": 0.9, "ci": [0.7, 0.99]}}}
        r = aspec.summarise_interval(per, 0.5, "f1")["at"]
        self.assertEqual(r, {"contexts": 2, "invariance": 0.5, "holds": 0.5, "fails": 0.0, "undecided": 0.5})

    def test_run_with_interval_verdict(self):
        spec = relation(statistic="share", x="on_chain", threshold=0.5, verdict="interval")
        r = aspec.run(spec, aspec.toy_model(TOY, "t"))
        self.assertIn("summary_interval", r)
        self.assertEqual(r["per_context_ci"]["t"]["cut all, tie small"]["value"], round(4 / 6, 6))

    def test_bad_verdict_and_confidence(self):
        with self.assertRaisesRegex(aspec.SpecError, "'verdict'"):
            aspec.validate(relation(verdict="bayes"))
        with self.assertRaisesRegex(aspec.SpecError, "'confidence'"):
            aspec.validate(relation(verdict="interval", confidence=1.2))


if __name__ == "__main__":
    unittest.main()
