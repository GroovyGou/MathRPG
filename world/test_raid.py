"""Tests for world/raid.py on a small graph whose raid board is known by hand.

    py -3 world/test_raid.py
"""
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("raid", ROOT / "world" / "raid.py")
raid = importlib.util.module_from_spec(spec)
spec.loader.exec_module(raid)

#   T stands on A and Q2;  A on Q1;  Q2 on Q1 and L;  Q1 on L;  L is land.
#   Q3 (flagged) stands on L, and only U (outside the realm) stands on Q3.
#   Flags: Q1 sorry (ready), Q2 axiom:X (waits on Q1), Q3 sorry (off the realm).
DOWN = {"T": ["A", "Q2"], "A": ["Q1"], "Q2": ["Q1", "L"], "Q1": ["L"], "L": [], "Q3": ["L"], "U": ["Q3"]}
RANKS = {"L": 0, "Q1": 1, "A": 2, "Q2": 2, "T": 3, "Q3": 1, "U": 2}
FLAGS = {"Q1": "sorry", "Q2": "axiom:X", "Q3": "sorry"}


def write(folder: Path, flags: dict) -> tuple[str, str, str]:
    ranks, edges, modules = folder / "r.tsv", folder / "e.tsv", folder / "m.tsv"
    ranks.write_text("".join(f"{n}\t{r}\n" for n, r in RANKS.items()), encoding="utf-8")
    edges.write_text("".join("\t".join([n] + qs) + "\n" for n, qs in DOWN.items()), encoding="utf-8")
    modules.write_text("".join(f"{n}\tM.{n}\t{flags.get(n, '')}\n" for n in DOWN), encoding="utf-8")
    return str(ranks), str(edges), str(modules)


def run(flags: dict) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        names, down, ranks, modules, fl, index = raid.load(*write(Path(tmp), flags))
    return raid.board(names, down, ranks, modules, fl, index["T"])


class Board(unittest.TestCase):
    def test_quests_impact_readiness(self):
        res = run(FLAGS)
        self.assertEqual(res["quests"], [
            {"name": "Q1", "module": "M.Q1", "rank": 1, "kind": "sorry", "kinds": ["sorry"], "impact": 3,
             "needs": [], "ready": True},                                           # A, Q2, T stand on Q1
            {"name": "Q2", "module": "M.Q2", "rank": 2, "kind": "axiom:X", "kinds": ["axiom:X"], "impact": 1,
             "needs": ["Q1"], "ready": False},                                      # T only
        ])
        self.assertEqual(res["ready"], ["Q1"])

    def test_critical_path(self):
        self.assertEqual([c["name"] for c in run(FLAGS)["critical_path"]], ["Q2", "Q1"])

    def test_summary(self):
        res = run(FLAGS)
        self.assertEqual(res["target"], "T")
        self.assertEqual(res["target_rank"], 3)
        # realm {T, A, Q2, Q1, L}; assumed {Q1, Q2, A, T}; land {L}
        self.assertEqual(res["summary"], {"realm": 5, "quests": 2, "ready_quests": 1, "assumed_places": 4,
                                          "land": 1, "land_share": 0.2})

    def test_quest_outside_the_realm_is_excluded(self):
        res = run(FLAGS)
        self.assertNotIn("Q3", [r["name"] for r in res["quests"]])
        self.assertNotIn("Q3", [c["name"] for c in res["critical_path"]])
        # a realm without Q1 and Q2's flags keeps only the off-realm flag: no quests at all
        self.assertEqual(run({"Q3": "sorry"})["summary"]["quests"], 0)

    def test_several_flags_on_one_place(self):
        r = run({"Q1": "sorry,axiom:FLT.knownin1980s"})["quests"][0]
        self.assertEqual((r["kind"], r["kinds"]), ("sorry,axiom:FLT.knownin1980s", ["sorry", "axiom:FLT.knownin1980s"]))

    def test_no_flags_means_all_land(self):
        res = run({})
        self.assertEqual(res["quests"], [])
        self.assertEqual(res["ready"], [])
        self.assertEqual(res["critical_path"], [])
        self.assertEqual(res["summary"], {"realm": 5, "quests": 0, "ready_quests": 0, "assumed_places": 0,
                                          "land": 5, "land_share": 1.0})

    def test_finished_matches_an_unflagged_board(self):
        res = raid.finished("T", 3, 5, ["propext", "Classical.choice", "Quot.sound"])
        unflagged = run({})
        for key in ("target", "target_rank", "summary", "quests", "ready", "critical_path"):
            self.assertEqual(res[key], unflagged[key], key)
        self.assertEqual(res["finished"]["axioms"], ["Classical.choice", "Quot.sound", "propext"])
        with self.assertRaises(ValueError):
            raid.finished("T", 3, 5, ["propext", "sorryAx"])     # sorry anywhere below: not finished
        with tempfile.TemporaryDirectory() as tmp:
            import json
            out = Path(tmp) / "f.json"
            self.assertEqual(raid.main(["--target", "T", "--finished", "3", "5", "propext,Quot.sound",
                                        "--json", str(out)]), 0)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["summary"]["land"], 5)
            self.assertEqual(raid.main(["--target", "T", "--finished", "3", "5", "propext,FLT.knownin1980s"]), 1)


class QuestCards(unittest.TestCase):
    """MR-0054: `--quests` embeds the card fields; without it the output is unchanged."""
    CARDS = {"format": "mathrpg-quests/1", "quests": [
        {"name": "Q1", "file": "M/Q1.lean", "line_start": 3, "line_end": 5, "statement_lean": "theorem Q1 : P :=",
         "statement_sha256": "ab", "blueprint": {"label": "thm:q1"}, "may_use": []}]}

    def cli(self, extra: list[str]) -> dict:
        import json
        with tempfile.TemporaryDirectory() as tmp:
            r, e, m = write(Path(tmp), FLAGS)
            cards = Path(tmp) / "cards.json"
            cards.write_text(json.dumps(self.CARDS), encoding="utf-8")
            out = Path(tmp) / "board.json"
            args = [r, e, m, "--target", "T", "--json", str(out)] + [str(cards) if x == "CARDS" else x for x in extra]
            self.assertEqual(raid.main(args), 0)
            res = json.loads(out.read_text(encoding="utf-8"))
        res.pop("seconds")
        return res

    def test_embed(self):
        res = self.cli(["--quests", "CARDS"])
        by = {r["name"]: r for r in res["quests"]}
        self.assertEqual(by["Q1"]["card"], {"file": "M/Q1.lean", "line_start": 3, "line_end": 5,
                                            "statement_lean": "theorem Q1 : P :=", "statement_sha256": "ab",
                                            "blueprint_label": "thm:q1"})
        self.assertIsNone(by["Q2"]["card"])
        self.assertEqual((by["Q1"]["impact"], by["Q1"]["name"]), (3, "Q1"))

    def test_without_the_flag_nothing_changes(self):
        res = self.cli([])
        self.assertTrue(all("card" not in r for r in res["quests"]))
        self.assertEqual(res["quests"], run(FLAGS)["quests"])


if __name__ == "__main__":
    unittest.main()
