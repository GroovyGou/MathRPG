"""MR-0034 tests for world/provenance.py, on a small git repository built in a temporary directory.

    python3 -I world/test_provenance.py
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import provenance  # noqa: E402

FIX = HERE / "fixtures" / "provenance"


def git(repo, *a, author=("Nobody", "n@example.invalid"), msg_file=None):
    env = {**os.environ, "GIT_AUTHOR_NAME": author[0], "GIT_AUTHOR_EMAIL": author[1],
           "GIT_COMMITTER_NAME": "Committer", "GIT_COMMITTER_EMAIL": "c@example.invalid",
           "GIT_CONFIG_NOSYSTEM": "1", "HOME": str(repo)}
    return subprocess.run(["git", "-c", "gc.auto=0", "-c", "init.defaultBranch=master", "-c", "commit.gpgsign=false",
                           *a], cwd=repo, env=env, check=True, capture_output=True, text=True).stdout


def commit(repo, author, message):
    git(repo, "add", "-A", author=author)
    (repo / ".msg").write_text(message, encoding="utf-8")
    git(repo, "commit", "-q", "-F", str(repo / ".msg"), author=author)
    (repo / ".msg").unlink()


class Provenance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = HERE.parent / ".lake"
        cls.tmp = tempfile.TemporaryDirectory(prefix="mr34-", dir=base if base.is_dir() else None)
        repo = cls.repo = Path(cls.tmp.name) / "mathlib"
        repo.mkdir()
        git(repo, "init", "-q")
        (repo / "docs").mkdir()
        (repo / "docs" / "references.bib").write_text((FIX / "references.bib").read_text(encoding="utf-8"),
                                                      encoding="utf-8")
        (repo / "Mathlib").mkdir()
        old = (FIX / "Old.lean").read_text(encoding="utf-8")
        (repo / "Mathlib" / "Old.lean").write_text(old, encoding="utf-8")
        # 1. the Lean 3 port of the file (header "ported from Lean 3 source module")
        commit(repo, ("Port Bot", "p@example.invalid"), "feat: port Algebra.Fixture (#1)")
        # 2. a Lean 4 addition with two co-authors, names as written (one with an accent, one without an address)
        old += "\nnamespace Foo\n\n/-- doc -/\n@[simp] lemma baz : True := trivial\n\nend Foo\n"
        (repo / "Mathlib" / "Old.lean").write_text(old, encoding="utf-8")
        commit(repo, ("Cee Writer", "c@example.invalid"),
               "feat: add baz (#2)\n\nSome text.\n\nCo-authored-by: Dee Ex <d@example.invalid>\n"
               "Co-authored-by: Éva Ünicode-Smith <e@example.invalid>\nco-authored-by: lowercase person\n")
        # 3. the file moves (a rename git detects), with a small edit
        (repo / "Mathlib" / "New").mkdir()
        git(repo, "mv", "Mathlib/Old.lean", "Mathlib/New/Place.lean")
        p = repo / "Mathlib" / "New" / "Place.lean"
        p.write_text(p.read_text(encoding="utf-8").replace("# A fixture module", "# A fixture module, moved"),
                     encoding="utf-8")
        commit(repo, ("Mover", "m@example.invalid"), "chore: move Old to New/Place (#3)")
        # 4. a declaration added after the move
        p.write_text(p.read_text(encoding="utf-8") + "\ntheorem _root_.qux : True := trivial\n", encoding="utf-8")
        commit(repo, ("Writer Four", "w@example.invalid"), "feat: qux (#4)")
        lines = p.read_text(encoding="utf-8").splitlines()

        def at(needle):
            return next(i + 1 for i, l in enumerate(lines) if needle in l)
        rows = [
            ("Foo.foo_bar", "Mathlib.New.Place", at("theorem foo_bar"), at("theorem foo_bar"), at("theorem foo_bar")),
            ("Foo.baz", "Mathlib.New.Place", at("/-- doc -/"), at("lemma baz"), at("lemma baz")),
            ("qux", "Mathlib.New.Place", at("_root_.qux"), at("_root_.qux"), at("_root_.qux")),
            # generated from foo_bar (as `to_additive` does): its name line is foo_bar's
            ("Foo.foo_add", "Mathlib.New.Place", at("theorem foo_bar"), at("theorem foo_bar"), at("theorem foo_bar")),
            ("Nat.core_thing", "Init.Core", 1, 2, 1),
        ]
        cls.ranges = Path(cls.tmp.name) / "ranges.tsv"
        cls.ranges.write_text("".join("\t".join(map(str, r)) + "\n" for r in rows), encoding="utf-8")
        cls.doc = provenance.build(cls.ranges, repo, log=lambda s: None)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def rec(self, name):
        return provenance.record(self.doc, name)

    def test_rename_is_followed(self):
        r = self.rec("Foo.foo_bar")
        self.assertEqual(r["file"], "Mathlib/New/Place.lean")
        self.assertEqual(r["introduced"]["subject"], "feat: port Algebra.Fixture (#1)")
        q = self.rec("qux")
        self.assertEqual(q["written"], "_root_.qux")
        self.assertEqual(q["introduced"]["author"], "Writer Four")

    def test_coauthors_kept(self):
        r = self.rec("Foo.baz")
        self.assertEqual(r["introduced"]["author"], "Cee Writer")
        self.assertEqual(r["introduced"]["coauthors"], ["Dee Ex", "Éva Ünicode-Smith", "lowercase person"])
        self.assertFalse(r["introduced"]["port"])
        self.assertEqual(r["lines"][0] < r["lines"][1], True)
        for c in self.doc["commits"].values():
            self.assertNotIn("@", " ".join([c["author"], *c["coauthors"]]))

    def test_port_commit_marked(self):
        r = self.rec("Foo.foo_bar")
        self.assertTrue(r["introduced"]["port"])
        self.assertEqual(r["introduced"]["port_signal"], "header")
        self.assertEqual(r["introduced"]["author"], "Port Bot")
        self.assertTrue(provenance.PORT_SUBJECT.search("feat: port Algebra.Fixture (#1)"))
        self.assertFalse(provenance.PORT_SUBJECT.search("feat: support porting notes"))
        self.assertEqual(self.doc["meta"]["counts"]["port_commits"], 1)

    def test_header_authors_as_written(self):
        r = self.rec("qux")
        self.assertEqual(r["header_authors"], ["Ann Example", "Bo Ünicode", "Cee Writer", "Dee Ex"])

    def test_citation_resolves_to_doi_and_arxiv(self):
        cites = {c["key"]: c for c in self.rec("Foo.baz")["cites"]}
        self.assertEqual(cites["ann2020"], {"key": "ann2020", "doi": "10.0000/fixture.2020.1",
                                            "arxiv": "2001.00001", "arxiv_from": "eprint"})
        self.assertEqual(cites["cee2021"], {"key": "cee2021", "arxiv": "2102.00002v2", "arxiv_from": "url"})
        self.assertEqual(cites["dee1999"], {"key": "dee1999"})
        # arXiv's own DOI prefix in a url: the id is what the DOI says, the field is named
        bib = {"x": {"url": "https://doi.org/10.48550/arXiv.math/0403276"}}
        self.assertEqual(provenance.cite("x", bib), {"key": "x", "arxiv": "math/0403276", "arxiv_from": "url"})

    def test_missing_key_reported_not_invented(self):
        cites = {c["key"]: c for c in self.rec("Foo.baz")["cites"]}
        self.assertEqual(cites["nobody2000"], {"key": "nobody2000", "missing": True})
        self.assertNotIn("a link", cites)
        self.assertEqual(self.doc["meta"]["counts"]["missing_keys"], ["nobody2000"])

    def test_generated_and_outside_names_have_no_introduced(self):
        g = self.rec("Foo.foo_add")
        self.assertIsNone(g["introduced"])
        self.assertIn("generated", g["reason"])
        o = self.rec("Nat.core_thing")
        self.assertIsNone(o["file"])
        self.assertIsNone(o["introduced"])
        c = self.doc["meta"]["counts"]
        self.assertEqual((c["places"], c["with_introduced"], c["introduced_port"]), (5, 3, 1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
