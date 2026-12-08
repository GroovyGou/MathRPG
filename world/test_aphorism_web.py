"""The aphorism lab in the browser (web/play/aphorism/) gives the same numbers as world/aphorism_spec.py.

    py -3 -m unittest world.test_aphorism_web

Toy specs always run; the Mathlib part runs when rank/aphorism-web/ exists (py -3 -I world/aphorism_pack.py).
"""
from __future__ import annotations

import copy
import importlib.util
import json
import math
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("aphorism_spec", ROOT / "world/aphorism_spec.py")
aspec = importlib.util.module_from_spec(_spec)
sys.modules["aphorism_spec"] = aspec
_spec.loader.exec_module(aspec)
NODE = shutil.which("node")
EXAMPLES = ROOT / "aphorisms" / "examples"
PACK = ROOT / "rank" / "aphorism-web"

TOY = {
    "name": "parity toy",
    "places": {
        "t": ["a", "b", "g"],
        "a": {"uses": ["c", "f"], "folder": "Alg.A", "logic": "Π2", "hidden": 1},
        "b": {"uses": ["c", "d"], "folder": "Alg.B", "logic": "Σ1", "higher": True},
        "g": {"uses": ["d", "h"], "folder": "Top", "axioms": ["propext"]},
        "c": {"uses": ["e"], "axioms": ["Classical.choice"], "logic": "0"},
        "d": {"folder": "Alg", "uses": ["e"]},
        "f": {"uses": ["e"], "axioms": ["sorryAx"]},
        "h": {"uses": ["e"], "axioms": ["Quot.sound"], "logic": "Π1"},
        "s": {"uses": ["a", "g"]},
    },
}

MEASURES = ["rank", "rank_in_view", "closure", "uses", "used_by", "distance", "on_chain", "near_chain", "choice",
            "propext", "quot", "other", "folder:Alg", "name:a", "logic_n", "sigma", "hidden", "higher"]


def toy_specs() -> list[dict]:
    specs = []
    frames = {"cut": ["all", 1, 2], "tie": ["small", "large"]}
    for x in MEASURES:
        specs.append({"text": f"mean {x}", "model": TOY, "statistic": "mean", "x": x, "threshold": 0.5, "frames": frames})
        specs.append({"text": f"share {x}", "model": TOY, "statistic": "share", "x": x, "threshold": 0.4,
                      "frames": frames, "verdict": "interval"})
        specs.append({"text": f"rho {x}", "model": TOY, "statistic": "spearman", "x": x, "y": "rank", "threshold": 0.2,
                      "frames": frames, "verdict": "interval", "confidence": 0.9})
    specs.append({"text": "versus", "model": TOY, "statistic": "mean", "x": "closure", "among": "folder:Alg",
                  "versus": "near_chain", "threshold": 0.0, "verdict": "interval", "frames": frames})
    specs.append({"text": "share at least", "model": TOY, "statistic": "share", "x": "uses", "at_least": 2,
                  "among": "on_chain", "versus": "choice", "threshold": 0.1, "frames": frames})
    specs.append({"text": "whole", "model": TOY, "contexts": "whole", "statistic": "spearman", "x": "distance",
                  "y": "rank", "threshold": 0.0, "frames": {"tie": ["small", "large"]}})
    specs.append({"text": "worlds subset", "model": dict(TOY, worlds={"one": "a", "two": "t", "three": "g"}),
                  "worlds": ["two", "one"], "statistic": "mean", "x": "rank_in_view", "threshold": 1.0})
    specs.append({"text": "translations whole", "model": TOY, "kind": "translations", "contexts": "whole",
                  "measures": ["rank", "closure", "uses", "used_by"]})
    specs.append({"text": "translations worlds", "kind": "translations",
                  "model": dict(TOY, worlds={"w1": "a", "w2": "b", "w3": "g", "w4": "t", "w5": "s"}),
                  "measures": ["rank", "closure", "distance", "on_chain"], "frames": {"cut": [2]}})
    specs.append({"text": "bad", "model": TOY, "statistic": "mean", "threshold": 1})
    for f in sorted(EXAMPLES.glob("*.toml")):
        spec = tomllib.loads(f.read_text(encoding="utf-8"))
        if "text" not in spec:
            continue
        model = spec.get("model", "mathlib")
        if model == "mathlib":
            continue
        if isinstance(model, str):
            data = tomllib.loads((f.parent / model).read_text(encoding="utf-8"))
            data.setdefault("name", Path(model).name)
            spec["model"] = data
        specs.append(spec)
    return specs


def mathlib_specs(worlds: list[str]) -> list[dict]:
    base = {"model": "mathlib", "worlds": worlds}
    frames = {"cut": ["all", 3], "tie": ["small", "large"]}
    return [
        dict(base, text="rank in view", statistic="spearman", x="rank_in_view", y="rank", threshold=0.8, frames=frames),
        dict(base, text="closure", statistic="spearman", x="closure", y="rank", threshold=0.5, verdict="interval"),
        dict(base, text="chain", statistic="share", x="near_chain", threshold=0.3, frames=frames),
        dict(base, text="choice", statistic="share", x="choice", among="folder:Mathlib.Analysis",
             versus="folder:Mathlib.Algebra", threshold=0.0, verdict="interval"),
        dict(base, text="used by", statistic="mean", x="used_by", threshold=2.0, verdict="interval", frames=frames),
        dict(base, text="logic", statistic="spearman", x="logic_n", y="rank", threshold=0.1),
        dict(base, text="names", statistic="share", x="name:add", threshold=0.05),
        dict(base, text="translations", kind="translations", measures=["rank", "closure", "uses", "distance"]),
    ]


def py_run(spec: dict, model) -> dict:
    try:
        r = aspec.run(copy.deepcopy(spec), model)
    except aspec.SpecError as e:
        return {"error": str(e)}
    r.pop("seconds", None)
    return r


def close(a, b, path="") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        if set(a) != set(b):
            return [f"{path}: keys {sorted(set(a) ^ set(b))}"]
        for k in a:
            out += close(a[k], b[k], f"{path}.{k}")
        return out
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} != {len(b)}"]
        out = []
        for k, (x, y) in enumerate(zip(a, b)):
            out += close(x, y, f"{path}[{k}]")
        return out
    if isinstance(a, bool) or isinstance(b, bool):
        return [] if a == b else [f"{path}: {a!r} != {b!r}"]
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if math.isnan(a) and math.isnan(b):
            return []
        return [] if a == b or abs(a - b) <= 1e-9 else [f"{path}: {a!r} != {b!r}"]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


def node(payload: dict) -> dict:
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "in.json"
        f.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        p = subprocess.run([NODE, str(ROOT / "world" / "aphorism_web_harness.mjs"), str(f)], capture_output=True,
                           text=True, encoding="utf-8", timeout=1800)
    if p.returncode:
        raise AssertionError(p.stderr[-3000:])
    return json.loads(p.stdout)


def py_judge(r: dict, spec: dict, target: str) -> bool:
    if spec.get("kind") == "translations":
        t = r["translations"]
        return t["disagreeing_pairs"] > 0 if target == "disagree" else t["pairs"] > 0 and t["disagreeing_pairs"] == 0
    th, ref = spec["threshold"], r["reference_frame"]
    st = lambda v: None if v is None else ("holds" if v >= th else "fails")
    ctx = r["per_context"]
    if target == "fails":
        return any(st(v[ref]) == "fails" for v in ctx.values())
    if target == "holds":
        return all(st(x) == "holds" for v in ctx.values() for x in v.values())
    return any({"holds", "fails"} <= {st(x) for x in v.values()} for v in ctx.values())


def comparable(r: dict) -> dict:
    r = json.loads(json.dumps(r, ensure_ascii=False))
    if "error" not in r:
        r["spec"] = None
        r["model"].pop("label", None)
    return r


@unittest.skipUnless(NODE, "node is not installed")
class Parity(unittest.TestCase):
    def test_toml_parser_reads_every_example(self):
        texts = {f.name: f.read_text(encoding="utf-8") for f in sorted(EXAMPLES.glob("*.toml"))}
        texts["inline.toml"] = ('a = "x\\ty"  # c\nb = [1, 2.5,\n  -3, ]\n[t.u]\nc = { d = true, e = [\'f\'] }\n'
                                '"q k" = 1_000\n')
        got = node({"toml": texts})["toml"]
        for name, text in texts.items():
            self.assertEqual(got[name], tomllib.loads(text), name)

    def test_toy_specs_match(self):
        specs = toy_specs()
        got = node({"toy": specs})["toy"]
        self.assertEqual(len(got), len(specs))
        for spec, js in zip(specs, got):
            try:
                model = aspec.toy_model(copy.deepcopy(spec["model"]), spec["model"].get("name", "inline toy model"))
                py = py_run(spec, model)
            except aspec.SpecError as e:
                py = {"error": str(e)}
            if "error" in py or "error" in js:
                self.assertEqual("error" in py, "error" in js, f"{spec['text']}: {py} / {js}")
                continue
            problems = close(comparable(py), comparable(js))
            self.assertEqual(problems, [], spec["text"])

    def test_model_search_finds_models_python_confirms(self):
        rho = {"text": "Deeper results stand on more.", "statistic": "spearman", "x": "closure", "y": "rank",
               "threshold": 0.95}
        choice = {"text": "Most places rest on choice.", "statistic": "share", "x": "choice", "threshold": 0.5}
        frame = {"text": "The chain is the spine.", "statistic": "share", "x": "on_chain", "threshold": 0.5,
                 "frames": {"tie": ["small", "large"], "cut": ["all", 1]}}
        transl = {"text": "Deeper.", "kind": "translations", "contexts": "whole", "measures": ["rank", "closure", "uses"]}
        impossible = {"text": "Rank is at least zero.", "statistic": "mean", "x": "rank", "threshold": -1}
        strict = dict(rho, threshold=0.999)
        jobs = [
            {"spec": strict, "options": {"target": "fails", "maxPlaces": 5}},
            {"spec": rho, "options": {"target": "holds", "maxPlaces": 5}},
            {"spec": choice, "options": {"target": "holds", "maxPlaces": 4}},
            {"spec": frame, "options": {"target": "frame", "maxPlaces": 6}},
            {"spec": transl, "options": {"target": "disagree", "maxPlaces": 5}},
            {"spec": impossible, "options": {"target": "fails", "maxPlaces": 4}},
            {"spec": strict, "mode": "mutations", "start": TOY, "options": {"target": "fails", "budget": 3000, "seed": 7}},
            {"spec": rho, "options": {"target": "fails", "maxPlaces": 5}},
        ]
        got = node({"search": jobs})["search"]
        targets = [job["options"]["target"] for job in jobs]
        for job, res, target in zip(jobs[:5] + jobs[6:7], got[:5] + got[6:7], targets[:5] + targets[6:7]):
            self.assertIsNotNone(res["found"], job)
            spec = dict(job["spec"], model=res["found"])
            model = aspec.toy_model(copy.deepcopy(res["found"]), "found")
            r = aspec.run(copy.deepcopy(spec), model)
            self.assertTrue(py_judge(r, spec, target), (target, res["found"], r.get("per_context")))
        self.assertIsNone(got[5]["found"])
        self.assertEqual([c["places"] for c in got[5]["covered"]], [2, 3, 4])
        self.assertEqual(got[0]["places"], 5)
        self.assertIsNone(got[7]["found"])
        self.assertEqual([c["models"] for c in got[7]["covered"]], [2, 8, 64, 1024])

    def test_lab_screen_helpers(self):
        p = subprocess.run([NODE, str(ROOT / "world" / "aphorism_lab_ui_check.mjs")], capture_output=True, text=True,
                           encoding="utf-8", timeout=600)
        self.assertEqual(p.returncode, 0, p.stderr[-3000:])
        self.assertIn("helpers passed", p.stdout)
        shown = json.loads(p.stdout.splitlines()[-2])
        tool = importlib.util.spec_from_file_location("aphorism_proof_tool", ROOT / "world/aphorism_proof.py")
        proof = importlib.util.module_from_spec(tool)
        tool.loader.exec_module(proof)
        self.assertEqual(sorted(shown["closers"]), sorted(proof.CLOSERS))
        server = (ROOT / "server" / "play.py").read_text(encoding="utf-8")
        for key, value in (("checkpoints", shown["limits"]["checkpoints"]), ("closers", shown["limits"]["closers"]),
                           ("budgets", shown["limits"]["budgets"]), ("max_budget", shown["limits"]["maxBudget"])):
            self.assertRegex(server, rf'"{key}": {value:_}'.replace("_000", "(_?)000"))

    @unittest.skipUnless((PACK / "meta.json").exists(), "no aphorism pack: py -3 -I world/aphorism_pack.py")
    def test_mathlib_worlds_match(self):
        model = aspec.MathlibModel(ROOT, lite_only=True)
        sizes = sorted((len(aspec.view_of(model, top, None, False)), w) for w, top in model.worlds.items())
        worlds = [w for _, w in sizes[:6]] + [sizes[len(sizes) // 2][1]]
        specs = mathlib_specs(worlds)
        got = node({"mathlib": specs})["mathlib"]
        for spec, js in zip(specs, got):
            py = py_run(spec, model)
            self.assertNotIn("error", py, spec["text"])
            self.assertNotIn("error", js, spec["text"])
            self.assertEqual(close(comparable(py), comparable(js)), [], spec["text"])


if __name__ == "__main__":
    unittest.main()
