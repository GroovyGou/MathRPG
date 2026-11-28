"""Tests for tools/notes.py and the site's note pages (MR-0081). Temporary folders only; no network.

    py -3 -m unittest tools.test_notes        (from the repository root)
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo_site as st  # noqa: E402
import notes as nt  # noqa: E402

PICTURE = b'<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"/>'
DATA = {
    "id": "2026-12-01-test-route", "date": "2026-12-01", "kind": "route", "title": "A test route",
    "summary": "Rank {{results.rank}}.", "subject": "Foo.bar",
    "pin": {"repo": "https://github.com/example/lib", "commit": "0123456789abcdef", "lean": "v4.36.0",
            "mathlib": "fc4f59e"},
    "results": {"rank": 1234567, "axioms": ["propext", "Quot.sound"],
                "landmarks": {"Complex.exists_root": 220}},
    "files": [{"path": "map.svg", "sha256": hashlib.sha256(PICTURE).hexdigest()},
              {"path": "big.tsv", "where": "not published", "sha256": "a" * 64, "why": "too large"}],
    "scripts": ["lake env lean Route.lean"],
    "credit": [{"work": "lib", "authors": "the lib authors", "licence": "Apache 2.0"}],
}
TEXT = "# Heading\n\nRank **{{results.rank}}**, axioms {{results.axioms}}, FTA {{results.landmarks.Complex.exists_root}}.\n"


def write_note(root: Path, data: dict = DATA, text: str = TEXT, extra: dict | None = None) -> Path:
    folder = root / DATA["id"] if data["id"] == "2026-12-01-other" else root / data["id"]
    folder.mkdir(parents=True)
    (folder / "data.json").write_text(json.dumps(data), encoding="utf-8")
    (folder / "note.md").write_text(text, encoding="utf-8")
    (folder / "map.svg").write_bytes(PICTURE)
    for name, content in (extra or {}).items():
        (folder / name).write_bytes(content)
    return folder


class Format(unittest.TestCase):
    def test_a_good_note_loads_and_fills(self):
        with tempfile.TemporaryDirectory() as t:
            note = nt.load(write_note(Path(t)))
            self.assertEqual(nt.fill(note.text, note.data), TEXT.replace("{{results.rank}}", "1,234,567")
                             .replace("{{results.axioms}}", "propext, Quot.sound")
                             .replace("{{results.landmarks.Complex.exists_root}}", "220"))
            self.assertEqual(nt.fill("{{results.rank}}", note.data, "tr"), "1.234.567")

    def test_problems_are_reported(self):
        cases = [
            (lambda d: d.pop("credit"), "missing field 'credit'"),
            (lambda d: d.update(kind="blog"), "kind must be one of"),
            (lambda d: d.update(date="2026-12-02"), "must start with the date"),
            (lambda d: d.update(id="2026-12-01-other"), "differs from the folder name"),
            (lambda d: d["pin"].update(commit="main"), "hex commit"),
            (lambda d: d["files"][0].update(sha256="b" * 64), "SHA-256 differs"),
            (lambda d: d["files"][1].pop("why"), "say why"),
            (lambda d: d["files"][0].update(path="../x.svg"), "without '..'"),
            (lambda d: d.update(colour="red"), "unknown field 'colour'"),
        ]
        for change, message in cases:
            with self.subTest(message), tempfile.TemporaryDirectory() as t:
                data = copy.deepcopy(DATA)
                change(data)
                folder = write_note(Path(t), data)
                with self.assertRaises(nt.NoteError) as e:
                    nt.load(folder)
                self.assertTrue(any(message in p for p in e.exception.problems), e.exception.problems)

    def test_text_fields_html_and_stray_files(self):
        for text, message in [("{{results.nope}}", "unknown field"), ("<script>x</script>", "raw HTML")]:
            with self.subTest(message), tempfile.TemporaryDirectory() as t:
                with self.assertRaises(nt.NoteError) as e:
                    nt.load(write_note(Path(t), text=text))
                self.assertTrue(any(message in p for p in e.exception.problems))
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(nt.NoteError) as e:
                nt.load(write_note(Path(t), extra={"run.sh": b"x", "other.png": b"x", "chain.txt": b"x"}))
            text = " ".join(e.exception.problems)
            self.assertIn("run.sh: only data.json", text)
            self.assertIn("other.png: file not listed", text)
            self.assertIn("chain.txt: file not listed", text)   # .txt data is allowed, but only when listed

    def test_newest_first_and_the_real_notes_pass(self):
        with tempfile.TemporaryDirectory() as t:
            write_note(Path(t))
            older = copy.deepcopy(DATA)
            older.update(id="2026-11-30-older", date="2026-11-30")
            write_note(Path(t), older)
            self.assertEqual([n.id for n in nt.load_all(Path(t))], ["2026-12-01-test-route", "2026-11-30-older"])
        real = nt.load_all()
        self.assertGreaterEqual(len(real), 3)
        for n in real:
            nt.render_body(n, "en")
            nt.render_body(n, "tr")


class Markdown(unittest.TestCase):
    def test_escapes_html_and_keeps_safe_links(self):
        out = nt.markdown('<img src=x onerror=alert(1)> [ok](https://lean-lang.org) [bad](javascript:alert(1)) '
                          '[rel](notes.html) [world](../game/web/world3d/index.html?scene=rh&x=1)')
        self.assertNotIn("<img", out)
        self.assertIn("&lt;img", out)
        self.assertIn('<a href="https://lean-lang.org" rel="noopener noreferrer">ok</a>', out)
        self.assertNotIn('href="javascript', out)
        self.assertIn('<a href="notes.html">rel</a>', out)
        self.assertIn('<a href="../game/web/world3d/index.html?scene=rh&amp;x=1">world</a>', out)

    def test_blocks(self):
        out = nt.markdown("# T\n\n- a\n  - b\n- c\n\n> q\n\n| x | y |\n|---|---|\n| 1 | 2 |\n\n---\n\n1. one\n2. two\n"
                          "\ntext *em* **strong** `code`")
        for piece in ['<h1 id="t">T</h1>', "<ul><li>a<ul><li>b</li></ul></li><li>c</li></ul>",
                      "<blockquote><p>q</p></blockquote>", "<th>x</th>", "<td>2</td>", "<hr>",
                      "<ol><li>one</li><li>two</li></ol>", "<em>em</em>", "<strong>strong</strong>",
                      "<code>code</code>"]:
            self.assertIn(piece, out)


class NewNoteNeedsNoCode(unittest.TestCase):
    def test_a_new_folder_appears_on_the_built_site(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            notes_root = t / "notes"
            for n in nt.load_all():                           # the real notes, plus one new folder
                dest = notes_root / n.id
                dest.mkdir(parents=True)
                for f in n.folder.iterdir():
                    (dest / f.name).write_bytes(f.read_bytes())
            chain = b"2  b\n1  a\n"
            data = {**DATA, "files": DATA["files"] + [{"path": "chain.txt", "sha256": hashlib.sha256(chain).hexdigest()}]}
            write_note(notes_root, data=data, extra={"chain.txt": chain})
            with mock.patch.object(nt, "NOTES", notes_root), \
                 mock.patch.object(nt.load_all, "__defaults__", (notes_root,)):
                st.build(t / "out", game=False)
            page = (t / "out" / "notes" / "2026-12-01-test-route" / "index.html").read_text(encoding="utf-8")
            self.assertIn("1,234,567", page)
            self.assertTrue((t / "out" / "notes" / "2026-12-01-test-route" / "map.svg").is_file())
            self.assertIn('<img src="map.svg"', page)          # a note's picture is shown on its page
            self.assertTrue((t / "out" / "notes" / "2026-12-01-test-route" / "chain.txt").is_file())
            self.assertIn('<a href="chain.txt">chain.txt</a>', page)  # a listed .txt file is copied and linked
            self.assertTrue((t / "out" / "notes" / "2026-12-01-test-route" / "tr.html").is_file())
            self.assertIn("2026-12-01-test-route", (t / "out" / "notes.html").read_text(encoding="utf-8"))
            self.assertEqual(st.check(t / "out", words=[]), [])


if __name__ == "__main__":
    unittest.main()
