"""Check the data produced by web/build.py (standard library only)."""
import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "world" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def setUpModule():
    global DATA, ENTITIES, RANKS, ROLES
    source = (ROOT / "web" / "data.js").read_text(encoding="utf-8")
    DATA = json.loads(source.split("window.MATHRPG = ", 1)[1].strip().removesuffix(";"))
    ENTITIES = {entity["name"]: entity for entity in DATA["entities"]}
    RANKS = load("numbering").read_ranks(ROOT / "rank" / "ivt-world.tsv")
    export = json.loads((ROOT / "ivt-cone.json").read_text(encoding="utf-8"))
    ROLES = load("rank").roles_of({decl["name"]: decl for decl in export["declarations"]})


class WebData(unittest.TestCase):
    def test_every_entity_has_grammar_fields(self):
        self.assertEqual(ENTITIES.keys(), ROLES.keys())
        for entity in DATA["entities"]:
            with self.subTest(entity=entity["name"]):
                self.assertTrue({"rank", "number", "kind", "role"} <= entity.keys())
                self.assertIn(entity["kind"], {"Definition", "Lemma", "Proposition", "Theorem", "Axiom"})
                if entity["role"] == "place":
                    self.assertEqual(entity["rank"], RANKS[entity["name"]])
                    self.assertRegex(entity["number"], rf'^{entity["rank"]}\.[1-9][0-9]*$')
                else:
                    self.assertIsNone(entity["rank"])
                    self.assertIsNone(entity["number"])

    def test_places_use_unique_shared_numbers(self):
        numbers = {entity["name"]: entity["number"] for entity in DATA["entities"] if entity["role"] == "place"}
        self.assertEqual(len(numbers), len(set(numbers.values())))
        self.assertEqual(numbers, load("numbering").numbers(numbers.keys(), RANKS))

    def test_the_summit_is_theorem_39_1(self):
        root = ENTITIES[DATA["root"]]
        self.assertEqual((root["kind"], root["number"], root["rank"], root["role"]),
                         ("Theorem", "39.1", 39, "place"))
        self.assertEqual(ENTITIES["isPreconnected_Icc"]["kind"], "Lemma")
        self.assertEqual(ENTITIES["isPreconnected_closed_iff"]["kind"], "Proposition")
        self.assertEqual(ENTITIES["ContinuousOn"]["kind"], "Definition")

    def test_roles_and_roads_keep_non_places_off_map(self):
        for name, (role, owner) in ROLES.items():
            with self.subTest(entity=name):
                entity = ENTITIES[name]
                self.assertEqual((entity["role"], entity["owner"]), (role, owner))
                if role != "place":
                    self.assertFalse(entity["standsOn"])
                for dep in entity["standsOn"]:
                    self.assertEqual(ENTITIES[dep]["role"], "place")
                    self.assertLess(ENTITIES[dep]["rank"], entity["rank"])

    def test_build_refuses_to_write_without_true_ranks(self):
        build = load_build()
        with mock.patch.object(Path, "is_file", return_value=False), \
             mock.patch.object(Path, "write_text") as write, redirect_stdout(io.StringIO()) as out:
            self.assertEqual(build.main(["--no-trust"]), 1)
        write.assert_not_called()
        self.assertIn("rank/ivt-world.tsv is missing", out.getvalue())


def load_build():
    spec = importlib.util.spec_from_file_location("web_build", ROOT / "web" / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TrustLedger(unittest.TestCase):
    """web/build.py applies the trust ledger (MR-0015). data.js is captured, never rewritten by the test."""

    def run_build(self, argv):
        writes = {}

        def capture(path, text, *args, **kwargs):
            writes[Path(path)] = text
            return len(text)
        build = load_build()
        with mock.patch("pathlib.Path.write_text", autospec=True, side_effect=capture), \
             redirect_stdout(io.StringIO()) as out:
            rc = build.main(argv)
        return rc, writes, out.getvalue()

    def test_data_js_carries_assumed_and_ledger(self):
        root, clean = DATA["root"], "ContinuousOn"
        with tempfile.TemporaryDirectory() as tmp:
            trust = Path(tmp) / "ivt-trust.json"
            trust.write_text(json.dumps({"world": "ivt", "assumed": 1, "land": 0, "kernel": {"not rechecked": 2},
                                         "ledger": {
                                             root: {"kernel": "not rechecked", "assumed": True, "first_assumption": clean,
                                                    "steps": 3, "reason": "stands on ContinuousOn (3 steps down), which rests on sorry"},
                                             clean: {"kernel": "not rechecked", "assumed": False, "axioms": [],
                                                     "reason": "no axioms"}}}), encoding="utf-8")
            rc, writes, out = self.run_build(["--trust", str(trust)])
        self.assertEqual(rc, 0, out)
        text = writes[ROOT / "web" / "data.js"]
        data = json.loads(text.split("window.MATHRPG = ", 1)[1].strip().removesuffix(";"))
        by = {e["name"]: e for e in data["entities"]}
        self.assertIs(by[root]["assumed"], True)
        self.assertEqual(by[root]["ledger"]["first_assumption"], clean)
        self.assertNotIn("assumed", by[clean])
        self.assertEqual(by[clean]["ledger"], {"kernel": "not rechecked", "axioms": [], "reason": "no axioms"})
        self.assertEqual(sum("ledger" in e for e in data["entities"]), 2)
        self.assertEqual((data["trust"]["world"], data["trust"]["annotated"], data["trust"]["assumed_entities"]),
                         ("ivt", 2, 1))
        self.assertIn("2 entities annotated, 1 assumed", out)
        # nothing else changed: without the two fields the entities are those of the committed data.js
        for e in data["entities"]:
            e.pop("ledger", None)
            e.pop("assumed", None)
        self.assertEqual(data["entities"], DATA["entities"])

    def test_missing_ledger_refused_and_no_trust(self):
        rc, writes, out = self.run_build(["--trust", str(ROOT / "rank" / "no-such-trust.json")])
        self.assertEqual((rc, writes), (1, {}))
        self.assertIn("trust ledger", out)
        rc, writes, out = self.run_build(["--no-trust"])
        self.assertEqual(rc, 0, out)
        data = json.loads(writes[ROOT / "web" / "data.js"].split("window.MATHRPG = ", 1)[1].strip().removesuffix(";"))
        self.assertIsNone(data["trust"])
        self.assertFalse(any("ledger" in e or "assumed" in e for e in data["entities"]))


if __name__ == "__main__":
    unittest.main()
