"""Tests for the binding language checks (binding-language.md V1-V6) and the laws. Standard library only.

    py -3 world/test_world.py
"""
import copy
import importlib.util
import json
import tomllib
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "world" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


world, encounter, rank = load("world"), load("encounter"), load("rank")
ENV = json.loads((ROOT / "ivt-cone.json").read_text(encoding="utf-8"))
BINDING = tomllib.loads((ROOT / "world" / "ivt.binding.toml").read_text(encoding="utf-8"))
PINS = world.lock(ENV, BINDING)


class Bindings(unittest.TestCase):
    def refused(self, binding, pins=PINS, env=ENV):
        return world.check_binding(env, binding, pins)

    def test_the_ivt_binding_passes_with_its_lock(self):
        self.assertEqual(self.refused(BINDING), [])

    def test_the_committed_lock_matches(self):
        committed = json.loads((ROOT / "world" / "ivt.binding.lock.json").read_text(encoding="utf-8"))
        self.assertEqual(committed, PINS)

    def test_v1_unknown_keys(self):
        b = copy.deepcopy(BINDING); b["proof"] = "trust me"
        self.assertIn("V1: unknown key 'proof'", self.refused(b))
        b = copy.deepcopy(BINDING); b["road"][0]["statement"] = "something else"
        self.assertIn("V1: unknown key 'road.statement'", self.refused(b))
        b = copy.deepcopy(BINDING); b["binding"] = 2
        self.assertIn("V1: unknown binding language version", self.refused(b))

    def test_v2_unknown_name_and_missing_lock(self):
        b = copy.deepcopy(BINDING); b["condition"][0]["lean"] = "Nat.riemann"
        self.assertTrue(any(p.startswith("V2: Nat.riemann") for p in self.refused(b)))
        self.assertTrue(any("no lock file" in p for p in self.refused(BINDING, pins=None)))

    def test_v2_changed_declaration_breaks_the_lock(self):
        env = copy.deepcopy(ENV)
        decl = next(d for d in env["declarations"] if d["name"] == "isPreconnected_Icc")
        decl["statement"] = decl["statement"] + " ∧ True"
        problems = self.refused(BINDING, env=env)
        self.assertIn("V2: isPreconnected_Icc changed since it was locked (or is not locked)", problems)

    def test_v3_road_must_be_a_direct_dependency(self):
        b = copy.deepcopy(BINDING)
        deep = next(d["name"] for d in ENV["declarations"] if d["distance"] == 2)
        b["road"].append({"lean": deep, "role": "a shortcut"})
        self.assertTrue(any(p.startswith(f"V3: road {deep}") for p in self.refused(b, pins=world.lock(ENV, b))))

    def test_v4_scenery_has_no_anchor(self):
        b = copy.deepcopy(BINDING); b["scenery"].append({"label": "a statue", "lean": "isPreconnected_Icc"})
        self.assertIn("V4: scenery may not name a declaration", self.refused(b))

    def test_v5_and_v6(self):
        b = copy.deepcopy(BINDING); b["root"] = "isPreconnected_Icc"
        self.assertIn("V5: binding root is not the cone's root", self.refused(b, pins=world.lock(ENV, b)))
        b = copy.deepcopy(BINDING); b["road"].append(dict(b["road"][0]))
        self.assertIn("V6: a road is named twice", self.refused(b))

    def test_binding_never_changes_the_decoded_environment(self):
        # soundness, by test: override adds attributes only, so r(ι_β(E)) = r(ι₀(E)) = E
        self.assertEqual(world.normal(world.decode(world.encode(ENV))), world.normal(ENV))


class Encounters(unittest.TestCase):
    def test_encounter_bindings_and_l6_samples(self):
        spec = encounter.load()
        self.assertEqual(encounter.check_bindings(spec), [])
        self.assertEqual(encounter.self_test(spec), [])

    def test_encounter_unknown_key(self):
        spec = copy.deepcopy(encounter.load()); spec["encounter"][0]["verified"] = True
        self.assertTrue(any("encounter.verified" in p for p in encounter.check_bindings(spec)))


class BasicTheoremsPack1(unittest.TestCase):
    """MR-0020: each certified strategy wins on the engine's sample schedule; the sum is the ε/2 split."""
    SAMPLES = [Fraction(1, 10 ** k) * m for k in range(0, 7) for m in (1, 3, 7)] + [Fraction(5), Fraction(100)]

    def wins(self, enc_id):
        enc = next(e for e in encounter.load()["encounter"] if e["id"] == enc_id)
        self.assertEqual(enc["certified"]["side"], "Prover")
        strategy = encounter.STRATEGIES[enc["certified"]["strategy"]]["delta"]
        schedule = encounter.REFUTER_SCHEDULE + self.SAMPLES
        for eps in schedule:
            delta = strategy(eps)
            self.assertGreater(delta, 0)
            self.assertIsNone(encounter.search_breach(enc, eps, delta), f"{enc_id} at ε = {eps}")

    def test_constant_wins(self):
        self.wins("constant")

    def test_identity_wins(self):
        self.wins("identity")

    def test_linear_wins(self):
        self.wins("linear")

    def test_sum_wins(self):
        self.wins("sum")

    def test_product_wins(self):
        self.wins("product")

    def test_sum_is_the_min_of_the_allies_at_half_eps(self):
        for eps in encounter.REFUTER_SCHEDULE + self.SAMPLES:
            self.assertEqual(encounter.sum_delta(eps),
                             min(encounter.square_delta(eps / 2), encounter.linear_delta(eps / 2)))
        self.assertEqual(encounter.sum_delta(Fraction(1, 10)), Fraction(1, 100))   # ε/10 < ε/6 < 1
        self.assertEqual(encounter.sum_delta(Fraction(100)), Fraction(1))         # the Gate's cap of 1

    def test_lean_sum_strategy_calls_the_allies(self):
        lean = (ROOT / "MathRPGLean" / "EpsDelta.lean").read_text(encoding="utf-8")
        self.assertIn("def sumDelta (ε : ℝ) : ℝ := min (squareDelta (ε / 2)) (linearDelta (ε / 2))", lean)
        self.assertNotIn("sorry", lean)


class MathematicalRank(unittest.TestCase):
    M = rank.math_rank(ENV)

    def test_roles(self):
        roles = self.M["roles"]
        for name, expected in [("propext", "ground"), ("Eq.mpr", "ground"), ("congrArg", "ground"),
                               ("instDistribLatticeOfLinearOrder", "plumbing"), ("LE.le", "plumbing"), ("Membership.mem", "plumbing"),
                               ("PartialOrder.toPreorder", "plumbing"), ("Lattice.inf", "member"), ("LinearOrder.mk", "member"),
                               ("ContinuousOn", "place"), ("isPreconnected_Icc", "place"), ("intermediate_value_Icc", "place")]:
            self.assertEqual(roles[name], expected, name)

    def test_folding_lowers_the_rank(self):
        self.assertLess(self.M["rank"][ENV["root"]], rank.raw_rank(ENV))

    def test_chain_is_a_path_of_places(self):
        chain = self.M["chain"]
        self.assertEqual(chain[0], ENV["root"])
        self.assertEqual(len(chain) - 1, self.M["rank"][ENV["root"]])
        for a, b in zip(chain, chain[1:]):
            self.assertIn(b, self.M["edges"][a])
            self.assertEqual(self.M["roles"][b], "place")

    def test_rank_respects_every_edge(self):
        for a, below in self.M["edges"].items():
            for b in below:
                if a not in rank_cycle_mates(self.M, b):
                    self.assertGreater(self.M["rank"][a], self.M["rank"][b], f"{a} -> {b}")


class MathlibDataHeads(unittest.TestCase):
    """Rule v2 (28.11.2026, rank/RULES.md): Mathlib's own names under List, Option, PUnit, Unit, Array and Char are
    places, as in MathRank.lean; the core library's stay ground; without the Mathlib table rule v1 is kept."""
    ENV = {"root": "gauss", "declarations": [
        {"name": "gauss", "kind": "theorem", "depsInCone": ["Char.card_pow_card", "List.map"]},
        {"name": "Char.card_pow_card", "kind": "theorem", "depsInCone": ["List.Perm"]},
        {"name": "List.Perm", "kind": "inductive", "depsInCone": []},
        {"name": "List.map", "kind": "definition", "depsInCone": []},
        {"name": "Char", "kind": "structure", "depsInCone": []}]}

    def run_with(self, tables):
        saved = rank.MATHLIB_PLACE_TABLES
        rank.MATHLIB_PLACE_TABLES = tables
        rank.reset_mathlib_data_places()
        try:
            return rank.math_rank(copy.deepcopy(self.ENV))
        finally:
            rank.MATHLIB_PLACE_TABLES = saved
            rank.reset_mathlib_data_places()

    def test_with_the_table_mathlib_names_are_places(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            table = Path(tmp) / "mathlib.tsv"
            table.write_text("Char.card_pow_card\t2\tList.Perm\nList.Perm\t1\t\nNat.Prime\t3\t\n", encoding="utf-8")
            m = self.run_with([Path(tmp) / "missing.tsv", table])
        self.assertEqual(m["roles"]["Char.card_pow_card"], "place")
        self.assertEqual(m["roles"]["List.Perm"], "place")
        self.assertEqual(m["roles"]["List.map"], "ground")       # the core library's own List
        self.assertEqual(m["roles"]["Char"], "ground")           # logic name
        self.assertEqual(m["rank"]["gauss"], 2)
        self.assertEqual(m["chain"], ["gauss", "Char.card_pow_card", "List.Perm"])

    def test_without_the_table_rule_v1_is_kept(self):
        m = self.run_with([ROOT / "rank" / "no-such-table.tsv"])
        for name in ("Char.card_pow_card", "List.Perm", "List.map"):
            self.assertEqual(m["roles"][name], "ground", name)
        self.assertEqual(m["rank"]["gauss"], 0)

    def test_committed_list_matches_the_table(self):
        listed = (ROOT / "rank" / "mathlib-data-places.txt").read_text(encoding="utf-8").split()
        self.assertEqual(listed, sorted(set(listed)))
        self.assertIn("Char.card_pow_card", listed)
        table = ROOT / "rank" / "mathlib.tsv"
        if not table.is_file():
            self.skipTest("rank/mathlib.tsv is generated locally (MathRankAll.lean)")
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.txt"
            rank.write_data_places(table, out)
            self.assertEqual(out.read_text(encoding="utf-8").split(), listed)

    def test_heads_match_mathrank_lean(self):
        for f in ("MathRank.lean", "MathRankAll.lean"):
            lean = (ROOT / f).read_text(encoding="utf-8")
            line = next(l for l in lean.splitlines() if l.startswith("def mathlibDataHeads"))
            heads = set(line.split(":=", 1)[1].strip(" []").replace('"', "").replace(" ", "").split(","))
            self.assertEqual(heads, rank.MATHLIB_DATA_HEADS, f)


class ReviewFixes(unittest.TestCase):
    """Findings of the 21.11 review, pinned."""

    def test_l5_catches_a_tampered_world(self):
        w = world.encode(ENV)
        eid = next(iter(w["entities"]))
        w["entities"][eid]["anchor"]["statement"] += " ∧ True"
        self.assertTrue(any(p.startswith("L5") for p in world.check(ENV, w)))

    def test_l4_catches_anchored_scenery(self):
        w = world.encode(ENV)
        w["scenery"].append({"id": "s:x", "sort": "Scenery", "anchor": {"name": "x"}})
        self.assertIn("L4: scenery carries an anchor", world.check(ENV, w))

    def test_bad_environments_are_reported_not_crashed(self):
        env = copy.deepcopy(ENV); env["declarations"][0]["depsInCone"].append("No.such.name")
        self.assertTrue(world.check(env)[0].startswith("E:"))
        env = copy.deepcopy(ENV); env["root"] = "No.such.root"
        self.assertTrue(world.check(env)[0].startswith("E:"))
        self.assertEqual(world.check({"root": "x", "declarations": []}), ["E: the environment has no declarations"])

    def test_v7_encounter_must_play_the_lean_claim(self):
        spec = copy.deepcopy(encounter.load()); spec["encounter"][0]["L"] = "4.00000001"
        self.assertTrue(any(p.startswith("V7") for p in encounter.check_bindings(spec)))
        spec = copy.deepcopy(encounter.load()); spec["encounter"][1]["x0"] = "1"
        self.assertTrue(any(p.startswith("V7") for p in encounter.check_bindings(spec)))

    def test_rank_root_not_a_place_is_a_clear_error(self):
        env = json.loads((ROOT / "landmarks" / "rat_denumerable.json").read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            rank.math_rank(env)


def rank_cycle_mates(m, name):
    for c in m["cycles"]:
        if name in c:
            return set(c)
    return {name}


if __name__ == "__main__":
    unittest.main()
