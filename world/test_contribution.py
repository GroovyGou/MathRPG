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
_spec = importlib.util.spec_from_file_location("contribution", ROOT / "world/contribution.py")
contribution = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(contribution)

TOY = {
    "name": "contribution toy",
    "places": {
        "T": {"uses": ["L1", "D1", "M1"], "folder": "Proj.Main"},
        "L1": {"uses": ["D1", "M2"], "folder": "Proj.Dev"},
        "D1": {"uses": ["M1", "C1"], "folder": "Proj.Dev"},
        "M1": {"uses": ["C1"], "folder": "Mathlib.Algebra.Group"},
        "M2": {"uses": ["M1"], "folder": "Mathlib.Analysis.Normed"},
        "C1": {"folder": "Init.Core"},
        "U1": {"uses": ["D1", "M3", "U2"], "folder": "Proj.Dev"},
        "U2": {"folder": "Side.Extra"},
        "M3": {"folder": "Mathlib.Topology.Basic"},
        "X": {},
    },
    "kinds": {"T": "theorem", "L1": "theorem", "D1": "def", "M1": "def", "M2": "theorem", "C1": "def",
              "U1": "theorem", "U2": "structure", "M3": "theorem"},
}
TOML = """name = "contribution toy"
[places]
T = { uses = ["L1", "D1", "M1"], folder = "Proj.Main" }
L1 = { uses = ["D1", "M2"], folder = "Proj.Dev" }
D1 = { uses = ["M1", "C1"], folder = "Proj.Dev" }
M1 = { uses = ["C1"], folder = "Mathlib.Algebra.Group" }
M2 = { uses = ["M1"], folder = "Mathlib.Analysis.Normed" }
C1 = { folder = "Init.Core" }
U1 = { uses = ["D1", "M3", "U2"], folder = "Proj.Dev" }
U2 = { folder = "Side.Extra" }
M3 = { folder = "Mathlib.Topology.Basic" }
X = {}
[kinds]
T = "theorem"
L1 = "theorem"
D1 = "def"
U1 = "theorem"
U2 = "structure"
"""


def measure(data=TOY, top="T", **kw):
    model, kinds = contribution.toy(data)
    kw.setdefault("folder", lambda m: contribution.anatomy.module_folder(m, "Proj"))
    return contribution.measure(model, [model.id[top]], kinds=kinds, width=2, most=2, **kw)


class Toy(unittest.TestCase):
    def setUp(self):
        self.r = measure()

    def test_sides(self):
        r = self.r
        self.assertEqual((r["places"], r["closure"], r["top_rank"]), (10, 6, 4))
        self.assertEqual(r["sides"], {"Mathlib": {"places": 3, "in_closure": 2}, "Core": {"places": 1, "in_closure": 1},
                                      "own": {"places": 5, "in_closure": 3}, "unknown": {"places": 1, "in_closure": 0}})

    def test_working_and_unused(self):
        self.assertEqual(self.r["own"], {"places": 5, "working": 3, "unused": 2, "share_working": 0.6,
                                         "share_of_closure": 0.5, "unused_tops": 1, "unused_without_roads": 0})

    def test_roads_of_the_closure_only(self):
        data = {**TOY, "places": {**TOY["places"], "U1": {"folder": "Proj.Dev"}}}
        model, kinds = contribution.toy(data)
        model.rank[model.id["U1"]] = 3
        r = contribution.measure(model, [model.id["T"]], kinds=kinds, width=2)
        self.assertEqual((r["own"]["unused_tops"], r["own"]["unused_without_roads"]), (None, 1))
        self.assertIn("users are not known", "\n".join(contribution.report(r)))

    def test_definitions_and_lemmas(self):
        k = self.r["kinds"]
        self.assertEqual(k["working"], {"definition": 1, "lemma": 2})
        self.assertEqual(k["unused"], {"definition": 1, "lemma": 1})
        self.assertEqual(k["reused"], {"definition": 2, "lemma": 1})
        self.assertEqual(k["own_kinds"], [["theorem", 2, 1], ["def", 1, 0], ["structure", 0, 1]])

    def test_bands(self):
        rows = {r["band"][0]: r for r in self.r["bands"]}
        self.assertEqual(sorted(rows), [0, 2, 4])
        self.assertEqual([rows[0][k] for k in ("places", "own", "unused", "share_own")], [2, 0, 1, 0.0])
        self.assertEqual([rows[2][k] for k in ("places", "own", "own_definitions", "own_lemmas", "unused",
                                               "load_bearing", "share_own")], [3, 2, 1, 1, 1, 2, 0.6667])
        self.assertEqual([rows[4][k] for k in ("places", "own", "own_lemmas", "load_bearing")], [1, 1, 1, 1])

    def test_folders(self):
        rows = {r["folder"]: r for r in self.r["folders"]}
        self.assertEqual([r["folder"] for r in self.r["folders"]], ["Proj.Dev", "Proj.Main", "Proj: Side"])
        self.assertEqual(rows["Proj.Dev"], {"folder": "Proj.Dev", "working": 2, "unused": 1, "definitions": 1, "lemmas": 2})
        self.assertEqual(rows["Proj: Side"]["unused"], 1)

    def test_chain_most_used_and_load_bearing(self):
        r = self.r
        self.assertEqual((r["chain"]["places"], r["chain"]["own"]), (5, 3))
        self.assertEqual(r["chain"]["own_places"], [[4, "T", "theorem", 0], [3, "L1", "theorem", 1], [2, "D1", "def", 2]])
        self.assertEqual([(m["name"], m["users"], m["on_chain"]) for m in r["most_used"]], [("D1", 2, True), ("L1", 1, True)])
        self.assertEqual(r["load_bearing"], {"places": 3, "on_chain": 3, "most_used": 2, "both": 2,
                                             "kinds": {"definition": 1, "lemma": 2}})

    def test_user_buckets(self):
        self.assertEqual(self.r["users"]["working"], [["1", 1], ["2-9", 1], ["10-99", 0], ["100+", 0]])
        self.assertEqual(self.r["users"]["reused"], [["1", 1], ["2-9", 2], ["10-99", 0], ["100+", 0]])

    def test_hidden_names_are_counted(self):
        r = measure(show=lambda n: n == "L1")
        self.assertEqual(r["most_used_not_named"], 1)
        self.assertNotIn("name", r["most_used"][0])
        self.assertEqual([row[1] for row in r["chain"]["own_places"]], ["L1"])
        self.assertEqual(contribution.named(r), {"T", "L1"})

    def test_given_chain_and_no_kinds(self):
        data = {k: v for k, v in TOY.items() if k != "kinds"}
        model, kinds = contribution.toy(data)
        self.assertIsNone(kinds)
        chain = [model.id[x] for x in ["T", "L1", "M2", "M1", "C1"]]
        r = contribution.measure(model, [model.id["T"]], chain=chain, width=2, most=1)
        self.assertIsNone(r["kinds"])
        self.assertEqual(r["chain"]["own"], 2)
        self.assertEqual(r["load_bearing"]["places"], 3)
        self.assertEqual(r["load_bearing"]["kinds"], {"unknown": 3})

    def test_dependency_counts_as_core(self):
        r = measure(dependencies=frozenset({"Proj"}))
        self.assertEqual((r["own"]["places"], r["own"]["working"]), (1, 0))
        self.assertEqual(r["sides"]["Core"], {"places": 5, "in_closure": 4})

    def test_kinds_must_name_places(self):
        with self.assertRaises(contribution.aspec.SpecError):
            contribution.toy({**TOY, "kinds": {"nowhere": "def"}})

    def test_kind_classes(self):
        self.assertEqual([contribution.kind_class(k) for k in ("def", "class", "opaque", "theorem", "axiom", "other", None)],
                         ["definition", "definition", "definition", "lemma", "axiom", "other", "unknown"])

    def test_report_lines(self):
        text = "\n".join(contribution.report(self.r))
        self.assertIn("working 3 (60.0 %)", text)
        self.assertIn("load-bearing: 3 own places", text)


class Cli(unittest.TestCase):
    def test_toy_command(self):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "toy.toml"
            path.write_text(TOML, encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                code = contribution.main(["toy", str(path), "T", "--width", "2", "--json"])
            self.assertEqual(code, 0)
            r = json.loads(out.getvalue())
            self.assertEqual(r["own"]["working"], 3)
            self.assertEqual(r["kinds"]["reused"], {"unknown": 3})

    def test_table_command_names_only_the_chain(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            model, kinds = contribution.toy(TOY)
            (d / "r.tsv").write_text("".join(f"{n}\t{model.rank[i]}\n" for i, n in enumerate(model.names)), encoding="utf-8")
            (d / "e.tsv").write_text("".join("\t".join([n] + [model.names[u] for u in model.down(i)]) + "\n"
                                             for i, n in enumerate(model.names)), encoding="utf-8")
            (d / "m.tsv").write_text("".join(f"{n}\t{model.folders[i] or ''}\n" for i, n in enumerate(model.names)),
                                     encoding="utf-8")
            (d / "k.tsv").write_text("name\tkind\n" + "".join(f"{n}\t{k}\n" for n, k in TOY["kinds"].items()),
                                     encoding="utf-8")
            (d / "c.txt").write_text("4  T\n3  L1\n2  M2\n1  M1\n0  C1\n", encoding="utf-8")
            args = ["table", "--label", "toy", "--project", "Proj", "--ranks", str(d / "r.tsv"), "--edges", str(d / "e.tsv"),
                    "--modules", str(d / "m.tsv"), "--kinds", str(d / "k.tsv"), "--chain", str(d / "c.txt"),
                    "--name-only-chain", "--top", "T", "--width", "2", "--most", "2", "--out", str(d / "o.json")]
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(contribution.main(args), 0)
            r = json.loads((d / "o.json").read_text(encoding="utf-8"))
            self.assertEqual(contribution.named(r), {"T", "L1"})
            self.assertEqual(r["most_used_not_named"], 1)
            self.assertEqual([f["folder"] for f in r["folders"]], ["Proj.Dev", "Proj.Main", "Proj: other modules"])
            self.assertEqual(r["kinds"]["working"], {"definition": 1, "lemma": 2})
            self.assertTrue(r["exact"])
            bad = list(args)
            bad[bad.index("--chain") + 1] = str(d / "missing.txt")
            err = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                self.assertEqual(contribution.main(bad), 2)
            self.assertIn("contribution:", err.getvalue())


SHIPPED = ROOT / "rank/contribution-rh.json"


@unittest.skipUnless(SHIPPED.exists(), "rank/contribution-rh.json is not in this copy")
class Shipped(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SHIPPED.read_text(encoding="utf-8"))

    def test_counts_add_up(self):
        d = self.d
        self.assertEqual(d["format"], contribution.FORMAT)
        self.assertEqual(d["tops"], ["riemannHypothesis"])
        self.assertEqual(sum(s["places"] for s in d["sides"].values()), d["places"])
        self.assertEqual(sum(s["in_closure"] for s in d["sides"].values()), d["closure"])
        self.assertEqual(d["own"]["working"] + d["own"]["unused"], d["own"]["places"])
        self.assertEqual(sum(b["places"] for b in d["bands"]), d["closure"])
        self.assertEqual(sum(b["own"] for b in d["bands"]), d["own"]["working"])
        self.assertEqual(sum(b["unused"] for b in d["bands"]), d["own"]["unused"])
        self.assertEqual(sum(f["working"] + f["unused"] for f in d["folders"]), d["own"]["places"])

    def test_only_chain_names(self):
        d = self.d
        chain = {row[1] for row in d["chain"]["own_places"]} | set(d["tops"])
        self.assertTrue({m["name"] for m in d["most_used"] if "name" in m} <= chain)
        allowed = {"RH project: Development", "RH project: GroundTheory", "RH project: Main", "RH project: other modules"}
        self.assertTrue({f["folder"] for f in d["folders"]} <= allowed)
        self.assertNotIn("own" + "er", SHIPPED.read_text(encoding="utf-8").lower())


@unittest.skipUnless(shutil.which("node") and SHIPPED.exists(), "needs Node.js and rank/contribution-rh.json")
class Console(unittest.TestCase):
    def test_console_command(self):
        script = """
import { pathToFileURL } from 'node:url';
import { readFileSync } from 'node:fs';
const root = process.argv[1];
const { execute } = await import(pathToFileURL(root + '/web/play/console.js'));
const data = JSON.parse(readFileSync(root + '/rank/contribution-rh.json', 'utf8'));
const ctx = { contribution: async () => data };
const main = await execute('contribution', ctx);
const bands = await execute('contribution bands', ctx);
const chain = await execute('contribution chain', ctx);
const none = await execute('contribution', { contribution: async () => { throw new Error('404'); } });
console.log(JSON.stringify({ main, bands, chain, none }));
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(ROOT)], capture_output=True,
                              text=True, encoding="utf-8", timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertTrue(out["main"][0].startswith("Contribution report of riemannHypothesis"))
        self.assertTrue(any("Load-bearing new places" in line for line in out["main"]))
        self.assertEqual(len(out["bands"]), len(self.d_bands()) + 2)
        self.assertTrue(out["chain"][0].startswith("The longest chain has"))
        self.assertIn("not in this copy", out["none"][0])

    def d_bands(self):
        return json.loads(SHIPPED.read_text(encoding="utf-8"))["bands"]


if __name__ == "__main__":
    unittest.main()
