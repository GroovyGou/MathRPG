"""Run with python3 -B world/test_latex_import.py."""
import contextlib
import io
import json
import random
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

import latex
import latex_import

WORLD = Path(__file__).resolve().parent
ROOT = WORLD.parent
PAPER = WORLD / "fixtures" / "ivt-paper.tex"
EXPECTED = PAPER.with_suffix(".expected.toml")
CONE = ROOT / "ivt-cone.json"
EXPORT = {"declarations": [
    {"name": "Clean", "axioms": ["propext", "Quot.sound", "Classical.choice"]},
    {"name": "Sorry", "axioms": ["sorryAx"]},
    {"name": "Extra", "axioms": ["Other.axiom"]},
]}


class LatexImport(unittest.TestCase):
    def test_fixture_matches_the_exact_fragment(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(latex_import.main([str(PAPER), "--export", str(CONE)]), 0)
        expected = EXPECTED.read_text(encoding="utf-8")
        self.assertEqual(stdout.getvalue(), expected)
        data = tomllib.loads(expected)
        self.assertEqual(len(data["paper"]), 3)
        self.assertEqual(data["fog"], [{"label": "cor:open"}])
        self.assertTrue(data["paper"][1]["leanok"])

    def test_out_writes_the_same_fragment(self):
        out = WORLD / "fixtures" / "fragment.toml"
        with patch.object(Path, "write_text", autospec=True) as write:
            self.assertEqual(latex_import.main([str(PAPER), "--export", str(CONE), "--out", str(out)]), 0)
        write.assert_called_once_with(out, EXPECTED.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")

    def test_ivt_round_trip(self):
        env = json.loads(CONE.read_text(encoding="utf-8"))
        binding = tomllib.loads((WORLD / "ivt.binding.toml").read_text(encoding="utf-8"))
        ranks = latex.read_ranks((ROOT / "rank" / "ivt-world.tsv").read_text(encoding="utf-8"))
        text = latex.render_tex(env, binding, ranks)
        shown = latex.entries(env, binding, ranks)
        names = {row["decl"]["name"] for row in shown}
        actual, problems = latex_import.import_paper(text, env)
        self.assertFalse(problems, problems)
        fragment = tomllib.loads(latex_import.render_fragment(actual))
        self.assertNotIn("fog", fragment)
        self.assertEqual(len(fragment["paper"]), len(shown))
        for entry, row in zip(fragment["paper"], shown):
            decl = row["decl"]
            name = decl["name"]
            with self.subTest(name=name):
                self.assertEqual(entry["label"], latex.label(name))
                self.assertEqual(entry["kind"], row["kind"])
                self.assertEqual(entry["lean"], [name])
                self.assertEqual(entry["uses"], [latex.label(dep) for dep in
                                               sorted((set(decl["depsInCone"]) & names) - {name})])
        root = next(entry for entry in fragment["paper"] if entry["lean"] == [env["root"]])
        self.assertTrue(root["proof"])

    def test_tokenizer_preserves_prose_and_ignores_macro_arguments(self):
        text = r"""\newcommand{\fake}{\begin{lemma}\lean{Wrong}\end{lemma}}
        \begin{proposition}[A {nested [title]} with \] escape]
        \label{prop:test}
        An escaped \% and \unknown{nested {\lean{Wrong}}}.% \end{proposition}
        \begin{equation}x=1\end{equation}
        \lean[display]{Clean}\lean{Clean}
        \end{proposition}"""
        entries, problems = latex_import.import_paper(text, EXPORT)
        self.assertFalse(problems, problems)
        data = tomllib.loads(latex_import.render_fragment(entries))["paper"]
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["title"], r"A {nested [title]} with \] escape")
        self.assertEqual(data[0]["lean"], ["Clean", "Clean"])
        self.assertEqual(data[0]["statement"], r"An escaped \% and \unknown{nested {\lean{Wrong}}}."
                         r"        \begin{equation}x=1\end{equation}")

    def test_forward_uses_and_generated_labels(self):
        text = (r"\begin{lemma}\uses{import:1}\leanokay\end{lemma}"
                r"\begin{corollary}\label{import:1}\end{corollary}")
        entries, problems = latex_import.import_paper(text, EXPORT)
        self.assertFalse(problems, problems)
        self.assertEqual([entry.label for entry in entries], ["import:1-", "import:1"])
        self.assertEqual("".join(entries[0].statement), r"\leanokay")

    def test_refuses_missing_links_and_untrusted_proof_marks(self):
        for tags, message in [
            (r"\uses{missing}", "missing label 'missing'"),
            (r"\lean{Unknown}", "unknown Lean name 'Unknown'"),
            (r"\lean{Clean, Sorry}\leanok", "depends on sorryAx"),
            (r"\lean{Extra}\leanok", "depends on Other.axiom"),
            (r"\leanok", "no \\lean name"),
        ]:
            with self.subTest(tags=tags):
                text = r"\begin{lemma}" + tags + r"\end{lemma}"
                entries, problems = latex_import.import_paper(text, EXPORT)
                self.assertTrue(any(message in problem for problem in problems), problems)
                self.assertFalse(entries[0].leanok)

    def test_refuses_unbalanced_environments(self):
        for text in (r"\begin{lemma}", r"\begin{lemma}\end{theorem}", r"\end{lemma}",
                     r"\begin{lemma}\begin{equation}\end{lemma}"):
            with self.subTest(text=text):
                self.assertTrue(latex_import.import_paper(text, EXPORT)[1])

    def test_cli_refusal_does_not_write_a_fragment(self):
        stderr = io.StringIO()
        with patch.object(Path, "write_text", autospec=True) as write, contextlib.redirect_stderr(stderr):
            self.assertEqual(latex_import.main([
                str(PAPER), "--export", str(EXPECTED), "--out", "fragment.toml"
            ]), 1)
            self.assertIn("import failed:", stderr.getvalue())
            with patch.object(Path, "read_text", side_effect=[
                r"\begin{lemma}\lean{Sorry}\leanok\end{lemma}", json.dumps(EXPORT)
            ]):
                self.assertEqual(latex_import.main([
                    str(PAPER), "--export", str(CONE), "--out", "fragment.toml"
                ]), 1)
                self.assertIn("depends on sorryAx", stderr.getvalue())
        write.assert_not_called()

    def test_seeded_fuzz_reports_problems_without_crashing(self):
        rng = random.Random(7007)
        pieces = ["x", "% comment\n", "\\", "{", "}", "[", "]", r"\%",
                  r"\begin{lemma}", r"\end{lemma}", r"\begin{proof}", r"\end{proof}",
                  r"\lean", r"\lean{Clean, Extra}", r"\leanok", r"\uses{label}", " \n", "é\x7f"]
        invalid = 0
        for index in range(200):
            text = "".join(rng.choices(pieces, k=rng.randrange(1, 60)))
            with self.subTest(index=index):
                entries, problems = latex_import.import_paper(text, EXPORT)
                invalid += bool(problems)
                self.assertTrue(all(isinstance(problem, str) and problem for problem in problems))
                tomllib.loads(latex_import.render_fragment(entries))
        self.assertGreater(invalid, 0)


class BindingIntegration(unittest.TestCase):
    """V9 (integration, 22.11): the imported fragment joins the IVT binding and passes the checker."""

    def test_fragment_joins_the_binding(self):
        import importlib.util, tomllib
        root = Path(__file__).resolve().parent.parent
        spec = importlib.util.spec_from_file_location("world_mod", root / "world" / "world.py")
        world_mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(world_mod)
        env = json.loads((root / "ivt-cone.json").read_text(encoding="utf-8"))
        binding = tomllib.loads((root / "world" / "ivt.binding.toml").read_text(encoding="utf-8"))
        fragment = tomllib.loads((root / "world" / "fixtures" / "ivt-paper.expected.toml").read_text(encoding="utf-8"))
        merged = dict(binding, **fragment)
        self.assertEqual([], [p for p in world_mod.check_binding(env, merged) if p.startswith(("V1", "V9"))])
        bad = dict(merged, paper=[dict(fragment["paper"][0], lean=["no.such.name"])] + fragment["paper"][1:])
        self.assertTrue(any("not in the export" in p for p in world_mod.check_binding(env, bad)))


if __name__ == "__main__":
    unittest.main()
