"""Tests for world/quests.py (MR-0054) on the hand-written fixture checkout in world/fixtures/quests/.

    python3 -I world/test_quests.py
"""
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "world" / "fixtures" / "quests"
spec = importlib.util.spec_from_file_location("quests", ROOT / "world" / "quests.py")
quests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quests)
raid = quests.raid

TARGET = "PNat.pow_add_pow_ne_pow"
GAL, BOSS, MAZUR = "WeierstrassCurve.galoisRep", "FLT.Bosses.B4_proof", "FreyPackage.mazur"
TORSION = FIX / "src" / "FLT" / "Toy" / "Torsion.lean"


def graph():
    return raid.load(str(FIX / "ranks.tsv"), str(FIX / "edges.tsv"), str(FIX / "modules.tsv"))


def board():
    names, down, ranks, modules, flags, index = graph()
    return raid.board(names, down, ranks, modules, flags, index[TARGET])


def dom():
    return quests.dominion.load("toy", FIX / "dominions", FIX / "THIRD_PARTY.md")


def build(src: Path = FIX / "src", texts: Path | None = FIX / "texts"):
    return quests.cards(board(), graph(), dom(), src, texts)


def lf(path: Path) -> str:
    return quests.normalise(path.read_text(encoding="utf-8"))


class Spans(unittest.TestCase):
    def test_nested_by_attribute_docstring(self):
        text = lf(TORSION)
        d = quests.find_declaration(text, GAL)
        # the declaration starts at its docstring (line 24) and ends at the last code line of the proof
        self.assertEqual((d["keyword"], d["line_start"], d["line_end"]), ("def", 24, 33))
        self.assertEqual(d["statement_lean"],
                         "def galoisRep (E : ℕ) (n : ℕ) (h : n ≠ 0 := by decide) :\n    {x : ℕ // x = E + n} :=")
        self.assertTrue(d["proof_lean"].startswith("by\n  have key"))
        self.assertTrue(d["proof_lean"].endswith("exact ⟨E + n, rfl⟩"))
        self.assertTrue(d["proof_has_sorry"])
        s, p = d["statement_span"], d["proof_span"]
        self.assertEqual((s["line_start"], s["col_start"], s["line_end"]), (27, 14, 28))   # after `noncomputable `
        self.assertEqual((p["line_start"], p["col_start"], p["line_end"]), (28, 28, 33))
        # the spans cut the LF file's UTF-8 bytes exactly
        raw = text.encode("utf-8")
        self.assertEqual(raw[s["byte_start"]:s["byte_end"]].decode("utf-8"), d["statement_lean"])
        self.assertEqual(raw[p["byte_start"]:p["byte_end"]].decode("utf-8"), d["proof_lean"])
        self.assertEqual(s["col_end"], len("    {x : ℕ // x = E + n} :="))

    def test_where_clause_and_equations(self):
        text = lf(TORSION)
        d = quests.find_declaration(text, "WeierstrassCurve.helper")
        self.assertEqual(d["statement_lean"], "def helper (n : ℕ) : ℕ :=")
        self.assertTrue(d["proof_lean"].startswith("go n\nwhere\n  go : ℕ → ℕ"))
        self.assertTrue(d["proof_lean"].endswith("| m + 1 => go m + 1"))
        inst = quests.find_declaration(text, "WeierstrassCurve.instHelper")
        self.assertEqual(inst["statement_lean"], "instance (priority := 100) instHelper : Inhabited ℕ")
        self.assertEqual(inst["proof_lean"], "where\n  default := helper 0")

    def test_strings_chars_prefix_root_and_comments(self):
        text = lf(TORSION)
        d = quests.find_declaration(text, "WeierstrassCurve.galoisRep_char")
        self.assertTrue(d["statement_lean"].endswith("s = \":= not the end\" → True :="))
        self.assertEqual(d["proof_lean"], "fun _ _ => trivial")
        self.assertFalse(d["proof_has_sorry"])
        pre = quests.find_declaration(text, "WeierstrassCurve.prefixed")
        self.assertEqual(pre["line_start"], 40)                   # the `set_option … in` line belongs to it
        self.assertEqual(pre["statement_lean"], "theorem prefixed : (1 : ℕ) + 1 = 2 :=")
        self.assertIsNotNone(quests.find_declaration(text, "Rooted.thing"))
        names = [x.name for x in quests.scan(text)]
        self.assertEqual(names.count(GAL), 1)                     # the mention in the header comment is no declaration
        self.assertIsNone(quests.find_declaration(text, "WeierstrassCurve.go"))

    def test_axiom_and_namespaces(self):
        text = lf(FIX / "src" / "FLT" / "Toy" / "Proof.lean")
        ax = quests.find_declaration(text, "knownin1980s")
        self.assertEqual((ax["line_start"], ax["statement_lean"], ax["proof_lean"]),
                         (5, "axiom knownin1980s {P : Prop} : P", None))
        boss = quests.find_declaration(text, BOSS)
        self.assertEqual((boss["line_start"], boss["line_end"]), (9, 13))
        self.assertEqual(boss["proof_lean"], "by\n  classical\n  sorry")
        mazur = quests.find_declaration(text, MAZUR)
        self.assertEqual((mazur["proof_lean"], mazur["proof_has_sorry"]), ("knownin1980s", False))


class Hash(unittest.TestCase):
    def test_statement_hash_is_stable_under_crlf(self):
        lf_doc, _ = build()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            shutil.copytree(FIX / "src", src)
            for f in src.rglob("*.lean"):
                f.write_bytes(f.read_bytes().replace(b"\n", b"\r\n"))
            crlf_doc, problems = build(src)
        self.assertEqual(problems, [])
        self.assertEqual(crlf_doc, lf_doc)                       # every hash, span and text identical
        gal = next(q for q in lf_doc["quests"] if q["name"] == GAL)
        self.assertEqual(gal["statement_sha256"], quests.sha256(gal["statement_lean"]))
        self.assertNotIn("\r", gal["statement_lean"])


class Blueprint(unittest.TestCase):
    def test_present_absent_and_also(self):
        doc, _ = build()
        by = {q["name"]: q for q in doc["quests"]}
        bp = by[GAL]["blueprint"]
        self.assertEqual((bp["label"], bp["kind"], bp["title"], bp["file"]),
                         ("def:galrep", "definition", "Galois representation", "chapter/ch01.tex"))
        self.assertIn(r"\rho_{E,n}", bp["latex"])
        self.assertEqual((bp["uses"], bp["also"]), (["def:torsion"], ["lem:galrep-again"]))
        self.assertEqual(by[BOSS]["blueprint"]["proof_latex"], "By modularity lifting.")
        self.assertIsNone(by[MAZUR]["blueprint"])                # absent: null, never guessed

    def test_no_blueprint_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            shutil.copytree(FIX / "src", src)
            shutil.rmtree(src / "blueprint")
            doc, _ = build(src)
        self.assertTrue(all(q["blueprint"] is None for q in doc["quests"]))


class Links(unittest.TestCase):
    def test_urls_from_the_pin(self):
        d = dom()
        self.assertEqual(quests.project_links(d, "FLT/Toy/Proof.lean", (9, 13)), {
            "repository": "https://github.com/example/ToyFLT", "commit": "019805815d7d",
            "file_url": "https://github.com/example/ToyFLT/blob/019805815d7d/FLT/Toy/Proof.lean#L9-L13",
            "issues_url": "https://github.com/example/ToyFLT/issues"})
        other = dict(d, repository="https://gitlab.example.org/a/b.git")
        self.assertEqual(quests.project_links(other, "X.lean", (1, 2))["file_url"], None)
        self.assertEqual(quests.project_links(other, "X.lean", (1, 2))["issues_url"], None)

    def test_checkout_head_must_match_the_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            shutil.copytree(FIX / "src", src)
            (src / ".git").mkdir()
            (src / ".git" / "HEAD").write_text("019805815d7d" + "0" * 28 + "\n", encoding="utf-8")
            doc, _ = build(src)
            self.assertTrue(doc["pin"]["pin_checked"])
            (src / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            (src / ".git" / "refs" / "heads").mkdir(parents=True)
            (src / ".git" / "refs" / "heads" / "main").write_text("f" * 40 + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                build(src)


class Cards(unittest.TestCase):
    def test_every_quest_has_a_card(self):
        doc, problems = build()
        self.assertEqual(problems, [])
        self.assertEqual(doc["format"], "mathrpg-quests/1")
        self.assertEqual([q["name"] for q in doc["quests"]], [q["name"] for q in board()["quests"]])
        for q in doc["quests"]:
            self.assertTrue(q["statement_lean"] and q["statement_sha256"] and q["file"] and q["line_start"])
            self.assertEqual(q["upstream_note"], "This is open work of the FLT project, which coordinates it itself.")

    def test_may_use_and_unlocks(self):
        doc, _ = build()
        by = {q["name"]: q for q in doc["quests"]}
        # B4 stands on Tainted.mid (which stands on galoisRep): not ready, so not offered
        self.assertEqual([p["name"] for p in by[BOSS]["may_use"]],
                         ["Nat.add_comm", "Nat.le_refl", "Nat.zero", "Mid.lemma"])
        self.assertEqual(by[BOSS]["may_use"][0], {"name": "Nat.add_comm", "module": "Mathlib.Nat", "rank": 2,
                                                  "distance": 1})
        gal = by[GAL]["unlocks"]
        self.assertEqual(gal, {"impact": 4, "waiting_quests": [BOSS, MAZUR], "critical_path_position": 1,
                               "next_on_critical_path": [BOSS]})
        self.assertEqual(by[MAZUR]["unlocks"]["next_on_critical_path"], [])

    def test_may_use_limit(self):
        names = [f"P{i}" for i in range(30)] + ["Q"]
        down = [[] for _ in range(30)] + [list(range(30))]
        ranks = list(range(30)) + [99]
        got = quests.may_use(30, names, down, ranks, ["M"] * 31, [True] * 31)
        self.assertEqual(len(got), 20)
        self.assertEqual(got[0]["name"], "P29")                   # same distance: highest rank first

    def test_readable_from_the_shards(self):
        doc, _ = build()
        by = {q["name"]: q for q in doc["quests"]}
        r = by[GAL]["readable"]
        self.assertEqual((r["round_trip"], r["shows"], r["label"]),
                         ("explicit", "statementExplicit", "the shorter form could not be checked"))
        self.assertIsNone(by[BOSS]["readable"])
        self.assertTrue(all(q["readable"] is None for q in build(texts=None)[0]["quests"]))

    def test_missing_source_is_a_problem_not_a_guess(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            shutil.copytree(FIX / "src", src)
            (src / "FLT" / "Toy" / "Proof.lean").unlink()
            doc, problems = build(src)
        self.assertEqual(len(problems), 2)
        boss = next(q for q in doc["quests"] if q["name"] == BOSS)
        self.assertIsNone(boss["statement_lean"])
        self.assertIsNone(boss["line_start"])


class Determinism(unittest.TestCase):
    def test_same_bytes_and_golden(self):
        a = quests.dumps(build()[0])
        b = quests.dumps(build()[0])
        self.assertEqual(a, b)
        self.assertEqual(a, (FIX / "expected-quests.json").read_text(encoding="utf-8"))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            rj = Path(tmp) / "raid.json"
            rj.write_text(json.dumps(board()), encoding="utf-8")
            out = Path(tmp) / "q.json"
            args = [str(rj), str(FIX / "ranks.tsv"), str(FIX / "edges.tsv"), str(FIX / "modules.tsv"),
                    "--dominion", "toy", "--dominions", str(FIX / "dominions"), "--third-party",
                    str(FIX / "THIRD_PARTY.md"), "--src", str(FIX / "src"), "--texts", str(FIX / "texts"),
                    "--out", str(out)]
            self.assertEqual(quests.main(args), 0)
            first = out.read_bytes()
            self.assertEqual(quests.main(args), 0)
            self.assertEqual(out.read_bytes(), first)
            self.assertNotIn(b"\r", first)
            self.assertEqual(first.decode("utf-8"), (FIX / "expected-quests.json").read_text(encoding="utf-8"))


class NotUsable(unittest.TestCase):
    def test_sorry_axiom_is_never_offered(self):
        # 0 = the quest, standing on 1 = sorryAx and 2 = a ready lemma (integration fix, 24.11)
        down = [[1, 2], [], []]
        got = quests.may_use(0, ["Q", "sorryAx", "lemma"], down, [3, 0, 1], ["M", "Init", "M"], [False, True, True])
        self.assertEqual([g["name"] for g in got], ["lemma"])


if __name__ == "__main__":
    unittest.main()
