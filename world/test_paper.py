"""Paper spec and standalone TeX tests."""
import copy
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

if __package__:
    from . import contrib
    from .paper import build_spec, paragraph_digest, validate_spec
    from .paper_tex import render_tex
else:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # `-I` leaves the script folder off the path
    import contrib
    from paper import build_spec, paragraph_digest, validate_spec
    from paper_tex import render_tex

FIXTURE = Path(__file__).with_name("fixtures") / "paper"


def load(name):
    return json.loads((FIXTURE / name).read_text(encoding="utf-8"))


class Paper(unittest.TestCase):
    def setUp(self):
        self.world = load("world.json")
        self.log = contrib.load(FIXTURE / "log.jsonl")
        self.spec = build_spec(self.world, self.log)

    def test_deterministic(self):
        self.assertEqual(self.spec, load("expected.json"))
        self.world["lean"]["declarations"].reverse()
        self.world["members"].reverse()
        self.assertEqual(self.spec, build_spec(self.world, self.log))
        self.assertEqual(render_tex(self.spec), (FIXTURE / "expected.tex").read_text(encoding="utf-8"))

    def test_uses_must_equal_lean_dependencies_in_view(self):
        claimed = self.world["places"]["intermediate_value_Icc"]
        for uses in ([], ["IsPreconnected.intermediate_value", "not_in_lean"]):
            with self.subTest(uses=uses):
                claimed["uses"] = uses
                with self.assertRaisesRegex(ValueError, "claimed uses differ"):
                    build_spec(self.world, self.log)

    def test_validation_refuses_tampered_paper(self):
        validate_spec(self.spec, self.world, self.log)
        tampered = copy.deepcopy(self.spec)
        tampered["theorems"][-1]["uses"].append("not_in_lean")
        with self.assertRaisesRegex(ValueError, "differs"):
            validate_spec(tampered, self.world, self.log)

    def test_only_human_contributors_are_authors(self):
        self.assertEqual([row["id"] for row in self.spec["authors"]], ["researcher", "reviewer"])
        self.assertEqual(self.spec["authors"][1]["roles"], ["Validation"])
        self.assertEqual([row["evidence"] for row in self.spec["ai_use"]], ["recorded", "declared"])
        self.assertNotIn("Fixture Assistant", render_tex(self.spec))

    def test_approval_covers_only_exact_draft_and_must_follow_it(self):
        paragraphs = self.spec["paragraphs"]
        self.assertEqual([p["text"] for p in paragraphs], self.world["paragraphs"])
        self.assertEqual([(p["ai_drafted"], p["human_approved"]) for p in paragraphs],
                         [(False, False), (True, False), (True, True)])
        self.assertEqual(render_tex(self.spec).count("AI-drafted, awaiting human approval."), 1)
        self.assertFalse(build_spec(self.world, self.log, stop=3)["paragraphs"][-1]["human_approved"])
        at = self.log[-1]["at"]
        digest = paragraph_digest(paragraphs[1]["text"])
        report = contrib.sha256("AI audit report")
        contrib.append(self.log, "assistant", [report], {"mode": "ai-declared"}, "audit", at, [digest])
        self.assertFalse(build_spec(self.world, self.log)["paragraphs"][1]["human_approved"])

    def test_effective_slice_applies_corrections_and_preserves_order(self):
        tex = render_tex(self.spec)
        self.assertNotIn("Retracted Model", tex)
        slice_spec = build_spec(self.world, self.log, start=1, stop=5)
        self.assertEqual(slice_spec["ai_use"], self.spec["ai_use"])
        self.assertEqual(slice_spec["authors"][0]["roles"], ["Investigation", "Software"])
        validate_spec(slice_spec, self.world, self.log, start=1, stop=5)

        # An authorized correction outside the slice changes the effective disclosure inside it.
        contrib.correct(self.log, "reviewer", self.log[2]["hash"],
                        {"set": {"how": {"mode": "ai-declared", "model": "Corrected Model"}}},
                        self.log[-1]["at"])
        self.assertEqual(build_spec(self.world, self.log, stop=3)["ai_use"][-1]["model"], None)
        corrected = build_spec(self.world, self.log, stop=3, editors=["reviewer"])
        self.assertEqual(corrected["ai_use"][-1]["model"], "Corrected Model")

    def test_refuses_invalid_chain_and_slice(self):
        with self.assertRaisesRegex(ValueError, "slice bounds"):
            build_spec(self.world, self.log, start=4, stop=3)
        self.log[0]["who"] = "reviewer"
        with self.assertRaisesRegex(ValueError, "invalid contribution log"):
            build_spec(self.world, self.log, start=1)

    def test_tex_sections_names_references_and_verification(self):
        tex = render_tex(self.spec)
        for declaration in self.world["lean"]["declarations"]:
            self.assertIn(r"\lean{" + declaration["name"] + "}", tex)
        self.assertEqual(set(self.spec["references"]["bib"]), {"fixture-topology"})
        self.assertEqual(set(self.spec["references"]["arxiv"]), {"fixture-v1"})
        self.assertIn(r"\section{AI-use statement}", tex)
        self.assertIn(r"\section{Verification appendix}", tex)
        self.assertIn(r"\thanks{\begin{tabular}", tex)
        self.assertIn(self.world["verification"]["mathlib"], tex)
        self.assertIn("fixture-v1", tex)
        self.assertNotIn("Unused fixture", tex)

    def test_tex_escapes_untrusted_fields(self):
        injected = r"\input{outside} \write18{bad} % $ & ^ ~ # _"
        self.spec["theorems"][0]["lean"] = injected
        self.spec["paragraphs"][0]["text"] = injected
        tex = render_tex(self.spec)
        self.assertNotIn(r"\input", tex)
        self.assertNotIn(r"\write18", tex)
        self.assertIn(r"\textbackslash{}input", tex)

    def test_compile_fixture(self):
        latexmk = shutil.which("latexmk")
        pdflatex = shutil.which("pdflatex")
        if not (latexmk or pdflatex):
            self.skipTest("latexmk and pdflatex are unavailable")
        with tempfile.TemporaryDirectory(dir=FIXTURE) as directory:
            cwd = Path(directory)
            (cwd / "paper.tex").write_text(render_tex(self.spec), encoding="utf-8")
            flags = ["-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode", "paper.tex"]
            command = ([latexmk, "-norc", "-pdf", *flags] if latexmk else [pdflatex, *flags])
            result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout[-4000:] + result.stderr[-2000:])
            self.assertTrue((cwd / "paper.pdf").read_bytes().startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
