import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("aphorism_lab", ROOT / "world/aphorism_lab.py")
lab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lab)


class Toy:
    """t stands on a and b; a on c; b on c and d; c on e. Ranks: e 0, d 0, c 1, a 2, b 2, t 3."""
    def __init__(self):
        self.names = ["t", "a", "b", "c", "d", "e"]
        self.id = {n: i for i, n in enumerate(self.names)}
        self.rank = [3, 2, 2, 1, 0, 0]
        self._down = {0: [1, 2], 1: [3], 2: [3, 4], 3: [5], 4: [], 5: []}

    def down(self, i):
        return self._down[i]

    def closure(self, seeds):
        seen = bytearray(len(self.names))
        stack = list(seeds)
        for s in seeds:
            seen[s] = 1
        while stack:
            for u in self._down[stack.pop()]:
                if not seen[u]:
                    seen[u] = 1
                    stack.append(u)
        return seen


class Statistics(unittest.TestCase):
    def test_spearman(self):
        self.assertAlmostEqual(lab.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertAlmostEqual(lab.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)
        self.assertIsNone(lab.spearman([1, 1, 1], [1, 2, 3]))
        self.assertIsNone(lab.spearman([1, 2], [1, 2]))
        self.assertEqual(lab.average_ranks([5, 1, 5]), [2.5, 1.0, 2.5])

    def test_verdicts_report_the_threshold_band(self):
        self.assertEqual(lab.verdicts(0.55, 0.5), {"at": True, "minus": True, "plus": False})
        self.assertEqual(lab.verdicts(None, 0.5)["at"], None)

    def test_summarise(self):
        per = {"w1": {"f": 0.9, "g": 0.8}, "w2": {"f": 0.6, "g": 0.2}, "w3": {"f": None, "g": None}}
        s = lab.summarise(per, 0.5, "f")["at"]
        self.assertEqual(s["contexts"], 2)
        self.assertEqual(s["invariance"], 0.5)      # w1 holds in both frames, w2 flips
        self.assertEqual(s["universality"], 1.0)    # both hold in the reference frame f


class Graph(unittest.TestCase):
    def test_cone_and_rank_within(self):
        g = Toy()
        self.assertEqual(sorted(lab.cone(g, 0, 1)), [0, 1, 2])
        self.assertEqual(sorted(lab.cone(g, 0, None)), [0, 1, 2, 3, 4, 5])
        full = lab.rank_within(g, lab.cone(g, 0, None))
        self.assertEqual([full[i] for i in range(6)], g.rank)          # no cut: the rank itself
        cut = lab.rank_within(g, lab.cone(g, 0, 2))                     # e is cut off: c is a rim place
        self.assertEqual((cut[0], cut[3]), (2, 0))

    def test_longest_chain_tie_breaks(self):
        g = Toy()
        self.assertEqual(lab.longest_chain(g, 0, "small"), [0, 1, 3, 5])
        self.assertEqual(lab.longest_chain(g, 0, "large"), [0, 2, 3, 5])
        self.assertEqual(lab.spine_share(g, [0, 1, 3, 5], {0, 1, 2, 3, 4, 5}, 1), 5 / 6)

    def test_contradiction_counts_opposite_pairs_and_cycles(self):
        r = lab.contradiction({"x": [3, 2, 1], "y": [1, 3, 2], "z": [2, 1, 3]})
        self.assertEqual(r["disagreeing_pairs"], 3)
        self.assertEqual(r["majority_3_cycles"], 1)                     # the Condorcet cycle
        same = lab.contradiction({"x": [1, 2, 3], "y": [10, 20, 30]})
        self.assertEqual((same["disagreeing_pairs"], same["majority_3_cycles"]), (0, 0))


_spec2 = importlib.util.spec_from_file_location("aphorism_more", ROOT / "world/aphorism_more.py")
more = importlib.util.module_from_spec(_spec2)
_spec2.loader.exec_module(more)


class More(unittest.TestCase):
    def test_names_tokens_and_stems(self):
        self.assertEqual(more.tokens("Cardinal.continuum"), ["continuum"])
        self.assertEqual(more.tokens("IsCompactOperator"), ["is", "compact", "operator"])
        self.assertEqual(more.head("IsCompact"), "compact")
        self.assertEqual(more.stem("continuous", "suffix"), more.stem("continuum", "suffix"))    # continu
        self.assertEqual(more.stem("continuous", "prefix6"), more.stem("continuum", "prefix6"))  # contin
        self.assertNotEqual(more.stem("continuous", "token"), more.stem("continuum", "token"))
        self.assertEqual(more.stem("normal", "suffix"), "normal")                              # not "norm"
        self.assertEqual(more.area_of("Mathlib.Topology.Defs.Basic"), "Topology")
        self.assertEqual(more.module_distance("Mathlib.A.B", "Mathlib.A.C"), 2)

    def test_constructive_share_frames(self):
        # bits: c = 1, p = 2, q = 4; 255 = not listed
        axbits = bytearray([0, 1, 2, 7, 255])
        kinds = ["theorem", "theorem", "def", "def", "theorem"]
        self.assertEqual(more.constructive_share(range(5), axbits, kinds, 1, None), 2 / 4)          # 0 and 2
        self.assertEqual(more.constructive_share(range(5), axbits, kinds, 1 | 2 | 4, None), 1 / 4)  # 0 only
        self.assertEqual(more.constructive_share(range(5), axbits, kinds, 1, "theorem"), 1 / 2)
        frames = more.a5_frames(range(5), axbits, kinds)
        self.assertEqual(len(frames), 6)
        self.assertIn(more.A5_REFERENCE, frames)

    def test_meet_is_the_lowest_common_upper_place(self):
        g = Toy()
        rev = more.Reverse(g)
        self.assertEqual(sorted(rev.up(3)), [1, 2])
        self.assertEqual(more.meet(g, rev, 4, 5)["place"], "b")       # d and e: b stands on both (rank 2)
        self.assertEqual(more.meet(g, rev, 1, 2)["place"], "t")
        self.assertEqual(more.meet(g, rev, 3, 1)["place"], "a")       # a stands on c itself
        self.assertFalse(more.meet(g, rev, 4, 5, slack=1)["found"])   # bounded below rank 2
        self.assertTrue(more.meet(g, rev, 4, 5, slack=1)["bounded"])

    def test_found_routes_and_baseline_helpers(self):
        g = Toy()
        self.assertEqual(more.found_route(g, 0, "first name"), [0, 1, 3, 5])
        self.assertEqual(more.found_route(g, 0, "last name"), [0, 2, 4])      # b, then d (rank 0): shorter than rank
        self.assertEqual(more.jaccard_distance({1, 2}, {2, 3}), 1 - 1 / 3)
        self.assertEqual(more.below_share(0.5, [0.6, 0.7, 0.9]), 1.0)
        self.assertEqual(more.below_share(0.7, [0.6, 0.7, 0.9]), 0.5)
        self.assertIsNone(more.below_share(0.7, []))

    def test_authors_quotes_are_short_and_sourced(self):
        ids = [a["id"] for a in more.AUTHORS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(5 <= len(ids) <= 15)
        for a in more.AUTHORS:
            self.assertLessEqual(len(a["quote"].split()), 15, a["id"])
            self.assertTrue(a["source"].startswith("Mathlib/"), a["id"])
            self.assertTrue(a.get("test") or a.get("why"), a["id"])          # measurable, or why not
            path = ROOT / ".lake/packages/mathlib" / a["source"].split(",")[0]
            if path.exists():                                                # the quote is in the file, verbatim
                self.assertIn(a["quote"], " ".join(path.read_text(encoding="utf-8").split()), a["id"])


class Results(unittest.TestCase):
    def test_committed_results_have_every_aphorism(self):
        path = ROOT / "rank/aphorism-lab.json"
        if not path.exists():
            self.skipTest("rank/aphorism-lab.json not written yet")
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], lab.FORMAT)
        for key in list(lab.APHORISMS) + list(more.APHORISMS_MORE):
            self.assertIn("summary", doc[key])
            self.assertIn(key, doc["aphorisms"])
        self.assertEqual([a["id"] for a in doc["authors"]], [a["id"] for a in more.AUTHORS])
        for a in doc["authors"]:
            self.assertIn(a["measurable"], ("yes", "partly", "no"))
            self.assertEqual(a["agrees"] is None, a["measurable"] == "no", a["id"])
        frames = doc["A1"]["frames"]
        plane = [v["plane"] for v in frames.values()]
        self.assertLess(max(plane) - min(plane), 1e-9)                  # rotation/reflection: an invariant translation


def doc_cycles(path, key):
    return json.loads(path.read_text(encoding="utf-8"))[key]["majority_3_cycles"]


class Cards(unittest.TestCase):
    def test_cards_read_the_committed_results(self):
        import subprocess
        path = ROOT / "rank/aphorism-lab.json"
        if not path.exists():
            self.skipTest("rank/aphorism-lab.json not written yet")
        script = """
import { readFileSync } from "node:fs";
import { CARDS, cardReading, contradictionText, authorLine, nearText, foundText } from "./web/play/stories.js";
const d = JSON.parse(readFileSync("rank/aphorism-lab.json", "utf8"));
const out = CARDS.map(card => {
  const r = card.part ? d[card.key].summary[card.part] : d[card.key].summary;
  return [card.key, card.part ?? "", cardReading(r, card.contexts).kind, card.numbers(d),
          cardReading(r, card.contexts).line];
});
console.log(JSON.stringify({ cards: out, contradiction: contradictionText(d.contradiction),
  near: nearText(d.contradiction_near), found: foundText(d.contradiction_deeper_with_found),
  authors: d.authors.map(a => authorLine(a)) }));
"""
        run = subprocess.run(["node", "--input-type=module", "--eval", script], cwd=ROOT, capture_output=True,
                             text=True, encoding="utf-8")
        self.assertEqual(run.returncode, 0, run.stderr)
        out = json.loads(run.stdout)
        kinds = {(k, part): kind for k, part, kind, _, _ in out["cards"]}
        self.assertTrue({"A5", "A6", "A7"} <= {k for k, _ in kinds})
        for k, part, kind, numbers, line in out["cards"]:
            self.assertNotIn("undefined", numbers + line)
            self.assertNotIn("NaN", numbers + line)
        words = next(line for k, part, _, _, line in out["cards"] if (k, part) == ("A6", "per word"))
        self.assertIn("words", words)
        self.assertNotIn("worlds", words)
        self.assertIn(f"{doc_cycles(path, 'contradiction_near'):,}", out["near"])
        self.assertIn(f"{doc_cycles(path, 'contradiction_deeper_with_found'):,}", out["found"])
        verdicts = [a["verdict"] for a in out["authors"]]
        self.assertIn("Not measurable on this data", verdicts)
        self.assertTrue(all(v in ("Agrees", "Disagrees", "Not measured", "Not measurable on this data")
                            for v in verdicts))
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(kinds[("A1", "plane")], "Invariant")         # distances do not see a rotation
        self.assertEqual(kinds[("A1", "left-right")], "Frame")        # the left-right axis does
        for (k, part), kind in kinds.items():
            summary = doc[k]["summary"][part] if part else doc[k]["summary"]
            self.assertEqual(kind, "Invariant" if summary["at"]["invariance"] == 1 else "Frame")
        self.assertIn(f"{doc['contradiction']['majority_3_cycles']:,}", out["contradiction"])
        for word in ("realm", "dominion", "land share", "scaffold"):
            self.assertNotIn(word, (ROOT / "web/play/stories.js").read_text(encoding="utf-8").lower())

    def test_meme_cards_read_the_committed_results(self):
        """The "Memes, measured" section (world/meme_lab.py): every card shows a label line and a number."""
        import subprocess
        path = ROOT / "rank/meme-lab.json"
        if not path.exists():
            self.skipTest("rank/meme-lab.json not written yet")
        script = """
import { readFileSync } from "node:fs";
import { memeCard } from "./web/play/stories.js";
const d = JSON.parse(readFileSync("rank/meme-lab.json", "utf8"));
console.log(JSON.stringify(d.memes.map(m => [m.label, memeCard(m, d.worlds)])));
"""
        run = subprocess.run(["node", "--input-type=module", "--eval", script], cwd=ROOT, capture_output=True,
                             text=True, encoding="utf-8")
        self.assertEqual(run.returncode, 0, run.stderr)
        cards = json.loads(run.stdout)
        self.assertGreaterEqual(len(cards), 5)
        for label, card in cards:
            text = " ".join(str(v) for v in card.values() if v)
            self.assertNotIn("undefined", text)
            self.assertNotIn("NaN", text)
            self.assertTrue(card["line"], label)                                   # never a bare meme
            self.assertNotEqual(card["numbers"], "–", label)
            if label != "not measurable":
                self.assertRegex(card["numbers"], r"\d", label)
                self.assertTrue(card["frames"].startswith("Frames tried: "), label)
        self.assertIn("not measurable", [label for label, _ in cards])

    def test_harder_cards_show_translations_and_agreement(self):
        """The "Harder claims, measured" group: label line, a number, each translation with its verdict."""
        import subprocess
        path = ROOT / "rank/meme-lab.json"
        if not path.exists():
            self.skipTest("rank/meme-lab.json not written yet")
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not doc.get("harder"):
            self.skipTest("no harder claims measured yet")
        script = """
import { readFileSync } from "node:fs";
import { harderCard, harderClashText, memeCard } from "./web/play/stories.js";
const d = JSON.parse(readFileSync("rank/meme-lab.json", "utf8"));
console.log(JSON.stringify({ cards: d.harder.map(h => [h.label, h.translations_agree, harderCard(h)]),
  clash: harderClashText(d.harder_contradiction), m5: memeCard(d.memes.find(m => m.id === "M5"), d.worlds) }));
"""
        run = subprocess.run(["node", "--input-type=module", "--eval", script], cwd=ROOT, capture_output=True,
                             text=True, encoding="utf-8")
        self.assertEqual(run.returncode, 0, run.stderr)
        out = json.loads(run.stdout)
        self.assertEqual(len(out["cards"]), len(doc["harder"]))
        for (label, agree, card), h in zip(out["cards"], doc["harder"]):
            text = json.dumps(card, ensure_ascii=False)
            self.assertNotIn("undefined", text)
            self.assertNotIn("NaN", text)
            self.assertTrue(card["line"], label)
            self.assertRegex(card["numbers"], r"\d", label)
            self.assertEqual(len(card["translations"]), len(h["translations"]))
            for line, t in zip(card["translations"], h["translations"]):
                self.assertTrue(line.endswith(t["label"]))
            self.assertIn("agree" if agree else "disagree", card["agree"])
        self.assertIn("depends on the translation", [label for label, _, _ in out["cards"]])
        self.assertIn(f"{doc['harder_contradiction']['pairs']:,}", out["clash"])
        sizes = json.loads((ROOT / "world/data/proof-sizes.json").read_text(encoding="utf-8"))["proofs"]
        self.assertIn(f"{sizes['one_add_one_eq_two']['term_tree_nodes']:,}", out["m5"]["numbers"])
        self.assertIn(f"{sizes['one_add_one_eq_two']['transitive_constants']:,}", out["m5"]["numbers"])
        self.assertIn("disagree", out["m5"]["verdicts"])
        source = (ROOT / "web/play/stories.js").read_text(encoding="utf-8")
        self.assertNotIn("1,555", source)                                  # numbers come from the JSON
        self.assertIn("Harder claims, measured", source)


if __name__ == "__main__":
    unittest.main()
