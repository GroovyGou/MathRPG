import importlib.util
import json
import unittest
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("meme_lab", ROOT / "world/meme_lab.py")
meme = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(meme)


class Toy:
    """CSR like gateways.Graph. t stands on a and b; a on c; b on c and d; c on e."""
    def __init__(self):
        self.names = ["t", "a", "b", "c", "d", "e"]
        self.id = {n: i for i, n in enumerate(self.names)}
        self.rank = [3, 2, 2, 1, 0, 0]
        down = {0: [1, 2], 1: [3], 2: [3, 4], 3: [5], 4: [], 5: []}
        self.start, self.targets = array("q"), array("i")
        for i in range(6):
            self.start.append(len(self.targets))
            self.targets.extend(down[i])
        self.start.append(len(self.targets))
        self.edges = len(self.targets)


class Helpers(unittest.TestCase):
    def test_up_set_is_every_place_whose_closure_holds_a_seed(self):
        g = Toy()
        users = meme.Users(g)
        self.assertEqual(sorted(users.up(3)), [1, 2])
        self.assertEqual(list(meme.up_set(users, 6, [5])), [1, 1, 1, 1, 0, 1])      # all but d stand on e
        self.assertEqual(list(meme.up_set(users, 6, [4])), [1, 0, 1, 0, 1, 0])
        self.assertEqual(list(meme.up_set(users, 6, [1, 4])), [1, 1, 1, 0, 1, 0])

    def test_share_skips_unlisted_and_other_kinds(self):
        kinds = ["theorem", "def", "theorem", "theorem"]
        hit = [True, False, None, False].__getitem__
        self.assertEqual(meme.share(range(4), hit, kinds, None), round(1 / 3, 4))
        self.assertEqual(meme.share(range(4), hit, kinds, "theorem"), 0.5)
        self.assertIsNone(meme.share(range(4), lambda i: None, kinds, None))

    def test_labels(self):
        def s(inv, univ):
            return {"contexts": 1, "invariance": inv, "universality": univ}
        self.assertEqual(meme.label(s(1.0, 1.0), s(1.0, 1.0), True), "invariant")
        self.assertEqual(meme.label(s(0.0, 0.0), s(1.0, 1.0), True), "frame")
        self.assertEqual(meme.label(s(1.0, 0.0), s(1.0, 1.0), True), "exaggerated but the direction is right")
        self.assertEqual(meme.label(s(1.0, 0.0), s(1.0, 0.0), False), "refuted")
        self.assertEqual(meme.label(s(1.0, 0.0), None, None), "refuted")              # an equation has no direction
        self.assertEqual(meme.label(s(None, None), None, None), "not measurable")

    def test_memes_follow_the_owner_rules(self):
        ids = [m["id"] for m in meme.MEMES]
        self.assertEqual(len(ids), len(set(ids)))
        measurable = [m for m in meme.MEMES if m["kind"] != "not measurable"]
        self.assertTrue(4 <= len(measurable) <= 6)
        for m in meme.MEMES:
            self.assertLessEqual(len(m["text"].split()), 12, m["id"])
            if m["kind"] == "not measurable":
                self.assertTrue(m["why"], m["id"])
            else:
                self.assertGreaterEqual(len(m["translations"]), 2, m["id"])       # the clear/vague test
                self.assertTrue(m["reference"], m["id"])
            for word in ("realm", "dominion", "land share", "scaffold"):
                self.assertNotIn(word, json.dumps(m).lower())


class Harder(unittest.TestCase):
    def test_auc_counts_ties_half(self):
        self.assertEqual(meme.auc([3, 4], [1, 2]), 1.0)
        self.assertEqual(meme.auc([1], [1]), 0.5)
        self.assertEqual(meme.auc([1, 2], [2, 3]), 0.125)
        self.assertIsNone(meme.auc([], [1]))

    def test_deepest_keeps_ties_and_beats_pool_leaves_itself_out(self):
        rank = [5, 4, 4, 1, 0]
        self.assertEqual(meme.deepest(range(5), rank, 0.2), [0])
        self.assertEqual(meme.deepest(range(5), rank, 0.4), [0, 1, 2])          # 4 ties with the second
        pool = sorted(rank)
        self.assertEqual(meme.beats_pool(0, rank.__getitem__, pool), 1.0)
        self.assertEqual(meme.beats_pool(1, rank.__getitem__, pool), (2 + 0.5) / 4)

    def test_translations_that_disagree_make_a_vague_claim(self):
        self.assertEqual(meme.combine(["invariant", "invariant"]), "invariant")
        self.assertEqual(meme.combine(["invariant", "refuted"]), "depends on the translation")
        lab = meme._module(ROOT / "world/aphorism_lab.py", "aphorism_lab_t")
        self.assertEqual(meme.judge({"a": 0.95, "b": 0.97}, "a", lab)["label"], "invariant")
        self.assertEqual(meme.judge({"a": 0.6, "b": 0.3}, "a", lab)["label"], "exaggerated but the direction is right")
        self.assertEqual(meme.judge({"a": 0.6, "b": 0.3}, "b", lab)["label"], "refuted")
        self.assertEqual(meme.judge({"a": 0.95, "b": 0.3}, "a", lab)["label"], "frame")
        # a yes/no literal translation with its own direction ("far more" = twice, "more" = more)
        self.assertEqual(meme.judge({"a": 0.0}, "a", lab, {"a": 1.0})["label"], "exaggerated but the direction is right")

    def test_harder_claims_follow_the_rules(self):
        ids = [h["id"] for h in meme.HARDER]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(5 <= len(ids) <= 7)
        self.assertFalse(set(ids) & {m["id"] for m in meme.MEMES})
        for h in meme.HARDER:
            self.assertLessEqual(len(h["text"].split()), 12, h["id"])
            self.assertGreaterEqual(len(h["translations"]), 2, h["id"])
            self.assertEqual(set(h["references"]), set(h["translations"]), h["id"])
            tid, frame = h["reference"].split(": ", 1)
            self.assertEqual(h["references"][tid], frame, h["id"])
            for word in ("realm", "dominion", "land share", "scaffold"):
                self.assertNotIn(word, json.dumps(h).lower())


class Results(unittest.TestCase):
    def test_committed_results(self):
        path = ROOT / "rank/meme-lab.json"
        if not path.exists():
            self.skipTest("rank/meme-lab.json not written yet")
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], meme.FORMAT)
        self.assertIn(doc["data"]["rule"], ("rule v1 (before 28.11.2026)", "rule v2 (28.11.2026)", "mixed", "unknown"))
        self.assertEqual([m["id"] for m in doc["memes"]], [m["id"] for m in meme.MEMES])
        by = {m["id"]: m for m in doc["memes"]}
        for m in doc["memes"]:
            self.assertIn(m["label"], meme.LABELS)
            if m["kind"] != "not measurable":
                self.assertTrue(m["frames"], m["id"])
                self.assertIn(m["reference"], m["frames"], m["id"])
                for v in m["frames"].values():
                    self.assertTrue(v is None or 0 <= v <= 1, m["id"])
        self.assertEqual(by["M7"]["label"], "not measurable")
        self.assertEqual(by["M6"]["label"], "refuted")                                 # π > 3 is a place
        self.assertGreater(by["M6"]["places"]["Real.pi_gt_three"]["rank"], 0)
        # the Zorn lemmas all stand on the primary statement (the authors' slogan U11), so the two frames agree
        z = by["M2"]["frames"]
        self.assertEqual(z["primary statement, all places"], z["any zorn lemma, all places"])
        # Ring extends Semiring: whatever stands on Ring stands on Semiring
        r = by["M3"]["frames"]
        self.assertLessEqual(r["Ring, all places"], r["Semiring, all places"])
        # counting more axioms as non-constructive can only raise the share
        a = by["M1"]["frames"]
        self.assertLessEqual(a["choice, all places"], a["choice or propext, all places"])
        self.assertLessEqual(a["choice or propext, all places"], a["any of the three, all places"])

    def test_m5_has_four_translations_from_the_proof_sizes(self):
        doc = json.loads((ROOT / "rank/meme-lab.json").read_text(encoding="utf-8"))
        sizes = json.loads((ROOT / "world/data/proof-sizes.json").read_text(encoding="utf-8"))["proofs"]
        m5 = next(m for m in doc["memes"] if m["id"] == "M5")
        self.assertEqual(len(m5["translations"]), 4)
        labels = {r["id"]: r["label"] for r in m5["readings"]}
        self.assertEqual(labels["source length"], "refuted")
        self.assertEqual(labels["dependency depth"], "refuted")
        self.assertEqual(labels["down to Lean's core"], "exaggerated but the direction is right")
        self.assertEqual(m5["label"], "depends on the translation")
        self.assertFalse(m5["readings_agree"])
        self.assertEqual(m5["proof_sizes"]["one_add_one_eq_two"], sizes["one_add_one_eq_two"])
        core = next(r for r in m5["readings"] if r["id"] == "down to Lean's core")
        self.assertEqual(core["values"]["constants, any AddMonoidWithOne"], sizes["one_add_one_eq_two"]["transitive_constants"])
        self.assertIn("constants are not pages", m5["note"])
        self.assertIn("Principia Mathematica", m5["note"])

    def test_harder_results(self):
        doc = json.loads((ROOT / "rank/meme-lab.json").read_text(encoding="utf-8"))
        self.assertEqual([h["id"] for h in doc["harder"]], [h["id"] for h in meme.HARDER])
        for h in doc["harder"]:
            self.assertIn(h["label"], meme.LABELS, h["id"])
            self.assertIn(h["reference"], h["frames"], h["id"])
            labels = [t["label"] for t in h["translations"]]
            self.assertEqual(h["translations_agree"], len(set(labels)) == 1, h["id"])
            self.assertEqual(h["label"], meme.combine(labels), h["id"])
            for t in h["translations"]:
                self.assertIn(t["reference"], t["frames"], h["id"])
                for v in t["frames"].values():
                    self.assertTrue(v is None or 0 <= v <= 1, h["id"])
        by = {h["id"]: h for h in doc["harder"]}
        strict = next(t for t in by["H7"]["translations"] if t["id"] == "strict conditional")["frames"]
        # a deeper cut can only keep fewer of the users
        self.assertLessEqual(strict["choice, among the deepest quarter"], strict["choice, deeper than the median"])
        # Category is a place of Mathlib.CategoryTheory: free of every CategoryTheory place implies free of Category
        places = next(t for t in by["H6"]["translations"] if t["id"] == "places")["frames"]
        self.assertLessEqual(places["any CategoryTheory place, outside CategoryTheory, all places"],
                             places["Category, outside CategoryTheory, all places"])
        c = doc["harder_contradiction"]
        self.assertEqual(c["worlds"], len(c["areas"]))
        self.assertEqual(len(c["readings"]), 4)


if __name__ == "__main__":
    unittest.main()
