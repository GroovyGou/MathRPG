"""Tests for the LaTeX renderer (formal-foundations.md §27). Standard library only.

    py -3 -I world/test_latex.py
"""
import importlib.util
import json
import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("latex", ROOT / "world" / "latex.py")
latex = importlib.util.module_from_spec(spec)
spec.loader.exec_module(latex)

ENV = json.loads((ROOT / "ivt-cone.json").read_text(encoding="utf-8"))
BINDING = tomllib.loads((ROOT / "world" / "ivt.binding.toml").read_text(encoding="utf-8"))
ENCOUNTERS = tomllib.loads((ROOT / "world" / "encounters.toml").read_text(encoding="utf-8"))
RANKS = latex.read_ranks((ROOT / "rank" / "ivt-world.tsv").read_text(encoding="utf-8"))
TEX = latex.render_tex(ENV, BINDING, RANKS, ENCOUNTERS)


class Document(unittest.TestCase):
    def test_complete_article(self):
        self.assertTrue(TEX.startswith(r"\documentclass[a4paper]{article}"))
        self.assertTrue(TEX.rstrip().endswith(r"\end{document}"))

    def test_begin_end_balanced(self):
        stack = []
        for verb, name in re.findall(r"\\(begin|end)\{(\w+)\}", TEX):
            if verb == "begin":
                stack.append(name)
            else:
                self.assertEqual(stack.pop() if stack else None, name)
        self.assertEqual(stack, [])

    def test_root_is_theorem_39_1(self):
        self.assertEqual(latex.renumber(ENV, RANKS)["intermediate_value_Icc"], "39.1")
        self.assertIn("\\num{39.1}\n\\begin{theorem}", TEX)
        self.assertIn(r"\lean{intermediate_value_Icc}", TEX)
        self.assertIn(r"\begin{proof}", TEX)

    def test_roads_are_lemmas(self):
        for road in BINDING["road"]:
            pattern = r"\\begin\{lemma\}\[\{[^}]*\}\]\\label\{" + re.escape(latex.label(road["lean"])) + "}"
            self.assertTrue(re.search(pattern, TEX), road["lean"])

    def test_infrastructure_is_left_out(self):
        for name in ("Preorder.toLE", "Set.instMembership", "instDistribLatticeOfLinearOrder"):
            self.assertNotIn(r"\lean{" + name + "}", TEX)

    def test_every_ref_has_a_label(self):
        labels = set(re.findall(r"\\label\{([^}]*)\}", TEX))
        refs = set(re.findall(r"\\ref\{([^}]*)\}", TEX))
        self.assertTrue(refs)
        self.assertEqual(refs - labels, set())
        self.assertEqual(len(re.findall(r"\\label\{", TEX)), len(labels))  # no duplicate labels

    def test_encounters(self):
        self.assertIn(r"\begin{example}[{The Squaring Gate}]", TEX)
        self.assertIn(r"\begin{counterexample}[{The Step at Zero}]", TEX)
        self.assertIn(r"\lean{MathRPG.EpsDelta.step_refuter_wins}", TEX)


class Escaping(unittest.TestCase):
    HARD = "a_b # 50% & {x} ~y^2 \\ $ ∀ ε > 0, f '' s ⊆ ℝ → ¬p ⋯ x⁻¹ 😀"

    def test_no_raw_specials(self):
        out = latex.escape(self.HARD)
        bare = re.sub(r"\\[A-Za-z]+|\\[#$%&_{}!]|\$[^$]*\$", "", out)  # drop commands and math groups
        for ch in "#%&_~^":
            self.assertNotIn(ch, bare, ch)
        self.assertTrue(all(ord(c) < 128 for c in out))
        self.assertIn(r"$\forall$", out)
        self.assertIn(r"$^{-1}$", out)
        self.assertIn(r"[U+1F600]", out)

    def test_only_lean_names_are_raw(self):
        # outside \lean{...} arguments the document is ASCII; a non-ASCII name carries an escaped display form
        rest = re.sub(r"\\lean(\[[^\]]*\])?\{[^}]*\}", "", TEX)
        self.assertTrue(all(ord(c) < 128 for c in rest))
        self.assertIn("\\lean[IsPreconnected.intermediate\\_value$_2$]{IsPreconnected.intermediate_value\u2082}", TEX)

    def test_no_display_math_from_adjacent_symbols(self):
        self.assertEqual(latex.escape("\u2212\u03b4"), r"$-\delta$")
        self.assertNotIn("$$", TEX)

    def test_labels_are_injective(self):
        self.assertNotEqual(latex.label("a_b"), latex.label("a-b"))
        self.assertNotEqual(latex.label("x\u2082"), latex.label("x"))


class Fixes(unittest.TestCase):
    def test_numbers_have_no_gaps(self):
        nums = latex.renumber(ENV, RANKS)
        by_rank = {}
        for n in nums.values():
            r, i = n.split(".")
            by_rank.setdefault(r, []).append(int(i))
        for r, items in by_rank.items():
            self.assertEqual(sorted(items), list(range(1, len(items) + 1)), r)
        self.assertEqual(nums["Set.left_mem_Icc"], "3.2")

    def test_instance_names_hidden_unless_used(self):
        self.assertEqual(latex.display("∀ {α} [inst : T α] [inst_1 : U α], P"), "∀ {α} [T α] [U α], P")
        self.assertEqual(latex.display("∀ [inst_1 : T α], f inst_1"), "∀ [inst_1 : T α], f inst_1")

    def test_two_scripts_in_a_row_are_separated(self):
        self.assertEqual(latex.escape("aᶜᶜ"), "a$^{c}{}^{c}$")
        self.assertNotIn("}^", latex.escape("sᶜᶜ").replace("{}^", ""))

    def test_definition_bodies_and_fields_shown(self):
        self.assertIn("ContinuousWithinAt", TEX)
        self.assertIn("Fields:", TEX)
        self.assertNotIn("[inst\\_1 :", TEX)


if __name__ == "__main__":
    unittest.main()
