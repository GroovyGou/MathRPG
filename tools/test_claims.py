import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import claims as cl  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def registry(claims):
    return {"format": cl.FORMAT, "claims": claims}


def claim(**kw):
    c = {"id": "C-0001", "kind": "computed", "status": "measured", "text": "t", "text_tr": "t",
         "evidence": {"file": "e.json", "path": ["a", "b"]}, "value": 0.5,
         "command": "py -3 -I tools/claims.py check", "since": "2026-12-01"}
    c.update(kw)
    return c


class Registry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "tools").mkdir()
        (self.root / "tools" / "claims.py").write_text("", encoding="utf-8")
        (self.root / "web" / "play").mkdir(parents=True)
        (self.root / "web" / "play" / "routes.js").write_text(
            'export const routes = Object.freeze({\n  "/": ["home"],\n  "/stories": ["stories"],\n});\n',
            encoding="utf-8")
        (self.root / "e.json").write_text(json.dumps({"a": {"b": 0.5, "c": [3, 4]}, "n": 4}), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_good_claim_passes(self):
        self.assertEqual(cl.check(registry([claim()]), self.root), [])

    def test_wrong_value_is_caught(self):
        problems = cl.check(registry([claim(value=0.6)]), self.root)
        self.assertIn("recorded value", problems[0])

    def test_paths_sum_and_divide(self):
        ok = [claim(id="C-0001", evidence={"file": "e.json", "paths": [["a", "b"], ["a", "c", 1]]}, value=[0.5, 4]),
              claim(id="C-0002", evidence={"file": "e.json", "sum": [["a", "c", 0], ["a", "c", 1]], "divide_by": ["n"]},
                    value=1.75)]
        self.assertEqual(cl.check(registry(ok), self.root), [])

    def test_kind_status_id_route_and_command(self):
        bad = [claim(id="X-1"), claim(id="C-0002", kind="opinion"), claim(id="C-0003", status="true"),
               claim(id="C-0004", also_on=["#/nowhere"]), claim(id="C-0005", command="py -3 -I world/missing.py"),
               claim(id="C-0001")]
        text = "\n".join(cl.check(registry(bad), self.root))
        for word in ("C-NNNN", "kind", "status", "not a game route", "names no existing", "unique"):
            self.assertIn(word, text)

    def test_missing_evidence_and_escape(self):
        problems = cl.check(registry([claim(evidence={"file": "../x.json", "path": []}),
                                      claim(id="C-0002", evidence={"file": "e.json", "path": ["zz"]})]), self.root)
        self.assertIn("outside the repository", problems[0])
        self.assertIn("no 'zz'", problems[1])

    def test_markdown_groups_by_kind(self):
        md = cl.markdown(registry([claim(), claim(id="C-0002", kind="Lean-checked", status="proved")]), "tr")
        self.assertLess(md.index("Lean'de denetlendi"), md.index("Hesaplandı"))


class RealRegistry(unittest.TestCase):
    def test_every_public_claim_matches_its_evidence(self):
        self.assertEqual(cl.check(cl.load()), [])

    def test_game_and_site_show_the_registry(self):
        routes = (ROOT / "web" / "play" / "routes.js").read_text(encoding="utf-8")
        self.assertIn('"/claims": ["claims", "./claims.js"]', routes)
        self.assertTrue((ROOT / "site" / "content" / "en" / "claims.md").exists())
        self.assertTrue((ROOT / "site" / "content" / "tr" / "claims.md").exists())


class ScreenAudit(unittest.TestCase):
    def test_every_data_file_is_declared_and_true(self):
        import screen_audit as sa
        problems, uses = sa.audit()
        self.assertEqual(problems, [])
        self.assertGreater(uses["screen"], 0)

    def test_undeclared_file_is_caught(self):
        import screen_audit as sa
        problems, _ = sa.audit(files=sa.tracked(ROOT) + ["rank/new-measure.json"])
        self.assertTrue(any("new-measure.json: not declared" in p for p in problems))


class Conjectures(unittest.TestCase):
    def conj(self, **kw):
        c = {"id": "J-0001", "text": "t", "text_tr": "t", "basis": "b", "basis_tr": "b",
             "test": {"state": "registered", "note": "n"}, "since": "2026-12-01"}
        c.update(kw)
        return c

    def data(self, items):
        return {"format": cl.CONJ_FORMAT, "about": "a", "about_tr": "a", "conjectures": items}

    def test_good_conjecture_passes(self):
        self.assertEqual(cl.check_conjectures(self.data([self.conj()])), [])

    def test_bad_conjectures_are_caught(self):
        bad = [self.conj(id="C-0001"), self.conj(id="J-0002", test={"state": "proved", "note": "n"}),
               self.conj(id="J-0003", since="01.12.2026"), self.conj(id="J-0004", value=1), self.conj(id="J-0005", text=" ")]
        text = "\n".join(cl.check_conjectures(self.data(bad)))
        for word in ("J-NNNN", "test must be", "since", "unknown", "non-empty"):
            self.assertIn(word, text)

    def test_shipped_list_is_valid_and_rendered(self):
        data = cl.load_conjectures()
        self.assertEqual(cl.check_conjectures(data), [])
        for lang in ("en", "tr"):
            md = cl.markdown_conjectures(data, lang)
            self.assertIn(data["conjectures"][0]["id"], md)


if __name__ == "__main__":
    unittest.main()
