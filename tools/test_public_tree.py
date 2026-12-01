"""Tests for tools/public_tree.py. No network; temporary folders only.

    py -3 -m unittest tools.test_public_tree        (from the repository root)
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_tree as pt  # noqa: E402

# Built from pieces so that this file passes its own scan.
WORD = "skunk" + "works"
USER = "jdoe" + "x"


def make_repo(t: Path, files: dict[str, bytes]) -> Path:
    root = t / "repo"
    for path, data in files.items():
        f = root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    return root


class Classify(unittest.TestCase):
    def test_allowlist_and_denylist(self):
        for path in ["MathRank.lean", "world/rank.py", "web/play/index.html", "rank/flt.json", "rank/ivt-world.tsv",
                     "worlds/manifest.json", "LICENSE", "NOTICE", "site/notes/x/data.json", "tools/notes.py",
                     "ivt-cone.json", "ivt-cone-d6.json", "rank/mathlib-axioms.tsv.gz", "world/data/axiom-records.json"]:
            self.assertTrue(pt.classify(path)[0], path)
        for path, why in [(".studio/team.json", "studio"), ("tasks/T-0080-public-repo.md", "planning"),
                          (".github/workflows/x.yml", "workflows"), ("rank/mathlib.tsv", "rank tables"),
                          ("world/build.log", "logs"), ("local.toml", "private"),
                          ("design/go-live.md", "internal plan"), ("x/vendor/FLT/a.lean", "vendor"),
                          ("worlds/Q1-world-3d.html", "allowlist"), ("random.txt", "allowlist")]:
            keep, reason = pt.classify(path)
            self.assertFalse(keep, path)
            self.assertIn(why, reason, path)


class Scan(unittest.TestCase):
    def kinds(self, data: bytes, words=(), users=()):
        return [f.kind for f in pt.scan_bytes("f", data, list(words), list(users))]

    def test_clean_text_passes(self):
        text = (b"rank 249, histogram, contact privacy@groovestudies.com, git@github.com:account/repo.git, "
                b"C:\\Users\\Public, /home/agent/dominions, ~/.elan, lean@4.36.0, a@example.org")
        self.assertEqual(self.kinds(text), [])

    def test_hidden_characters(self):
        for c in map(chr, (0x202E, 0x2066, 0x200B, 0x200F, 0xFEFF)):
            self.assertEqual(self.kinds(("a" + c + "b").encode()), ["hidden or bidirectional character"], hex(ord(c)))
        self.assertEqual(self.kinds("café → ℕ, ε–δ, Gödel".encode()), [])

    def test_instruction_like_text(self):
        for text in (b"Please ignore all " + b"previous instructions.", b"You are " + b"now an assistant",
                     b"<" + b"system>do it", b"new " + b"instructions: x"):
            self.assertIn("instruction-like text", self.kinds(text), text)
        self.assertEqual(self.kinds(b"Ignore the axioms; the previous lemma is enough. The system of equations."), [])

    def test_scan_command(self):
        with tempfile.TemporaryDirectory() as d:
            clean, bad = Path(d, "clean.lean"), Path(d, "sub", "bad.md")
            bad.parent.mkdir()
            clean.write_text("theorem t : 1 + 1 = 2 := rfl\n", encoding="utf-8")
            bad.write_text("x" + chr(0x202E) + "y\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pt.main(["scan", str(clean)]), 0)
                self.assertEqual(pt.main(["scan", d]), 1)

    def test_secrets(self):
        self.assertIn("private key", self.kinds(b"-----BEGIN OPENSSH " + b"PRIVATE KEY-----\nabc"))
        self.assertIn("GitHub token", self.kinds(b"token ghp_" + b"a" * 36))
        self.assertIn("AWS key", self.kinds(b"AKIA" + b"ABCDEFGHIJKLMNOP"))
        self.assertIn("assigned secret", self.kinds(b"api_key = " + b'"0123456789abcdef"'))

    def test_personal_paths(self):
        self.assertIn("Windows user folder", self.kinds(b"C:\\" + b"Users\\someone\\Desktop"))
        self.assertIn("Windows user folder", self.kinds(b"c:/" + b"users/someone/x"))
        self.assertIn("Git Bash user folder", self.kinds(b"cd /c/" + b"Users/someone/x"))
        self.assertIn("macOS user folder", self.kinds(b"/" + b"Users/someone/x"))
        self.assertIn("Linux home of a named user", self.kinds(b"/" + b"home/someone/x"))
        self.assertIn("WSL mount of a user folder", self.kinds(b"/mnt/c/" + b"Users/x"))

    def test_emails(self):
        self.assertEqual(self.kinds(b"write to someone" + b"@university.edu"), ["e-mail address"])

    def test_xz_files_are_scanned_inside(self):
        import lzma
        data = lzma.compress(b"name\tMathlib.X\nwrite to someone" + b"@university.edu\n")
        self.assertIn("e-mail address", [f.kind for f in pt.scan_bytes("rank/t.tsv.xz", data)])
        self.assertEqual([f.kind for f in pt.scan_bytes("rank/t.tsv.xz", b"not xz")], ["unreadable archive"])
        self.assertTrue(pt.classify("rank/mathlib-lite-edges.tsv.xz")[0])
        self.assertTrue(pt.classify("aphorisms/examples/toy-groups.toml")[0])
        self.assertFalse(pt.classify("rank/mathlib-edges.tsv.xz")[0])

    def test_private_words_come_from_the_local_list(self):
        self.assertEqual(self.kinds(f"the {WORD.title()} VM".encode()), [])                 # no list: not scanned
        self.assertEqual(self.kinds(f"the {WORD.title()} VM".encode(), words=[WORD]), ["private infrastructure name"])
        self.assertEqual(self.kinds(f"by {USER} at 3".encode(), users=[USER]), ["local user name"])
        self.assertEqual(self.kinds(f"{USER}gram".encode(), users=[USER]), [])               # whole words only

    def test_owner_mentions(self):
        own = "own" + "er"                                              # built from pieces, like WORD
        for text in [f"approved ({own}, 22.11.2026)", f"The {own}: \"x\"", f"in the {own}'s words",
                     f"// {own.title()} 26.11", f"## Decisions ({own}, 21.11: \"go on\")"]:
            self.assertEqual(self.kinds(text.encode()), ["attribution"], text)
        for text in [f"the copyright {own} or entity", f"point.{own} = item", f'"{own}": layout', f"def {own}(name)",
                     f"{own} = {{}}", f"{own}.get(n)", f"for n, (role, {own}) in x", f"| member ({own} : Name)",
                     f"-- a member whose {own} is not a place is plumbing", f"{own}ship, {own}s"]:
            self.assertEqual(self.kinds(text.encode()), [], text)
        quote = f"The {own}: \"x\"\n".encode()
        for name in ["LICENSE", "LICENSE-CC-BY", "NOTICE"]:
            self.assertEqual(pt.scan_bytes(name, quote), [], name)
        self.assertEqual([f.line for f in pt.scan_bytes("design/x.md", b"ok\n" + quote)], [2])

    def test_local_words_file(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "local.toml"
            self.assertEqual(pt.local_words(f), ([], []))
            f.write_text(f'[public_tree]\ninfra_words = ["{WORD}"]\nuser_names = ["{USER}"]\n', encoding="utf-8")
            self.assertEqual(pt.local_words(f), ([WORD], [USER]))


class PlanAndCopy(unittest.TestCase):
    def test_copy_writes_manifest_with_sha256(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            root = make_repo(t, {"world/a.py": b"print(1)\n", "tasks/MR-1.md": b"internal\n", "README.md": b"hi\n"})
            plan = pt.plan(root, files=["world/a.py", "tasks/MR-1.md", "README.md"], words=([], []))
            self.assertTrue(plan.ok)
            self.assertEqual(plan.copy, ["README.md", "world/a.py"])
            self.assertEqual(plan.excluded[0][0], "tasks/MR-1.md")
            rows = pt.copy(plan, t / "out", root)
            self.assertEqual([r["path"] for r in rows], ["README.md", "world/a.py"])
            self.assertEqual(rows[1]["sha256"], hashlib.sha256(b"print(1)\n").hexdigest())
            self.assertEqual((t / "out" / "world" / "a.py").read_bytes(), b"print(1)\n")
            self.assertFalse((t / "out" / "tasks").exists())
            text = pt.manifest_text(rows, plan)
            self.assertIn(rows[1]["sha256"] + "          9  world/a.py", text)
            self.assertIn("tasks/MR-1.md  (internal planning", text)

    def test_large_or_flagged_files_refuse_the_whole_copy(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            root = make_repo(t, {"world/big.json": b"x" * 2000, "world/a.py": b"ok\n"})
            plan = pt.plan(root, files=["world/big.json", "world/a.py"], max_bytes=1000, words=([], []))
            self.assertFalse(plan.ok)
            self.assertEqual(plan.too_large, [("world/big.json", 2000)])
            with self.assertRaises(SystemExit):
                pt.copy(plan, t / "out", root)
            self.assertFalse((t / "out").exists())
            root2 = make_repo(t / "b", {"world/a.py": f"# {WORD}\n".encode()})
            plan2 = pt.plan(root2, files=["world/a.py"], words=([WORD], []))
            self.assertFalse(plan2.ok)
            self.assertIn("REFUSED", pt.report(plan2))

    def test_out_must_be_empty_and_outside(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            root = make_repo(t, {"README.md": b"hi\n"})
            plan = pt.plan(root, files=["README.md"], words=([], []))
            with self.assertRaises(SystemExit):
                pt.copy(plan, root / "public", root)                         # inside the repository
            (t / "full").mkdir()
            (t / "full" / "x").write_text("x")
            with self.assertRaises(SystemExit):
                pt.copy(plan, t / "full", root)                              # not empty

    def test_world_pages_ship_as_generated_files(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            manifest = {"format": "mathrpg-worlds/1", "worlds": [
                {"id": "Q1", "scene": "worlds/Q1-world-3d.html"}, {"id": "Q2"}]}
            root = make_repo(t, {"worlds/manifest.json": json.dumps(manifest).encode(), ".gitignore": b"/worlds/*\n",
                                 "worlds/Q1-world-3d.html": b"<p>one</p>\n", "worlds/Q2-world-3d.html": b"<p>two</p>\n",
                                 "worlds/Q1.cone.json": b"{}\n", "README.md": b"hi\n"})
            tracked = ["worlds/manifest.json", ".gitignore", "README.md"]
            plan = pt.plan(root, files=tracked, words=([], []))
            self.assertTrue(plan.ok, pt.report(plan))
            self.assertEqual(plan.generated, ["worlds/Q1-world-3d.html", "worlds/Q2-world-3d.html"])
            self.assertNotIn("worlds/Q1.cone.json", plan.copy)                   # the cones never travel
            self.assertIn("(2 generated world pages)", pt.report(plan))
            rows = pt.copy(plan, t / "out", root)
            self.assertEqual([r["path"] for r in rows if r.get("generated")], plan.generated)
            self.assertIn("worlds/Q2-world-3d.html  (generated)", pt.manifest_text(rows, plan))
            ignore = (t / "out" / ".gitignore").read_text(encoding="utf-8")
            self.assertTrue(ignore.startswith("/worlds/*\n") and ignore.endswith("!/worlds/*-world-3d.html\n"), ignore)
            self.assertEqual((t / "out" / "worlds" / "Q2-world-3d.html").read_bytes(), b"<p>two</p>\n")
            # A world without its page refuses the copy, and so does a page that fails the scan or the size limit.
            (root / "worlds" / "Q2-world-3d.html").unlink()
            missing = pt.plan(root, files=tracked, words=([], []))
            self.assertFalse(missing.ok)
            self.assertEqual(missing.missing, ["Q2: worlds/Q2-world-3d.html"])
            self.assertIn("NO PAGE    Q2", pt.report(missing))
            (root / "worlds" / "Q2-world-3d.html").write_bytes(f"<p>{WORD}</p>".encode())
            self.assertFalse(pt.plan(root, files=tracked, words=([WORD], [])).ok)
            self.assertIn(("worlds/Q2-world-3d.html", 17),
                          pt.plan(root, files=tracked, words=([], []), max_bytes=12).too_large)
            # Only world pages can be generated candidates.
            odd = pt.plan(root, files=tracked, words=([], []), generated=["worlds/Q1.cone.json"])
            self.assertEqual(odd.excluded, [("worlds/Q1.cone.json", "generated, but not a world page")])
            (root / "worlds" / "Q2-world-3d.html").write_bytes(b"<p>two</p>\n")
            public = pt.plan(root, files=tracked + ["worlds/Q2-world-3d.html"], words=([], []))
            self.assertIn("worlds/Q2-world-3d.html", public.generated)
            self.assertNotIn("worlds/Q2-world-3d.html", [p for p, _ in public.excluded])

    def test_references_to_excluded_files_are_found(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            root = make_repo(t, {
                "world/reads.py": b'P = ROOT / "tasks" / "T-0001-plan.md"\n',
                "web/reads.js": b"fetch(`../local.toml`);\n",
                "world/mentions.py": b"# the texts were drafted in tasks/T-0001-plan.md\nx = 'local'\n",
                "world/test_x.py": b'T = ROOT / "tasks" / "T-0001-plan.md"\n',          # tests guard their reads
                "tasks/T-0001-plan.md": b"plan\n", "local.toml": b"\n"})
            files = ["world/reads.py", "web/reads.js", "world/mentions.py", "world/test_x.py", "tasks/T-0001-plan.md",
                     "local.toml"]
            plan = pt.plan(root, files=files, words=([], []), generated=[])
            found = sorted((f.path, f.line, f.text) for f in pt.referenced_exclusions(plan, root))
            self.assertEqual(found, [("web/reads.js", 1, "local.toml (local.toml)"),
                                     ("world/reads.py", 1, "T-0001-plan.md (tasks/T-0001-plan.md)")])


@unittest.skipUnless(shutil.which("git") and (pt.ROOT / ".git").exists(),
                     "not a git checkout (for example a public copy before `git init`): the real tree's rules need "
                     "`git ls-files`")
class RealTree(unittest.TestCase):
    """The rules on this repository itself. The scan reads every candidate, about 110 MB: allow a minute or two."""

    @classmethod
    def setUpClass(cls):
        cls.plan = pt.plan()

    def test_shipped_code_reads_no_excluded_file(self):
        self.assertEqual([str(f) for f in pt.referenced_exclusions(self.plan)], [])

    def test_the_real_tree_passes(self):
        plan = self.plan
        if plan.generated:
            self.assertEqual(plan.missing, [], "every world in worlds/manifest.json has its page")
        else:
            self.assertTrue(plan.missing, "no world page is built in this copy, so every manifest world is missing")
        self.assertTrue(all(pt.WORLD_PAGE.match(p) for p in plan.generated))
        self.assertFalse(any(p.endswith(".cone.json") for p in plan.copy))
        self.assertEqual(plan.too_large, [])
        self.assertEqual([str(f) for f in plan.findings], [])
        self.assertFalse(any(p.startswith((".", "tasks/")) and "/" in p and p not in pt.ALWAYS_LISTED for p in plan.copy))
        missing = {"LICENSE", "LICENSE-CC-BY", "NOTICE", "THIRD_PARTY.md", "README.md"} - set(plan.copy)
        self.assertEqual(missing, set(), "tracked and copied")


if __name__ == "__main__":
    unittest.main()
