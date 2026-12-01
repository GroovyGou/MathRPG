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
_spec = importlib.util.spec_from_file_location("anatomy", ROOT / "world/anatomy.py")
anatomy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(anatomy)

TOY = {
    "name": "anatomy toy",
    "places": {
        "T": {"uses": ["A", "B"], "folder": "Top"},
        "A": {"uses": ["C"], "folder": "X"},
        "B": {"uses": ["C", "D"], "folder": "Y"},
        "C": {"uses": ["E"], "folder": "X"},
        "D": {"folder": "Y"},
        "E": {"folder": "X"},
        "Z": {"uses": ["T"], "folder": "Y"},
    },
}
CHAIN = {"name": "chain", "places": {f"c{k}": {"uses": [f"c{k - 1}"] if k else [], "folder": f}
                                     for k, f in enumerate("PPPQPPPP")}}


def toy(data):
    return anatomy.aspec.toy_model(data, data["name"])


def run(model, tops, **kw):
    return anatomy.measure(model, [model.id[t] for t in tops], **kw)


class Toy(unittest.TestCase):
    def setUp(self):
        self.m = toy(TOY)
        self.r = run(self.m, ["T"], width=2, frames=(1, 4), min_share=0)

    def test_closure_bands_and_counts(self):
        r = self.r
        self.assertEqual(r["places"], 6)
        self.assertEqual(r["top_rank"], 3)
        self.assertEqual(r["bands"], 2)
        cells = {(b["band"][0], b["folder"]): b["places"] for b in r["blocks"]}
        self.assertEqual(cells, {(0, "X"): 2, (0, "Y"): 1, (2, "X"): 1, (2, "Y"): 1, (2, "Top"): 1})
        self.assertEqual([b["band"] for b in r["blocks"]][:2], [[0, 1], [0, 1]])

    def test_block_entry_points(self):
        entries = {(b["band"][0], b["folder"]): (b["entries"], b["entry_names"]) for b in self.r["blocks"]}
        self.assertEqual(entries[(0, "X")], (2, ["A", "B"]))
        self.assertEqual(entries[(0, "Y")], (1, ["B"]))
        self.assertEqual(entries[(2, "X")], (1, ["T"]))
        self.assertEqual(entries[(2, "Y")], (1, ["T"]))
        self.assertEqual(entries[(2, "Top")], (0, []))

    def test_folder_rows(self):
        rows = {f["folder"]: f for f in self.r["folders"]}
        self.assertEqual([f["folder"] for f in self.r["folders"]], ["X", "Y", "Top"])
        self.assertEqual((rows["X"]["places"], rows["X"]["lowest"], rows["X"]["highest"]), (3, 0, 2))
        self.assertEqual((rows["X"]["entries"], rows["X"]["entry_names"]), (2, ["B", "T"]))
        self.assertEqual((rows["Y"]["entries"], rows["Y"]["entry_names"]), (1, ["T"]))
        self.assertEqual(rows["Top"]["entries"], 0)
        self.assertEqual(rows["X"]["peak"], [0, 1])

    def test_place_outside_the_closure_is_not_counted(self):
        self.assertNotIn("Z", {n for b in self.r["blocks"] for n in b["entry_names"]})
        whole = run(self.m, ["Z"], width=2, frames=(4,), min_share=0)
        self.assertEqual(whole["places"], 7)

    def test_hidden_names_are_counted(self):
        r = run(self.m, ["T"], width=2, frames=(4,), min_share=0, show=lambda n: n != "A")
        x0 = next(b for b in r["blocks"] if b["band"][0] == 0 and b["folder"] == "X")
        self.assertEqual((x0["entries"], x0["entry_names"], x0["entries_not_named"]), (2, ["B"], 1))

    def test_unknown_folder(self):
        m = toy({"name": "u", "places": {"t": ["a"], "a": []}})
        r = run(m, ["t"])
        self.assertEqual([f["folder"] for f in r["folders"]], ["unknown"])
        self.assertEqual(r["blocks"][0]["entries"], 0)

    def test_bad_width(self):
        with self.assertRaises(ValueError):
            run(self.m, ["T"], width=0)


class Frames(unittest.TestCase):
    def test_order_survives_one_width_and_not_the_other(self):
        m = toy(CHAIN)
        r = run(m, ["c7"], width=2, frames=(1, 4), min_share=0)
        self.assertEqual(r["order"], [["P", 0, 1], ["Q", 2, 3]])
        self.assertEqual(r["frames"]["1"]["reversed"], 0)
        self.assertEqual(r["frames"]["4"]["reversed"], 1)
        self.assertEqual(r["frames"]["4"]["pairs"], [["P", "Q"]])
        self.assertEqual(r["frames"]["4"]["order"], [["Q", 0, 3], ["P", 4, 7]])
        self.assertFalse(r["survives"])

    def test_min_share_drops_small_folders_from_the_frame_check(self):
        m = toy(CHAIN)
        r = run(m, ["c7"], width=2, frames=(4,), min_share=0.2)
        self.assertEqual([o[0] for o in r["order"]], ["P"])
        self.assertTrue(r["survives"])


class Folders(unittest.TestCase):
    def test_module_folder(self):
        f = anatomy.module_folder
        self.assertEqual(f("Mathlib.Algebra.Group.Basic"), "Mathlib.Algebra")
        self.assertEqual(f("Mathlib"), "Mathlib")
        self.assertEqual(f("Init.Prelude"), "Core")
        self.assertEqual(f("Batteries.Data.List"), "Core")
        self.assertEqual(f("FLT.Basic"), "Core")
        self.assertEqual(f("FLT.Basic.More", "FLT"), "FLT.Basic")
        self.assertEqual(f("Other.Basic", "FLT"), "FLT: Other")
        self.assertEqual(f("Secret.Part", "P", {"Open"}), "P: other modules")
        self.assertEqual(f("Open.Part", "P", {"Open"}), "P: Open")
        self.assertEqual(f(None), "unknown")

    def test_chain_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "chain.txt"
            p.write_text("3  top\n2  mid.name\n\nnot a row\n", encoding="utf-8")
            self.assertEqual(anatomy.read_chain(p), ["top", "mid.name"])

    def test_scene_tops(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.json"
            p.write_text(json.dumps({"root": "R", "nodes": [{"name": "a", "role": "top0"}, {"name": "b", "role": "d1"},
                                                            {"name": "c", "role": "top1"}]}), encoding="utf-8")
            self.assertEqual(anatomy.scene_tops(p), ["a", "c"])
            p.write_text(json.dumps({"root": "R", "nodes": [{"name": "b", "role": "d1"}]}), encoding="utf-8")
            self.assertEqual(anatomy.scene_tops(p), ["R"])


class Table(unittest.TestCase):
    def test_table_model_with_chain_hides_other_project_names(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "r.tsv").write_text("top\t3\nP.lem\t2\nQ.hid\t1\nM.base\t0\n", encoding="utf-8")
            (d / "e.tsv").write_text("top\tP.lem\tQ.hid\nP.lem\tM.base\nQ.hid\tM.base\n", encoding="utf-8")
            (d / "m.tsv").write_text("top\tOpen.Main\nP.lem\tOpen.A\nQ.hid\tSecret.B\nM.base\tMathlib.Order.Basic\n",
                                     encoding="utf-8")
            (d / "c.txt").write_text("3  top\n2  P.lem\n0  M.base\n", encoding="utf-8")
            r = anatomy.build_table("t", d / "r.tsv", d / "e.tsv", d / "m.tsv", ["top"], d / "c.txt", "Proj",
                                    log=lambda *a: None)
        folders = {f["folder"]: f for f in r["folders"]}
        self.assertEqual(set(folders), {"Proj: Open", "Proj: other modules", "Mathlib.Order"})
        self.assertEqual(folders["Mathlib.Order"]["entry_names"], ["P.lem"])
        self.assertEqual(folders["Mathlib.Order"]["entries_not_named"], 1)
        text = json.dumps(r)
        self.assertNotIn("Q.hid", text)
        self.assertNotIn("Secret", text)
        self.assertTrue(r["exact"])


class Cli(unittest.TestCase):
    def test_toy_command(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "toy.toml"
            p.write_text('name = "t"\n[places]\nT = { uses = ["A"], folder = "X" }\nA = { folder = "Y" }\n',
                         encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = anatomy.main(["toy", str(p), "T", "--json"])
            self.assertEqual(code, 0, err.getvalue())
            data = json.loads(out.getvalue())
            self.assertEqual(data["places"], 2)
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                self.assertEqual(anatomy.main(["toy", str(p), "nope"]), 2)
            self.assertIn("not places", err.getvalue())


class Published(unittest.TestCase):
    def test_rh_measurement_file(self):
        path = ROOT / "rank/anatomy-rh.json"
        if not path.exists():
            self.skipTest("rank/anatomy-rh.json is not in this copy")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["format"], anatomy.FORMAT)
        self.assertEqual(data["tops"], ["riemannHypothesis"])
        self.assertTrue(data["exact"])
        self.assertEqual(sum(f["places"] for f in data["folders"]), data["places"])
        self.assertEqual(sum(b["places"] for b in data["blocks"]), data["places"])
        allowed = ("Mathlib", "Core", "RH project: ")
        self.assertTrue(all(f["folder"].startswith(allowed) for f in data["folders"]))

    def test_worlds_file(self):
        path = ROOT / "rank/anatomy-worlds.json"
        if not path.exists():
            self.skipTest("rank/anatomy-worlds.json is not in this copy")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["format"], anatomy.WORLDS_FORMAT)
        for key in ("ivt", "reciprocity"):
            self.assertIn(key, data["worlds"])
        for w, entry in data["worlds"].items():
            self.assertEqual(sum(f["places"] for f in entry["folders"]), entry["places"], w)
            self.assertEqual(sum(b[2] for b in entry["blocks"]), entry["places"], w)


@unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
class Browser(unittest.TestCase):
    def test_js_matches_python_on_toys(self):
        cases = []
        for data, tops, kw in [(TOY, ["T"], {"width": 2, "frames": (1, 4), "min_share": 0}),
                               (TOY, ["Z"], {"width": 1, "frames": (3,), "min_share": 0.2}),
                               (CHAIN, ["c7"], {"width": 2, "frames": (1, 4), "min_share": 0}),
                               (CHAIN, ["c7", "c3"], {})]:
            m = toy(data)
            r = run(m, tops, **kw)
            r.pop("format"), r.pop("model")
            cases.append({"graph": {"names": m.names, "ranks": list(m.rank), "down": [list(m.down(i)) for i in range(len(m.names))],
                                    "folders": m.folders},
                          "tops": [m.id[t] for t in tops],
                          "options": {"width": kw.get("width", 10), "frames": list(kw.get("frames", (5, 20))),
                                      "minShare": kw.get("min_share", 0.01)},
                          "expected": r})
        runner = """
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
const { measureAnatomy, anatomyLines, normaliseAnatomy } = await import(pathToFileURL(process.argv[1] + '/web/world3d/anatomy.js'));
const cases = JSON.parse(readFileSync(0, 'utf8'));
const out = cases.map(c => measureAnatomy(c.graph, c.tops, c.options));
const lines = anatomyLines(normaliseAnatomy({ ...out[0], blocks: [[0, 'X', 2, 2]] }));
process.stdout.write(JSON.stringify({ out, lines }));
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", runner, str(ROOT)], input=json.dumps(cases),
                              capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        got = json.loads(proc.stdout)
        for case, js in zip(cases, got["out"]):
            self.assertEqual(js, case["expected"])
        self.assertIn("6 places under T", got["lines"][0])

    def test_console_command(self):
        runner = """
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
const { execute, commands } = await import(pathToFileURL(process.argv[1] + '/web/play/console.js'));
const asked = [];
const ctx = { anatomy: place => { asked.push(place); return place === 'nowhere' ? null : ['line ' + place]; } };
assert.ok(commands.anatomy.usage.startsWith('anatomy'));
assert.deepEqual(await execute('anatomy', ctx), ['line null']);
assert.deepEqual(await execute('anatomy Nat.succ_le', ctx), ['line Nat.succ_le']);
assert.match((await execute('anatomy nowhere', ctx))[0], /open a world first/);
assert.match((await execute('anatomy', {}))[0], /open a world first/);
assert.deepEqual(asked, [null, 'Nat.succ_le', 'nowhere']);
console.log('anatomy console ok');
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", runner, str(ROOT)], capture_output=True, text=True,
                              encoding="utf-8", timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("anatomy console ok", proc.stdout)

    def test_map_anatomy_on_a_world(self):
        runner = """
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
const { mapAnatomy, worldTops, anatomyView, anatomyNote } = await import(pathToFileURL(process.argv[1] + '/web/world3d/anatomy.js'));
const nodes = [
  { name: 'Top.t', rank: 2, role: 'top0', group: 'G' }, { name: 'A.a', rank: 1, role: 'd1', group: 'H' },
  { name: 'b', rank: 0, role: 'd0' }, { name: 'anchor', rank: 0, role: 'anchor' }, { name: 'gate', rank: 0, gateway: {} },
];
const world = { nodes, down: [[1, 4, 3], [2], [], [], []] };
assert.deepEqual(worldTops(world), [0]);
const r = mapAnatomy(world);
assert.equal(r.places, 3);
assert.deepEqual(r.folders.map(f => f.folder), ['(no namespace)', 'G', 'H']);
assert.equal(mapAnatomy(world, [1]).places, 2);
assert.equal(mapAnatomy({ nodes: [{ name: 'x', role: 'anchor' }], down: [[]] }), null);
assert.match(anatomyNote(null, 'map'), /Inside this map only/);
assert.match(anatomyNote({ source: 'rh' }, 'world'), /Exact/);
const made = [];
const doc = { createElement: tag => {
  const el = { tag, children: [], append(...c) { this.children.push(...c); }, set textContent(t) { this.text = t; },
    createTHead() { const row = { insertRow: () => el }; return row; },
    createTBody() { return { insertRow: () => ({ insertCell: () => ({}) }) }; } };
  made.push(el); return el; } };
anatomyView(doc, r, 'note');
anatomyView(doc, null);
assert.ok(made.some(el => el.tag === 'table'));
console.log('map anatomy ok');
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", runner, str(ROOT)], capture_output=True, text=True,
                              encoding="utf-8", timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("map anatomy ok", proc.stdout)


if __name__ == "__main__":
    unittest.main()
