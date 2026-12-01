import gzip
import importlib.util
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("statement_audit", ROOT / "world/statement_audit.py")
sa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sa)
_spec2 = importlib.util.spec_from_file_location("aphorism_spec", ROOT / "world/aphorism_spec.py")
aspec = importlib.util.module_from_spec(_spec2)
_spec2.loader.exec_module(aspec)

FIXTURE = ROOT / "world/fixtures/logic/logic.tsv"
HEADER = "\t".join(sa.COLUMNS)


def rows(lines):
    return [dict(zip(sa.COLUMNS, line.split("\t"))) for line in lines]


class Forms(unittest.TestCase):
    def setUp(self):
        self.rows = {r["name"]: r for r in sa.read_rows(FIXTURE)}

    def test_forms_from_the_fixture(self):
        f = sa.form_of(self.rows["A.pi2"])
        self.assertEqual((f["label"], f["hidden"], f["quantifiers"], f["mixed"]), ("Π2", 1, 2, False))
        self.assertTrue(sa.form_of(self.rows["B.mixed"])["mixed"])
        self.assertEqual(sa.form_of(self.rows["B.sigma1"])["label"], "Σ1")
        self.assertEqual(sa.form_of(self.rows["A.leaf"])["label"], "0")
        self.assertEqual(sa.form_of(self.rows["C"]), {"label": "-", "source": "none"})
        self.assertEqual(sa.form_of(self.rows["A.pi1"])["q_fun"], 0)

    def test_classes(self):
        self.assertEqual([sa.class_of(x) for x in ["0", "Π1", "Π2", "Π3", "Π9", "Σ1", "Σ4", "-"]],
                         ["0", "Π1", "Π2", "Π3+", "Π3+", "Σ", "Σ", None])

    def test_distribution_and_standing_by_hand(self):
        d = sa.Distribution()
        for r in self.rows.values():
            d.add(sa.form_of(r))
        j = d.to_json()
        self.assertEqual((j["places"], j["levelled"]), (8, 7))
        self.assertEqual(j["classes"], [["0", 1], ["Π1", 3], ["Π2", 1], ["Π3+", 1], ["Σ", 1]])
        self.assertEqual(j["n"], [[0, 1], [1, 4], [2, 1], [3, 1]])
        s = sa.standing(j, "Π2", 1)
        self.assertEqual(s["below"], round(5 / 7, 6))
        self.assertEqual(s["at_least"], round(2 / 7, 6))
        self.assertEqual(s["percentile"], round(100 * 5.5 / 7, 2))
        self.assertEqual(s["label_share"], round(1 / 7, 6))
        self.assertEqual(s["hidden_percentile"], round(100 * (4 + 2 / 2) / 7, 2))
        self.assertEqual(sa.standing(j, "0")["percentile"], round(100 * 0.5 / 7, 2))
        self.assertIsNone(sa.standing(j, "-"))
        self.assertEqual(j["share_n_ge_2"], round(2 / 7, 6))
        self.assertEqual(j["share_sigma"], round(1 / 7, 6))
        self.assertEqual(j["mean_hidden"], round(6 / 7, 6))

    def test_rarity(self):
        self.assertEqual([sa.rarity(x) for x in (0.5, 0.05, 0.01, 0.004, None)],
                         ["common", "common", "uncommon", "rare", "unknown"])


class Refutation(unittest.TestCase):
    def test_shapes_known_by_hand(self):
        self.assertIn("One counterexample", sa.refutation("Π1")["refute"])
        self.assertIn("One witness proves it", sa.refutation("Σ1")["prove"])
        self.assertIn("witness function", sa.refutation("Π2")["prove"])
        self.assertIn("counterexample point", sa.refutation("Π2")["refute"])
        self.assertIn("answers every candidate", sa.refutation("Σ2")["refute"])
        self.assertEqual(sa.refutation("Π3")["moves"], ["refuter", "prover", "refuter"])
        self.assertEqual(sa.refutation("Σ3")["moves"], ["prover", "refuter", "prover"])
        self.assertEqual(sa.refutation("Π2")["moves"], ["refuter", "prover"])
        self.assertEqual(sa.refutation("0")["moves"], [])
        self.assertIn("not a statement", sa.refutation("-")["refute"])

    def test_notes(self):
        n = sa.notes_for({"label": "Π1", "hidden": 2, "mixed": True, "q_fun": 1, "fun_label": "Π1"})
        self.assertEqual(len(n), 3)
        self.assertIn("2 hidden leaves", n[1])
        self.assertIn("function or a set", n[2])
        self.assertIn("first-order", sa.notes_for({"label": "Π2", "hidden": 0, "q_fun": 0})[0])
        self.assertEqual(sa.notes_for({"label": "0", "hidden": 0, "q_fun": 0}), [])


class Encoding(unittest.TestCase):
    def test_round_trip(self):
        forms = {
            "Nat.add_comm": ({"label": "Π1", "hidden": 0, "quantifiers": 2, "mixed": False, "q_fun": 0,
                              "fun_label": "0"}, "Core"),
            "Nat.add_assoc": ({"label": "Π1", "hidden": 0, "quantifiers": 3, "mixed": False, "q_fun": 0,
                               "fun_label": "0"}, "Core"),
            "Real.sqrt_two_mul_self": ({"label": "0", "hidden": 1, "quantifiers": 0, "mixed": False, "q_fun": 0,
                                        "fun_label": "0"}, "Mathlib.Analysis"),
            "ZMod.χ₄": ({"label": "-", "source": "none"}, "Mathlib.NumberTheory"),
            "zorn": ({"label": "Π4", "hidden": 6, "quantifiers": 6, "mixed": True, "q_fun": 5,
                      "fun_label": "Π4"}, "Mathlib.Order"),
        }
        data = sa.encode_forms(forms)
        self.assertEqual(data["places"], 5)
        self.assertEqual(sa.decode_forms(data), forms)
        first = data["names"].split("\n")
        self.assertTrue(first[1].startswith("8\t"))


def write_rh(d: Path):
    lines = [HEADER,
             "riemannHypothesis\t0\t0\t0\t1\t0\ttype\tMain.Statement\t0\t0\t0\t0",
             "secretLemma\tΠ\t2\t3\t4\t0\ttype\tDevelopment.Deep.Part\t1\t0\tΠ\t1",
             "hiddenOther\tΣ\t1\t1\t0\t0\ttype\tFormalism.Thing\t0\t0\t0\t0",
             "otherTwo\tΠ\t3\t5\t2\t0\ttype\tLemmata.X\t2\t1\tΠ\t2",
             "chainStep\tΠ\t1\t2\t3\t0\ttype\tGroundTheory.A\t0\t0\t0\t0",
             "Nat.add_comm\tΠ\t1\t2\t0\t0\ttype\tInit.Core\t0\t0\t0\t0",
             "Real.foo\tΠ\t2\t2\t1\t0\ttype\tMathlib.Analysis.Foo\t1\t0\tΠ\t1",
             "SomeData\t-\t\t\t\t\tnone\tDevelopment.D\t\t\t\t"]
    p = d / "rh-logic.tsv.gz"
    with gzip.open(p, "wt", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    c = d / "chain.txt"
    c.write_text("2  riemannHypothesis\n1  chainStep\n0  Nat.add_comm\n", encoding="utf-8")
    return p, c


class RH(unittest.TestCase):
    def test_groups_sides_and_chain(self):
        with tempfile.TemporaryDirectory() as t:
            p, c = write_rh(Path(t))
            chain = sa.read_chain(c)
            self.assertEqual(chain, [(2, "riemannHypothesis"), (1, "chainStep"), (0, "Nat.add_comm")])
            rh = sa.rh_summary(sa.read_rows(p), chain, log=None)
        self.assertEqual(sorted(rh["groups"]), ["Core", "Mathlib.Analysis", "RH project: Development",
                                                 "RH project: GroundTheory", "RH project: Main",
                                                 "RH project: other modules"])
        self.assertEqual(rh["groups"]["RH project: other modules"]["levelled"], 2)
        self.assertEqual(rh["sides"]["own"]["levelled"], 5)
        self.assertEqual(rh["sides"]["mathlib"]["levelled"], 2)
        self.assertEqual(rh["sides"]["own"]["higher"], 2)
        self.assertEqual([x["name"] for x in rh["chain"]], ["riemannHypothesis", "chainStep", "Nat.add_comm"])
        self.assertEqual([x["label"] for x in rh["chain"]], ["0", "Π1", "Π1"])
        self.assertEqual(rh["chain"][1]["group"], "RH project: GroundTheory")
        self.assertEqual(sa.check_names(rh, {"riemannHypothesis", "chainStep", "Nat.add_comm"}), [])
        text = json.dumps(rh, ensure_ascii=False)
        for secret in ("secretLemma", "hiddenOther", "otherTwo", "SomeData", "Formalism", "Lemmata"):
            self.assertNotIn(secret, text)
        mathlib = {"whole": sa.Distribution().to_json()}
        d = sa.Distribution()
        for r in rows(["a\tΠ\t1\t1\t0\t0\ttype\tMathlib.A\t0\t0\t0\t0", "b\tΠ\t2\t2\t1\t0\ttype\tMathlib.A\t0\t0\t0\t0"]):
            d.add(sa.form_of(r))
        mathlib["whole"] = d.to_json()
        rh["chain_distribution"] = sa.chain_distribution(rh["chain"])
        cmp = sa.compare(rh, mathlib)
        self.assertEqual(cmp["tvd_mathlib"], 0.0)
        self.assertEqual(cmp["rh_own"]["Σ"], round(1 / 5, 6))
        preds = {p["id"]: p for p in sa.score_predictions(mathlib, rh)}
        self.assertTrue(preds["P1"]["pass"])
        self.assertTrue(preds["P2"]["pass"])
        self.assertEqual(preds["P5"]["value"][0], 1)

    def test_check_names_flags_a_project_group(self):
        rh = {"groups": {"RH project: Formalism": {}}, "chain": [{"name": "x"}]}
        self.assertEqual(sa.check_names(rh, set()), ["RH project: Formalism", "x"])


class Lean(unittest.TestCase):
    def test_parse_messages(self):
        text = ("Audit.lean:4:0: error: logic FAIL mathrpg_audit_target: Π2 hidden 3 (source type, quantifiers 5, "
                "mixed false); expected 0 hidden 0\nAudit.lean:5:0: error: logic FAIL mathrpg_audit_target: functions "
                "or sets 1, types 2, level over functions or sets Π1; expected 0, 0, 0\n")
        self.assertEqual(sa.parse_messages(text), {"label": "Π2", "hidden": 3, "quantifiers": 5, "mixed": False,
                                                   "source": "type", "q_fun": 1, "q_type": 2, "fun_label": "Π1"})
        self.assertIsNone(sa.parse_messages("error: unknown identifier"))

    def test_statement_file(self):
        text = sa.statement_file("∀ n : ℕ, ∃ m, n < m", ["Nat"])
        self.assertTrue(text.startswith("import MathLogic\nopen Nat\n"))
        self.assertIn(f"theorem {sa.TARGET} : ∀ n : ℕ, ∃ m, n < m := by", text)
        self.assertIn(f"#logic_expect {sa.TARGET}", text)
        self.assertIn(f"#logic_domain_expect {sa.TARGET}", text)

    def test_new_statement_with_lean(self):
        why = sa.lean_ready()
        if why:
            self.skipTest(why)
        form = sa.read_statement("∀ n : ℕ, ∃ m : ℕ, n < m", [])
        self.assertEqual((form["label"], form["q_fun"]), ("Π2", 0))


class Spec(unittest.TestCase):
    def test_logic_measures_on_the_toy(self):
        spec = aspec.load_spec(ROOT / "aphorisms/examples/statement-forms-toy.toml")
        model = aspec.load_model(spec, ROOT / "aphorisms/examples")
        view = aspec.View(model, model.id["T"], aspec.view_of(model, model.id["T"], None, False))
        by = lambda m: {model.names[i]: v for i, v in view.measure(m, None).items()}
        self.assertEqual(by("logic_n"), {"Nat": None, "A": 1.0, "B": 2.0, "C": 1.0, "D": None, "T": 3.0})
        self.assertEqual(by("sigma")["C"], 1.0)
        self.assertEqual(by("sigma")["T"], 0.0)
        self.assertEqual(by("hidden")["B"], 2.0)
        self.assertEqual(by("higher"), {"Nat": None, "A": 0.0, "B": 1.0, "C": 0.0, "D": None, "T": 0.0})
        result = aspec.run(spec, model)
        self.assertEqual(round(result["per_context"]["T"][result["reference_frame"]], 4), 0.6325)

    def test_bad_toy_levels(self):
        for entry, word in (({"logic": "P2"}, "level"), ({"hidden": 2}, "no 'logic'"), ({"logic": "Π1", "higher": 1},
                                                                                     "true or false")):
            with self.assertRaises(aspec.SpecError) as e:
                aspec.toy_model({"places": {"a": entry}}, "bad")
            self.assertIn(word, str(e.exception))


class Published(unittest.TestCase):
    def setUp(self):
        self.doc, self.forms = sa.load_published()
        if self.doc is None or self.forms is None:
            self.skipTest("rank/statement-audit.json or rank/statement-forms.json is not in this copy")

    def test_shape_and_names(self):
        self.assertEqual(self.doc["format"], sa.FORMAT)
        self.assertEqual(self.forms["format"], sa.FORMS_FORMAT)
        rh = self.doc["rh"]
        for g in rh["groups"]:
            if g.startswith(sa.PROJECT):
                self.assertIn(g.split(": ", 1)[1], set(sa.RH_NAMED) | {"other modules"})
        self.assertEqual(rh["chain"][0]["name"], sa.RH_TOP)
        self.assertEqual(len(rh["predictions"]), 5)
        self.assertEqual(rh["whole"]["places"], 1010172)

    def test_forms_are_mathlib_places(self):
        full = ROOT / "rank/mathlib-logic.tsv"
        if not full.exists():
            self.skipTest("rank/mathlib-logic.tsv is not in this copy")
        names = {r["name"] for r in sa.read_rows(full)}
        decoded = sa.decode_forms(self.forms)
        self.assertEqual(set(decoded) - names, set())

    def test_cli(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(sa.main(["place", "riemannHypothesis"]), 0)
        self.assertIn("riemannHypothesis: 0, 1 hidden", out.getvalue())
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(sa.main(["level", "P2"]), 0)
        self.assertIn("witness function", out.getvalue())
        with redirect_stderr(io.StringIO()):
            self.assertEqual(sa.main(["place", "no.such.place"]), 1)
            self.assertEqual(sa.main(["level", "X"]), 2)


@unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
class NodeParity(unittest.TestCase):
    def test_same_audit_in_the_browser(self):
        d = sa.Distribution()
        for r in sa.read_rows(FIXTURE):
            d.add(sa.form_of(r))
        dist = d.to_json()
        forms = [
            {"label": "Π2", "hidden": 1, "quantifiers": 2, "mixed": False, "q_fun": 0, "fun_label": "0"},
            {"label": "Π1", "hidden": 3, "quantifiers": 4, "mixed": True, "q_fun": 2, "fun_label": "Π1"},
            {"label": "Σ1", "hidden": 0, "quantifiers": 1, "mixed": False, "q_fun": 0, "fun_label": "0"},
            {"label": "Π5", "hidden": 20, "quantifiers": 9, "mixed": False, "q_fun": 1, "fun_label": "Σ1"},
            {"label": "0", "hidden": 1, "quantifiers": 0, "mixed": False, "q_fun": 0, "fun_label": "0"},
            {"label": "-", "source": "none"},
        ]
        encoded = sa.encode_forms({"Nat.a": (forms[0], "Core"), "Nat.ab": (forms[3], "Mathlib.X"),
                                   "ZMod.χ": (forms[5], "Mathlib.X")})
        cases = {"dist": dist, "forms": forms, "encoded": encoded}
        runner = """
import { pathToFileURL } from 'node:url';
const root = process.argv[1];
const m = await import(pathToFileURL(root + '/web/world3d/statement-audit.js'));
let input = '';
for await (const chunk of process.stdin) input += chunk;
const c = JSON.parse(input);
const audits = c.forms.map(f => m.audit(f, c.dist, 'Area', c.dist));
const lines = c.forms.map((f, k) => m.auditLines('p' + k, audits[k]));
const decoded = Object.fromEntries([...m.decodeForms(c.encoded)].map(([k, v]) => [k, v]));
process.stdout.write(JSON.stringify({ audits, lines, decoded }));
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", runner, str(ROOT)], input=json.dumps(cases),
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        js = json.loads(proc.stdout)
        py_audits = [sa.audit(f, dist, "Area", dist) for f in forms]
        self.assertEqual(js["audits"], json.loads(json.dumps(py_audits, ensure_ascii=False)))
        self.assertEqual(js["lines"], [sa.audit_lines(f"p{k}", a) for k, a in enumerate(py_audits)])
        self.assertEqual({k: [v[0], v[1]] for k, v in sa.decode_forms(encoded).items()}, js["decoded"])


if __name__ == "__main__":
    unittest.main()
