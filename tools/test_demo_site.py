"""Tests for tools/demo_site.py (MR-0081): the built site's checks and the game's storage guard. No network.

    py -3 -m unittest tools.test_demo_site        (from the repository root)
"""
from __future__ import annotations

import atexit
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo_site as st  # noqa: E402


def site(files: dict[str, str]) -> Path:
    root = Path(tempfile.mkdtemp())
    atexit.register(shutil.rmtree, root, True)
    for name, text in files.items():
        f = root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    return root


class Check(unittest.TestCase):
    def test_external_requests_are_found(self):
        bad = {
            "a.html": '<script src="https://cdn.example/x.js"></script>',
            "b.html": '<link rel="stylesheet" href="//fonts.example/css">',
            "c.css": "@import url('https://fonts.example/a.css');",
            "d.css": "body { background: url(https://img.example/a.png) }",
            "e.js": 'fetch("https://api.example/x")',
            "f.html": '<img src="http://img.example/a.png">',
            "g.js": 'import x from "https://esm.example/x.js"',
            "h.html": '<iframe src="https://video.example/embed"></iframe>',
        }
        root = site(bad)
        flagged = {p.split(":")[0] for p in st.check(root, words=[]) if "external reference" in p}
        self.assertEqual(flagged, set(bad))

    def test_plain_links_and_same_origin_are_fine(self):
        root = site({
            "index.html": '<a href="https://github.com/x">x</a> <a href="b.html">b</a> <link rel="stylesheet" href="s.css">',
            "b.html": "<p>b</p>", "s.css": "a { color: red }",
            "t.js": 'const DOCS = new URL("https://docs.example/"); fetch("/api/quests")',
        })
        self.assertEqual(st.check(root, words=[]), [])

    def test_storage_cookies_broken_links_and_forbidden_names(self):
        root = site({"index.html": '<script>localStorage.setItem("a", 1); document.cookie = "x=1"</script>'
                                   '<a href="missing.html">m</a> SecretNamespace.foo'})
        problems = " ".join(st.check(root, words=["SecretNamespace"]))
        for needle in ["web storage on a site page", "cookie or storage call", "broken link 'missing.html'",
                       "forbidden name 'SecretNamespace'"]:
            self.assertIn(needle, problems)


class Game(unittest.TestCase):
    def test_every_rank_file_the_game_fetches_is_shipped(self):
        import re
        fetched = set()
        for js in (st.ROOT / "web").rglob("*.js"):
            if js.name == "console.js":
                continue
            fetched |= set(re.findall(r"rank/[a-z0-9-]+\.json", js.read_text(encoding="utf-8")))
        self.assertTrue(fetched)
        self.assertEqual(sorted(fetched - set(st.GAME_FILES)), [])

    def test_the_guard_comes_first_in_every_game_page(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "out"
            for page in st.GAME_PAGES:
                (out / "game" / Path(page).parent).mkdir(parents=True, exist_ok=True)
            every = st.game_sources()
            self.assertFalse(any(f.endswith((".py", ".log", ".tsv")) for f in every))
            self.assertTrue(set(st.GAME_PAGES) <= set(every))
            small = [f for f in every if f in st.GAME_PAGES or f == "rank/raid-flt.json"]
            with mock.patch.object(st, "game_sources", return_value=small):
                written = st.build_game(out)
            for page in st.GAME_PAGES:
                self.assertIn("game/" + page, written)
                text = (out / "game" / page).read_text(encoding="utf-8")
                first = text.index("<script")
                self.assertIn("assets/no-storage.js", text[first:first + 120])
            self.assertTrue((out / "game" / "rank" / "raid-flt.json").is_file())

    def test_relative_links(self):
        self.assertEqual(st.rel("index.html", "assets/site.css"), "assets/site.css")
        self.assertEqual(st.rel("tr/index.html", "assets/site.css"), "../assets/site.css")
        self.assertEqual(st.rel("notes/x/tr.html", "tr/notes.html"), "../../tr/notes.html")
        self.assertEqual(st.page_name("about", "tr"), "tr/about.html")


if __name__ == "__main__":
    unittest.main()
